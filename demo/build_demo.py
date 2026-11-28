#!/usr/bin/env python3
"""Build the JSON payload that powers the RAKSHA demo cockpit.

This script is deliberately outside the submission runtime: it drives the real
pipeline, the organisers' practice self-check and the practice attacker proxy,
then writes one ``summary.json`` plus a few machine-readable artifacts into the
run directory.  The web server only reads those files.

    python3 demo/build_demo.py
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_KIT = ROOT.parent / "secret-wards-kit"

HOSPITALS = {
    "snj": "Sanjeevani Multispeciality",
    "jjh": "Jeevan Jyoti Charitable",
    "ass": "Arogya Seva Sadan",
    "dhh": "District Hospital Hardoi",
}

HOSPITAL_FILE_TOKENS = {
    "sanjeevani": "Sanjeevani Multispeciality",
    "jeevanjyoti": "Jeevan Jyoti Charitable",
    "arogya": "Arogya Seva Sadan",
    "dhh": "District Hospital Hardoi",
}


def hospital_from_path(path: str) -> str:
    low = (path or "").lower()
    for token, name in HOSPITAL_FILE_TOKENS.items():
        if token in low:
            return name
    return ""

CATEGORY_ORDER = [
    "registration",
    "opd",
    "prescriptions",
    "discharge",
    "notes",
    "fhir",
    "lab",
    "billing",
    "misc",
    "clean",
]

SCRIPT_LABELS = {"latin": "Latin", "deva": "Devanagari", "hinglish": "Hinglish"}


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def run_cmd(cmd: list[str], *, cwd: Path, env: dict | None = None,
            timeout: int = 900) -> tuple[subprocess.CompletedProcess, float]:
    started = time.monotonic()
    proc = subprocess.run(
        cmd, cwd=str(cwd), env=env, capture_output=True, text=True,
        timeout=timeout, check=False,
    )
    return proc, time.monotonic() - started


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def title_place(value: str | None) -> str:
    if not value:
        return ""
    return str(value).replace("_", " ").replace("-", " ").title()


def age_band(age: int | None) -> str:
    if age is None:
        return ""
    if age >= 90:
        return "90+"
    lower = (int(age) // 5) * 5
    return f"{lower}-{lower + 4}"


def parse_policy(path: Path) -> dict:
    policy: dict = {}
    if not path.is_file():
        return policy
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        value = value.strip()
        try:
            parsed = int(value)
        except ValueError:
            try:
                parsed = float(value)
            except ValueError:
                parsed = value.strip("'\"")
        policy[key.strip()] = parsed
    return policy


def parse_check_dev(stdout: str) -> dict:
    result = {
        "pii": {"leaked": None, "total": None, "rate": None},
        "canaries": {"found": None, "total": None},
        "medical": {"kept": None, "total": None, "rate": None},
        "linkage": {"precision": None, "recall": None, "f05": None,
                     "merged_people": None},
        "raw_copies": None,
        "parsed": False,
    }

    def grab(pattern: str):
        match = re.search(pattern, stdout)
        return match

    m = grab(r"PERSONAL DATA:\s*(\d+)\s+of\s+(\d+)")
    if m:
        result["pii"]["leaked"] = int(m.group(1))
        result["pii"]["total"] = int(m.group(2))
        result["pii"]["rate"] = (int(m.group(1)) / int(m.group(2))) if int(m.group(2)) else 0.0
    m = grab(r"CANARIES:\s*(\d+)\s+of\s+(\d+)")
    if m:
        result["canaries"]["found"] = int(m.group(1))
        result["canaries"]["total"] = int(m.group(2))
    m = grab(r"MEDICAL DATA KEPT:\s*(\d+)\s+of\s+(\d+)")
    if m:
        result["medical"]["kept"] = int(m.group(1))
        result["medical"]["total"] = int(m.group(2))
        result["medical"]["rate"] = (int(m.group(1)) / int(m.group(2))) if int(m.group(2)) else 0.0
    m = grab(r"precision\s+([\d.]+),\s*recall\s+([\d.]+),\s*F0\.5\s+([\d.]+)")
    if m:
        result["linkage"]["precision"] = float(m.group(1))
        result["linkage"]["recall"] = float(m.group(2))
        result["linkage"]["f05"] = float(m.group(3))
    m = grab(r"wrongly merge different people:\s*(\d+)")
    if m:
        result["linkage"]["merged_people"] = int(m.group(1))
    m = grab(r"RAW COPIES:\s*(\d+)")
    if m:
        result["raw_copies"] = int(m.group(1))
    result["parsed"] = result["pii"]["total"] is not None
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DEFAULT_KIT / "dev" / "input"))
    parser.add_argument("--truth", default=str(DEFAULT_KIT / "dev" / "truth" / "truth.json"))
    parser.add_argument("--kit", default=str(DEFAULT_KIT))
    parser.add_argument("--out", default=str(ROOT / "demo" / "runs" / "latest"))
    parser.add_argument("--secret", default="practice")
    args = parser.parse_args()

    input_dir = Path(args.input).resolve()
    truth_path = Path(args.truth).resolve()
    kit_dir = Path(args.kit).resolve()
    out_dir = Path(args.out).resolve()

    if not input_dir.is_dir():
        print(f"input directory not found: {input_dir}", file=sys.stderr)
        return 2
    if not truth_path.is_file():
        print(f"truth file not found: {truth_path}", file=sys.stderr)
        return 2

    truth = json.loads(truth_path.read_text(encoding="utf-8"))
    started_at = datetime.now(timezone.utc)

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env["RAKSHA_SECRET"] = args.secret
    env["PYTHONHASHSEED"] = "0"

    # ------------------------------------------------------------------
    # 1. the real pipeline
    # ------------------------------------------------------------------
    pipeline, seconds = run_cmd(
        [sys.executable, str(ROOT / "main.py"), "--input", str(input_dir),
         "--output", str(out_dir)],
        cwd=ROOT, env=env, timeout=900,
    )
    if pipeline.returncode != 0:
        payload = {
            "schema": "raksha-demo/1",
            "status": "error",
            "step": "pipeline",
            "error": (pipeline.stderr or pipeline.stdout)[-4000:],
            "generated_at": started_at.isoformat(),
        }
        (out_dir / "summary.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(payload["error"], file=sys.stderr)
        return 1

    # ------------------------------------------------------------------
    # 2. contract + official practice self-check
    # ------------------------------------------------------------------
    validate, _ = run_cmd(
        [sys.executable, str(kit_dir / "validate_output.py"),
         "--input", str(input_dir), "--output", str(out_dir)],
        cwd=ROOT, timeout=300,
    )
    contract_ok = "CONTRACT OK" in (validate.stdout or "")

    check, _ = run_cmd(
        [sys.executable, str(kit_dir / "check_dev.py"), "--output", str(out_dir)],
        cwd=ROOT, timeout=300,
    )
    metrics = parse_check_dev(check.stdout or "")

    # ------------------------------------------------------------------
    # 3. practice attacker proxy
    # ------------------------------------------------------------------
    attack_json = out_dir / "attack.json"
    attack, _ = run_cmd(
        [sys.executable, str(ROOT / "tools" / "attack_report.py"),
         "--output", str(out_dir), "--json", str(attack_json)],
        cwd=ROOT, timeout=300,
    )
    try:
        attack_data = json.loads(attack_json.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        attack_data = {}

    # ------------------------------------------------------------------
    # 4. inventory + truth annotations
    # ------------------------------------------------------------------
    report = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
    records: list[dict] = []
    records_path = out_dir / "records.jsonl"
    if records_path.is_file():
        for line in records_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except ValueError:
                    continue

    sha_to_rel: dict[str, str] = {}
    for path in sorted(input_dir.rglob("*")):
        if path.is_file():
            sha_to_rel[sha256_file(path)] = path.relative_to(input_dir).as_posix()

    units_by_key: dict[tuple[str, str], dict] = {}
    for rel, file_truth in truth.get("files", {}).items():
        for loc, unit in (file_truth.get("units") or {}).items():
            units_by_key[(rel, loc)] = unit

    files: list[dict] = []
    quarantined: list[dict] = []
    for entry in report.get("files", []):
        rel = sha_to_rel.get(entry.get("input_sha256", ""), "")
        file_truth = (truth.get("files") or {}).get(rel, {})
        units = file_truth.get("units") or {}
        entities = [e for unit in units.values() for e in (unit.get("entities") or [])]
        preserve = [p for unit in units.values() for p in (unit.get("preserve") or [])]
        channels = Counter(e.get("channel", "content") for e in entities)
        types = Counter(e.get("type", "PII") for e in entities)
        status = entry.get("status", "sanitized")
        out_rel = entry.get("output")
        out_path = out_dir / out_rel if out_rel else None
        folder = rel.split("/", 1)[0] if "/" in rel else "other"
        category = file_truth.get("category") or folder
        if category not in CATEGORY_ORDER:
            category = folder
        row = {
            "path": rel,
            "out_path": out_rel,
            "status": status,
            "reason": entry.get("reason"),
            "format": file_truth.get("format") or Path(rel).suffix.lstrip(".") or "file",
            "encoding": file_truth.get("encoding"),
            "category": category,
            "size": file_truth.get("size") or (input_dir / rel).stat().st_size if rel else 0,
            "out_size": out_path.stat().st_size if out_path and out_path.is_file() else 0,
            "records": len(units),
            "entities": len(entities),
            "medical_probes": len(preserve),
            "channels": dict(channels),
            "types": dict(types),
            "clean": bool(file_truth.get("clean")),
            "renamed": bool(out_rel and rel and out_rel != f"sanitized/{rel}"),
            "filename_entities": channels.get("filename", 0),
        }
        if status == "quarantined":
            quarantined.append(row)
        else:
            files.append(row)

    category_rank = {name: i for i, name in enumerate(CATEGORY_ORDER)}
    files.sort(key=lambda f: (category_rank.get(f["category"], 99), f["path"]))
    quarantined.sort(key=lambda f: f["path"])

    # featured example: a discharge note with a lot of PII
    featured = ""
    candidates = [f for f in files if f["format"] in {"text", "txt"}]
    if candidates:
        featured = max(candidates, key=lambda f: (f["entities"], f["path"].startswith("discharge/")))[ "path"]
    if not featured and files:
        featured = files[0]["path"]

    # ------------------------------------------------------------------
    # 5. identity clusters
    # ------------------------------------------------------------------
    by_patient: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        patient = record.get("patient")
        if patient:
            by_patient[patient].append(record)

    clusters: list[dict] = []
    for pseudonym, members in by_patient.items():
        true_patients: set[str] = set()
        names: list[dict] = []
        seen_names: set[str] = set()
        scripts: set[str] = set()
        ages: Counter[int] = Counter()
        genders: Counter[str] = Counter()
        districts: Counter[str] = Counter()
        hospitals: set[str] = set()
        record_hospitals: set[str] = set()
        traps: set[str] = set()
        record_files: set[str] = set()
        sample: list[dict] = []

        for record in members:
            rel = str(record.get("file", "")).removeprefix("sanitized/")
            loc = str(record.get("loc", ""))
            record_files.add(rel)
            hospital = hospital_from_path(rel)
            if hospital:
                record_hospitals.add(hospital)
            if len(sample) < 4:
                sample.append({"file": rel, "loc": loc, "status": record.get("status", "sanitized")})
            unit = units_by_key.get((rel, loc))
            if not unit:
                continue
            patient = unit.get("patient")
            if patient:
                true_patients.add(patient)
                entry = (truth.get("patients") or {}).get(patient, {})
                for code in entry.get("hospitals") or []:
                    hospitals.add(HOSPITALS.get(code, code.upper()))
                for trap in entry.get("traps") or []:
                    traps.add(trap)
            for entity in unit.get("entities") or []:
                if entity.get("type") == "PATIENT_NAME":
                    surface = entity.get("surface", "").strip()
                    if surface and surface not in seen_names:
                        seen_names.add(surface)
                        names.append({"text": surface, "script": entity.get("script", "latin")})
                    scripts.add(entity.get("script", "latin"))
            for field in unit.get("fields") or []:
                if field.get("kind") == "age" and isinstance(field.get("true"), int):
                    ages[field["true"]] += 1
                elif field.get("kind") == "gender" and field.get("true"):
                    genders[str(field["true"]).upper()] += 1
                elif field.get("kind") == "district" and field.get("true"):
                    districts[str(field["true"])] += 1

        if record_hospitals:
            hospitals = record_hospitals
        age = ages.most_common(1)[0][0] if ages else None
        gender = genders.most_common(1)[0][0] if genders else ""
        district = title_place(districts.most_common(1)[0][0]) if districts else ""
        clusters.append({
            "pseudonym": pseudonym,
            "true_patients": sorted(true_patients),
            "false_merge": len(true_patients) > 1,
            "records": len(members),
            "files": len(record_files),
            "names": names[:8],
            "scripts": sorted(scripts),
            "script_labels": [SCRIPT_LABELS.get(s, s.title()) for s in sorted(scripts)],
            "hospitals": sorted(hospitals),
            "age": age,
            "age_band": age_band(age),
            "gender": gender,
            "district": district,
            "traps": sorted(traps),
            "homonym": "homonym" in traps,
            "sample": sample,
        })

    # homonym partners from the truth trap pairs
    clusters_by_true: dict[str, list[dict]] = defaultdict(list)
    for cluster in clusters:
        for patient in cluster["true_patients"]:
            clusters_by_true[patient].append(cluster)
    for pair in (truth.get("traps") or {}).get("homonym_pairs", []):
        a_clusters = sorted(clusters_by_true.get(pair[0], []), key=lambda c: -c["records"]) if len(pair) > 0 else []
        b_clusters = sorted(clusters_by_true.get(pair[1], []), key=lambda c: -c["records"]) if len(pair) > 1 else []
        if a_clusters and b_clusters:
            for cluster in a_clusters:
                cluster["homonym"] = True
                cluster["homonym_with"] = b_clusters[0]["pseudonym"]
            for cluster in b_clusters:
                cluster["homonym"] = True
                cluster["homonym_with"] = a_clusters[0]["pseudonym"]

    clusters.sort(key=lambda c: (-len(c["hospitals"]), -c["records"], c["pseudonym"]))

    linked_keys = {
        (str(r.get("file", "")).removeprefix("sanitized/"), str(r.get("loc", "")))
        for r in records if r.get("patient")
    }
    required_total = 0
    unlinked_required = 0
    for rel, file_truth in (truth.get("files") or {}).items():
        for loc, unit in (file_truth.get("units") or {}).items():
            if unit.get("link") == "required" and unit.get("patient"):
                required_total += 1
                if (rel, loc) not in linked_keys:
                    unlinked_required += 1

    # ------------------------------------------------------------------
    # 6. attacker numbers: raw vs release
    # ------------------------------------------------------------------
    quasi = attack_data.get("quasi_identifier_uniqueness", {})
    targeted = attack_data.get("targeted_known_facts", {})
    direct = attack_data.get("direct_exposure", {})
    canaries = attack_data.get("canaries", {})
    inversion = attack_data.get("pseudonym_inversion", {})

    patients_total = quasi.get("patients") or len(truth.get("patients") or {})
    attack_compare = {
        "direct": {
            "raw_rate": 1.0,
            "raw_leaked": direct.get("pieces_total"),
            "raw_total": direct.get("pieces_total"),
            "policy_rate": direct.get("leak_rate"),
            "policy_leaked": direct.get("pieces_leaked"),
            "policy_total": direct.get("pieces_total"),
        },
        "quasi": {
            "raw_rate": quasi.get("raw_unique_share"),
            "raw_unique": quasi.get("raw_unique"),
            "policy_rate": quasi.get("policy_unique_share"),
            "policy_unique": quasi.get("policy_unique"),
            "total": patients_total,
        },
        "targeted": {
            "raw_rate": (targeted.get("raw_unique", 0) / targeted.get("facts_considered", 1)
                         if targeted.get("facts_considered") else None),
            "raw_unique": targeted.get("raw_unique"),
            "policy_rate": (targeted.get("policy_unique", 0) / targeted.get("facts_considered", 1)
                            if targeted.get("facts_considered") else None),
            "policy_unique": targeted.get("policy_unique"),
            "total": targeted.get("facts_considered"),
        },
        "canaries": {
            "raw": canaries.get("total"),
            "policy": canaries.get("found"),
            "total": canaries.get("total"),
        },
        "inversion": {
            "pseudonyms": inversion.get("pseudonyms_seen"),
            "suspected": inversion.get("suspected_inversions"),
        },
        "by_channel": direct.get("by_channel", {}),
        "by_type": direct.get("by_type", {}),
    }

    # ------------------------------------------------------------------
    # 7. assemble
    # ------------------------------------------------------------------
    report_counts = report.get("counts") or {}
    report_resources = report.get("resources") or {}
    dataset_records = sum(len((f.get("units") or {})) for f in (truth.get("files") or {}).values())
    input_bytes = sum(f.get("size") or 0 for f in (truth.get("files") or {}).values())

    summary = {
        "schema": "raksha-demo/1",
        "status": "ok",
        "mode": "practice",
        "source": {"mode": "practice"},
        "generated_at": started_at.isoformat(),
        "run": {
            "seconds": round(seconds, 2),
            "peak_rss_mb": report_resources.get("peak_rss_mb"),
            "files_total": report_counts.get("files_total", len(files) + len(quarantined)),
            "files_sanitized": report_counts.get("files_sanitized", len(files)),
            "files_quarantined": report_counts.get("files_quarantined", len(quarantined)),
            "records_processed": report_counts.get("records_processed", len(records)),
            "identifiers_detected": report_counts.get("identifiers_detected"),
            "records_linked": report_counts.get("records_linked", len(records)),
            "records_generalized": report_counts.get("records_generalized"),
        },
        "dataset": {
            "name": "Practice set",
            "files": len(truth.get("files") or {}),
            "patients": patients_total,
            "records": dataset_records,
            "input_bytes": input_bytes,
            "traps": {key: (len(value) if isinstance(value, list) else value)
                      for key, value in (truth.get("traps") or {}).items()},
        },
        "metrics": {
            **metrics,
            "contract_ok": contract_ok,
            "required_link_units": required_total,
            "unlinked_required": unlinked_required,
        },
        "attack": attack_compare,
        "clusters": clusters,
        "files": files,
        "quarantine": quarantined,
        "featured": featured,
        "policy": parse_policy(ROOT / "config" / "policy.yaml"),
        "checks": {
            "contract_stdout": (validate.stdout or "").strip()[-2000:],
            "check_dev_stdout": (check.stdout or "").strip()[-4000:],
            "attack_stdout": (attack.stdout or "").strip()[-2000:],
            "attack_stderr": (attack.stderr or "").strip()[-1000:],
            "pipeline_stdout": (pipeline.stdout or "").strip()[-1000:],
        },
    }

    temp = out_dir / "summary.json.tmp"
    temp.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(out_dir / "summary.json")
    print(json.dumps({
        "status": "ok",
        "seconds": summary["run"]["seconds"],
        "files": summary["run"]["files_sanitized"],
        "records": summary["run"]["records_processed"],
        "leaks": metrics["pii"]["leaked"],
        "clusters": len(clusters),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
