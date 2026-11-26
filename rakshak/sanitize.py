"""File-format handlers that turn a parsed plan into a safe research release."""
from __future__ import annotations

import copy
import csv
import datetime as dt
import io
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from .config import Settings
from .detect import Detector, SanitizeContext
from .extract import parse_csv_text
from .fields import (
    AADHAAR, AADHAAR_MASKED, ABHA, ADDRESS, AGE, AGE_SEX, BASE64, DATE,
    DIAGNOSIS, DISTRICT, DOB, DOCTOR, EMAIL, FREE_TEXT, GENDER, HOSPITAL,
    HOUSE, INSURANCE, KEEP, LAB, MEDICATION, METADATA, MRN, PAN, PATIENT_NAME,
    PATIENT_REF, PHONE, PIN, PROCEDURE, RELATION, RELATIVE_NAME, STATUS,
    TEHSIL, UNKNOWN, VILLAGE, WARD, classify_path,
)
from .link import Cluster
from .model import FileInfo, RecordPlan
from .privacy import age_band, age_from_dob, parse_date_at, pin_generalise, shift_date_text
from .textio import decode_base64_text, decode_bytes, dump_json, encode_base64_text

_RELATION_PREFIX = re.compile(r"(?i)^\s*(s/o|d/o|w/o|c/o|s\.o\.|d\.o\.|w\.o\.)\s*[:\-]?\s*")


class Sanitiser:
    def __init__(self, detector: Detector, settings: Settings, ref_date: dt.date,
                 clusters: list[Cluster]) -> None:
        self.detector = detector
        self.settings = settings
        self.ref_date = ref_date
        self.clusters = clusters

    def ctx_for(self, info: FileInfo, record: RecordPlan) -> SanitizeContext:
        ev = record.evidence
        district = sorted(ev.districts)[0] if ev.districts else None
        if record.risk_high:
            district = "[DISTRICT]"
        return SanitizeContext(
            pseudonym=record.pseudonym,
            district=district,
            date_offset=record.date_offset,
            hint=info.extra.get("hint"),
            ref_date=self.ref_date,
            patient_names={n for n, role in ev.names if role != "relative"},
            relative_names=set(ev.relatives),
        )

    # ------------------------------------------------------------------
    # Scalar cells
    # ------------------------------------------------------------------
    def sanitize_cell(self, value, kind: str, ctx: SanitizeContext) -> str:
        text = "" if value is None else str(value)
        if text == "":
            return text
        if kind in {PATIENT_NAME}:
            if ctx.pseudonym and not ctx.used_pseudonym:
                ctx.used_pseudonym = True
                return ctx.pseudonym
            return "[NAME]"
        if kind == RELATIVE_NAME:
            m = _RELATION_PREFIX.match(text)
            prefix = m.group(1) + " " if m else ""
            return prefix + "[RELATIVE]"
        if kind == MRN:
            if ctx.pseudonym and not ctx.used_pseudonym:
                ctx.used_pseudonym = True
                return ctx.pseudonym
            return "[MRN]"
        if kind == PHONE:
            return "[PHONE]"
        if kind in {AADHAAR, AADHAAR_MASKED}:
            return "[AADHAAR]"
        if kind == ABHA:
            return "[ABHA]"
        if kind == PAN:
            return "[PAN]"
        if kind == INSURANCE:
            return "[INSURANCE]"
        if kind == EMAIL:
            return "[EMAIL]"
        if kind in {ADDRESS, HOUSE}:
            return "[ADDRESS]"
        if kind == VILLAGE:
            return "[VILLAGE]" if ctx.district == "[DISTRICT]" else (ctx.district or "[VILLAGE]")
        if kind == TEHSIL:
            return "[TEHSIL]" if ctx.district == "[DISTRICT]" else (ctx.district or "[TEHSIL]")
        if kind == DISTRICT:
            return "[DISTRICT]" if ctx.district == "[DISTRICT]" else text
        if kind == PIN:
            return "[PIN]" if ctx.district == "[DISTRICT]" else pin_generalise(text)
        if kind == AGE:
            try:
                age = int(re.sub(r"\D", "", text)[:3])
            except ValueError:
                return "[AGE]"
            width = self.settings.risk_age_band_years if ctx.district == "[DISTRICT]" else self.settings.age_band_years
            return age_band(age, width)
        if kind == DOB:
            parsed = parse_date_at(text, 0, ctx.hint)
            if parsed:
                age = age_from_dob(parsed.value, self.ref_date)
                width = self.settings.risk_age_band_years if ctx.district == "[DISTRICT]" else self.settings.age_band_years
                return age_band(age, width)
            return "[AGE]"
        if kind == AGE_SEX:
            m = re.match(r"\s*(\d{1,3})\s*/\s*([MFmf])", text)
            if m:
                age = int(m.group(1))
                width = self.settings.risk_age_band_years if ctx.district == "[DISTRICT]" else self.settings.age_band_years
                return f"{age_band(age, width)}/{m.group(2).upper()}"
            return "[AGE]"
        if kind == DATE:
            parsed = parse_date_at(text, 0, ctx.hint)
            if parsed:
                return shift_date_text(parsed, ctx.date_offset)
            return "[DATE]"
        if kind == BASE64:
            decoded = decode_base64_text(text)
            if decoded:
                clone = ctx.clone()
                clone.aggressive = True
                cleaned = self.detector.sanitize_text(decoded, clone, allow_base64=False)
                return encode_base64_text(cleaned) if cleaned != decoded else text
            return text
        if kind == METADATA:
            return self.detector.sanitize_metadata(text, ctx)
        if kind in {FREE_TEXT, UNKNOWN, ADDRESS, PATIENT_REF}:
            return self.detector.sanitize_text(text, ctx)
        # Medical and administrative values are deliberately preserved.
        return text

    # ------------------------------------------------------------------
    # CSV / TSV
    # ------------------------------------------------------------------
    def process_csv(self, info: FileInfo, text: str) -> str:
        header, body, _ = parse_csv_text(text, info.delimiter)
        out_header = []
        header_ctx = SanitizeContext(ref_date=self.ref_date, hint=info.extra.get("hint"))
        for cell in header:
            out_header.append(self.detector.sanitize_text(cell, header_ctx))
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=info.delimiter, lineterminator="\n")
        writer.writerow(out_header)
        for i, row in enumerate(body):
            record = info.records.get(f"row:{i}")
            ctx = self.ctx_for(info, record) if record else SanitizeContext(ref_date=self.ref_date)
            kinds = info.header_kinds
            out_row = []
            for j, value in enumerate(row):
                kind = kinds[j] if j < len(kinds) else UNKNOWN
                out_row.append(self.sanitize_cell(value, kind, ctx))
            # Guarantee that a claimed pseudonym is actually present.
            if record and record.pseudonym and not ctx.used_pseudonym:
                for j, kind in enumerate(kinds[: len(out_row)]):
                    if kind in {PATIENT_NAME, MRN}:
                        out_row[j] = record.pseudonym
                        ctx.used_pseudonym = True
                        break
            writer.writerow(out_row)
        return buf.getvalue()

    # ------------------------------------------------------------------
    # JSON / FHIR
    # ------------------------------------------------------------------
    def process_json(self, info: FileInfo, text: str) -> str:
        data = json.loads(text)
        if info.fmt == "fhir" or info.extra.get("json_mode") == "fhir":
            return self.process_fhir(info, data)
        mode = info.extra.get("json_mode")
        if mode == "list":
            key = info.extra.get("json_key")
            base_ctx = SanitizeContext(ref_date=self.ref_date, hint=info.extra.get("hint"))
            # Metadata and file-level keys outside the record array also leak.
            for root_key in list(data.keys()):
                if root_key != key:
                    data[root_key] = self._sanitize_obj(
                        data[root_key], f"/{root_key}", base_ctx, info
                    )
            values = []
            for i, item in enumerate(data.get(key, [])):
                record = info.records.get(f"/{key}/{i}")
                ctx = self.ctx_for(info, record) if record else SanitizeContext(ref_date=self.ref_date)
                values.append(self._sanitize_obj(item, f"/{key}/{i}", ctx, info))
            data[key] = values
        else:
            record = info.records.get("doc")
            ctx = self.ctx_for(info, record) if record else SanitizeContext(ref_date=self.ref_date)
            data = self._sanitize_obj(data, "", ctx, info)
        return dump_json(data)

    def _sanitize_obj(self, obj, path: str, ctx: SanitizeContext, info: FileInfo):
        if isinstance(obj, dict):
            out = {}
            used_keys: set[str] = set()
            for key, value in obj.items():
                new_key = self._sanitize_key(key, ctx)
                if new_key in used_keys:
                    suffix = 2
                    candidate = f"{new_key}__{suffix}"
                    while candidate in used_keys:
                        suffix += 1
                        candidate = f"{new_key}__{suffix}"
                    new_key = candidate
                used_keys.add(new_key)
                child = f"{path}/{key}" if path else f"/{key}"
                out[new_key] = self._sanitize_obj(value, child, ctx, info)
            return out
        if isinstance(obj, list):
            return [self._sanitize_obj(v, f"{path}/{i}", ctx, info) for i, v in enumerate(obj)]
        if isinstance(obj, str):
            kind = classify_path(path, path.rsplit("/", 1)[-1] if path else "", obj)
            if kind in {FREE_TEXT, METADATA, ADDRESS, BASE64, UNKNOWN, PATIENT_NAME,
                        RELATIVE_NAME, MRN, PHONE, AADHAAR, AADHAAR_MASKED, ABHA,
                        PAN, INSURANCE, EMAIL, VILLAGE, TEHSIL, DISTRICT, PIN,
                        DOB, DATE, AGE, AGE_SEX}:
                return self.sanitize_cell(obj, kind, ctx)
            return obj
        if isinstance(obj, (int, float)) and not isinstance(obj, bool):
            kind = classify_path(path, path.rsplit("/", 1)[-1] if path else "", obj)
            if kind == AGE:
                width = self.settings.risk_age_band_years if ctx.district == "[DISTRICT]" else self.settings.age_band_years
                return age_band(int(obj), width)
            if kind in {AADHAAR, PHONE, MRN, PIN, ABHA}:
                return f"[{kind}]"
            return obj
        return obj

    def _sanitize_key(self, key: str, ctx: SanitizeContext) -> str:
        if not isinstance(key, str) or not key:
            return key
        # Do not touch ordinary schema keys.
        low = key.casefold()
        if low in {"visits", "patients", "results", "claims", "tickets", "records",
                   "entries", "meta", "source", "data", "by_uhid", "by_name",
                   "patient", "name", "first", "last", "local", "id", "type",
                   "status", "value", "system", "code", "display", "text"}:
            return key
        cleaned = self.detector.sanitize_key(
            key, SanitizeContext(ref_date=self.ref_date, hint=ctx.hint)
        )
        return cleaned if cleaned else key

    _FHIR_SKIP = {
        "resourceType", "id", "fullUrl", "reference", "system", "code", "status",
        "use", "type", "category", "url", "profile", "gender", "intent",
        "priority", "method", "sequence", "rank", "unit", "comparator",
        "language", "contentType", "hash", "size", "title",
    }

    def process_fhir(self, info: FileInfo, bundle) -> str:
        record = info.records.get("doc")
        ctx = self.ctx_for(info, record) if record else SanitizeContext(ref_date=self.ref_date)
        data = copy.deepcopy(bundle)
        if not isinstance(data, dict):
            return dump_json(data)
        self._sanitize_fhir_node(data, ctx, "", "", None)
        # If a Bundle had no Patient.name, still make the claimed pseudonym
        # visible somewhere in the record.
        if ctx.pseudonym and not ctx.used_pseudonym:
            self._inject_patient_name(data, ctx)
        return dump_json(data)

    def _inject_patient_name(self, node, ctx: SanitizeContext) -> None:
        if isinstance(node, dict):
            if node.get("resourceType") == "Patient":
                node["name"] = [{"text": ctx.pseudonym or "[NAME]"}]
                ctx.used_pseudonym = True
                return
            for value in node.values():
                self._inject_patient_name(value, ctx)
                if ctx.used_pseudonym:
                    return
        elif isinstance(node, list):
            for value in node:
                self._inject_patient_name(value, ctx)
                if ctx.used_pseudonym:
                    return

    def _sanitize_fhir_node(self, node, ctx: SanitizeContext, key: str,
                            path: str, rtype: str | None) -> None:
        if isinstance(node, dict):
            current_type = node.get("resourceType", rtype)
            for child_key, value in list(node.items()):
                if child_key in self._FHIR_SKIP:
                    continue
                child_path = f"{path}/{child_key}" if path else f"/{child_key}"
                if child_key == "birthDate" and isinstance(value, str):
                    parsed = parse_date_at(value, 0, "ymd")
                    node[child_key] = str(parsed.value.year) if parsed else "1900"
                    continue
                if child_key == "postalCode" and isinstance(value, str):
                    node[child_key] = pin_generalise(value)
                    continue
                if child_key == "value" and "identifier" in path:
                    node[child_key] = "[MRN]"
                    continue
                if child_key == "data" and any(x in path for x in ("attachment", "content")):
                    if isinstance(value, str):
                        decoded = decode_base64_text(value)
                        if decoded:
                            clone = ctx.clone()
                            clone.aggressive = True
                            cleaned = self.detector.sanitize_text(decoded, clone, allow_base64=False)
                            node[child_key] = encode_base64_text(cleaned) if cleaned != decoded else value
                    continue
                if isinstance(value, (dict, list)):
                    self._sanitize_fhir_node(value, ctx, child_key, child_path, current_type)
                    continue
                if not isinstance(value, str):
                    continue
                node[child_key] = self._fhir_string(value, ctx, child_key, child_path, current_type)
        elif isinstance(node, list):
            for i, value in enumerate(node):
                child_path = f"{path}/{i}"
                if isinstance(value, str):
                    node[i] = self._fhir_string(value, ctx, key, child_path, rtype)
                else:
                    self._sanitize_fhir_node(value, ctx, key, child_path, rtype)

    def _fhir_string(self, value: str, ctx: SanitizeContext, key: str,
                     child_path: str, rtype: str | None) -> str:
        # Doctor / organisation names are intentionally preserved.
        if rtype in {"Practitioner", "Organization"} and "/name/" in child_path:
            return value
        if rtype == "Composition" and ("/author/" in child_path or "/performer/" in child_path):
            return value
        if key == "display" and ("subject" in child_path or "patient" in child_path):
            if ctx.pseudonym and not ctx.used_pseudonym:
                ctx.used_pseudonym = True
                return ctx.pseudonym
            return "[NAME]"
        if key == "display" and (
            "author" in child_path or "performer" in child_path or
            any(x in child_path for x in ("coding", "code", "type", "category"))
        ):
            return value
        if "/address/" in child_path:
            if key in {"line", "text"}:
                return "[ADDRESS]"
            if key == "city":
                return "[VILLAGE]"
            if key == "district":
                return value
        if rtype in {"Patient", "RelatedPerson"} and "/name/" in child_path:
            if key == "text":
                if ctx.pseudonym and not ctx.used_pseudonym:
                    ctx.used_pseudonym = True
                    return ctx.pseudonym
                return "[NAME]"
            if key in {"given", "family", "prefix", "suffix"}:
                return "[NAME]"
        return self.detector.sanitize_text(value, ctx)

    # ------------------------------------------------------------------
    # Text / XML
    # ------------------------------------------------------------------
    def process_text(self, info: FileInfo, text: str) -> tuple[str, bool]:
        record = info.records.get("doc")
        ctx = self.ctx_for(info, record) if record else SanitizeContext(ref_date=self.ref_date)
        cleaned = self.detector.sanitize_text(text, ctx)
        return cleaned, ctx.used_pseudonym

    def process_xml(self, info: FileInfo, text: str) -> tuple[str, bool]:
        record = info.records.get("doc")
        ctx = self.ctx_for(info, record) if record else SanitizeContext(ref_date=self.ref_date)
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            raise
        for element in root.iter():
            if element.text and element.text.strip():
                element.text = self.detector.sanitize_text(element.text, ctx)
            if element.tail and element.tail.strip():
                element.tail = self.detector.sanitize_text(element.tail, ctx)
            for key, value in list(element.attrib.items()):
                element.attrib[key] = self.detector.sanitize_text(value, ctx)
        return ET.tostring(root, encoding="unicode", xml_declaration=True), ctx.used_pseudonym
