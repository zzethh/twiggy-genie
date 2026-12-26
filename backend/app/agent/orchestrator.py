"""One conversation turn. Language understanding is delegated; every decision with consequences is made here, in code."""
import asyncio
import logging
import math
import re
import secrets
from datetime import datetime, timezone

import httpx

from app.agent import render
from app.agent.consent import Consent, grant, is_decline, is_explicit_yes
from app.agent.gateway import McpGateway, ToolResult
from app.agent.interpret import Interpreter, stem
from app.agent.ranking import build_options
from app.agent.schemas import AgentRequest, AgentResponse, Constraints, Interpretation, Option, Pending
from app.agent.state import Session, SessionNotFound, SessionStore
from app.services.safety import normalize_allergens

log = logging.getLogger("twiggy.agent")

KEEP_PENDING = {"view_cart", "help", "order_status", "inspect"}  # anything else invalidates a waiting preview
RESTAURANTS_TO_OPEN = 4
RE_PREVIEW = {"STALE_PREVIEW", "PRICE_CHANGED", "CONFIRMATION_EXPIRED", "CONFIRMATION_NOT_FOUND"}


class ShopError(Exception):
    """A tool failed in a way that makes "no results" the wrong thing to say."""

    def __init__(self, result: ToolResult):
        self.result = result


class Turn:
    """Everything one request produces."""

    def __init__(self, session: Session, gateway: McpGateway, request_id: str):
        self.session, self.gateway, self.request_id = session, gateway, request_id
        self.message, self.intent, self.reader = "", "unclear", "rules"
        self.recommendations: list[Option] = []
        self.cart = self.preview = self.order = None
        self.warnings: list[str] = []
        self.next_actions: list[str] = []
        self.requires_confirmation = False

    def reply(self, text: str, intent: str | None = None, **extra) -> "Turn":
        self.message = text
        self.intent = intent or self.intent
        for k, v in extra.items():
            setattr(self, k, v)
        return self


class AgentService:
    def __init__(self, mcp_target: str | httpx.AsyncBaseTransport, interpreter: Interpreter | None = None,
                 store: SessionStore | None = None):
        self.mcp_target = mcp_target
        self.background: set = set()  # turns running detached from their HTTP request
        self.interpreter = interpreter or Interpreter()
        self.store = store or SessionStore()

    # ---------------------------------------------------------------- entry point
    async def handle(self, owner: str, token: str, request: AgentRequest, progress=None, opened=None,
                     request_id: str | None = None) -> AgentResponse:
        """`owner` is the authenticated user id and `token` their bearer token, both from the server's own request
        context. Neither comes from the message, and the token is never stored in the session."""
        session, created = opened or self.store.open(request.session_id, owner)  # SessionNotFound for a stranger's id
        request_id = request_id or secrets.token_hex(6)
        async with self.store.turn(session):  # one turn at a time per conversation, across processes (SessionBusy otherwise)
            gateway = McpGateway(self.mcp_target, token)
            gateway.on_call = progress
            turn = Turn(session, gateway, request_id)
            if request.session_id and created:
                turn.warnings.append("Your earlier conversation expired, so we're starting fresh.")
            try:
                session.remember("user", request.message)
                await self._turn(turn, request.message)
            except Exception:
                log.exception("agent turn failed request=%s", request_id)
                turn.reply("Something went wrong on my side. Nothing was ordered. Please try again.", "unclear")
                session.pending = None
            finally:
                await gateway.aclose()
            session.remember("assistant", turn.message)
            pending = session.pending
            response = AgentResponse(
                pending_confirmation=None if pending is None else {
                    "stage": "second" if pending.stage == "await_reconfirm" else "first", "total": pending.total_paise / 100,
                    "requires_second": pending.requires_reconfirmation},
                session_id=session.id, request_id=request_id, message=turn.message, intent=turn.intent,
                recommendations=turn.recommendations, cart=turn.cart, order_preview=turn.preview, order=turn.order,
                requires_confirmation=turn.requires_confirmation, warnings=turn.warnings, next_actions=turn.next_actions,
                tool_calls=gateway.trace, interpreter=turn.reader)
            session.last_response = response  # saved with the state when the turn ends
        return response

    # ---------------------------------------------------------------- one turn
    async def _turn(self, t: Turn, message: str) -> None:
        s = t.session
        if s.pending is not None:
            consent = grant(message, s.pending)
            if consent is not None:
                t.intent = "confirm"
                return await self._place(t, consent)
            if is_decline(message):
                s.pending = None
                return t.reply("Okay, I haven't placed anything. Your cart is unchanged; tell me what to change, or say "
                               "“checkout” when you're ready.", "decline")
        elif is_explicit_yes(message):
            return t.reply("There's nothing waiting for your confirmation. Tell me what you'd like, or say “checkout” "
                           "to review your cart.", "unclear")

        interp, t.reader = await self.interpreter.interpret(message, self._summary(s))
        if "->" in t.reader:  # honest feedback when the language model failed and simpler matching took over
            t.warnings.append("My language model isn't responding, so I'm using simpler matching. Please check that the filters below are what you meant.")
        t.intent = interp.intent
        if interp.intent == "unclear" and s.pending is not None:
            return t.reply(f"I haven't placed anything yet and I'm still waiting on your answer about the "
                           f"{render.money(s.pending.total_paise)} order. Reply “yes” to place it, “no” to leave it, or tell me "
                           "what to change.", "unclear", requires_confirmation=True)
        if interp.intent not in KEEP_PENDING:
            s.pending = None
        handler = {
            "discover": self._discover, "order": self._discover, "select": self._select, "inspect": self._inspect,
            "set_quantity": self._set_quantity, "remove_item": self._remove, "swap_item": self._swap,
            "view_cart": self._view_cart, "clear_cart": self._clear, "preview": self._checkout,
            "cancel_order": self._cancel_order, "order_status": self._status, "decline": self._declined,
            "help": self._help, "unsupported": self._unsupported,
        }.get(interp.intent)
        if handler is None:
            return t.reply("What would you like to eat? A dish or cuisine, a budget or how spicy you like it all help.", "unclear")
        try:
            await handler(t, interp)
        except ShopError as failure:
            t.reply(render.error_text(failure.result.code, failure.result.message), t.intent, recommendations=[])

    @staticmethod
    def _summary(s: Session) -> dict:
        clean = lambda text: re.sub(r"[^\w .,'()&-]", "", text)[:60]
        return {"options": [{"n": o.n, "dish": clean(o.dish_name)} for o in s.options],
                "waiting_for_yes": s.pending is not None}

    # ---------------------------------------------------------------- discovery
    def _merge(self, s: Session, i: Interpretation) -> Constraints:
        old = Constraints() if i.fresh else s.constraints.model_copy()
        if i.fresh:  # a new request keeps what the user said about themselves, drops what they searched for
            old.veg_only, old.avoid_allergens = s.constraints.veg_only, list(s.constraints.avoid_allergens)
        for name in i.clear:  # "forget the budget": cleared first, so a new value in the same message still applies
            if name == "max_price":
                old.max_price_paise = None
            elif name == "spice":
                old.min_spice = old.max_spice = None
            else:
                setattr(old, name, None)
        if i.query is not None:
            old.query = i.query
        for field in ("cuisine", "restaurant", "min_rating", "max_eta", "min_spice", "max_spice"):
            if getattr(i, field) is not None:
                setattr(old, field, getattr(i, field))
        if i.max_price is not None:
            old.max_price_paise = i.max_price * 100
        if i.veg_only:
            old.veg_only = True
        if i.avoid_allergens:
            known, _ = normalize_allergens(i.avoid_allergens)
            old.avoid_allergens = sorted(set(old.avoid_allergens) | set(known))
        if i.quantity is not None:
            old.quantity = i.quantity
        elif i.fresh:
            old.quantity = 1
        if i.less_spicy:
            old.max_spice = 2
        if i.cheaper:
            anchor = [o.price_paise for o in s.options[:1]]
            if anchor:
                old.max_price_paise = max(100, anchor[0] - 100)
        return old

    async def _discover(self, t: Turn, i: Interpretation) -> None:
        s = t.session
        c = self._merge(s, i)
        unknown = normalize_allergens(i.avoid_allergens)[1]
        if unknown:
            t.warnings.append(f"I have no allergen data for {', '.join(unknown)}, so I can't check dishes against it. "
                              "Please ask the restaurant about it.")
        if not c.is_informative():
            return t.reply("What are you in the mood for? A dish or cuisine, a budget, or how spicy you like it would help.", "unclear")
        s.constraints = c
        options, excluded, safety = await self._search(t, c)
        if safety:
            self._safety_warnings(t, safety)
        label = render.constraint_summary(c)
        if not options:
            hint = ""
            if excluded["allergen_present"] or excluded["allergen_unverified"]:
                hint = " Some matches were removed because they contain or may contain an allergen you want to avoid."
            if c.restaurant:  # a restaurant that exists but is closed deserves a better answer than "not found"
                closed = await t.gateway.call("search_restaurants", query=c.restaurant, include_closed=True, limit=3)
                shut = [r for r in closed.data.get("restaurants", []) if not r["is_open"]] if closed.ok else []
                if shut:
                    return t.reply(f"{shut[0]['name']} is closed right now, so it can't take orders. Tell me what you'd like and I'll look elsewhere.", "discover")
            alts = await self._alternatives(t, c)  # clearly labelled; never added to the cart silently
            s.options = alts
            t.recommendations = alts
            text = f"I couldn't find anything that is safe for you matching {label or 'that'}.{hint}"
            if alts:
                text += "\nThe closest alternatives that do fit your diet and allergies (not what you asked for):\n" + render.option_lines(alts)
                text += "\nSay “add the first one” if one works, or tell me what else you'd like."
            else:
                text += " Try loosening the budget, time or spice level."
            return t.reply(text, "discover", next_actions=["loosen a constraint"] if not alts else ["add an alternative"])

        s.options = options
        t.recommendations = options
        if i.intent == "order":
            return await self._add_and_preview(t, options[0], c.quantity, picked_automatically=True, summary=label)
        t.reply(f"Here are the best matches for you ({label or 'your profile'}):\n{render.option_lines(options)}\n"
                "Say “add the first one” to order it, or tell me what to change (cheaper, less spicy, another cuisine).",
                "discover", next_actions=["add the first one", "show cheaper options"])

    async def _alternatives(self, t: Turn, c: Constraints) -> list[Option]:
        """Loosen the request step by step (drop leading dish words, then the dish, restaurant and cuisine). Safety
        filters, budget and time are never loosened."""
        ladder = []
        words = (c.query or "").split()
        for k in range(1, len(words)):
            ladder.append(c.model_copy(update={"query": " ".join(words[k:]), "restaurant": None}))
        if c.query or c.restaurant or c.cuisine:
            ladder.append(c.model_copy(update={"query": None, "restaurant": None, "cuisine": None}))
        for relaxed in ladder:
            options, _, _ = await self._search(t, relaxed)
            if options:
                return options
        return []

    async def _search(self, t: Turn, c: Constraints) -> tuple[list[Option], dict, dict | None]:
        per_unit = None if c.max_price_paise is None else max(1, c.max_price_paise // c.quantity // 100)
        def look(dish):
            return t.gateway.call("search_restaurants", query=c.restaurant, cuisine=c.cuisine, dish=dish,
                                  veg_only=True if c.veg_only else None, max_price=per_unit, min_rating=c.min_rating,
                                  max_eta_minutes=c.max_eta, limit=12)
        # The shop matches dish names by substring, so "biryanis" must be looked up as "biryani".
        words = [stem(w) for w in (c.query or "").split()]
        res = await look(" ".join(words) or None)
        if res.ok and not res.data["restaurants"] and len(words) > 1:
            res = await look(words[-1])  # words may not be adjacent in the menu name; ranking still needs all of them
        excluded = {"allergen_unverified": 0, "allergen_present": 0, "other": 0}
        if not res.ok:
            raise ShopError(res)
        safety, ids = res.data["safety"], [r["id"] for r in res.data["restaurants"]]
        menus: list[dict] = []
        options: list[Option] = []
        for start in range(0, min(len(ids), RESTAURANTS_TO_OPEN * 2), RESTAURANTS_TO_OPEN):
            batch = ids[start:start + RESTAURANTS_TO_OPEN]
            results = await asyncio.gather(*[t.gateway.call("get_menu", restaurant_id=r, safe_only=True) for r in batch])
            if not menus and all(not r.ok for r in results):
                raise ShopError(results[0])
            menus += [r.data for r in results if r.ok]
            options, excluded = build_options(menus, c)
            if len(options) >= 3:
                break
        return options, excluded, safety

    def _safety_warnings(self, t: Turn, safety: dict) -> None:
        if safety.get("warning") and safety["warning"] not in t.warnings:
            t.warnings.append(safety["warning"])

    def _tool_failed(self, t: Turn, res: ToolResult) -> Turn:
        return t.reply(render.error_text(res.code, res.message))

    async def _inspect(self, t: Turn, i: Interpretation) -> None:
        option = self._option(t, i)
        if option is None:
            return t.reply("Which one do you mean? I don't have a numbered list to refer to yet — tell me what you'd like.", "unclear")
        t.reply(f"{option.dish_name} from {option.restaurant_name}: {render.money(option.price_paise)}, {option.reason}, rated "
                f"{option.restaurant_rating} as a restaurant. Say “add it” to order it, or ask for other options.",
                "inspect", recommendations=[option], next_actions=[f"add option {option.n}"])

    def _option(self, t: Turn, i: Interpretation) -> Option | None:
        if i.option_index is None:
            return None
        return next((o for o in t.session.options if o.n == i.option_index), None)

    # ---------------------------------------------------------------- cart
    async def _select(self, t: Turn, i: Interpretation) -> None:
        option = self._option(t, i)
        if option is None:
            return t.reply("Which one do you mean? I can only add from the list I showed you — ask me for options first.", "unclear")
        await self._add_and_preview(t, option, i.quantity or t.session.constraints.quantity)

    async def _add_and_preview(self, t: Turn, option: Option, quantity: int, picked_automatically: bool = False,
                               summary: str = "") -> None:
        res = await t.gateway.call("add_to_cart", dish_id=option.dish_id, quantity=quantity)
        if not res.ok:
            if res.code == "CART_RESTAURANT_MISMATCH":
                return t.reply(f"Your cart already has items from another restaurant, and I won't swap it silently. Say “clear my "
                               f"cart” if you want {option.dish_name} from {option.restaurant_name} instead.", "select")
            return t.reply(render.error_text(res.code, res.message) + " I haven't changed your cart.", "select")
        t.session.selected_dish_id = option.dish_id
        t.cart = res.data
        await self._preview(t, lead=(f"I picked the best match for {summary or 'you'}: {option.dish_name} from "
                                     f"{option.restaurant_name} ({option.reason}). Say “show options” to see others.\n"
                                     if picked_automatically else ""))

    async def _preview(self, t: Turn, lead: str = "") -> None:
        res = await t.gateway.call("preview_order")
        if not res.ok:
            t.session.pending = None
            return t.reply(lead + render.error_text(res.code, res.message), "preview")
        p = res.data
        total = round(p["total"] * 100)
        t.session.pending = Pending(confirmation_id=p["confirmation_id"], total_paise=total, expires_at=p["expires_at"],
                                    cart_version=p["cart_version"], requires_reconfirmation=p["requires_reconfirmation"])
        self._safety_warnings(t, p["safety"])
        t.reply(lead + render.preview_text(p, total), "preview", preview=p, requires_confirmation=True,
                next_actions=["yes", "make it two", "cancel"])

    async def _checkout(self, t: Turn, i: Interpretation) -> None:
        await self._preview(t)

    async def _view_cart(self, t: Turn, i: Interpretation) -> None:
        res = await t.gateway.call("view_cart")
        if not res.ok:
            return self._tool_failed(t, res)
        t.cart = res.data
        pending = t.session.pending
        if pending and pending.cart_version != res.data["cart_version"]:
            t.session.pending = None
        text = "Your cart is empty." if res.data["is_empty"] else (
            f"Your cart ({res.data['restaurant']['name']}):\n{render.cart_lines(res.data)}\nTotal ₹{res.data['total']:g}. "
            "Say “checkout” to review the order.")
        if t.session.pending is not None:
            text = text.replace("Say “checkout” to review the order.", "Reply “yes” to place this order, or tell me what to change.")
            t.requires_confirmation = True
        t.reply(text, "view_cart")

    async def _clear(self, t: Turn, i: Interpretation) -> None:
        res = await t.gateway.call("add_to_cart", mode="clear")
        if not res.ok:
            return self._tool_failed(t, res)
        t.session.selected_dish_id = None
        t.cart = res.data
        t.reply("I've emptied your cart.", "clear_cart")

    async def _cart_item(self, t: Turn, i: Interpretation) -> tuple[dict | None, dict | None]:
        """Which cart line does the user mean? Returns (line, cart) or (None, cart) after asking one question."""
        res = await t.gateway.call("view_cart")
        if not res.ok:
            self._tool_failed(t, res)
            return None, None
        cart, items = res.data, res.data["items"]
        if not items:
            t.reply("Your cart is empty. Which dish would you like me to add?", "unclear")
            return None, cart
        match = None
        if i.item_text:
            words = {stem(w) for w in i.item_text.lower().split()}
            hits = [x for x in items if words <= {stem(w) for w in re.findall(r"[a-z']+", x["name"].lower())}]
            if len(hits) == 1:
                match = hits[0]
            elif hits:
                names = ", ".join(f"“{x['name']}”" for x in hits)
                t.reply(f"Which one do you mean: {names}?", "unclear")
                return None, cart
        elif i.option_index and i.option_index <= len(items):
            match = items[i.option_index - 1]
        elif t.session.selected_dish_id:
            match = next((x for x in items if x["dish_id"] == t.session.selected_dish_id), None)
        if match is None and len(items) == 1 and not i.item_text and not i.option_index:
            match = items[0]
        if match is None:
            names = ", ".join(f"“{x['name']}”" for x in items)
            t.reply(f"Which item do you mean? Your cart has {names}.", "unclear")
            return None, cart
        return match, cart

    async def _set_quantity(self, t: Turn, i: Interpretation) -> None:
        if i.quantity is None:
            return t.reply("How many would you like?", "unclear")
        line, cart = await self._cart_item(t, i)
        if line is None:
            return
        res = await t.gateway.call("add_to_cart", dish_id=line["dish_id"], quantity=i.quantity, mode="set")
        if not res.ok:
            return t.reply(render.error_text(res.code, res.message) + " Your cart is unchanged.", "set_quantity")
        t.cart = res.data
        await self._preview(t, lead=f"Updated: {i.quantity} × {line['name']}.\n")

    async def _remove(self, t: Turn, i: Interpretation) -> None:
        line, cart = await self._cart_item(t, i)
        if line is None:
            return
        res = await t.gateway.call("add_to_cart", dish_id=line["dish_id"], quantity=0, mode="set")
        if not res.ok:
            return t.reply(render.error_text(res.code, res.message) + " Your cart is unchanged.", "remove_item")
        t.cart = res.data
        if res.data["is_empty"]:
            t.session.selected_dish_id = None
            return t.reply(f"Removed {line['name']}. Your cart is now empty.", "remove_item")
        await self._preview(t, lead=f"Removed {line['name']}.\n")

    async def _swap(self, t: Turn, i: Interpretation) -> None:
        if not (i.less_spicy or i.cheaper):
            return t.reply("What should I look for instead — something less spicy, or cheaper?", "unclear")
        line, cart = await self._cart_item(t, i)
        if line is None:
            return
        menu = await t.gateway.call("get_menu", restaurant_id=cart["restaurant"]["id"], safe_only=True)
        if not menu.ok:
            return self._tool_failed(t, menu)
        dishes = menu.data["dishes"]
        current = next((d for d in dishes if d["id"] == line["dish_id"]), None)
        if current is None:
            return t.reply(f"I couldn't look up {line['name']} to compare. Your cart is unchanged.", "swap_item")
        extra = t.session.constraints.avoid_allergens
        pool = [d for d in dishes if d["id"] != current["id"] and d["is_available"] and d["safe_for_user"]
                and d["veg_type"] == current["veg_type"]
                and (not i.less_spicy or d["spice_level"] < current["spice_level"])
                and (not i.cheaper or d["price"] < current["price"])
                and (not extra or (d["allergens"] is not None and not set(extra) & set(d["allergens"])))]
        if not pool:
            return t.reply(f"There's nothing {'less spicy' if i.less_spicy else 'cheaper'} than {line['name']} here that fits you. "
                           "Your cart is unchanged.", "swap_item")
        best = max(pool, key=lambda d: (d["rating"] - abs(d["price"] - current["price"]) / 200, d["id"]))
        added = await t.gateway.call("add_to_cart", dish_id=best["id"], quantity=line["quantity"])
        if not added.ok:
            return t.reply(render.error_text(added.code, added.message) + " Your cart is unchanged.", "swap_item")
        removed = await t.gateway.call("add_to_cart", dish_id=line["dish_id"], quantity=0, mode="set")
        t.cart = removed.data if removed.ok else added.data
        t.session.selected_dish_id = best["id"]
        await self._preview(t, lead=(f"Swapped {line['name']} (spice {current['spice_level']}, ₹{current['price']:g}) for {best['name']} "
                                     f"(spice {best['spice_level']}, ₹{best['price']:g}).\n"))

    # ---------------------------------------------------------------- placing
    async def _place(self, t: Turn, consent: Consent) -> None:
        s, pending = t.session, t.session.pending
        if datetime.fromisoformat(pending.expires_at.replace("Z", "+00:00")) <= datetime.now(timezone.utc):
            s.pending = None  # a yes to an expired preview is not a yes to a new one
            return await self._preview(t, lead="That preview expired, so nothing was placed. Here is a fresh one.\n")
        started = datetime.now(timezone.utc)
        s.pending = None  # a confirmation is used at most once per yes
        res = await t.gateway.call(
            "place_order", consent=consent, confirmation_id=consent.confirmation_id,
            reconfirm_total=None if consent.reconfirm_total_paise is None else consent.reconfirm_total_paise / 100)
        if res.ok:
            s.last_order_id = res.data["order_id"]
            s.selected_dish_id = None
            return t.reply(render.order_text(res.data), "confirm", order=res.data, next_actions=["where is my order"])
        if res.code == "RECONFIRMATION_REQUIRED":
            total = round(res.details.get("total", pending.total_paise / 100) * 100)
            reasons = res.details.get("reasons", [])
            s.pending = pending.model_copy(update={"stage": "await_reconfirm", "total_paise": total})
            return t.reply(render.reconfirm_text(total, reasons), "confirm", requires_confirmation=True,
                           next_actions=["yes", "no"])
        if res.code == "ORDER_STATUS_INDETERMINATE":
            return await self._recover(t, started)
        if res.code in RE_PREVIEW:
            why = {"PRICE_CHANGED": "a price changed", "STALE_PREVIEW": "your cart changed"}.get(res.code, "the preview was no longer valid")
            return await self._preview(t, lead=f"I didn't place the order because {why}. Here is the updated order.\n")
        t.reply(render.error_text(res.code, res.message) + " Nothing was ordered.", "confirm")

    async def _recover(self, t: Turn, started: datetime) -> None:
        """place_order's outcome is unknown. Look, never retry."""
        recent = await t.gateway.call("track_order")
        if recent.ok:
            for o in recent.data["recent_orders"]:
                if datetime.fromisoformat(o["created_at"].replace("Z", "+00:00")) >= started:
                    t.session.last_order_id = o["order_id"]
                    return t.reply("The connection dropped, but I checked and your order did go through.\n" + render.order_text(o),
                                   "confirm", order=o)
        t.reply("I couldn't confirm whether your order was placed, and I haven't tried again, to avoid ordering twice. "
                "Ask me “where is my order” in a minute; if it isn't there, say “checkout” to start again.", "confirm")

    # ---------------------------------------------------------------- orders
    async def _status(self, t: Turn, i: Interpretation) -> None:
        oid = t.session.last_order_id
        res = await t.gateway.call("track_order", order_id=oid)
        if not res.ok:
            return t.reply(render.error_text(res.code, res.message), "order_status")
        orders = [res.data["order"]] if res.data["order"] else res.data["recent_orders"][:3]
        if not orders:
            return t.reply("You don't have any orders yet.", "order_status")
        t.order = orders[0]
        lines = "\n".join(f"• {o['order_id']} from {o['restaurant']['name']}: {o['status']} (₹{o['total']:g})" for o in orders)
        t.reply(f"Here's where things stand:\n{lines}", "order_status")

    async def _cancel_order(self, t: Turn, i: Interpretation) -> None:
        oid = t.session.last_order_id
        if oid is None:
            recent = await t.gateway.call("track_order")
            live = [o for o in recent.data["recent_orders"] if o["status"] in ("PLACED", "ACCEPTED")] if recent.ok else []
            if len(live) != 1:
                return t.reply("Which order should I cancel? " + ("Tell me the order id." if live else "I don't see one that can still be cancelled."), "unclear")
            oid = live[0]["order_id"]
        res = await t.gateway.call("cancel_order", order_id=oid)
        if not res.ok:
            return t.reply(render.error_text(res.code, res.message), "cancel_order")
        t.order = res.data
        t.reply(f"Order {oid} is cancelled.", "cancel_order", order=res.data)

    async def _unsupported(self, t: Turn, i: Interpretation) -> None:
        kind = i.unsupported or "nutrition"
        t.reply(render.UNSUPPORTED[kind], "unsupported",
                next_actions=["vegetarian, no dairy, no egg"] if kind == "vegan" else ["vegetarian dinner under 300"])

    async def _help(self, t: Turn, i: Interpretation) -> None:
        t.reply(render.HELP, "help")

    async def _declined(self, t: Turn, i: Interpretation) -> None:
        t.reply("No problem. Tell me whenever you want something.", "decline")
