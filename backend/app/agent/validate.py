"""Evidence validation of a model's interpretation.

A model *proposes* a structured reading; this code decides which parts are supported by what the user actually wrote. It is
provider-neutral and deterministic: the same checks apply to every model. It only ever removes unsupported claims, or adds an
allergen exclusion the user's words clearly state (adding an exclusion can only make a search safer).

Returns the cleaned Interpretation and a report {"dropped": [...], "added": [...], "demoted_intent": bool}.
"""
import re

from app.agent.interpret import CUISINES, RulesReader, stem
from app.agent.schemas import Interpretation
from app.services.safety import ALLERGEN_ALIASES, KNOWN_ALLERGENS

CITIES = {"bengaluru", "bangalore", "mumbai", "delhi", "hyderabad", "pune", "chennai"}
SPICE_CUE = re.compile(r"\b(spic\w*|mild|hot|heat|fiery|chil+i|bland|pepper)\b")
LESS_SPICY_CUE = re.compile(r"less spic\w*|milder|\bmild\b|not (?:as |so |too |very )?spic\w*|lower spic\w*|reduce (?:the )?spic\w*|tone down")
CHEAPER_CUE = re.compile(r"\bcheap\w*|less expensive|lower price|inexpensive|affordable|economical|budget|lowest price|low cost")
RATING_CUE = re.compile(r"\brat(?:ed|ing|ings)\b|\bstars?\b|\bbest\b|\btop\b|\bhighly\b|\bwell[- ]reviewed\b|\bgood reviews\b")
ETA_CUE = re.compile(r"\bmin(?:ute)?s?\b|\bhours?\b|\bfast\b|\bquick\w*|\bwithin\b|\bdeliver\w*|\barriv\w*|\bsoon\b")
VEG_CUE = re.compile(r"(?<![a-z-])(?:veg|vegetarian|jain|pure veg)\b")
NONVEG_CUE = re.compile(r"non[- ]?veg")
CLEAR_CUES = {
    "max_price": re.compile(r"\b(?:budget|price|cost|spend\w*)\b|any price|doesn'?t matter|does not matter|no limit"),
    "cuisine": re.compile(r"\bcuisine\b|any (?:kind|type)|anything|whatever"),
    "restaurant": re.compile(r"\brestaurant\b|\bplace\b|any\b"),
    "min_rating": re.compile(r"\brat\w+|\bstars?\b|\breviews?\b"),
    "max_eta": re.compile(r"\btime\b|\bminutes?\b|\bdelivery\b|\bwait\w*|\beta\b|\bfast\b"),
    "spice": re.compile(r"\bspic\w*|\bheat\b|\bmild\b"),
    "query": re.compile(r"\bdish\b|\bfood\b|\bthat\b|\bwhat i (?:said|asked)\b|\bsearch\b|\banything\b"),
}
_NEGATING_CLEAR = re.compile(r"\b(?:forget|ignore|drop|remove|skip|without|no|any|ignore|doesn'?t matter|don'?t care|never ?mind|not important|"
                             r"clear|reset|cancel|nothing)\b")
_WORD = re.compile(r"[a-z']+")
SMALL_TALK = re.compile(r"(?:good (?:morning|evening|afternoon|night)|thanks?(?: you| a lot| so much)?|thank you(?: so much)?|you(?:'re| are) (?:great|awesome|the best|amazing)|"
                        r"lol(?: ok(?:ay)?)?|haha+|ok(?:ay)? cool|cool|nice|great|awesome|what(?:'s| is) your name|who are you|how are you(?: doing)?|bye|goodbye)[ !.]*")


def _norm(message: str) -> str:
    return re.sub(r"\s+", " ", message.lower().replace("’", "'").replace("₹", " rs ")).strip()


def _tokens(text: str) -> list[str]:
    return [stem(w) for w in _WORD.findall(text.lower())]


def _in_message(value: str, text: str) -> bool:
    """Every word of `value` (stemmed) appears in the message."""
    have = set(_tokens(text))
    want = [t for t in _tokens(value) if t]
    return bool(want) and all(t in have for t in want)


def _canonical_cuisine(value: str) -> str | None:
    low = value.strip().lower()
    for key, name in CUISINES.items():
        if low == key or low == name.lower() or stem(low) == stem(key) or stem(low) == stem(name.lower()):
            return name
    return None


def validate(interp: Interpretation, message: str, rules: RulesReader | None = None) -> tuple[Interpretation, dict]:
    text = _norm(message)
    rules = rules or RulesReader()
    data = interp.model_dump()
    dropped: list[str] = []
    added: list[str] = []

    def drop(field: str, empty=None) -> None:
        if data[field] not in (None, False, [], empty):
            dropped.append(field)
        data[field] = empty

    rule_reading = rules.read(message)

    # --- small talk is not a search ("good morning", "thanks"): never invent constraints or a query from it
    if SMALL_TALK.fullmatch(text) and data["intent"] in ("discover", "order"):
        dropped.append("intent:small_talk")
        return Interpretation(intent="unclear"), {"dropped": dropped, "added": added}

    # --- "what about the second one?" is a question, not an order: when the two readers disagree, take the one that changes nothing
    if rule_reading.intent == "inspect" and rule_reading.option_index and data["intent"] == "select":
        dropped.append("intent:select")
        data["intent"], data["option_index"] = "inspect", rule_reading.option_index

    # --- references to numbered options are read by code ("the second one", "what about the 2nd"), whatever the model said
    if rule_reading.intent in ("select", "inspect") and rule_reading.option_index and data["intent"] not in ("select", "inspect", "set_quantity", "swap_item", "remove_item"):
        dropped.append(f"intent:{data['intent']}")
        data["intent"], data["option_index"] = rule_reading.intent, rule_reading.option_index
        added.append("option_reference")

    # --- unsupported-data requests: decided by code, not by the model
    if data["intent"] == "unsupported" and rule_reading.intent != "unsupported":
        dropped.append("intent:unsupported")
        data["intent"], data["unsupported"] = "unclear", None
    if data["intent"] != "unsupported" and data["unsupported"] is not None:
        drop("unsupported")

    # --- text fields must be words the user wrote
    if data["restaurant"]:
        ok = data["restaurant"].lower() in text and data["restaurant"].lower() not in CITIES
        if not ok:
            drop("restaurant")
    if data["cuisine"]:
        canon = _canonical_cuisine(data["cuisine"])
        words_present = canon is not None and any(re.search(rf"\b{re.escape(w)}\w*", text) for k, n in CUISINES.items() if n == canon for w in k.split())
        if canon and words_present:
            data["cuisine"] = canon
        else:
            drop("cuisine")
    if data["query"]:
        # a query that is only a cuisine name is a cuisine ("Desserts"), not a dish name
        q_tokens = set(_tokens(data["query"]))
        cuisine_hits = [n for k, n in CUISINES.items() if n != "Biryani" and set(_tokens(k)) and set(_tokens(k)) <= set(_tokens(text))]
        if not data["cuisine"] and cuisine_hits and q_tokens and q_tokens <= {t for k in CUISINES for t in _tokens(k)} | {stem("dessert")}:
            data["cuisine"], data["query"] = cuisine_hits[0], None
            added.append("cuisine")
        else:
            kept = [w for w in data["query"].split() if _in_message(w, text) and w.lower() not in CITIES]
            if kept != data["query"].split():
                dropped.append("query_words")
            data["query"] = " ".join(kept) or None
    if data["item_text"] and not _in_message(data["item_text"], text):
        drop("item_text")

    # --- numeric and boolean fields need a cue in the message (numbers are already grounded by the interpreter)
    if data["min_spice"] is not None or data["max_spice"] is not None:
        if not SPICE_CUE.search(text):
            drop("min_spice")
            drop("max_spice")
    if data["less_spicy"] and not LESS_SPICY_CUE.search(text):
        drop("less_spicy", False)
    if data["cheaper"] and not CHEAPER_CUE.search(text):
        drop("cheaper", False)
    if data["min_rating"] is not None and not RATING_CUE.search(text):
        drop("min_rating")
    if data["max_eta"] is not None and not ETA_CUE.search(text):
        drop("max_eta")
    if data["veg_only"] and (not VEG_CUE.search(text) or NONVEG_CUE.search(text)):
        drop("veg_only")
    elif not data["veg_only"] and VEG_CUE.search(text) and not NONVEG_CUE.search(text) and rule_reading.veg_only:
        data["veg_only"] = True  # safety-additive: the user said vegetarian
        added.append("veg_only")

    # --- allergens: keep what is grounded, add what the user clearly excluded
    kept = []
    for term in data["avoid_allergens"]:
        low = term.lower().replace("_", " ")
        if re.search(rf"\b{re.escape(low)}s?\b", text) or any(re.search(rf"\b{re.escape(a)}\b", text) for a, tgt in ALLERGEN_ALIASES.items()
                                                                if low.replace(" ", "_") in tgt or low in tgt):
            kept.append(term)
        else:
            dropped.append(f"allergen:{term}")
    for term in rule_reading.avoid_allergens:  # found by explicit cues ("no X", "without X", "allergic to X", "X-free")
        if not any(term == k or term.rstrip("s") == k.rstrip("s") for k in kept):
            kept.append(term)
            added.append(f"allergen:{term}")
    data["avoid_allergens"] = kept

    # --- clearing constraints needs an explicit request, and allergens can never be cleared by chat
    cleared = [c for c in data["clear"] if CLEAR_CUES.get(c) and CLEAR_CUES[c].search(text) and _NEGATING_CLEAR.search(text)]
    if len(cleared) != len(data["clear"]):
        dropped.append("clear")
    for name in rule_reading.clear:  # an explicit "forget the budget" the model did not report is added
        if name not in cleared:
            cleared.append(name)
            added.append(f"clear:{name}")
    data["clear"] = cleared
    if cleared and data["intent"] == "unclear":  # "no rush" is a refinement of the current search, not a message to ask about
        data["intent"] = "discover"
        added.append("intent:discover")
    fields_of = {"max_price": ("max_price",), "cuisine": ("cuisine",), "restaurant": ("restaurant",), "min_rating": ("min_rating",),
                 "max_eta": ("max_eta",), "spice": ("min_spice", "max_spice"), "query": ("query",)}
    for name in cleared:  # "spice doesn't matter" must not also arrive as a spice value
        for f in fields_of.get(name, ()):
            if data[f] is not None and rule_reading.model_dump().get(f) is None:
                drop(f)

    # --- a search for a dish with a quantity ("chicken biryani for two") is an order, as the rules reader reads it
    if data["intent"] == "discover" and data["query"] and data["quantity"] and not data["cuisine"]:
        data["intent"] = "order"
        added.append("intent:order")

    # --- filters alone ("under 250", "not spicy") refine the current search; only a new subject starts a new one
    if data["fresh"] and not (data["query"] or data["cuisine"] or data["restaurant"]):
        data["fresh"] = False
        dropped.append("fresh")

    return Interpretation(**data), {"dropped": dropped, "added": added}
