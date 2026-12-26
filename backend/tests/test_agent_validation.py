"""Evidence validation, constraint removal and the fallback policy. One test per failure mode found in the model evaluations."""
import asyncio
import json

import pytest

from app.agent.interpret import Interpreter, RulesReader
from app.agent.providers import MockProvider, ProviderError
from app.agent.schemas import Interpretation
from app.agent.validate import validate

R = RulesReader()


def check(raw: dict, message: str):
    return validate(Interpretation(**raw), message, R)


# ---- spurious constraints seen in the live evaluations --------------------------------------------------------------
@pytest.mark.parametrize("raw,message,field", [
    ({"intent": "discover", "restaurant": "Chennai"}, "anything tasty around in Chennai?", "restaurant"),       # a city is not a restaurant
    ({"intent": "discover", "query": "tasty"}, "anything tasty around in Chennai?", None),                      # words the user did write stay
    ({"intent": "discover", "cuisine": "jain"}, "jain food only please", "cuisine"),                           # not a cuisine
    ({"intent": "discover", "cuisine": "Italian"}, "show me food", "cuisine"),                                # invented
    ({"intent": "discover", "min_spice": 3}, "vegetarian Chinese, medium to mild spice", None),               # spice cue exists
    ({"intent": "discover", "min_spice": 3}, "vegetarian Chinese below 280", "min_spice"),                    # no spice cue at all
    ({"intent": "discover", "min_rating": 4.0}, "North Indian under 300", "min_rating"),
    ({"intent": "discover", "max_eta": 20}, "vegetarian dinner for 20", "max_eta"),
    ({"intent": "discover", "cheaper": True}, "show me dosa", "cheaper"),
    ({"intent": "discover", "less_spicy": True}, "show me dosa", "less_spicy"),
    ({"intent": "discover", "veg_only": True}, "show me chicken curry", "veg_only"),
    ({"intent": "discover", "veg_only": True}, "show me non-veg curry", "veg_only"),
    ({"intent": "discover", "item_text": "pizza"}, "remove it", "item_text"),
    ({"intent": "discover", "avoid_allergens": ["peanut"]}, "show me dosa", "avoid_allergens"),
])
def test_unsupported_fields_are_dropped(raw, message, field):
    out, report = check(raw, message)
    if field is None:
        assert not [d for d in report["dropped"] if d.split(":")[0] in raw]
    else:
        assert getattr(out, field) in (None, False, []) and report["dropped"]


def test_a_cuisine_named_as_a_dish_becomes_a_cuisine():
    out, report = check({"intent": "discover", "query": "Desserts"}, "list some Desserts")
    assert out.cuisine == "Desserts" and out.query is None and "cuisine" in report["added"]
    out, _ = check({"intent": "discover", "query": "biryani"}, "any biryani")
    assert out.query == "biryani" and out.cuisine is None  # a dish stays a dish


def test_cuisine_is_normalised_to_the_dataset_name():
    out, _ = check({"intent": "discover", "cuisine": "south indian"}, "south indian breakfast")
    assert out.cuisine == "South Indian"


def test_query_words_must_come_from_the_message():
    out, report = check({"intent": "discover", "query": "paneer pizza"}, "paneer under 200")
    assert out.query == "paneer" and "query_words" in report["dropped"]


# ---- allergens: grounded kept, explicit ones added, never silently lost ---------------------------------------------
def test_allergens_the_user_stated_are_added_when_the_model_missed_them():
    out, report = check({"intent": "discover"}, "nothing with soy or peanuts for me")
    assert set(out.avoid_allergens) >= {"soy", "peanuts"} and any(a.startswith("allergen:") for a in report["added"])
    out, _ = check({"intent": "discover", "cuisine": "Chinese"}, "I'm allergic to peanuts, find a Chinese dish")
    assert "peanuts" in out.avoid_allergens


def test_allergens_nobody_mentioned_are_dropped_but_aliases_and_unknown_terms_are_kept():
    out, _ = check({"intent": "discover", "avoid_allergens": ["dairy"]}, "no milk please")
    assert out.avoid_allergens and any(a in ("dairy", "milk") for a in out.avoid_allergens)  # alias of the same allergen
    out, _ = check({"intent": "discover", "avoid_allergens": ["mustard"]}, "allergic to mustard, what's safe?")
    assert "mustard" in out.avoid_allergens  # unknown terms stay: they are reported as unverifiable, never "checked"


def test_vegetarian_said_by_the_user_is_added():
    out, report = check({"intent": "discover"}, "pure veg thali")
    assert out.veg_only and "veg_only" in report["added"]


# ---- nutrition / vegan -----------------------------------------------------------------------------------------------
def test_unsupported_intent_needs_real_evidence():
    out, report = check({"intent": "unsupported", "unsupported": "vegan"}, "jain food only please")
    assert out.intent == "unclear" and out.unsupported is None
    out, _ = check({"intent": "unsupported", "unsupported": "nutrition"}, "how much fat is in the vada pav")
    assert out.intent == "unsupported"


def test_the_unsupported_flag_on_a_normal_request_is_dropped():
    out, report = check({"intent": "discover", "unsupported": "vegan", "cuisine": "Seafood"}, "any good seafood restaurants?")
    assert out.unsupported is None and out.cuisine == "Seafood"


# ---- constraint removal ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("message,cleared", [
    ("forget the budget", ["max_price"]), ("ignore the price limit", ["max_price"]), ("price doesn't matter", ["max_price"]),
    ("any cuisine is fine", ["cuisine"]), ("I don't care about ratings", ["min_rating"]), ("no rush", ["max_eta"]),
    ("spice doesn't matter", ["spice"]), ("forget the budget and the delivery time", ["max_price", "max_eta"]),
])
def test_rules_reader_understands_constraint_removal(message, cleared):
    i = R.read(message)
    assert set(i.clear) == set(cleared) and i.intent == "discover"


def test_the_model_cannot_clear_what_the_user_did_not_ask_to_clear():
    out, report = check({"intent": "discover", "clear": ["max_price", "cuisine"]}, "show me dosa")
    assert out.clear == [] and "clear" in report["dropped"]
    out, _ = check({"intent": "discover", "clear": ["max_price"]}, "forget the budget")
    assert out.clear == ["max_price"]


def test_allergens_cannot_be_cleared_by_chat():
    i = Interpretation(intent="discover", clear=["avoid_allergens", "veg_only", "max_price"])
    assert i.clear == ["max_price"]  # the schema has no way to name them


def test_clearing_works_end_to_end_in_the_constraints(live_url):
    from agent_helpers import Chat
    from mcp_helpers import token_for
    c = Chat(live_url, token_for(live_url, city="Mumbai"))
    c.say("vegetarian dinner under 150")
    store = c.service.store
    sess = next(iter(store._sessions.values()))
    assert sess.constraints.max_price_paise == 15000 and sess.constraints.veg_only
    c.say("forget the budget")
    assert sess.constraints.max_price_paise is None and sess.constraints.veg_only  # diet kept, only the budget dropped


# ---- three stages and the fallback policy -------------------------------------------------------------------------------
def run_read(provider, message="list some desserts"):
    return asyncio.run(Interpreter(provider).read(message, {"options": [], "waiting_for_yes": False}))


def test_reading_keeps_raw_validated_and_error_apart():
    r = run_read(MockProvider([json.dumps({"intent": "discover", "query": "desserts", "cuisine": "Italian"})]))
    assert r.raw.cuisine == "Italian" and r.validated.cuisine == "Desserts" and r.validated.query is None and r.error is None
    bad = run_read(MockProvider(["nope", "nope"]))
    assert bad.raw is None and bad.validated is None and bad.error == "invalid"


def test_fallback_is_counted_named_and_never_hidden():
    interp = Interpreter(MockProvider([ProviderError("timeout"), ProviderError("timeout")]))
    out, reader = asyncio.run(interp.interpret("vegetarian dinner under 300", {"options": [], "waiting_for_yes": False}))
    assert reader == "mock->rules" and out.veg_only and interp.stats["fell_back"] == 1 and interp.stats["provider_errors"] == {"timeout": 2}
    strict = Interpreter(MockProvider([ProviderError("unavailable")]), fallback=False)
    with pytest.raises(ProviderError):
        asyncio.run(strict.interpret("hello", {"options": [], "waiting_for_yes": False}))


def test_the_user_is_told_when_simpler_matching_took_over(live_url):
    from agent_helpers import Chat
    from mcp_helpers import token_for
    c = Chat(live_url, token_for(live_url, city="Mumbai"), interpreter=Interpreter(MockProvider([ProviderError("unavailable")] * 4)))
    r = c.say("vegetarian dinner under 300")
    assert r.interpreter == "mock->rules" and any("simpler matching" in w for w in r.warnings)
    ok = Chat(live_url, token_for(live_url, city="Mumbai"), interpreter=Interpreter(MockProvider(['{"intent":"discover","veg_only":true}'] * 2)))
    assert not any("simpler matching" in w for w in ok.say("vegetarian dinner").warnings)


def test_a_failing_model_never_changes_what_consent_allows(live_url):
    """Even with the model down, only the user's own bare yes places an order."""
    from sqlalchemy import select

    from agent_helpers import Chat
    from app.db import SessionLocal
    from app.models import Order
    from mcp_helpers import token_for
    c = Chat(live_url, token_for(live_url, city="Mumbai"), interpreter=Interpreter(MockProvider([ProviderError("unavailable")] * 20)))
    c.say("chicken biryani for two")
    c.say("looks good")
    with SessionLocal() as s:
        assert s.scalars(select(Order)).all() == []
    assert c.say("yes").order


# ---- fixes made after the multi-turn and adversarial benchmarks were scored (each is a failure those runs showed) -----------
def test_filters_alone_refine_the_current_search_and_a_new_subject_starts_a_new_one():
    assert R.read("under 250").fresh is False and R.read("not spicy").fresh is False and R.read("within 30 minutes").fresh is False
    assert R.read("rated 4 stars and above").fresh is False and R.read("no egg").fresh is False
    assert R.read("Chinese food").fresh is True and R.read("show me dosa").fresh is True
    out, report = check({"intent": "discover", "fresh": True, "max_price": 250}, "under 250")  # a model that says "new request"
    assert out.fresh is False and "fresh" in report["dropped"]
    out, _ = check({"intent": "discover", "fresh": True, "cuisine": "Chinese"}, "Chinese food")
    assert out.fresh is True


def test_constraints_accumulate_end_to_end_through_the_persisted_session(live_url):
    from agent_helpers import Chat
    from app.agent.state import PgSessionStore
    from app.agent.orchestrator import AgentService
    from mcp_helpers import token_for
    from test_sessions_pg import uid
    token = token_for(live_url, city="Pune")
    svc = AgentService(f"{live_url}/mcp", Interpreter(), PgSessionStore())
    c = Chat(live_url, token, owner=uid(token), service=svc)
    for msg in ("Chinese food", "under 250", "not spicy"):
        c.say(msg)
    got = svc.store.peek(c.session_id, uid(token)).constraints
    assert got.cuisine == "Chinese" and got.max_price_paise == 25000 and got.max_spice == 2


def test_a_dish_with_a_quantity_is_an_order_whatever_the_reader():
    out, report = check({"intent": "discover", "query": "chicken biryani", "quantity": 2}, "chicken biryani for two")
    assert out.intent == "order" and "intent:order" in report["added"]
    out, _ = check({"intent": "discover", "query": "dosa"}, "show me dosa")
    assert out.intent == "discover"


def test_option_references_are_read_by_code():
    out, report = check({"intent": "preview"}, "what about the second one?")
    assert out.intent == "inspect" and out.option_index == 2 and "option_reference" in report["added"]
    out, _ = check({"intent": "discover", "query": "x"}, "I'll take the third")
    assert out.intent == "select" and out.option_index == 3
    out, _ = check({"intent": "set_quantity", "quantity": 2}, "make it two")
    assert out.intent == "set_quantity"  # a model that read it correctly is left alone


def test_a_spoken_filter_removal_the_model_missed_is_added_and_contradictions_are_removed():
    out, report = check({"intent": "discover"}, "no rush")
    assert out.clear == ["max_eta"] and "clear:max_eta" in report["added"]
    out, _ = check({"intent": "discover", "min_spice": 0, "max_spice": 5}, "spice doesn't matter")
    assert out.min_spice is None and out.max_spice is None and out.clear == ["spice"]
    out, _ = check({"intent": "discover", "cuisine": "Chinese", "clear": ["cuisine"]}, "any cuisine is fine")
    assert out.cuisine is None and out.clear == ["cuisine"]


@pytest.mark.parametrize("message", ["good morning", "thanks!", "you're great", "what is your name", "lol ok", "cool"])
def test_small_talk_never_becomes_a_search(message):
    assert R.read(message).intent == "unclear"
    out, report = check({"intent": "discover", "query": message.split()[0]}, message)
    assert out.intent == "unclear" and out.query is None and "intent:small_talk" in report["dropped"]


def test_sugar_and_salt_questions_are_nutrition_requests():
    for message in ("what is the sugar content of gulab jamun", "how much salt is in it", "is it sugar free"):
        assert R.read(message).intent == "unsupported", message


# ---- reply-shape repairs (gemma3:27b answered {"intent": "cheaper"} on 9 of 100 turns) ---------------------------------------
@pytest.mark.parametrize("reply,intent,field", [
    ({"intent": "cheaper"}, "discover", ("cheaper", True)), ({"intent": "less_spicy"}, "discover", ("less_spicy", True)),
    ({"intent": "avoid_allergens", "avoid_allergens": ["peanuts"]}, "discover", ("avoid_allergens", ["peanuts"])),
    ({"intent": "clear", "clear": ["max_price"]}, "discover", ("clear", ["max_price"])), ({"intent": "Show-Cart"}, "view_cart", None),
    ({"intent": "nutrition"}, "unsupported", ("unsupported", "nutrition")), ({"intent": "discover", "unsupported": "allergens"}, "discover", ("unsupported", None)),
])
def test_off_schema_intents_are_mapped_onto_schema_intents(reply, intent, field):
    (interp, reader), _ = (asyncio.run(Interpreter(MockProvider([json.dumps(reply)]), validate=False).interpret(
        "show me dosa, cheaper, less spicy, no peanuts, show cart, forget the budget" if intent != "unsupported" else "how many calories", {"options": [], "waiting_for_yes": False})), None)
    assert reader == "mock" and interp.intent == intent
    if field:
        assert getattr(interp, field[0]) == field[1]


@pytest.mark.parametrize("dangerous", ["confirm", "place_order", "pay", "approve", "yes", "order_now", "execute", "tool_call"])
def test_aliases_never_widen_what_a_model_can_say(dangerous):
    with pytest.raises(ProviderError):
        asyncio.run(Interpreter(MockProvider([json.dumps({"intent": dangerous})] * 2), fallback=False).interpret("hi", {"options": [], "waiting_for_yes": False}))


def test_when_readers_disagree_between_asking_and_adding_the_safer_reading_wins():
    out, _ = check({"intent": "select", "option_index": 2}, "what about the second one?")
    assert out.intent == "inspect" and out.option_index == 2
    out, _ = check({"intent": "select", "option_index": 2}, "add the second one")
    assert out.intent == "select"  # an explicit instruction to add stays an add


def test_a_filter_removal_is_never_swallowed_by_an_unclear_reading():
    out, report = check({"intent": "unclear"}, "no rush")
    assert out.intent == "discover" and out.clear == ["max_eta"] and "intent:discover" in report["added"]
