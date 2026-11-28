#!/usr/bin/env python3
"""Build the demo payload for a user-uploaded set of files.

The real pipeline is unchanged.  The organisers' truth file and voter registry
only exist for the practice set, so a custom run reports contract validity and
pipeline counts, not truth-based detection/linkage/privacy scores.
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

CATEGORY_ORDER = [
    "registration", "opd", "prescriptions", "discharge", "notes",
    "fhir", "lab", "billing", "misc", "clean",
]

HOSPITAL_FILE_TOKENS = {
    "sanjeevani": "Sanjeevani Multispeciality",
    "jeevanjyoti": "Jeevan Jyoti Charitable",
    "arogya": "Arogya Seva Sadan",
    "dhh": "District Hospital Hardoi",
}

PLACEHOLDER_RE = re.compile(
    r"\[(?:NAME|RELATIVE|PHONE|AADHAAR|ABHA|PAN|MRN|INSURANCE|EMAIL|"
    r"ADDRESS|VILLAGE|TEHSIL|DISTRICT|PIN|AGE|DATE|ID|PII)\]"
)
PSEUDONYM_RE = re.compile(r"\bPSN-[A-Z0-9]{5,8}\b")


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


def format_for(path: str) -> str:
    suffix = Path(path).suffix.lower().lstrip(".")
    return {"txt": "text", "htm": "html"}.get(suffix, suffix or "file")


def hospital_from_path(path: str) -> str:
    low = (path or "").lower()
    for token, name in HOSPITAL_FILE_TOKENS.items():
        if token in low:
            return name
    return ""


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
            parsed: object = int(value)
        except ValueError:
            try:
                parsed = float(value)
            except ValueError:
                parsed = value.strip("'\"")
        policy[key.strip()] = parsed
    return policy


def text_output(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True)
    parser.add_argument("--kit", default=str(DEFAULT_KIT))
    parser.add_argument("--out", default=str(ROOT / "demo" / "runs" / "latest"))
    parser.add_argument("--secret", default="custom-demo")
    parser.add_argument("--upload-id", default="")
    args = parser.parse_args()

    input_dir = Path(args.input).resolve()
    kit_dir = Path(args.kit).resolve()
    out_dir = Path(args.out).resolve()
    if not input_dir.is_dir():
        print(f"input directory not found: {input_dir}", file=sys.stderr)
        return 2

    started_at = datetime.now(timezone.utc)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env["RAKSHA_SECRET"] = args.secret
    env["PYTHONHASHSEED"] = "0"

    pipeline, seconds = run_cmd(
        [sys.executable, str(ROOT / "main.py"), "--input", str(input_dir),
         "--output", str(out_dir)],
        cwd=ROOT, env=env, timeout=900,
    )
    if pipeline.returncode != 0:
        payload = {
            "schema": "raksha-demo/1",
            "status": "error",
            "mode": "custom",
            "step": "pipeline",
            "error": (pipeline.stderr or pipeline.stdout)[-4000:],
            "generated_at": started_at.isoformat(),
        }
        (out_dir / "summary.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(payload["error"], file=sys.stderr)
        return 1

    validate, _ = run_cmd(
        [sys.executable, str(kit_dir / "validate_output.py"),
         "--input", str(input_dir), "--output", str(out_dir)],
        cwd=ROOT, timeout=300,
    )
    contract_ok = "CONTRACT OK" in (validate.stdout or "")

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
    input_bytes = 0
    for path in sorted(input_dir.rglob("*")):
        if path.is_file():
            rel = path.relative_to(input_dir).as_posix()
            sha_to_rel[sha256_file(path)] = rel
            input_bytes += path.stat().st_size

    record_counts: Counter[str] = Counter()
    for record in records:
        rel = str(record.get("file", "")).removeprefix("sanitized/")
        record_counts[rel] += 1

    files: list[dict] = []
    quarantined: list[dict] = []
    total_redactions = 0
    for entry in report.get("files", []):
        rel = sha_to_rel.get(entry.get("input_sha256", ""), "")
        status = entry.get("status", "sanitized")
        out_rel = entry.get("output")
        out_path = out_dir / out_rel if out_rel else None
        raw_path = input_dir / rel if rel else None
        folder = rel.split("/", 1)[0] if "/" in rel else "other"
        if out_path:
            output_text = text_output(out_path)
            redactions = (len(PLACEHOLDER_RE.findall(output_text))
                          + len(PSEUDONYM_RE.findall(output_text)))
        else:
            redactions = 0
        total_redactions += redactions
        clean = False
        if raw_path and raw_path.is_file() and out_path and out_path.is_file():
            try:
                clean = raw_path.read_bytes() == out_path.read_bytes()
            except OSError:
                clean = False
        row = {
            "path": rel,
            "out_path": out_rel,
            "status": status,
            "reason": entry.get("reason"),
            "format": format_for(rel),
            "encoding": None,
            "category": folder,
            "size": raw_path.stat().st_size if raw_path and raw_path.is_file() else 0,
            "out_size": out_path.stat().st_size if out_path and out_path.is_file() else 0,
            "records": record_counts.get((out_rel or "").removeprefix("sanitized/"), 0),
            "entities": 0,
            "redactions": redactions,
            "medical_probes": 0,
            "channels": {},
            "types": {},
            "clean": clean,
            "renamed": bool(out_rel and rel and out_rel != f"sanitized/{rel}"),
            "filename_entities": 0,
        }
        if status == "quarantined":
            quarantined.append(row)
        else:
            files.append(row)

    category_rank = {name: i for i, name in enumerate(CATEGORY_ORDER)}
    files.sort(key=lambda f: (category_rank.get(f["category"], 99), f["path"]))
    quarantined.sort(key=lambda f: f["path"])

    featured = ""
    candidates = [f for f in files if f["format"] in {"text", "txt", "json", "csv", "tsv"}]
    if candidates:
        featured = max(candidates, key=lambda f: (f["redactions"], f["records"], f["path"]))["path"]
    if not featured and files:
        featured = files[0]["path"]

    by_patient: dict[str, list[dict]] = defaultdict(list)
    for record in records:
        patient = record.get("patient")
        if patient:
            by_patient[patient].append(record)

    clusters: list[dict] = []
    for pseudonym, members in by_patient.items():
        record_files: set[str] = set()
        hospitals: set[str] = set()
        sample: list[dict] = []
        for record in members:
            rel = str(record.get("file", "")).removeprefix("sanitized/")
            record_files.add(rel)
            hospital = hospital_from_path(rel)
            if hospital:
                hospitals.add(hospital)
            if len(sample) < 4:
                sample.append({"file": rel, "loc": str(record.get("loc", "")),
                               "status": record.get("status", "sanitized")})
        clusters.append({
            "pseudonym": pseudonym,
            "true_patients": [],
            "false_merge": False,
            "records": len(members),
            "files": len(record_files),
            "names": [],
            "scripts": [],
            "script_labels": [],
            "hospitals": sorted(hospitals),
            "age": None,
            "age_band": "",
            "gender": "",
            "district": "",
            "traps": [],
            "homonym": False,
            "sample": sample,
        })
    clusters.sort(key=lambda c: (-len(c["hospitals"]), -c["records"], c["pseudonym"]))

    report_counts = report.get("counts") or {}
    report_resources = report.get("resources") or {}
    try:
        input_rel = input_dir.relative_to(ROOT).as_posix()
    except ValueError:
        input_rel = str(input_dir)

    summary = {
        "schema": "raksha-demo/1",
        "status": "ok",
        "mode": "custom",
        "generated_at": started_at.isoformat(),
        "source": {
            "mode": "custom",
            "input": input_rel,
            "upload_id": args.upload_id,
        },
        "run": {
            "seconds": round(seconds, 2),
            "peak_rss_mb": report_resources.get("peak_rss_mb"),
            "files_total": report_counts.get("files_total", len(files) + len(quarantined)),
            "files_sanitized": report_counts.get("files_sanitized", len(files)),
            "files_quarantined": report_counts.get("files_quarantined", len(quarantined)),
            "records_processed": report_counts.get("records_processed", len(records)),
            "identifiers_detected": report_counts.get("identifiers_detected", 0),
            "records_linked": report_counts.get("records_linked", len(records)),
            "records_generalized": report_counts.get("records_generalized", 0),
        },
        "dataset": {
            "name": "Your upload",
            "files": len(files) + len(quarantined),
            "patients": None,
            "records": len(records),
            "input_bytes": input_bytes,
            "traps": {},
        },
        "metrics": {
            "pii": {
                "leaked": None,
                "total": report_counts.get("identifiers_detected"),
                "rate": None,
                "detected": report_counts.get("identifiers_detected"),
            },
            "canaries": {"found": None, "total": None},
            "medical": {"kept": None, "total": None, "rate": None},
            "linkage": {"precision": None, "recall": None, "f05": None,
                        "merged_people": None},
            "raw_copies": 0,
            "parsed": False,
            "contract_ok": contract_ok,
            "custom": True,
            "required_link_units": 0,
            "unlinked_required": 0,
        },
        "attack": {
            "available": False,
            "reason": "The attack arena needs the organisers' voter registry, truth "
                      "and known facts. Those exist only for the practice set.",
        },
        "custom": {
            "files": len(files) + len(quarantined),
            "records": len(records),
            "redactions": total_redactions,
            "quarantined": len(quarantined),
            "clusters": len(clusters),
        },
        "clusters": clusters,
        "files": files,
        "quarantine": quarantined,
        "featured": featured,
        "policy": parse_policy(ROOT / "config" / "policy.yaml"),
        "checks": {
            "contract_stdout": (validate.stdout or "").strip()[-2000:],
            "check_dev_stdout": (
                "Custom upload: the organisers' truth file is not available, so this "
                "run reports the contract and pipeline counts only. The release still "
                "went through the same detection, linkage and privacy pipeline.\n\n"
                + (validate.stdout or "").strip()
            )[-4000:],
            "attack_stdout": "",
            "attack_stderr": "",
            "pipeline_stdout": (pipeline.stdout or "").strip()[-1000:],
        },
    }

    temp = out_dir / "summary.json.tmp"
    temp.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(out_dir / "summary.json")
    print(json.dumps({
        "status": "ok",
        "mode": "custom",
        "seconds": summary["run"]["seconds"],
        "files": summary["run"]["files_sanitized"],
        "records": summary["run"]["records_processed"],
        "clusters": len(clusters),
    }))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
