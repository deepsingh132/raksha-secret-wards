"""Pseudonyms, date shifting, age bands and simple generalisation primitives."""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import re
from dataclasses import dataclass

from .patterns import (
    DATE_DMY2_RE, DATE_DMY_RE, DATE_TEXT_DMY_RE, DATE_TEXT_MDY_RE,
    DATE_YMD_RE, ISO_DATETIME_RE,
)

_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
           "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_MONTH_INDEX = {name.casefold(): i + 1 for i, name in enumerate(_MONTHS)}

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def pseudonym(secret: bytes, patient_key: str) -> str:
    """Keyed, non-reversible six-character pseudonym (HMAC-SHA256)."""
    digest = hmac.new(secret, b"psn|" + patient_key.encode("utf-8"), hashlib.sha256).digest()
    n = int.from_bytes(digest[:5], "big")
    code = "".join(_CROCKFORD[(n >> (5 * i)) & 31] for i in range(6))
    return f"PSN-{code}"


def date_shift_days(secret: bytes, patient_key: str, max_days: int = 180) -> int:
    digest = hmac.new(secret, b"shift|" + patient_key.encode("utf-8"), hashlib.sha256).digest()
    value = int.from_bytes(digest[:4], "big") % (2 * max_days) - max_days
    return value if value != 0 else 1


def age_band(age: int, width: int = 5) -> str:
    if age is None:
        return "[AGE]"
    if age < 0:
        age = 0
    if age >= 90:
        return "90+"
    lo = (age // width) * width
    return f"{lo}-{lo + width - 1}"


def age_from_dob(dob: dt.date, ref: dt.date) -> int:
    years = ref.year - dob.year - ((ref.month, ref.day) < (dob.month, dob.day))
    return max(0, min(120, years))


@dataclass(frozen=True)
class ParsedDate:
    value: dt.date
    fmt: str
    start: int
    end: int
    text: str


def _two_digit_year(y: int) -> int:
    return 2000 + y if y <= 40 else 1900 + y


def _valid(y: int, m: int, d: int) -> dt.date | None:
    try:
        return dt.date(y, m, d)
    except ValueError:
        return None


def parse_date_at(text: str, start: int, hint: str | None = None) -> ParsedDate | None:
    """Parse the date beginning at ``start`` and return its span and format."""
    chunk = text[start : start + 40]
    m = ISO_DATETIME_RE.match(chunk)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        value = _valid(y, mo, d)
        if value:
            return ParsedDate(value, "iso_dt", start, start + m.end(), m.group(0))
    m = DATE_YMD_RE.match(chunk)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        value = _valid(y, mo, d)
        if value:
            sep = m.group(0)[4]
            return ParsedDate(value, f"ymd{sep}", start, start + m.end(), m.group(0))
    m = DATE_DMY_RE.match(chunk)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        order = hint
        if order not in {"dmy", "mdy"}:
            if a > 12 and b <= 12:
                order = "dmy"
            elif b > 12 and a <= 12:
                order = "mdy"
            else:
                order = "dmy"
        d, mo = (a, b) if order == "dmy" else (b, a)
        value = _valid(y, mo, d)
        if value:
            sep = re.search(r"[/.-]", m.group(0)).group(0)
            return ParsedDate(value, f"{order}{sep}", start, start + m.end(), m.group(0))
    m = DATE_TEXT_DMY_RE.match(chunk)
    if m:
        d, mon, y = int(m.group(1)), _MONTH_INDEX[m.group(2).casefold()], int(m.group(3))
        value = _valid(y, mon, d)
        if value:
            return ParsedDate(value, "text_dmy", start, start + m.end(), m.group(0))
    m = DATE_TEXT_MDY_RE.match(chunk)
    if m:
        mon, d, y = _MONTH_INDEX[m.group(1).casefold()], int(m.group(2)), int(m.group(3))
        value = _valid(y, mon, d)
        if value:
            return ParsedDate(value, "text_mdy", start, start + m.end(), m.group(0))
    m = DATE_DMY2_RE.match(chunk)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), _two_digit_year(int(m.group(3)))
        order = hint if hint in {"dmy", "mdy"} else "dmy"
        d, mo = (a, b) if order == "dmy" else (b, a)
        value = _valid(y, mo, d)
        if value:
            sep = re.search(r"[/.-]", m.group(0)).group(0)
            return ParsedDate(value, f"{order}{sep}yy", start, start + m.end(), m.group(0))
    return None


def format_date(value: dt.date, fmt: str) -> str:
    if fmt == "text_dmy":
        return f"{value.day:02d}-{_MONTHS[value.month - 1]}-{value.year:04d}"
    if fmt == "text_mdy":
        return f"{_MONTHS[value.month - 1]} {value.day:02d}, {value.year:04d}"
    if fmt.startswith("ymd"):
        return f"{value.year:04d}{fmt[3]}{value.month:02d}{fmt[3]}{value.day:02d}"
    if fmt.startswith("dmy") or fmt.startswith("mdy"):
        order, sep = fmt[:3], fmt[3]
        if order == "dmy":
            day, month = value.day, value.month
        else:
            day, month = value.month, value.day
        if fmt.endswith("yy"):
            return f"{day:02d}{sep}{month:02d}{sep}{value.year % 100:02d}"
        return f"{day:02d}{sep}{month:02d}{sep}{value.year:04d}"
    return value.isoformat()


def shift_date_text(parsed: ParsedDate, offset: int) -> str:
    shifted = parsed.value + dt.timedelta(days=offset)
    if parsed.fmt == "iso_dt":
        # Preserve the time and timezone suffix from the original token.
        original = parsed.text
        m = ISO_DATETIME_RE.match(original)
        if m:
            tail = original[m.end(3) :]
            return f"{shifted.year:04d}-{shifted.month:02d}-{shifted.day:02d}{tail}"
        return shifted.isoformat()
    return format_date(shifted, parsed.fmt)


def date_hint_from_label(label: str | None) -> str | None:
    if not label:
        return None
    low = label.lower()
    if any(x in low for x in ("mm/dd", "month first", "mdy")):
        return "mdy"
    if any(x in low for x in ("dd/mm", "day first", "dmy")):
        return "dmy"
    if "dob" in low or "birth" in low or "janm" in low:
        return "dmy"
    return None


def pin_generalise(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if len(digits) >= 6:
        return digits[:3] + "***"
    if len(digits) == 3:
        return digits + "***"
    return "[PIN]"


def village_generalise(village: str | None, district: str | None) -> str:
    if district:
        return district
    if village:
        return "[VILLAGE]"
    return "[VILLAGE]"
