"""Context-aware PII detection and in-place text sanitisation."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

from .fields import (
    AADHAAR, AADHAAR_MASKED, ABHA, ADDRESS, BASE64, DATE, DOB, EMAIL,
    INSURANCE, MRN, PAN, PATIENT_NAME, PHONE, PIN, RELATIVE_NAME, VILLAGE,
)
from .model import Evidence
from .names import NameIndex, NameSpan, condition_tokens, phonetic_key
from .patterns import (
    AADHAAR_MASKED_RE, AADHAAR_RE, ABHA_COMPACT_RE, ABHA_RE, B64_RE,
    COMPLAINT_WORDS, DATE_DMY2_RE, DATE_DMY_RE, DATE_TEXT_DMY_RE,
    DATE_TEXT_MDY_RE, DATE_YMD_RE, DOCTOR_RE,
    DOSE_RE, EMAIL_RE, EPONYM_RE, HOSPITAL_RE, ICD_RE, INSURANCE_RE,
    ISO_DATETIME_RE, MRN_RE, PAN_RE, PHONE_COMPACT_RE, PHONE_RE, PIN_RE,
    SAFE_MEDICAL_WORDS, URL_RE, WARD_RE, ascii_digits, normalise_space,
)
from .privacy import age_band, age_from_dob, parse_date_at, pin_generalise, shift_date_text
from .textio import decode_base64_text, encode_base64_text

# Span priorities: higher wins when two detections overlap.
P_BASE64 = 100
P_ADDRESS = 90
P_ID = 80
P_DATE = 70
P_NAME = 60
P_VILLAGE = 50
P_PIN = 40


@dataclass
class Span:
    start: int
    end: int
    kind: str
    text: str
    role: str = ""
    priority: int = P_NAME
    confidence: float = 0.8
    parsed: object | None = None


@dataclass
class SanitizeContext:
    pseudonym: str | None = None
    district: str | None = None
    date_offset: int = 0
    hint: str | None = None
    ref_date: dt.date | None = None
    patient_names: set[str] = field(default_factory=set)
    relative_names: set[str] = field(default_factory=set)
    used_pseudonym: bool = False
    aggressive: bool = False

    def clone(self) -> "SanitizeContext":
        return SanitizeContext(
            pseudonym=self.pseudonym,
            district=self.district,
            date_offset=self.date_offset,
            hint=self.hint,
            ref_date=self.ref_date,
            patient_names=set(self.patient_names),
            relative_names=set(self.relative_names),
            used_pseudonym=self.used_pseudonym,
            aggressive=self.aggressive,
        )


class Detector:
    def __init__(self, names: NameIndex, ref_date: dt.date | None = None) -> None:
        self.names = names
        self.ref_date = ref_date or dt.date.today()

    # ------------------------------------------------------------------
    # Protected clinical spans
    # ------------------------------------------------------------------
    def protected_spans(self, text: str) -> list[tuple[int, int]]:
        spans: list[tuple[int, int]] = []
        for rx in (DOCTOR_RE, HOSPITAL_RE, WARD_RE, DOSE_RE, EPONYM_RE, ICD_RE, URL_RE):
            for m in rx.finditer(text):
                spans.append((m.start(), m.end()))
        # "ASHA worker" is a role, not a person; "Asha ji" is a name.
        for m in re.finditer(r"(?i)\bASHA\s+(?:workers?|didi|kaki|sahayika)\b", text):
            spans.append((m.start(), m.end()))
        # K/C/O and H/O introduce a medical history, never a relative name.
        for m in re.finditer(r"(?i)\b(?:K\s*/\s*C\s*/\s*O|H\s*/\s*O)\b[^\n.;]*", text):
            spans.append((m.start(), m.end()))
        # C/O followed by a complaint is a symptom, not a person.
        for m in re.finditer(r"(?i)\bC\s*/\s*O\s*[:\-]?\s*([^\n.;]{0,120})", text):
            first = re.split(r"[\s,]+", m.group(1).strip())[0].casefold() if m.group(1).strip() else ""
            if first in COMPLAINT_WORDS:
                spans.append((m.start(), m.end()))
        return spans

    @staticmethod
    def _overlaps(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
        return any(start < e and end > s for s, e in spans)

    def _add(self, out: list[Span], span: Span) -> None:
        for existing in out:
            if span.start < existing.end and span.end > existing.start:
                if span.priority > existing.priority or (
                    span.priority == existing.priority
                    and (span.end - span.start) > (existing.end - existing.start)
                ):
                    out.remove(existing)
                    out.append(span)
                return
        out.append(span)

    # ------------------------------------------------------------------
    # Identifier detection
    # ------------------------------------------------------------------
    def find_ids(self, text: str) -> list[Span]:
        out: list[Span] = []
        for m in EMAIL_RE.finditer(text):
            self._add(out, Span(m.start(), m.end(), EMAIL, m.group(0), priority=P_ID))
        for m in PAN_RE.finditer(text):
            self._add(out, Span(m.start(), m.end(), PAN, m.group(0), priority=P_ID))
        for m in INSURANCE_RE.finditer(text):
            self._add(out, Span(m.start(), m.end(), INSURANCE, m.group(0), priority=P_ID))
        for m in AADHAAR_MASKED_RE.finditer(text):
            self._add(out, Span(m.start(), m.end(), AADHAAR_MASKED, m.group(0), priority=P_ID))
        for m in AADHAAR_RE.finditer(text):
            digits = re.sub(r"\D", "", m.group(0))
            if len(digits) == 12:
                self._add(out, Span(m.start(), m.end(), AADHAAR, m.group(0), priority=P_ID))
        for m in ABHA_RE.finditer(text):
            self._add(out, Span(m.start(), m.end(), ABHA, m.group(0), priority=P_ID))
        for m in ABHA_COMPACT_RE.finditer(text):
            digits = re.sub(r"\D", "", m.group(0))
            if len(digits) == 14:
                self._add(out, Span(m.start(), m.end(), ABHA, m.group(0), priority=P_ID))
        for m in MRN_RE.finditer(text):
            # Do not swallow a date or a dose that happens to start with "IP".
            if re.fullmatch(r"(?i)(?:IP|OP)\d{1,3}", m.group(0)):
                continue
            self._add(out, Span(m.start(), m.end(), MRN, m.group(0), priority=P_ID))
        for rx in (PHONE_RE, PHONE_COMPACT_RE):
            for m in rx.finditer(text):
                digits = re.sub(r"\D", "", m.group(0))
                if len(digits) == 10 or (len(digits) == 12 and digits.startswith("91")):
                    self._add(out, Span(m.start(), m.end(), PHONE, m.group(0), priority=P_ID))
        # PIN only with an explicit context; a bare six-digit number may be a lab value.
        for m in re.finditer(r"(?i)\b(?:pin|pincode|pin\s*code|postal|zip)\s*[:\-]?\s*(\d{6})\b", text):
            self._add(out, Span(m.start(1), m.end(1), PIN, m.group(1), priority=P_PIN))
        return out

    # ------------------------------------------------------------------
    # Dates
    # ------------------------------------------------------------------
    def find_dates(self, text: str, hint: str | None = None) -> list[Span]:
        out: list[Span] = []
        candidates: list[tuple[int, str]] = []
        for m in ISO_DATETIME_RE.finditer(text):
            candidates.append((m.start(), "iso"))
        for rx in (DATE_YMD_RE, DATE_DMY_RE, DATE_DMY2_RE, DATE_TEXT_DMY_RE, DATE_TEXT_MDY_RE):
            for m in rx.finditer(text):
                candidates.append((m.start(), "plain"))
        seen: set[int] = set()
        for start, _ in sorted(candidates):
            if start in seen:
                continue
            parsed = parse_date_at(text, start, hint)
            if not parsed:
                continue
            seen.add(start)
            before = text[max(0, start - 30) : start].casefold()
            is_dob = bool(re.search(r"\b(?:dob|date\s+of\s+birth|birth\s*date|janm|जन्म)\b", before))
            kind = DOB if is_dob else DATE
            self._add(out, Span(parsed.start, parsed.end, kind, parsed.text,
                                priority=P_DATE, parsed=parsed))
        return out

    # ------------------------------------------------------------------
    # Addresses / villages / base64
    # ------------------------------------------------------------------
    def find_addresses(self, text: str) -> list[Span]:
        out: list[Span] = []
        for m in re.finditer(
            r"(?i)\b(?:address|pata|residence|निवास|पता)\s*(?:\([^)]*\))?\s*[:\-]\s*([^\n]{5,240})",
            text,
        ):
            value = m.group(1).strip()
            start = m.start(1) + (len(m.group(1)) - len(m.group(1).lstrip()))
            if value:
                self._add(out, Span(start, start + len(value), ADDRESS, value, priority=P_ADDRESS))
        # Whole address lines: require strong address markers and at least one
        # administrative marker, so a clinical line mentioning "Ward 8" survives.
        for m in re.finditer(
            r"(?im)^[^\n]{0,80}\b(?:H\.?\s*No|House|Makan|Mohalla|Vill\.)\b[^\n]{0,240}$",
            text,
        ):
            line = m.group(0)
            if re.search(r"(?i)\b(?:tehsil|distt|district|pin|village|mohalla|ward)\b", line):
                self._add(out, Span(m.start(), m.end(), ADDRESS, line, priority=P_ADDRESS))
        return out

    def find_villages(self, text: str) -> list[Span]:
        out: list[Span] = []
        if not self.names.villages:
            return out
        tokens = [(m.group(0), m.start(), m.end()) for m in re.finditer(r"[A-Za-z][A-Za-z.'-]*|[\u0900-\u097F]+", text)]
        for n in (1, 2, 3):
            for i in range(0, len(tokens) - n + 1):
                group = tokens[i : i + n]
                surface = text[group[0][1] : group[-1][2]]
                norm = normalise_space(surface).casefold()
                pkey = phonetic_key(surface)
                if norm in self.names.villages or (pkey and pkey in self.names.village_phonetic):
                    self._add(out, Span(group[0][1], group[-1][2], VILLAGE, surface,
                                        priority=P_VILLAGE))
        return out

    def find_base64(self, text: str) -> list[Span]:
        out: list[Span] = []
        for m in B64_RE.finditer(text):
            decoded = decode_base64_text(m.group(0))
            if decoded:
                self._add(out, Span(m.start(), m.end(), BASE64, m.group(0),
                                    priority=P_BASE64, parsed=decoded))
        return out

    # ------------------------------------------------------------------
    # Names
    # ------------------------------------------------------------------
    def find_names(self, text: str, aggressive: bool = False) -> list[Span]:
        protected = self.protected_spans(text)
        out: list[Span] = []
        for span in self.names.find_names(text, aggressive=aggressive):
            if self._overlaps(span.start, span.end, protected):
                continue
            norm = normalise_space(span.text).casefold()
            if norm in self.names.districts or norm in self.names.tehsils:
                continue
            kind = RELATIVE_NAME if span.role == "relative" else PATIENT_NAME
            self._add(out, Span(span.start, span.end, kind, span.text,
                                role=span.role, priority=P_NAME,
                                confidence=span.confidence))
        return out

    # ------------------------------------------------------------------
    # Full text sanitisation
    # ------------------------------------------------------------------
    def _replacement(self, span: Span, ctx: SanitizeContext) -> str:
        if span.kind == DATE:
            offset = ctx.date_offset
            if span.parsed is not None:
                return shift_date_text(span.parsed, offset)
            return "[DATE]"
        if span.kind == DOB:
            if span.parsed is not None and ctx.ref_date:
                return age_band(age_from_dob(span.parsed.value, ctx.ref_date))
            return "[AGE]"
        if span.kind == PATIENT_NAME:
            if span.role == "unknown":
                return "[NAME]"
            if ctx.pseudonym and not ctx.used_pseudonym:
                ctx.used_pseudonym = True
                return ctx.pseudonym
            return "[NAME]"
        if span.kind == RELATIVE_NAME:
            return "[RELATIVE]"
        if span.kind == MRN:
            if ctx.pseudonym and not ctx.used_pseudonym:
                ctx.used_pseudonym = True
                return ctx.pseudonym
            return "[MRN]"
        if span.kind == PHONE:
            return "[PHONE]"
        if span.kind in {AADHAAR, AADHAAR_MASKED}:
            return "[AADHAAR]"
        if span.kind == ABHA:
            return "[ABHA]"
        if span.kind == PAN:
            return "[PAN]"
        if span.kind == INSURANCE:
            return "[INSURANCE]"
        if span.kind == EMAIL:
            return "[EMAIL]"
        if span.kind == ADDRESS:
            return "[ADDRESS]"
        if span.kind == VILLAGE:
            return ctx.district or "[VILLAGE]"
        if span.kind == PIN:
            return pin_generalise(span.text)
        if span.kind == BASE64:
            decoded = span.parsed or ""
            clone = ctx.clone()
            clone.aggressive = True
            cleaned = self.sanitize_text(decoded, clone, allow_base64=False)
            return encode_base64_text(cleaned) if cleaned != decoded else span.text
        return "[PII]"

    def sanitize_text(
        self,
        text: str,
        ctx: SanitizeContext,
        allow_base64: bool = True,
    ) -> str:
        if not text:
            return text
        # Detection runs on a same-length probe: Devanagari digits become
        # ASCII, and underscores become spaces so "Anita_Sharma_010565" is
        # treated as a name plus an ID.  Spans map 1:1 back to the original.
        probe = ascii_digits(text).replace("_", " ")
        spans: list[Span] = []
        spans.extend(self.find_ids(probe))
        spans.extend(self.find_dates(probe, ctx.hint))
        spans.extend(self.find_addresses(probe))
        spans.extend(self.find_names(probe, aggressive=ctx.aggressive))
        spans.extend(self.find_villages(probe))
        if allow_base64:
            spans.extend(self.find_base64(probe))
        if not spans:
            return text
        # Resolve overlaps: priority first, then length.  A selected span is
        # never partially replaced; this keeps the output deterministic.
        spans.sort(key=lambda s: (-s.priority, -(s.end - s.start), s.start))
        selected: list[Span] = []
        for span in spans:
            if any(span.start < s.end and span.end > s.start for s in selected):
                continue
            selected.append(span)
        selected.sort(key=lambda s: s.start, reverse=True)
        result = text
        for span in selected:
            replacement = self._replacement(span, ctx)
            result = result[: span.start] + replacement + result[span.end :]
        return result

    def sanitize_metadata(self, text: str, ctx: SanitizeContext) -> str:
        """High-recall pass for export paths, JSON keys and attachments.

        Underscores are path separators here, not part of a name; converting
        them to spaces lets the normal context rules see 'Anita Sharma 010565'.
        """
        probe = ascii_digits(text).replace("_", " ")
        clone = ctx.clone()
        clone.aggressive = True
        cleaned = self.sanitize_text(probe, clone, allow_base64=False)
        # A 5+ digit run in a path/key is an ID core (UHID, phone, MRN), never
        # a clinically useful value.
        return re.sub(r"(?<!\d)\d{5,14}(?!\d)", "[ID]", cleaned)

    def sanitize_filename(self, text: str, ctx: SanitizeContext) -> str:
        # Filenames often contain harmless record numbers; only names, phones
        # and prefixed MRNs are removed here.
        return self.sanitize_text(text, ctx)

    def sanitize_key(self, key: str, ctx: SanitizeContext) -> str:
        """Only sanitise JSON keys that actually look like personal data."""
        if not isinstance(key, str) or not key:
            return key
        probe = key.replace("_", " ")
        looks_pii = bool(self.find_ids(probe))
        if not looks_pii:
            looks_pii = bool(self.find_names(probe))
        if not looks_pii:
            looks_pii = bool(re.search(r"[A-Z][a-z]{2,}\s+[A-Z][a-z]{2,}", probe))
        if not looks_pii:
            return key
        return self.sanitize_metadata(key, ctx)

    # ------------------------------------------------------------------
    # Evidence extraction (no mutation)
    # ------------------------------------------------------------------
    def extract_text(self, text: str, file: str, loc: str, fmt: str = "text",
                     hint: str | None = None) -> Evidence:
        ev = Evidence(file=file, loc=loc, fmt=fmt)
        probe = ascii_digits(text).replace("_", " ")
        relation_prefix = re.compile(
            r"(?i)^\s*(?:s/o|d/o|w/o|c/o|son\s+of|daughter\s+of|wife\s+of)"
            r"\s*[:\-]?\s*(.+)$"
        )
        for span in self.find_names(probe):
            surface = text[span.start : span.end]
            relation = relation_prefix.match(surface)
            if relation:
                ev.relatives.append(relation.group(1).strip())
                continue
            if span.kind == RELATIVE_NAME:
                ev.relatives.append(surface)
            else:
                ev.names.append((surface, span.role or "patient"))
        for span in self.find_ids(probe):
            value = span.text
            digits = re.sub(r"\D", "", value)
            if span.kind == PHONE:
                if len(digits) == 12 and digits.startswith("91"):
                    digits = digits[2:]
                ev.phones.add(digits[-10:])
            elif span.kind == AADHAAR:
                ev.aadhaars.add(digits)
            elif span.kind == AADHAAR_MASKED:
                ev.aadhaars.add(digits)
            elif span.kind == ABHA:
                ev.abhas.add(digits)
            elif span.kind == MRN:
                ev.mrns.add(normalise_mrn(value))
            elif span.kind == PAN:
                ev.pans.add(value.upper())
            elif span.kind == INSURANCE:
                ev.insurance.add(value.upper())
            elif span.kind == EMAIL:
                ev.emails.add(value.casefold())
        for span in self.find_dates(probe, hint):
            if span.parsed is not None:
                if span.kind == DOB:
                    ev.dobs.append(span.parsed.value)
                else:
                    ev.dates.append(span.parsed.value)
        # Age / sex in text.
        for m in re.finditer(r"(?i)\b(?:age\s*[:\-]?\s*)?(\d{1,3})\s*(?:yrs?|years?|y/o|वर्ष)\s*/?\s*([mf])\b", probe):
            ev.ages.append(int(m.group(1)))
            ev.genders.add(m.group(2).upper())
        for m in re.finditer(r"(?i)\b(?:age|umar|आयु|उम्र)\s*[:\-]?\s*(\d{1,3})\b", probe):
            ev.ages.append(int(m.group(1)))
        for m in re.finditer(r"(?i)\b(\d{1,3})\s*/\s*([mf])\b", probe):
            ev.ages.append(int(m.group(1)))
            ev.genders.add(m.group(2).upper())
        for code in ICD_RE.findall(probe):
            ev.conditions.add(code.upper())
        for m in re.finditer(r"(?i)\b(?:diagnosis|dx|condition)\s*[:\-]\s*([^\n;]{3,120})", probe):
            ev.conditions.update(condition_tokens(m.group(1)))
        ev.is_patient = bool(ev.names or ev.relatives or ev.phones or ev.aadhaars or
                             ev.abhas or ev.mrns or ev.pans or ev.insurance or ev.emails
                             or ev.ages or ev.dobs)
        return ev


def normalise_mrn(value: str) -> str:
    value = ascii_digits(value).upper()
    value = re.sub(r"[\s_]+", "", value)
    return value
