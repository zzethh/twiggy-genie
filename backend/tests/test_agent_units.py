"""Ranking, filtering and the rules reader as plain functions."""
import pytest

from app.agent.interpret import RulesReader, stem
from app.agent.ranking import build_options
from app.agent.render import money
from app.agent.schemas import Constraints


def dish(id, name=None, price=100.0, spice=2, rating=4.0, eta=30, allergens=(), veg="veg", safe=True, avail=True):
    return {"id": id, "name": name or f"Dish {id}", "veg_type": veg, "jain_friendly": True, "spice_level": spice,
            "allergens": None if allergens is None else list(allergens), "price": price, "prep_minutes": 10, "eta_minutes": eta,
            "rating": rating, "is_available": avail, "safe_for_user": safe, "violations": []}


def menu(dishes, rid="R1", name="Cafe", rating=4.0, is_open=True):
    return {"restaurant": {"id": rid, "name": name, "rating": rating, "is_open": is_open}, "dishes": dishes}


def ids(options):
    return [o.dish_id for o in options]


def test_hard_filters_run_before_ranking():
    m = menu([dish("D1", price=100, rating=5.0, allergens=["peanut"]), dish("D2", price=250, rating=1.0),
              dish("D3", price=90, spice=0, rating=5.0, safe=False), dish("D4", price=80, rating=5.0, avail=False),
              dish("D5", price=120, rating=5.0, veg="nonveg"), dish("D6", price=100, rating=2.0)])
    c = Constraints(max_price_paise=20000, avoid_allergens=["peanut"], veg_only=True)
    options, excluded = build_options([m], c)
    assert ids(options) == ["D6"]  # the best-rated dishes were all excluded by a rule, so a high score never wins
    assert excluded["allergen_present"] == 1


def test_unknown_allergen_data_is_never_treated_as_safe():
    m = menu([dish("D1", allergens=None), dish("D2", allergens=[])])
    options, excluded = build_options([m], Constraints(avoid_allergens=["soy"]))
    assert ids(options) == ["D2"] and excluded["allergen_unverified"] == 1
    options, _ = build_options([m], Constraints())  # no allergen asked: unknown is kept but flagged
    assert {o.dish_id: bool(o.warnings) for o in options} == {"D1": True, "D2": False}


def test_budget_is_total_not_per_item():
    m = menu([dish("D1", price=150), dish("D2", price=90)])
    assert ids(build_options([m], Constraints(max_price_paise=30000, quantity=2))[0]) == ["D2", "D1"]
    assert ids(build_options([m], Constraints(max_price_paise=30000, quantity=3))[0]) == ["D2"]  # 3 x 150 > 300


def test_eta_spice_rating_and_closed_restaurant_filters():
    m = menu([dish("D1", eta=20, spice=4), dish("D2", eta=45, spice=4), dish("D3", eta=20, spice=1)])
    assert ids(build_options([m], Constraints(max_eta=30, min_spice=3))[0]) == ["D1"]
    assert ids(build_options([m], Constraints(max_spice=2))[0]) == ["D3"]
    assert build_options([menu([dish("D1")], is_open=False)], Constraints())[0] == []
    assert build_options([menu([dish("D1")], rating=3.0)], Constraints(min_rating=4.0))[0] == []


def test_query_matches_all_words_and_plurals_not_substrings_of_other_words():
    m = menu([dish("D1", name="Paneer Biryani (Large)"), dish("D2", name="Paneer Tikka"), dish("D3", name="Biryani Rice Bowl")])
    assert ids(build_options([m], Constraints(query="paneer biryanis"))[0]) == ["D1"]
    assert ids(build_options([m], Constraints(query="biryani"))[0]) == ["D1", "D3"]
    assert build_options([m], Constraints(query="chicken biryani"))[0] == []


def test_same_name_variants_collapse_to_the_best_one():
    m = menu([dish("D1", name="Rava Upma", price=343, rating=4.6), dish("D2", name="Rava Upma", price=286, rating=3.8),
              dish("D3", name="Idli", price=100, rating=4.0)])
    options, _ = build_options([m], Constraints())
    assert sorted(ids(options)) in (["D1", "D3"], ["D2", "D3"]) and len(options) == 2


def test_ranking_is_deterministic_and_prefers_better_value():
    m = menu([dish("D2", price=100, rating=4.0), dish("D1", price=100, rating=4.0), dish("D3", price=100, rating=4.8)])
    first, _ = build_options([m], Constraints())
    again, _ = build_options([m], Constraints())
    assert ids(first) == ids(again) == ["D3", "D1", "D2"]  # better rating first; exact ties broken by id
    cheap = build_options([menu([dish("A", price=300, rating=4.0), dish("B", price=100, rating=4.0)])], Constraints())[0]
    assert ids(cheap) == ["B", "A"]


def test_degenerate_data_does_not_divide_by_zero():
    options, _ = build_options([menu([dish("D1"), dish("D2")])], Constraints(min_spice=0))
    assert len(options) == 2 and all(0 <= o.score <= 1 for o in options)
    assert build_options([], Constraints())[0] == []


def test_prices_become_exact_integer_paise():
    options, _ = build_options([menu([dish("D1", price=249.5), dish("D2", price=19.99)])], Constraints())
    assert {o.dish_id: o.price_paise for o in options} == {"D1": 24950, "D2": 1999}
    assert money(24950) == "₹249.50" and money(30000) == "₹300" and money(200000) == "₹2,000"


def test_limit_and_numbering():
    options, _ = build_options([menu([dish(f"D{i}", name=f"Dish {i}") for i in range(12)])], Constraints())
    assert [o.n for o in options] == [1, 2, 3, 4, 5]


@pytest.mark.parametrize("text,expected", [
    ("order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
     {"intent": "order", "max_price": 300, "max_eta": 30, "min_spice": 3, "veg_only": True, "avoid_allergens": ["peanuts"]}),
    ("get me a light jain lunch", {"intent": "order", "max_spice": 2, "veg_only": True}),
    ("I want prawn curry", {"intent": "order", "query": "prawn curry"}),
    ("something nice", {"intent": "unclear"}),
    ("order 10 paneer biryanis for the office", {"intent": "order", "quantity": 10, "query": "paneer biryanis"}),
    ("order from Spice House 7, whatever they recommend", {"intent": "order", "restaurant": "spice house 7", "min_spice": None}),
    ("a vegetarian dinner without dairy under 350", {"intent": "discover", "max_price": 350, "avoid_allergens": ["dairy"]}),
    ("chicken biryani for two", {"intent": "order", "quantity": 2, "query": "chicken biryani"}),
    ("jain food, gluten free", {"intent": "discover", "veg_only": True, "avoid_allergens": ["gluten"]}),
    ("chinese food, I am allergic to soy", {"intent": "discover", "cuisine": "Chinese", "avoid_allergens": ["soy"]}),
    ("make it two", {"intent": "set_quantity", "quantity": 2}),
    ("egg fried rice please", {"intent": "discover", "query": "egg fried rice", "avoid_allergens": []}),
    ("a dessert under 150", {"intent": "discover", "cuisine": "Desserts", "max_price": 150}),
    ("a dessert, no tree nuts", {"intent": "discover", "avoid_allergens": ["tree nuts"]}),
    ("a dessert, no nuts", {"intent": "discover", "avoid_allergens": ["nuts"]}),
    ("Show cheaper options", {"intent": "discover", "cheaper": True}),
    ("make it cheaper", {"intent": "discover", "cheaper": True}),
    ("What about the second one?", {"intent": "inspect", "option_index": 2}),
    ("Add the second one.", {"intent": "select", "option_index": 2}),
    ("remove the first item", {"intent": "remove_item", "option_index": 1}),
    ("swap the paneer for something less spicy", {"intent": "swap_item", "item_text": "paneer", "less_spicy": True}),
    ("Only vegetarian options now", {"intent": "discover", "veg_only": True, "fresh": False}),
    ("where is my order", {"intent": "order_status"}), ("cancel my order", {"intent": "cancel_order"}),
    ("clear my cart", {"intent": "clear_cart"}), ("what's the total?", {"intent": "view_cart"}),
    ("show my cart", {"intent": "view_cart"}), ("checkout", {"intent": "preview"}), ("help", {"intent": "help"}),
    ("non-veg biryani", {"veg_only": None}),
    ("I'd like a Chinese dish below 200 rupees", {"intent": "order", "cuisine": "Chinese", "max_price": 200, "query": None}),
    ("any spicy biryani in 25 mins?", {"intent": "discover", "query": "biryani", "min_spice": 3, "max_eta": 25, "cuisine": None}),
    ("has my order arrived yet", {"intent": "order_status"}), ("when will my order reach me", {"intent": "order_status"}),
    ("empty my basket", {"intent": "clear_cart"}), ("show the first one in detail", {"intent": "inspect", "option_index": 1}),
    ("Find vegetarian meals under ₹250", {"intent": "discover", "veg_only": True, "max_price": 250, "query": None}),
    ("Show highly rated restaurants", {"intent": "discover", "min_rating": 4.0, "query": None}),
    ("Find something less spicy", {"intent": "discover", "max_spice": 2, "query": None}),
    ("Show dishes without peanuts", {"intent": "discover", "avoid_allergens": ["peanuts"], "query": None}),
    ("add option 2", {"intent": "select", "option_index": 2}), ("what about option 2", {"intent": "inspect", "option_index": 2}),
])
def test_rules_reader(text, expected):
    got = RulesReader().read(text)
    for field, value in expected.items():
        assert getattr(got, field) == value, (text, field, getattr(got, field))


def test_stemming_is_consistent():
    assert stem("biryanis") == stem("biryani") and stem("noodles") == stem("noodles") and stem("rice") == "rice"


def test_bare_ordinals_select_an_option_and_remove_allergen_is_an_exclusion():
    from app.agent.interpret import RulesReader
    r = RulesReader()
    for text, n in [("the second one", 2), ("The second one.", 2), ("third", 3), ("option 2", 2), ("I'll take the first", 1), ("2", 2)]:
        i = r.read(text)
        assert (i.intent, i.option_index) == ("select", n), text
    i = r.read("Remove peanuts")
    assert i.intent == "discover" and i.avoid_allergens == ["peanuts"]
    i = r.read("remove the lemon rice")
    assert i.intent == "remove_item" and i.item_text == "lemon rice"  # cart edits are unchanged


def test_spoken_numbers_become_digits_only_when_clearly_numbers():
    from app.agent.interpret import RulesReader, _grounded, digitize
    from app.agent.schemas import Interpretation
    for spoken, digits in [("under three hundred rupees", "under 300 rupees"), ("two fifty max", "250 max"), ("twenty five minutes", "25 minutes"),
                           ("a hundred and fifty", "150"), ("twelve hundred", "1200"), ("budget is one fifty", "budget is 150")]:
        assert digitize(spoken) == digits
    for untouched in ("get me one biryani", "make it two", "the first one", "two plates of vada pav", "a dozen idli"):
        assert digitize(untouched) == untouched
    assert RulesReader().read("something vegetarian and under three hundred rupees").max_price == 300
    assert _grounded(Interpretation(intent="discover", max_price=300), "under three hundred rupees").max_price == 300  # no longer dropped
