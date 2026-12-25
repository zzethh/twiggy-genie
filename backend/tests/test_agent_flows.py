"""Conversations through the real agent, MCP server, backend and Postgres."""
from sqlalchemy import func, select

from app.models import Cart, CartItem, Order

from agent_helpers import Chat
from mcp_helpers import token_for


def orders(db):
    db.expire_all()
    return db.scalars(select(Order).order_by(Order.created_at)).all()


def chat(live_url, **profile) -> Chat:
    return Chat(live_url, token_for(live_url, **profile))


def test_one_shot_order_needs_a_yes_and_respects_every_constraint(live_url, db):
    c = chat(live_url, diet="veg", allergens=["peanut"], city="Bengaluru", budget=1000)
    r = c.say("order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian")
    assert r.intent == "preview" and r.requires_confirmation and r.order_preview and not orders(db)
    assert "place_order" not in c.all_tools()
    p = r.order_preview
    assert p["total"] <= 300 and p["eta_minutes"] <= 30
    dish = db.get(__import__("app.models", fromlist=["Dish"]).Dish, p["items"][0]["dish_id"])
    assert dish.veg_type == "veg" and "peanut" not in dish.allergens and dish.spice_level >= 3

    done = c.say("yes")
    assert done.order and done.order["status"] == "PLACED" and "placed" in done.message
    assert [o.id for o in orders(db)] == [done.order["order_id"]]
    assert c.all_tools().count("place_order") == 1


def test_things_that_are_not_a_yes_never_place_the_order(live_url, db):
    c = chat(live_url, diet="nonveg", city="Mumbai")
    c.say("chicken biryani for two")
    for text in ("looks good", "what is the total?", "maybe", "sounds great"):
        r = c.say(text)
        assert not orders(db), text
        assert "place_order" not in c.all_tools(), text
        assert r.requires_confirmation, text  # the preview is still waiting, and it says so
    assert c.say("yes").order and len(orders(db)) == 1


def test_asking_for_a_cheaper_one_replaces_the_waiting_preview(live_url, db):
    c = chat(live_url, diet="nonveg", city="Mumbai")
    c.say("chicken biryani for two")
    r = c.say("can you make it cheaper")  # a new search, not an answer
    assert r.intent == "discover" and not r.requires_confirmation
    assert "nothing waiting" in c.say("yes").message and not orders(db)


def test_no_declines_and_a_later_bare_yes_has_nothing_to_confirm(live_url, db):
    c = chat(live_url, city="Mumbai")
    c.say("order chicken biryani")
    assert "haven't placed" in c.say("no").message
    r = c.say("yes")
    assert not orders(db) and "nothing waiting" in r.message and not r.tool_calls


def test_a_yes_belongs_to_the_latest_preview_only(live_url, db):
    c = chat(live_url, city="Mumbai")
    first = c.say("chicken biryani for two")
    second = c.say("make it three")  # edits the cart, so the first preview is dead
    assert first.order_preview["confirmation_id"] != second.order_preview["confirmation_id"]
    placed = c.say("yes")
    assert placed.order["total"] == second.order_preview["total"] and len(orders(db)) == 1


def test_ambiguous_requests_get_one_clarifying_question_and_no_tools(live_url, db):
    c = chat(live_url, city="Delhi")
    r = c.say("something nice")
    assert r.intent == "unclear" and r.message.count("?") == 1 and not r.tool_calls and not r.recommendations
    r = c.say("make it two")  # nothing to make two of
    assert r.intent == "unclear" and "cart is empty" in r.message and c.all_tools() == ["view_cart"]
    assert not orders(db)


def test_multi_turn_options_selection_quantity_and_edit(live_url, db):
    c = chat(live_url, diet="veg", allergens=["dairy"], city="Mumbai")
    r = c.say("a vegetarian dinner without dairy under 350")
    assert r.intent == "discover" and 1 < len(r.recommendations) <= 5 and not r.requires_confirmation
    assert all(o.price_paise <= 35000 and o.veg_type == "veg" and "dairy" not in o.allergens for o in r.recommendations)
    second = r.recommendations[1]

    r = c.say("What about the second one?")  # looks, does not add
    assert r.intent == "inspect" and second.dish_name in r.message and c.tools_used() == []

    r = c.say("Add the second one.")
    assert r.order_preview["items"][0]["dish_id"] == second.dish_id and r.requires_confirmation

    r = c.say("make it two")
    assert r.order_preview["items"][0]["quantity"] == 2 and abs(r.order_preview["total"] - 2 * second.price_paise / 100) < 0.01

    r = c.say("Remove the first item.")
    assert "cart is now empty" in r.message and not r.requires_confirmation and not orders(db)
    assert db.scalar(select(func.count()).select_from(CartItem)) == 0


def test_constraints_persist_across_turns_and_cheaper_is_cheaper(live_url):
    c = chat(live_url, diet="veg", city="Pune")
    first = c.say("a vegetarian dinner under 350")
    cheaper = c.say("Show cheaper options")
    assert cheaper.recommendations and all(o.price_paise < first.recommendations[0].price_paise for o in cheaper.recommendations)
    assert all(o.veg_type == "veg" for o in cheaper.recommendations)  # still vegetarian
    only = c.say("only vegetarian options now")
    assert only.recommendations and all(o.veg_type == "veg" for o in only.recommendations)


def test_swap_for_something_less_spicy_keeps_quantity_and_shows_the_change(live_url, db):
    c = chat(live_url, diet="veg", city="Mumbai")
    c.say("order 2 paneer tikka")
    cart = c.say("view my cart")
    assert cart.cart["items"], "needs a paneer dish in the cart for this scenario"
    before = cart.cart["items"][0]
    r = c.say("swap the paneer for something less spicy")
    assert r.intent in ("preview", "unclear", "swap_item")
    if r.intent == "preview":
        new = r.order_preview["items"][0]
        assert new["dish_id"] != before["dish_id"] and new["quantity"] == before["quantity"] and "Swapped" in r.message
        assert not orders(db)


def test_allergy_refusal_offers_labelled_alternatives_that_are_safe(live_url, db):
    c = chat(live_url, diet="nonveg", allergens=["shellfish"], city="Chennai")
    r = c.say("I want prawn curry")
    assert not r.requires_confirmation and not orders(db)
    assert "couldn't find" in r.message and "not what you asked for" in r.message
    assert "add_to_cart" not in c.all_tools()
    for o in r.recommendations:
        assert "shellfish" not in o.allergens and "prawn" not in o.dish_name.lower()

    c2 = chat(live_url, diet="nonveg", allergens=["egg"], city="Mumbai")
    r2 = c2.say("egg fried rice please")
    assert not r2.requires_confirmation and all("egg" not in (o.allergens or []) for o in r2.recommendations)


def test_conversational_allergen_is_a_hard_filter_even_if_profile_lacks_it(live_url, db):
    c = chat(live_url, diet="nonveg", allergens=[], city="Hyderabad")
    r = c.say("chinese food, I am allergic to soy")  # no Chinese dish in the dataset is soy-free
    assert "couldn't find" in r.message and "not what you asked for" in r.message and not r.requires_confirmation
    assert all("soy" not in o.allergens for o in r.recommendations)
    r = c.say("a vegetarian dinner")
    assert r.recommendations and all("soy" not in o.allergens for o in r.recommendations)  # remembered for the conversation


def test_unverifiable_allergen_is_flagged_not_filtered(live_url):
    c = chat(live_url, diet="veg", allergens=["sesame"], city="Pune")
    r = c.say("chinese food")
    assert r.recommendations and any("sesame" in w for w in r.warnings)
    r = c.say("a dessert, no sesame")
    assert any("no allergen data for sesame" in w for w in r.warnings)


def test_large_order_needs_two_separate_yeses(live_url, db):
    c = chat(live_url, diet="veg", city="Mumbai", budget=400)
    r = c.say("order 12 paneer biryanis for the office")
    assert r.order_preview["total"] > 2000 and r.order_preview["requires_reconfirmation"]
    assert set(r.order_preview["reconfirm_reasons"]) == {"HIGH_VALUE", "OVER_BUDGET"}
    assert "second time" in r.message
    total = r.order_preview["total"]

    r = c.say("yes")
    assert r.requires_confirmation and not r.order and not orders(db)
    assert f"{round(total):,}" in r.message.replace("₹", "") and "once more" in r.message

    for filler in ("looks good", "what's the total?", "hmm ok"):
        c.say(filler)
        assert not orders(db), filler
    r = c.say("yes")
    assert r.order and abs(r.order["total"] - total) < 0.01 and len(orders(db)) == 1


def test_saying_no_at_the_second_stage_leaves_it_unplaced(live_url, db):
    c = chat(live_url, diet="veg", city="Mumbai", budget=400)
    c.say("order 12 paneer biryanis for the office")
    c.say("yes")
    assert "haven't placed" in c.say("no").message
    assert not orders(db) and "nothing waiting" in c.say("yes").message


def test_cart_from_another_restaurant_is_never_swapped_silently(live_url, db):
    c = chat(live_url, city="Mumbai")
    c.say("chicken biryani for two")
    first_restaurant = c.last.order_preview["restaurant"]["id"]
    r = c.say("order a dessert")
    cart = c.say("view cart").cart
    assert cart["restaurant"]["id"] == first_restaurant
    if "another restaurant" in r.message:
        assert "clear my cart" in r.message and not r.requires_confirmation


def test_clear_cart_then_order_from_elsewhere(live_url, db):
    c = chat(live_url, city="Mumbai")
    c.say("chicken biryani for two")
    assert c.say("clear my cart").cart["is_empty"]
    assert c.say("view cart").message == "Your cart is empty."


def test_order_status_and_cancel(live_url, db):
    c = chat(live_url, city="Mumbai")
    c.say("order chicken biryani")
    oid = c.say("yes").order["order_id"]
    assert oid in c.say("where is my order").message
    r = c.say("cancel my order")
    assert r.order["status"] == "CANCELLED" and db.get(Order, oid) is not None
    again = c.say("cancel my order")
    assert "already cancelled" in again.message and again.order is None


def test_no_results_explains_and_does_not_invent(live_url, db):
    c = chat(live_url, city="Chennai")
    r = c.say("I want something under 20 rupees")
    assert not r.recommendations and "couldn't find" in r.message and not orders(db)
    assert "add_to_cart" not in c.all_tools()


def test_restaurant_by_name_and_unknown_restaurant(live_url):
    c = chat(live_url, diet="nonveg", allergens=["peanut"], city="Bengaluru")
    r = c.say("order from Spice House 7, whatever they recommend")
    assert not r.requires_confirmation or all("peanut" not in (o.allergens or []) for o in r.recommendations)
    assert "couldn't find" in r.message or r.order_preview


def test_help_and_greeting_use_no_tools(live_url):
    c = chat(live_url)
    assert c.say("help").intent == "help" and c.all_tools() == []


def test_pending_confirmation_is_reported_structurally(live_url):
    c = chat(live_url, diet="veg", city="Mumbai", budget=400)
    assert c.say("help").pending_confirmation is None
    r = c.say("order 12 paneer biryanis for the office")
    assert r.pending_confirmation == {"stage": "first", "total": r.order_preview["total"], "requires_second": True}
    r2 = c.say("yes")
    assert r2.pending_confirmation["stage"] == "second" and r2.pending_confirmation["total"] == r.order_preview["total"]
    assert c.say("yes").pending_confirmation is None
    assert chat(live_url, city="Mumbai").say("chicken biryani for two").pending_confirmation["requires_second"] is False


def test_nutrition_and_vegan_requests_are_declined_honestly_without_tools(live_url, db):
    c = chat(live_url, diet="veg", city="Mumbai")
    r = c.say("highest protein meal")
    assert r.intent == "unsupported" and "don't have nutrition information" in r.message and not r.tool_calls and not r.recommendations
    assert "won't guess" in r.message and not any(ch.isdigit() for ch in r.message.replace("₹", ""))
    r = c.say("show me vegan options")
    assert r.intent == "unsupported" and "no vegan label" in r.message and not r.tool_calls
    assert r.next_actions == ["vegetarian, no dairy, no egg"]
    r = c.say("vegetarian, no dairy, no egg")  # the suggested follow-up works and applies both allergens
    assert r.recommendations and all("dairy" not in o.allergens and "egg" not in o.allergens and o.veg_type == "veg" for o in r.recommendations)
    assert c.say("a non-vegan burger").intent != "unsupported"


def test_a_closed_restaurant_is_reported_as_closed_not_as_missing(live_url, db):
    from app.models import Restaurant
    closed = db.get(Restaurant, "R013")
    c = chat(live_url, city=closed.city)
    r = c.say(f"order from {closed.name}")
    assert "is closed right now" in r.message and closed.name in r.message and not r.requires_confirmation and not orders(db)
