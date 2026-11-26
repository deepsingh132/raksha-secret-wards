"""Two-stage parsing: harvest structured identities, then augment with free text."""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import io
import json
from pathlib import Path

from .detect import Detector, normalise_mrn
from .fields import (
    AADHAAR, ABHA, ADDRESS, AGE, AGE_SEX, BASE64, DATE, DIAGNOSIS, DISTRICT,
    DOB, DOCTOR, EMAIL, FREE_TEXT, GENDER, HOSPITAL, INSURANCE, KEEP, LAB,
    MEDICATION, METADATA, MRN, PAN, PATIENT_NAME, PHONE, PIN, PROCEDURE,
    RELATIVE_NAME, TEHSIL, UNKNOWN, VILLAGE, WARD, classify_header, classify_path,
)
from .model import Evidence, FileInfo, RecordPlan
from .patterns import DATE_DMY_RE, DATE_YMD_RE, ascii_digits, normalise_space
from .privacy import parse_date_at
from .textio import decode_bytes, looks_binary, parse_json, parse_xml, safe_reason

JSON_RECORD_KEYS = {
    "visits", "encounters", "patients", "persons", "results", "lab_results",
    "claims", "tickets", "records", "patient_records", "entries", "observations",
    "items", "rows", "prescriptions", "labs", "admissions", "discharges",
    "invoices", "bills",
}

def read_basic(path: Path, rel: str) -> tuple[bytes, str, str, str | None]:
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    ext = path.suffix.lower()
    if not raw.strip():
        return raw, sha, ext, None
    text, enc = decode_bytes(raw)
    return raw, sha, ext, text if text is not None else None


def parse_csv_text(text: str, delimiter: str) -> tuple[list[str], list[list[str]], str | None]:
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    if not rows:
        return [], [], None
    header = [normalise_space(c) for c in rows[0]]
    body = rows[1:]
    hint = None
    joined = " ".join(header).casefold()
    if "mm/dd" in joined or "month first" in joined or "mdy" in joined:
        hint = "mdy"
    elif "dd/mm" in joined or "day first" in joined or "dmy" in joined:
        hint = "dmy"
    return header, body, hint


def _parse_int(value) -> int | None:
    try:
        number = int(str(value).strip())
        return number if 0 <= number <= 130 else None
    except (TypeError, ValueError):
        return None


def _add_phone(ev: Evidence, value: str) -> None:
    digits = "".join(ch for ch in ascii_digits(value) if ch.isdigit())
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) >= 10:
        ev.phones.add(digits[-10:])
        ev.is_patient = True


def _add_direct(ev: Evidence, kind: str, value, detector: Detector,
                hint: str | None = None, role: str = "patient") -> None:
    if value is None:
        return
    text = str(value).strip()
    if not text:
        return
    if kind == PATIENT_NAME:
        ev.names.append((text, role))
        detector.names.add_name(text, role)
        ev.is_patient = True
    elif kind == RELATIVE_NAME:
        ev.relatives.append(text)
        detector.names.add_name(text, "relative")
        ev.is_patient = True
    elif kind == PHONE:
        _add_phone(ev, text)
    elif kind == AADHAAR:
        digits = "".join(ch for ch in ascii_digits(text) if ch.isdigit())
        if digits:
            ev.aadhaars.add(digits)
            ev.is_patient = True
    elif kind == ABHA:
        digits = "".join(ch for ch in ascii_digits(text) if ch.isdigit())
        if digits:
            ev.abhas.add(digits)
            ev.is_patient = True
    elif kind == MRN:
        ev.mrns.add(normalise_mrn(text))
        ev.is_patient = True
    elif kind == PAN:
        ev.pans.add(text.upper())
        ev.is_patient = True
    elif kind == INSURANCE:
        ev.insurance.add(text.upper())
        ev.is_patient = True
    elif kind == EMAIL:
        ev.emails.add(text.casefold())
        ev.is_patient = True
    elif kind == AGE:
        age = _parse_int(text)
        if age is not None:
            ev.ages.append(age)
    elif kind == AGE_SEX:
        m = __import__("re").match(r"\s*(\d{1,3})\s*/\s*([MFmf])", text)
        if m:
            ev.ages.append(int(m.group(1)))
            ev.genders.add(m.group(2).upper())
        else:
            age = _parse_int(text)
            if age is not None:
                ev.ages.append(age)
    elif kind == DOB:
        parsed = parse_date_at(text, 0, hint)
        if parsed:
            ev.dobs.append(parsed.value)
    elif kind == DATE:
        parsed = parse_date_at(text, 0, hint)
        if parsed:
            ev.dates.append(parsed.value)
    elif kind == GENDER:
        g = text.upper()[:1]
        if g in {"M", "F"}:
            ev.genders.add(g)
    elif kind == VILLAGE:
        ev.villages.add(text)
        detector.names.add_village(text)
    elif kind == TEHSIL:
        ev.tehsils.add(text)
        detector.names.add_tehsil(text)
    elif kind == DISTRICT:
        ev.districts.add(text)
        detector.names.add_district(text)
    elif kind == PIN:
        digits = "".join(ch for ch in ascii_digits(text) if ch.isdigit())
        if len(digits) == 6:
            ev.pins.add(digits)
    elif kind == DOCTOR:
        detector.names.add_doctor(text)
        detector.names.add_protected(text)
    elif kind == HOSPITAL:
        detector.names.add_hospital(text)
        detector.names.add_protected(text)
    elif kind == WARD:
        detector.names.add_protected(text)


def harvest_csv(info: FileInfo, text: str, detector: Detector) -> None:
    header, body, hint = parse_csv_text(text, info.delimiter)
    if not header:
        raise ValueError("empty_csv")
    info.header = header
    info.extra["hint"] = hint
    sample_rows = body[: min(30, len(body))]
    kinds: list[str] = []
    for i, name in enumerate(header):
        values = [row[i] for row in sample_rows if i < len(row)]
        kinds.append(classify_header(name, values))
    info.header_kinds = kinds
    info.extra["rows"] = len(body)
    for row_index, row in enumerate(body):
        loc = f"row:{row_index}"
        ev = Evidence(file=info.rel, loc=loc, fmt=info.fmt)
        for i, value in enumerate(row):
            kind = kinds[i] if i < len(kinds) else UNKNOWN
            if kind in {FREE_TEXT, METADATA, ADDRESS, BASE64, UNKNOWN, LAB, MEDICATION,
                        DIAGNOSIS, PROCEDURE, KEEP}:
                continue
            _add_direct(ev, kind, value, detector, hint)
        info.records[loc] = RecordPlan(loc=loc, evidence=ev)


def _walk_json(obj, path: str = ""):
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield from _walk_json(value, f"{path}/{key}")
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            yield from _walk_json(value, f"{path}/{i}")
    else:
        yield path, obj


def _json_record_mode(data) -> tuple[str, str | None]:
    if isinstance(data, dict) and data.get("resourceType") == "Bundle":
        return "fhir", None
    if isinstance(data, dict):
        for key, value in data.items():
            if key in JSON_RECORD_KEYS and isinstance(value, list) and value and all(
                isinstance(x, dict) for x in value
            ):
                return "list", key
    return "doc", None


def harvest_json(info: FileInfo, text: str, detector: Detector) -> None:
    data = parse_json(text)
    mode, key = _json_record_mode(data)
    info.extra["json_mode"] = mode
    info.extra["json_key"] = key
    if mode == "fhir":
        info.fmt = "fhir"
        ev = Evidence(file=info.rel, loc="doc", fmt="fhir")
        _harvest_fhir(data, ev, detector)
        info.records["doc"] = RecordPlan(loc="doc", evidence=ev)
        return
    if mode == "list":
        for i, item in enumerate(data.get(key, [])):
            loc = f"/{key}/{i}"
            ev = Evidence(file=info.rel, loc=loc, fmt="json")
            _harvest_json_obj(item, ev, detector, path=f"/{key}/{i}")
            info.records[loc] = RecordPlan(loc=loc, evidence=ev)
        return
    ev = Evidence(file=info.rel, loc="doc", fmt="json")
    _harvest_json_obj(data, ev, detector, path="")
    info.records["doc"] = RecordPlan(loc="doc", evidence=ev)


def _harvest_json_obj(obj, ev: Evidence, detector: Detector, path: str = "") -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{path}/{key}" if path else f"/{key}"
            # Keys themselves can be PII (e.g. a dict keyed by patient name).
            _harvest_key(key, ev, detector)
            if isinstance(value, (dict, list)):
                _harvest_json_obj(value, ev, detector, child)
            else:
                kind = classify_path(child, key, value)
                _harvest_leaf(kind, value, ev, detector, child, key)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            _harvest_json_obj(value, ev, detector, f"{path}/{i}")


def _harvest_key(key: str, ev: Evidence, detector: Detector) -> None:
    if not isinstance(key, str) or len(key) < 4:
        return
    # A key like "JJH-0077112 Zainab Siddiqui" is an MRN plus a name.
    parts = key.split(None, 1)
    if parts and normalise_mrn(parts[0]) and detector.find_ids(parts[0]):
        _add_direct(ev, MRN, parts[0], detector)
        if len(parts) > 1:
            name = parts[1].strip()
            if detector.names._known_match(name) or len(name.split()) >= 2:
                _add_direct(ev, PATIENT_NAME, name, detector)
    elif any(ch.isdigit() for ch in key) and detector.find_ids(key):
        for span in detector.find_ids(key):
            kind = span.kind
            _add_direct(ev, kind, span.text, detector)
    else:
        # Only harvest alphabetic keys that look like a person, not schema keys.
        if key.casefold() in {"visits", "patients", "results", "tickets", "records",
                              "entries", "meta", "source", "data", "by_uhid",
                              "by_name", "patient", "name", "first", "last", "local"}:
            return
        if detector.names._known_match(key):
            _add_direct(ev, PATIENT_NAME, key, detector)


def _harvest_leaf(kind: str, value, ev: Evidence, detector: Detector,
                  path: str, key: str) -> None:
    if kind in {KEEP, FREE_TEXT, METADATA, ADDRESS, BASE64, UNKNOWN, LAB,
                MEDICATION, DIAGNOSIS, PROCEDURE}:
        return
    if isinstance(value, (int, float)) and kind in {AADHAAR, PHONE, MRN, PIN, ABHA}:
        _add_direct(ev, kind, str(value), detector)
    elif isinstance(value, str):
        _add_direct(ev, kind, value, detector)


def _harvest_fhir(bundle, ev: Evidence, detector: Detector) -> None:
    if not isinstance(bundle, dict):
        return
    for entry in bundle.get("entry", []) or []:
        resource = entry.get("resource") if isinstance(entry, dict) else None
        if not isinstance(resource, dict):
            continue
        rtype = resource.get("resourceType")
        if rtype == "Patient":
            for name in resource.get("name", []) or []:
                if isinstance(name, dict):
                    if name.get("text"):
                        _add_direct(ev, PATIENT_NAME, name["text"], detector)
                    for given in name.get("given", []) or []:
                        _add_direct(ev, PATIENT_NAME, given, detector)
                    if name.get("family"):
                        _add_direct(ev, PATIENT_NAME, name["family"], detector)
            for ident in resource.get("identifier", []) or []:
                if not isinstance(ident, dict):
                    continue
                value = ident.get("value")
                system = str(ident.get("system", "")).casefold()
                if not value:
                    continue
                if "aadhaar" in system or "aadhar" in system:
                    _add_direct(ev, AADHAAR, value, detector)
                elif "abha" in system:
                    _add_direct(ev, ABHA, value, detector)
                else:
                    _add_direct(ev, MRN, value, detector)
            for telecom in resource.get("telecom", []) or []:
                if isinstance(telecom, dict) and telecom.get("value"):
                    if str(telecom.get("system", "")).casefold() == "phone":
                        _add_direct(ev, PHONE, telecom["value"], detector)
                    elif str(telecom.get("system", "")).casefold() == "email":
                        _add_direct(ev, EMAIL, telecom["value"], detector)
            if resource.get("birthDate"):
                _add_direct(ev, DOB, resource["birthDate"], detector)
            if resource.get("gender"):
                _add_direct(ev, GENDER, resource["gender"], detector)
            for address in resource.get("address", []) or []:
                if not isinstance(address, dict):
                    continue
                for line in address.get("line", []) or []:
                    _add_direct(ev, ADDRESS, line, detector)
                if address.get("city"):
                    _add_direct(ev, VILLAGE, address["city"], detector)
                if address.get("district"):
                    _add_direct(ev, DISTRICT, address["district"], detector)
                if address.get("postalCode"):
                    _add_direct(ev, PIN, address["postalCode"], detector)
        elif rtype == "Composition":
            subject = resource.get("subject") or {}
            if isinstance(subject, dict) and subject.get("display"):
                _add_direct(ev, PATIENT_NAME, subject["display"], detector)
            for author in resource.get("author", []) or []:
                if isinstance(author, dict) and author.get("display"):
                    detector.names.add_doctor(author["display"])
                    detector.names.add_protected(author["display"])
            for section in resource.get("section", []) or []:
                if not isinstance(section, dict):
                    continue
                title = section.get("title")
                if title:
                    detector.names.add_protected(title)
        else:
            subject = resource.get("subject") or {}
            if isinstance(subject, dict) and subject.get("display"):
                _add_direct(ev, PATIENT_NAME, subject["display"], detector)
            for field in ("author", "performer"):
                for actor in resource.get(field, []) or []:
                    if isinstance(actor, dict) and actor.get("display"):
                        detector.names.add_doctor(actor["display"])
                        detector.names.add_protected(actor["display"])
    # meta.source on the Bundle itself
    meta = bundle.get("meta") or {}
    if isinstance(meta, dict) and meta.get("source"):
        _add_direct(ev, METADATA, meta["source"], detector)


def harvest_text_file(info: FileInfo, text: str, detector: Detector) -> None:
    ev = Evidence(file=info.rel, loc="doc", fmt=info.fmt)
    # Text is augmented later; create the record now.
    info.records["doc"] = RecordPlan(loc="doc", evidence=ev)


def harvest_file(path: Path, rel: str, detector: Detector) -> FileInfo:
    raw, sha, ext, text = read_basic(path, rel)
    info = FileInfo(rel=rel, path=str(path), sha256=sha, fmt="text")
    if text is None or not raw.strip():
        info.status = "quarantined"
        info.reason = "empty_file" if not raw.strip() else "undecodable_text"
        return info
    try:
        if ext in (".csv", ".tsv"):
            info.fmt = "tsv" if ext == ".tsv" else "csv"
            info.delimiter = "\t" if ext == ".tsv" else ","
            harvest_csv(info, text, detector)
        elif ext == ".json":
            info.fmt = "json"
            harvest_json(info, text, detector)
        elif ext == ".txt":
            info.fmt = "text"
            harvest_text_file(info, text, detector)
        elif ext == ".xml":
            info.fmt = "xml"
            parse_xml(text)  # validate before accepting
            harvest_text_file(info, text, detector)
        else:
            info.status = "quarantined"
            info.reason = "unsupported_format"
    except Exception as exc:  # noqa: BLE001 - fail safe, never expose content
        info.status = "quarantined"
        info.reason = safe_reason(exc)
    return info


# ---------------------------------------------------------------------------
# Stage 2: add free-text evidence with the complete gazetteer
# ---------------------------------------------------------------------------
def augment_file(info: FileInfo, path: Path, detector: Detector) -> None:
    if info.status == "quarantined":
        return
    raw = path.read_bytes()
    text, _ = decode_bytes(raw)
    if text is None:
        return
    hint = info.extra.get("hint")
    if info.fmt in {"csv", "tsv"}:
        header, body, _ = parse_csv_text(text, info.delimiter)
        kinds = info.header_kinds
        for row_index, row in enumerate(body):
            record = info.records.get(f"row:{row_index}")
            if not record:
                continue
            for i, value in enumerate(row):
                kind = kinds[i] if i < len(kinds) else UNKNOWN
                if kind in {FREE_TEXT, ADDRESS, METADATA, UNKNOWN, BASE64}:
                    if value and str(value).strip():
                        sub = detector.extract_text(str(value), info.rel, record.loc, info.fmt, hint)
                        record.evidence.merge(sub)
                        for name, role in sub.names:
                            detector.names.add_name(name, role)
                        for relative in sub.relatives:
                            detector.names.add_name(relative, "relative")
        # header can hide a name / ID
        for name in header:
            if name:
                sub = detector.extract_text(name, info.rel, "@header", info.fmt, hint)
                # Header evidence is only used for sanitisation, not linkage.
                info.extra.setdefault("header_evidence", Evidence(file=info.rel, loc="@header", fmt=info.fmt))
                info.extra["header_evidence"].merge(sub)
    elif info.fmt in {"json", "fhir"}:
        data = parse_json(text)
        mode = info.extra.get("json_mode")
        if info.fmt == "fhir" or mode == "fhir":
            _augment_fhir(data, info, detector, hint)
        elif mode == "list":
            key = info.extra.get("json_key")
            for i, item in enumerate(data.get(key, [])):
                record = info.records.get(f"/{key}/{i}")
                if record:
                    _augment_json_obj(item, record.evidence, detector, info, f"/{key}/{i}", hint)
        else:
            record = info.records.get("doc")
            if record:
                _augment_json_obj(data, record.evidence, detector, info, "", hint)
    else:
        record = info.records.get("doc")
        if record:
            sub = detector.extract_text(text, info.rel, "doc", info.fmt, hint)
            record.evidence.merge(sub)
            for name, role in sub.names:
                detector.names.add_name(name, role)
            for relative in sub.relatives:
                detector.names.add_name(relative, "relative")


def _augment_json_obj(obj, ev: Evidence, detector: Detector, info: FileInfo,
                      path: str, hint: str | None) -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            child = f"{path}/{key}" if path else f"/{key}"
            if isinstance(value, (dict, list)):
                _augment_json_obj(value, ev, detector, info, child, hint)
            elif isinstance(value, str):
                kind = classify_path(child, key, value)
                if kind in {FREE_TEXT, METADATA, ADDRESS, BASE64, UNKNOWN}:
                    # Unknown strings are scanned too; the detector is conservative.
                    sub = detector.extract_text(value, info.rel, ev.loc, info.fmt, hint)
                    ev.merge(sub)
                    for name, role in sub.names:
                        detector.names.add_name(name, role)
                    for relative in sub.relatives:
                        detector.names.add_name(relative, "relative")
                    if kind == BASE64:
                        from .textio import decode_base64_text
                        decoded = decode_base64_text(value)
                        if decoded:
                            extra = detector.extract_text(decoded, info.rel, ev.loc, info.fmt, hint)
                            ev.merge(extra)
                            for name, role in extra.names:
                                detector.names.add_name(name, role)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            _augment_json_obj(value, ev, detector, info, f"{path}/{i}", hint)


def _augment_fhir(bundle, info: FileInfo, detector: Detector, hint: str | None) -> None:
    record = info.records.get("doc")
    if not record:
        return
    for entry in bundle.get("entry", []) or []:
        resource = entry.get("resource") if isinstance(entry, dict) else None
        if not isinstance(resource, dict):
            continue
        # Narrative and note text is where unseen names hide.
        for path, value in _walk_json(resource):
            if isinstance(value, str) and any(
                marker in path for marker in ("/text/div", "/note/", "/valueString",
                                               "/description", "/title", "/meta/source",
                                               "/subject/display", "/author/")
            ):
                record.evidence.merge(
                    detector.extract_text(value, info.rel, "doc", "fhir", hint)
                )
