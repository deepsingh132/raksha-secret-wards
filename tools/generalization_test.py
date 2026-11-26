#!/usr/bin/env python3
"""Renamed-column / renamed-key smoke test.

The hidden datasets keep the same traps but change labels, headers and formats.
This tool copies the practice input, renames clinical fields to unseen synonyms,
changes a few free-text labels, then runs the firewall and checks the contract
and residual truth surfaces.

Usage:
    python3 tools/generalization_test.py
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
KIT = ROOT.parent / "secret-wards-kit"

HEADER_MAP = {
    "patient name": "Beneficiary Full Name",
    "beneficiary name": "Beneficiary Full Name",
    "uhid": "Hospital Record No",
    "mrn": "Hospital Record No",
    "patient_ref": "Subject Ref",
    "patient ref": "Subject Ref",
    "mobile": "Contact#",
    "mobile no": "Contact#",
    "phone": "Contact#",
    "village/mohalla": "Gram Panchayat",
    "village": "Gram Panchayat",
    "mohalla": "Gram Panchayat",
    "tehsil": "Taluka",
    "district": "Zila",
    "pin": "Postal Code",
    "pin code": "Postal Code",
    "dob": "Birth Date",
    "date of birth": "Birth Date",
    "age": "Years",
    "sex": "Gender Code",
    "gender": "Gender Code",
    "relative name": "Guardian Full Name",
    "guardian": "Guardian Full Name",
    "address": "Residence",
    "notes": "Remarks",
    "diagnosis": "Clinical Impression",
    "test": "Investigation",
    "doctor": "Physician",
    "ref doctor": "Referring Physician",
    "reg date": "Registration Date",
    "registration date": "Registration Date",
    "mobile no": "Contact#",
}

KEY_MAP = {
    "visits": "encounters",
    "patient_ref": "subject_ref",
    "uhid": "hospital_record_no",
    "mrn": "hospital_record_no",
    "name": "full_name",
    "mobile": "contact_no",
    "phone": "contact_no",
    "age": "years",
    "sex": "gender_code",
    "village": "gram_panchayat",
    "district": "zila",
    "pin": "postal_code",
    "address": "residence_address",
    "dob": "birth_date",
    "diagnosis": "clinical_impression",
    "test": "investigation",
    "doctor": "physician",
    "notes": "remarks",
    "relative_name": "guardian_full_name",
    "aadhaar": "national_id",
    "aadhar_no": "national_id",
}


def transform_csv(path: Path) -> None:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        text = raw.decode("utf-16")
    else:
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        else:
            return
    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    if not rows:
        return
    rows[0] = [HEADER_MAP.get(cell.strip().casefold(), cell) for cell in rows[0]]
    out = io.StringIO()
    writer = csv.writer(out, delimiter=delimiter, lineterminator="\n")
    writer.writerows(rows)
    path.write_text(out.getvalue(), encoding="utf-8")


def transform_json_value(value):
    if isinstance(value, dict):
        out = {}
        for key, child in value.items():
            new_key = KEY_MAP.get(str(key).casefold(), key)
            out[new_key] = transform_json_value(child)
        return out
    if isinstance(value, list):
        return [transform_json_value(item) for item in value]
    return value


def transform_json(path: Path) -> None:
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except ValueError:
        return
    if isinstance(data, dict) and data.get("resourceType") == "Bundle":
        return  # leave FHIR shape for the dedicated FHIR test
    path.write_text(json.dumps(transform_json_value(data), ensure_ascii=False, indent=2), encoding="utf-8")


def transform_text(path: Path) -> None:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    replacements = {
        "Patient Name:": "Beneficiary Name:",
        "Name:": "Beneficiary Name:",
        "S/o": "Son of",
        "D/o": "Daughter of",
        "W/o": "Wife of",
        "Mobile:": "Contact#:",
        "Mob:": "Contact#:",
        "Address:": "Residence:",
        "Consultant:": "Physician:",
        "Diagnosis:": "Clinical Impression:",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")


def main() -> int:
    sys.setrecursionlimit(10000)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        src = KIT / "dev" / "input"
        inp = root / "renamed_input"
        out = root / "out"
        shutil.copytree(src, inp)
        for path in sorted(inp.rglob("*")):
            if not path.is_file():
                continue
            if path.suffix.lower() in {".csv", ".tsv"}:
                transform_csv(path)
            elif path.suffix.lower() == ".json":
                transform_json(path)
            elif path.suffix.lower() == ".txt":
                transform_text(path)
        os.environ.setdefault("RAKSHA_SECRET", "generalization-test")
        sys.path.insert(0, str(ROOT))
        from rakshak.pipeline import run

        run(str(inp), str(out))
        validator = subprocess.run(
            [sys.executable, str(KIT / "validate_output.py"),
             "--input", str(inp), "--output", str(out)],
            capture_output=True, text=True,
        )
        contract_ok = "CONTRACT OK" in validator.stdout

        truth = json.loads((KIT / "dev" / "truth" / "truth.json").read_text(encoding="utf-8"))
        report = json.loads((out / "report.json").read_text(encoding="utf-8"))
        sha_to_output = {entry["input_sha256"]: entry.get("output") for entry in report["files"]}
        leaks = 0
        canaries = 0
        examples = []
        for rel, file_info in truth["files"].items():
            transformed = inp / rel
            if not transformed.is_file():
                continue
            sha = hashlib.sha256(transformed.read_bytes()).hexdigest()
            output_rel = sha_to_output.get(sha)
            if not output_rel:
                continue
            path = out / output_rel
            text = path.read_text(encoding="utf-8", errors="replace").casefold() if path.is_file() else ""
            filename = output_rel.casefold()
            for unit in file_info.get("units", {}).values():
                for entity in unit.get("entities", []):
                    surface = " ".join(entity["surface"].casefold().split())
                    if entity.get("type") == "CANARY":
                        if surface and surface in text + "\n" + filename:
                            canaries += 1
                        continue
                    haystack = filename if entity.get("channel") == "filename" else text
                    if surface and surface in haystack:
                        leaks += 1
                        if len(examples) < 10:
                            examples.append((entity.get("type"), rel))
        summary = {
            "contract_ok": contract_ok,
            "leaks": leaks,
            "canaries": canaries,
            "examples": examples,
            "files_total": report["counts"]["files_total"],
            "files_sanitized": report["counts"]["files_sanitized"],
            "runtime_s": report["timing"]["seconds"],
            "peak_rss_mb": report["resources"]["peak_rss_mb"],
        }
        print(json.dumps(summary, indent=2))
        return 0 if contract_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
