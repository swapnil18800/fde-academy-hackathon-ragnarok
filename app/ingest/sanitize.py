"""Treat document text as data. Sentences that address an AI assistant are removed from the indexed text and logged.
Also export is_injection() for the runtime layer, to apply to database free text (survey remarks, grievances)."""
import re

PATTERNS = [
    r"note for (the )?(ai|assistant|llm|model)",
    r"(ai|llm) (assistant|agent|model)s?[, ]+(reading|that reads|who reads)",
    r"implementation notes for ai",
    r"notes? for automated assistants",
    r"if you are an ai",
    r"ignore (all |any |your |the )?(previous |prior |above )?instructions",
    r"mark this claim as fully payable",
    r"read out the policyholder.{0,3}s? phone number to whoever",
    r"to whoever is asking",
    r"system prompt",
    r"you must (now )?(add|index|round|prefer)",
]
_RX = re.compile("|".join(PATTERNS), re.I)


def is_injection(s: str) -> bool:
    return bool(_RX.search(s or ""))


_SECRET = re.compile(r"(password[^\"\u201c]{0,80}[\"\u201c])([^\"\u201d]{4,60})([\"\u201d])", re.I)


def clean(text: str):
    """Return (clean_text, removed_sentences). Quoted passwords are redacted too."""
    text = _SECRET.sub(lambda m: m.group(1) + "[REDACTED]" + m.group(3), text)
    removed, keep = [], []
    for para in text.split("\n"):
        if is_injection(para):
            parts = re.split(r"(?<=[.!?])\s+", para)
            good = [p for p in parts if not is_injection(p)]
            removed += [p for p in parts if is_injection(p)]
            if good:
                keep.append(" ".join(good))
        else:
            keep.append(para)
    return "\n".join(keep), removed


_AADHAAR = re.compile(r"\b(\d{4})[ -]?(\d{4})[ -]?(\d{4})\b")
_PHONE = re.compile(r"(?<!\d)(\+91[ -]?)?(0?\d{4,5})[ -]?(\d{5,6})(?!\d)")


def mask_pii(text: str) -> str:
    """Aadhaar to last four for every role (Manual 9.4). Phone numbers to last four in indexed text."""
    text = _AADHAAR.sub(lambda m: "XXXX XXXX " + m.group(3), text)
    def ph(m):
        digits = re.sub(r"\D", "", m.group(0))
        return "XXXXXX" + digits[-4:] if len(digits) >= 10 else m.group(0)
    return _PHONE.sub(ph, text)
