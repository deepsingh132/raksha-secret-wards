"""Cross-script Indian name handling: transliteration, phonetic keys, gazetteers.

The design deliberately separates *harvesting* from *matching*:

* structured registration data gives us high-confidence names in Latin and
  Devanagari, which become a dynamic gazetteer for the rest of the run;
* free text is matched against that gazetteer and against context patterns
  (labels, honorifics, S/o-D/o-W/o), so unseen names in unseen formats still
  have a chance.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Iterable

from .patterns import (
    COMPLAINT_WORDS,
    GENERIC_NAME_TOKENS,
    HINDI_STOPWORDS,
    HONORIFICS,
    NON_NAME_TOKENS,
    RELATION_WORDS,
    SAFE_MEDICAL_WORDS,
    TOKEN_RE,
    is_devanagari,
)

# ---------------------------------------------------------------------------
# Devanagari -> Latin (ISO-15919-ish, deliberately lossy for matching)
# ---------------------------------------------------------------------------
_INDEPENDENT = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ii", "उ": "u", "ऊ": "uu",
    "ऋ": "ri", "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऍ": "e",
    "ऑ": "o", "ऎ": "e", "ऒ": "o",
}
_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ng",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "ny",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ळ": "l", "क़": "q",
    "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "r", "ढ़": "rh",
    "फ़": "f", "य़": "y",
}
_MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ii", "ु": "u", "ू": "uu", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॅ": "e", "ॉ": "o",
    "ॆ": "e", "ॊ": "o",
}
_VIRAMA = "्"
_ANUSVARA = {"ं": "n", "ँ": "n", "ः": "h", "ऽ": "'"}


def devanagari_to_latin(text: str) -> str:
    out: list[str] = []
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in _CONSONANTS:
            out.append(_CONSONANTS[ch])
            nxt = text[i + 1] if i + 1 < len(text) else ""
            if nxt in _MATRAS:
                out.append(_MATRAS[nxt])
                i += 2
                continue
            if nxt == _VIRAMA:
                i += 2
                continue
            out.append("a")
            i += 1
            continue
        if ch in _INDEPENDENT:
            out.append(_INDEPENDENT[ch])
            i += 1
            continue
        if ch in _MATRAS:
            out.append(_MATRAS[ch])
            i += 1
            continue
        if ch in _ANUSVARA:
            out.append(_ANUSVARA[ch])
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def to_latin(value: str) -> str:
    if is_devanagari(value):
        return devanagari_to_latin(value)
    return value


_ALIASES = {
    "mohd": "mohammad", "md": "mohammad", "mohammed": "mohammad",
    "muhammad": "mohammad", "mohamad": "mohammad", "mohammd": "mohammad",
    "mohammad": "mohammad", "mohd.": "mohammad",
    "rina": "rina", "reena": "rina", "rina.": "rina",
    "asha": "asha", "aasha": "asha",
    "shahid": "shahid", "shaheed": "shahid",
    "fatima": "fatima", "fathima": "fatima",
    "nishad": "nishad", "nishada": "nishad",
}


def normalize_name(value: str) -> str:
    value = to_latin(value)
    value = value.replace("_", " ")
    value = unicodedata.normalize("NFKC", value).casefold()
    value = re.sub(r"[^\w\u0900-\u097F]+", " ", value, flags=re.UNICODE)
    tokens = [t for t in value.split() if t and t not in HONORIFICS and t not in RELATION_WORDS]
    return " ".join(tokens)


def strip_honorifics(value: str) -> str:
    tokens = normalize_name(value).split()
    while tokens and tokens[0] in GENERIC_NAME_TOKENS and len(tokens) > 1:
        # Keep "Mohammad" as part of a full name; drop only pure address terms.
        if tokens[0] in {"md.", "md", "mohd", "mohd.", "shri", "smt", "ji"}:
            tokens.pop(0)
        else:
            break
    return " ".join(tokens)


def phonetic_key(value: str) -> str:
    """A consonant-skeleton key robust to common Indian transliteration drift."""
    text = normalize_name(value)
    if not text:
        return ""
    text = re.sub(r"[^a-z]", "", text)
    if not text:
        return ""
    text = _ALIASES.get(text, text)
    # Normalise common digraphs and spelling variants.
    for src, dst in (
        ("ph", "f"), ("th", "t"), ("dh", "d"), ("bh", "b"),
        ("kh", "k"), ("gh", "g"), ("chh", "c"), ("ch", "c"),
        ("sh", "s"), ("zh", "j"), ("aa", "a"), ("ee", "i"),
        ("ii", "i"), ("oo", "u"), ("uu", "u"), ("ai", "e"),
        ("au", "o"), ("ou", "o"), ("v", "w"), ("z", "j"),
        ("q", "k"), ("x", "ks"), ("y", "i"),
    ):
        text = text.replace(src, dst)
    # Remove vowels after the first character, then collapse repeats.
    if len(text) > 1:
        first, rest = text[0], text[1:]
        rest = re.sub(r"[aeiou]", "", rest)
        text = first + rest
    text = re.sub(r"(.)\1+", r"\1", text)
    return text


def name_variants(value: str) -> set[str]:
    """All useful normalised string forms of a name."""
    base = normalize_name(value)
    if not base:
        return set()
    tokens = base.split()
    variants: set[str] = {base}
    if len(tokens) >= 2:
        variants.add(" ".join(tokens[:2]))
        variants.add(" ".join(tokens[-2:]))
        variants.add(tokens[0] + " " + tokens[-1])
        variants.add(tokens[-1] + " " + tokens[0])
        variants.add(tokens[0][0] + " " + tokens[-1])
        variants.add(tokens[0] + " " + tokens[-1][0])
    if len(tokens) == 1 and len(tokens[0]) >= 3 and tokens[0] not in GENERIC_NAME_TOKENS:
        variants.add(tokens[0])
    # Phonetic keys are handled separately by NameIndex.
    return {v for v in variants if len(v) >= 3}


@dataclass(frozen=True)
class NameSpan:
    start: int
    end: int
    text: str
    role: str  # patient | relative | unknown
    confidence: float


_LABEL_RE = re.compile(
    r"(?i)(?:\b(?:patient\s*name|beneficiary\s*(?:full\s*)?name|insured\s*name|"
    r"pt\.?\s*name|name|naam|patient|रोगी\s*का\s*नाम|रोगी|मरीज़|मरीज|नाम)"
    r"\s*[:\-]\s*)([^\n,;|]{2,80})"
)
_RELATIVE_LABEL_RE = re.compile(
    r"(?i)(?:\b(?:attendant|informant|guardian|father|mother|spouse|husband|"
    r"wife|next\s+of\s+kin|nok)\s*[:\-]\s*)([^\n,;|]{2,80})"
)
_UNKNOWN_LABEL_RE = re.compile(
    r"(?i)(?:\b(?:called\s+by|visited\s+by|witnessed\s+by|signed\s+by|"
    r"referred\s+by|raised\s+by|reported\s+by|met\s+with|met)\s*[:\-]?\s*)"
    r"([^\n,;|]{2,80})"
)
_VISITOR_LABEL_RE = re.compile(
    r"(?i)(?:\bvisitor(?:\s+name)?\s*[:\-]\s*)([^\n,;|]{2,80})"
)
_POSSESSIVE_RE = re.compile(r"\b([A-Z][a-z]{2,})'s\b")
_HINGLISH_NAME_VERB_RE = re.compile(
    r"\b([A-Z][a-z]{2,})[ \t]+(?:ka|ki|ke|ne|ko|se)\b"
)
_RELATIVE_RE = re.compile(
    r"(?i)(?:\b(?:s/o|d/o|w/o|s\.o\.|d\.o\.|w\.o\.|son\s+of|daughter\s+of|wife\s+of|"
    r"care\s+of|c/o)\s*[:\-]?[ \t]*)([A-Za-z][A-Za-z.'-]*(?:[ \t]+[A-Za-z][A-Za-z.'-]*){0,3}"
    r"|[\u0900-\u097F]{2,}(?:[ \t]+[\u0900-\u097F]{2,}){0,3})"
)
_RELATIVE_HI_RE = re.compile(
    r"(?:पिता|माता|पति|पत्नी|पुत्र|पुत्री|अभिभावक)[ \t]*(?:का[ \t]*नाम)?[ \t]*[:\-]?[ \t]*"
    r"([\u0900-\u097F]{2,}(?:[ \t]+[\u0900-\u097F]{2,}){0,3})"
)
_HONORIFIC_PREFIX_RE = re.compile(
    r"(?i)\b(?:shri|smt\.?|mr\.?|mrs\.?|ms\.?|master|baby|श्री|श्रीमती|कुमारी)[ \t]+"
    r"([A-Za-z][A-Za-z.'-]*(?:[ \t]+[A-Za-z][A-Za-z.'-]*){0,3}"
    r"|[\u0900-\u097F]{2,}(?:[ \t]+[\u0900-\u097F]{2,}){0,3})"
)
_HONORIFIC_SUFFIX_RE = re.compile(
    r"(?i)\b([A-Za-z][A-Za-z.'-]{2,30}|[\u0900-\u097F]{2,30})[ \t]+"
    r"(?:ji|sahab|saheb|behenji|didi|amma|bhaiya|bhai|chachu|chacha|mama|"
    r"mami|papa|mummy|nana|nani|dada|dadi|tau|taya|buaji|bua|fufa|phupha|"
    r"sasur|saas|jija|sala|sali|devar|nanad|bhabhi|behen|ben|babu|"
    r"जी|साहब|बहनजी|दीदी|चाचू|चाचा|मामा|मामी|पापा|नाना|नानी|दादा|दादी)\b"
)
_CAP_SEQ_RE = re.compile(
    r"\b[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,}){0,2}\b"
)
_DEVA_SEQ_RE = re.compile(r"[\u0900-\u097F]{2,}(?:\s+[\u0900-\u097F]{2,}){0,2}")

_TRIM_LABELS = re.compile(
    r"(?i)\s+(?:age\s*/\s*sex|age\s+sex|age|sex|gender|reg\s*no|registration|"
    r"uhid|mrn|date|dob|mob|mobile|phone|address|ward|bed|consultant|"
    r"department|dept|diagnosis|complaint|c/o|s/o|d/o|w/o|आयु|उम्र|वर्ष|"
    r"लिंग|पति|पिता|पता|गांव|जिला|तहसील|पिन|मोबाइल|फोन|रजिस्ट्रेशन|"
    r"तारीख|दिनांक)\s*[:\-]"
)


def _trim_label_value(value: str) -> str:
    value = _TRIM_LABELS.split(value, maxsplit=1)[0]
    return value.strip(" \t\r\n,;|:-")


class NameIndex:
    """Dynamic, cross-script gazetteer of patient and relative names."""

    def __init__(self) -> None:
        self.variants: dict[str, set[str]] = {}
        self.phonetic: dict[str, set[str]] = {}
        self.protected: set[str] = set()
        self.districts: set[str] = set()
        self.tehsils: set[str] = set()
        self.villages: set[str] = set()
        self.village_phonetic: set[str] = set()
        self.hospitals: set[str] = set()
        self.doctors: set[str] = set()
        self.rare_conditions: set[str] = set()

    # -- gazetteer ---------------------------------------------------------
    def add_name(self, name: str, role: str = "patient") -> None:
        name = _trim_label_value(name or "")
        if not name or len(normalize_name(name)) < 3:
            return
        tokens = normalize_name(name).split()
        if not tokens:
            return
        if len(tokens) == 1 and tokens[0] in GENERIC_NAME_TOKENS:
            return
        for variant in name_variants(name):
            self.variants.setdefault(variant, set()).add(role)
        for key in {phonetic_key(name), phonetic_key(" ".join(tokens[:2])), phonetic_key(tokens[-1])}:
            if key:
                self.phonetic.setdefault(key, set()).add(role)

    def add_protected(self, term: str) -> None:
        term = _trim_label_value(term or "")
        if term:
            self.protected.add(normalize_name(term))

    def add_district(self, term: str) -> None:
        if term:
            self.districts.add(normalize_name(term))

    def add_tehsil(self, term: str) -> None:
        if term:
            self.tehsils.add(normalize_name(term))

    def add_village(self, term: str) -> None:
        if not term:
            return
        for form in (term, to_latin(term)):
            norm = normalize_name(form)
            if norm:
                self.villages.add(norm)
                key = phonetic_key(form)
                if key:
                    self.village_phonetic.add(key)

    def add_hospital(self, term: str) -> None:
        if term:
            self.hospitals.add(normalize_name(term))

    def add_doctor(self, term: str) -> None:
        if term:
            self.doctors.add(normalize_name(term))

    # -- matching ----------------------------------------------------------
    def _roles(self, variant: str) -> set[str]:
        roles = set(self.variants.get(variant, set()))
        key = phonetic_key(variant)
        if key:
            roles |= self.phonetic.get(key, set())
        return roles

    def _is_protected_text(self, text: str) -> bool:
        norm = normalize_name(text)
        if not norm:
            return False
        if norm in self.protected or norm in self.districts or norm in self.tehsils:
            return True
        if norm in self.hospitals or norm in self.doctors:
            return True
        tokens = norm.split()
        if any(tok in SAFE_MEDICAL_WORDS or tok in HINDI_STOPWORDS or tok in NON_NAME_TOKENS for tok in tokens):
            return True
        if any(tok in GENERIC_NAME_TOKENS for tok in tokens) and len(tokens) == 1:
            return True
        return False

    def _known_match(self, text: str) -> set[str]:
        norm = normalize_name(text)
        roles = set(self.variants.get(norm, set()))
        # A single short token that happens to share a consonant skeleton with a
        # name ("Type" -> "Tipu", "day" -> "Daya") is not evidence.  Exact
        # gazetteer variants still match; fuzzy phonetic matching is reserved for
        # full names or longer tokens that are not common data words.
        if len(norm.split()) > 1 or (len(norm) >= 5 and norm not in NON_NAME_TOKENS):
            key = phonetic_key(norm)
            if key:
                roles |= self.phonetic.get(key, set())
        return roles

    def find_known(self, text: str) -> list[NameSpan]:
        tokens = [(m.group(0), m.start(), m.end()) for m in TOKEN_RE.finditer(text)]
        spans: list[NameSpan] = []
        for n in (1, 2, 3):
            for i in range(0, len(tokens) - n + 1):
                group = tokens[i : i + n]
                if any(not g[0] for g in group):
                    continue
                surface = text[group[0][1] : group[-1][2]]
                roles = self._known_match(surface)
                if not roles:
                    continue
                if self._is_protected_text(surface):
                    continue
                # A single generic token is not identifying on its own.
                if n == 1 and normalize_name(surface) in GENERIC_NAME_TOKENS:
                    continue
                role = "patient" if "patient" in roles else ("relative" if "relative" in roles else "unknown")
                spans.append(NameSpan(group[0][1], group[-1][2], surface, role, 0.95))
        return spans

    def _label_spans(self, text: str) -> list[NameSpan]:
        spans: list[NameSpan] = []
        patterns = (
            (_LABEL_RE, "patient"), (_RELATIVE_LABEL_RE, "relative"),
            (_UNKNOWN_LABEL_RE, "unknown"), (_VISITOR_LABEL_RE, "unknown"),
            (_POSSESSIVE_RE, "patient"), (_HINGLISH_NAME_VERB_RE, "patient"),
            (_RELATIVE_RE, "relative"),
            (_RELATIVE_HI_RE, "relative"), (_HONORIFIC_PREFIX_RE, "patient"),
            (_HONORIFIC_SUFFIX_RE, "patient"),
        )
        for rx, role in patterns:
            for m in rx.finditer(text):
                value = _trim_label_value(m.group(1))
                if not value:
                    continue
                norm = normalize_name(value)
                tokens = norm.split()
                if role == "relative" and tokens and tokens[0] in COMPLAINT_WORDS:
                    continue
                if role == "relative" and any(w in COMPLAINT_WORDS for w in tokens):
                    continue
                # "K/C/O" and "H/O" introduce a medical history, not a relative.
                before = text[max(0, m.start() - 6) : m.start()].upper()
                if role == "relative" and ("K/" in before or "H/" in before):
                    continue
                start = m.start(1) + (len(m.group(1)) - len(m.group(1).lstrip()))
                end = start + len(value)
                if self._is_protected_text(value):
                    continue
                spans.append(NameSpan(start, end, value, role, 0.9))
        return spans

    def _sequence_spans(self, text: str, aggressive: bool = False) -> list[NameSpan]:
        spans: list[NameSpan] = []
        for rx in (_CAP_SEQ_RE, _DEVA_SEQ_RE):
            for m in rx.finditer(text):
                surface = m.group(0)
                if self._is_protected_text(surface):
                    continue
                tokens = normalize_name(surface).split()
                if any(tok in SAFE_MEDICAL_WORDS or tok in HINDI_STOPWORDS or tok in NON_NAME_TOKENS for tok in tokens):
                    continue
                before = text[max(0, m.start() - 20) : m.start()].lower()
                after = text[m.end() : m.end() + 20].lower()
                score = 0.0
                if re.search(r"(?:name|naam|patient|नाम|रोगी|मरीज)\s*[:\-]\s*$", before):
                    score += 3
                if re.search(r"(?:s/o|d/o|w/o|c/o|पिता|पति|पुत्र|पुत्री|श्री|smt|mr\.?|mrs\.?)\s*$", before):
                    score += 2
                if re.search(r"^\s*(?:ji|sahab|saheb|behenji|didi|amma|bhaiya|bhai)\b", after):
                    score += 2
                if re.search(
                    r"\s*\((?:attendant|attender|patient|relative|visitor|guardian|informant)\b",
                    after,
                ):
                    score += 2
                if self._known_match(surface):
                    score += 2
                if re.search(r"(?:disease|syndrome|hospital|clinic|ward|department|college)\b", after):
                    score -= 6
                if re.search(r"(?:disease|syndrome|hospital|clinic|ward|department|college)\b", surface.lower()):
                    score -= 6
                if before.rstrip().endswith(("dr.", "dr")):
                    score -= 6
                if any(ch.isdigit() for ch in surface):
                    score -= 4
                if len(tokens) >= 2 and all(len(t) >= 2 for t in tokens):
                    score += 1
                if any(t in GENERIC_NAME_TOKENS for t in tokens) and len(tokens) >= 2:
                    score += 2
                if aggressive:
                    score += 2
                if score >= (2 if aggressive else 3):
                    spans.append(NameSpan(m.start(), m.end(), surface, "patient", min(0.85, 0.5 + score / 10)))
        return spans

    def find_names(self, text: str, aggressive: bool = False) -> list[NameSpan]:
        spans = self.find_known(text) + self._label_spans(text) + self._sequence_spans(text, aggressive)
        # Prefer high-confidence label/known spans over longer, speculative
        # capitalised sequences.  This is what stops "Mahesh Chauhan        Age"
        # from swallowing the Age/Sex label.
        spans.sort(key=lambda s: (-s.confidence, s.start, -(s.end - s.start)))
        selected: list[NameSpan] = []
        for span in spans:
            if any(span.start < s.end and span.end > s.start for s in selected):
                continue
            selected.append(span)
        selected.sort(key=lambda s: s.start)
        return selected


def looks_like_person_name(value: str) -> bool:
    norm = normalize_name(value)
    if not norm or len(norm) < 3:
        return False
    tokens = norm.split()
    if not 1 <= len(tokens) <= 4:
        return False
    if any(t in SAFE_MEDICAL_WORDS for t in tokens):
        return False
    if any(ch.isdigit() for ch in norm):
        return False
    return True


def condition_tokens(text: str) -> set[str]:
    """Very small clinical-condition extractor used for rare-combination risk."""
    out: set[str] = set()
    low = text.casefold()
    for word in re.findall(r"[a-z]{4,}", low):
        if word in SAFE_MEDICAL_WORDS or word in {
            "disease", "syndrome", "disorder", "infection", "carcinoma",
            "failure", "chronic", "acute", "primary", "secondary", "unspecified",
        }:
            continue
        if word in {"patient", "hospital", "doctor", "tablet", "capsule"}:
            continue
        out.add(word)
    return out
