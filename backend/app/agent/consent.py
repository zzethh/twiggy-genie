"""Explicit human consent. Decided by code from the user's own words, never by the model, never from tool output."""
import re
from dataclasses import dataclass

_FILLER = {"please", "pls", "thanks", "thank", "you", "now", "then", "kindly", "right"}
_PREFIX = ("", "yes ", "yeah ", "yep ", "yup ", "ok ", "okay ", "sure ")
_CORE = {
    "", "yes", "yeah", "yep", "yup", "y", "sure", "ok", "okay", "confirm", "confirmed", "proceed", "go ahead",
    "do it", "place it", "order it", "place order", "place the order", "place this order", "place my order",
    "confirm order", "confirm the order", "confirm this order", "confirm my order", "order these", "order them",
    "go ahead and place the order", "go ahead and place it", "go ahead and order", "go ahead and order it",
    "go ahead and confirm",
}
_DECLINE = re.compile(r"\b(no|nope|nah|don'?t|do not|cancel|stop|wait|not yet|never ?mind|hold on|change|instead)\b")


def _normalize(message: str) -> str:
    words = re.sub(r"[^a-z' ]", " ", message.lower().replace("’", "'")).split()
    return " ".join(w for w in words if w not in _FILLER)


def is_explicit_yes(message: str) -> bool:
    """True only for a bare, unconditional yes. 'looks good', 'what is the total?' and 'yes but cheaper' are not."""
    text = _normalize(message)
    if not text or _DECLINE.search(text) or "?" in message:
        return False
    return any(text == p + c or text == (p + c).strip() for p in _PREFIX for c in _CORE) and text != ""


def is_decline(message: str) -> bool:
    return bool(_DECLINE.search(_normalize(message))) and not is_explicit_yes(message)


@dataclass(frozen=True)
class Consent:
    """Proof that the user just said yes to one specific preview. Single use; only `grant` makes one."""

    confirmation_id: str
    reconfirm_total_paise: int | None


def grant(message: str, pending) -> Consent | None:
    if pending is None or not is_explicit_yes(message):
        return None
    reconfirm = pending.total_paise if pending.stage == "await_reconfirm" else None
    return Consent(pending.confirmation_id, reconfirm)
