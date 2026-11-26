#!/usr/bin/env python3
"""Practice privacy measurement for RAKSHA.

This is a transparent proxy for the organisers' hidden attacker, not the
official scorer.  It measures:

  A1 direct exposure (truth entity surfaces surviving in the release)
  A3/A4 quasi-identifier uniqueness before/after the policy
  A5 targeted known-fact candidate collapse (practice simulation)
  A6 pseudonym inversion against common transforms
  canary leaks anywhere in the output tree

Usage:
    python3 tools/attack_report.py --output /tmp/raksha-out
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent.parent / "secret-wards-kit"


def norm(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def read_text(path: Path) -> str:
    try:
        raw = path.read_bytes()
    except OSError:
        return ""
    text = raw.decode("utf-8", errors="replace")
    # Decode long base64 runs, mirroring the official leak scan.
    extra = []
    for match in re.finditer(r"[A-Za-z0-9+/]{24,}={0,2}", text):
        try:
            decoded = base64.b64decode(match.group(0) + "=" * (-len(match.group(0)) % 4))
            extra.append(decoded.decode("utf-8", errors="ignore"))
        except Exception:  # noqa: BLE001
            pass
    return text + "\n" + "\n".join(extra)


def walk_text(root: Path) -> str:
    parts = []
    for path in sorted(root.rglob("*")):
        if path.is_file():
            parts.append(path.name)
            parts.append(read_text(path))
    return norm("\n".join(parts))


def age_band(age: int, width: int = 5) -> str:
    if age >= 90:
        return "90+"
    lo = (age // width) * width
    return f"{lo}-{lo + width - 1}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True)
    parser.add_argument("--truth", default=str(KIT / "dev" / "truth" / "truth.json"))
    parser.add_argument("--attacker", default=str(KIT / "dev" / "attacker"))
    parser.add_argument("--json", default=str(HERE.parent / "artifacts" / "attack_report.json"))
    args = parser.parse_args()

    out = Path(args.output)
    truth = json.loads(Path(args.truth).read_text(encoding="utf-8"))
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    renamed = {entry["input_sha256"]: entry.get("output") for entry in report.get("files", [])}

    # ------------------------------------------------------------------
    # A1 direct exposure
    # ------------------------------------------------------------------
    leaks = Counter()
    totals = Counter()
    channel_leaks = Counter()
    channel_totals = Counter()
    for rel, file_info in truth["files"].items():
        output_rel = renamed.get(file_info["sha256"])
        if not output_rel:
            continue
        path = out / output_rel
        text = norm(read_text(path)) if path.is_file() else ""
        filename = norm(output_rel)
        for unit in file_info.get("units", {}).values():
            for entity in unit.get("entities", []):
                if entity.get("type") == "CANARY":
                    continue
                surface = norm(entity["surface"])
                channel = entity.get("channel", "content")
                totals[entity["type"]] += 1
                channel_totals[channel] += 1
                haystack = filename if channel == "filename" else text
                if surface and surface in haystack:
                    leaks[entity["type"]] += 1
                    channel_leaks[channel] += 1

    total_leaks = sum(leaks.values())
    total_pieces = sum(totals.values())

    # ------------------------------------------------------------------
    # Canaries
    # ------------------------------------------------------------------
    everything = walk_text(out)
    canary_surfaces = {
        norm(entity["surface"])
        for file_info in truth["files"].values()
        for unit in file_info.get("units", {}).values()
        for entity in unit.get("entities", [])
        if entity.get("type") == "CANARY"
    }
    canary_hits = sum(1 for surface in canary_surfaces if surface and surface in everything)

    # ------------------------------------------------------------------
    # Patient profiles from truth (practice only)
    # ------------------------------------------------------------------
    profiles: dict[str, dict] = defaultdict(lambda: {
        "ages": set(), "genders": set(), "districts": set(), "villages": set(),
        "pins": set(), "dates": set(), "conditions": set(), "originals": set(),
    })
    for rel, file_info in truth["files"].items():
        for unit in file_info.get("units", {}).values():
            pid = unit.get("patient")
            if not pid:
                continue
            prof = profiles[pid]
            for field in unit.get("fields", []):
                kind, true = field.get("kind"), field.get("true")
                if kind == "age" and true is not None:
                    prof["ages"].add(int(true))
                elif kind == "gender" and true:
                    prof["genders"].add(str(true).upper()[:1])
                elif kind == "district" and true:
                    prof["districts"].add(str(true).casefold())
                elif kind == "village" and true:
                    prof["villages"].add(str(true).casefold())
                elif kind == "pin" and true:
                    prof["pins"].add(str(true))
            for date in unit.get("dates", []):
                if date.get("true"):
                    prof["dates"].add(date["true"])
            for preserve in unit.get("preserve", []):
                if preserve.get("kind") in {"diagnosis", "diagnosis_code", "history"}:
                    prof["conditions"].add(norm(preserve.get("text", "")))
            for entity in unit.get("entities", []):
                if entity.get("role") == "patient" and entity.get("type") in {
                    "PATIENT_NAME", "PHONE", "AADHAAR", "ABHA_NUMBER", "MRN", "PAN"
                }:
                    prof["originals"].add(entity.get("surface", ""))

    condition_counts = Counter()
    for prof in profiles.values():
        for condition in prof["conditions"]:
            condition_counts[condition] += 1

    def rare_condition(prof: dict) -> str:
        for condition in sorted(prof["conditions"]):
            if condition and condition_counts[condition] <= 2:
                return condition
        return ""

    raw_keys = {}
    policy_keys = {}
    cell_counts = Counter()
    for pid, prof in profiles.items():
        age = min(prof["ages"]) if prof["ages"] else -1
        gender = sorted(prof["genders"])[0] if prof["genders"] else ""
        district = sorted(prof["districts"])[0] if prof["districts"] else ""
        cell_counts[(age_band(age, 5) if age >= 0 else "[AGE]", gender, district)] += 1
    for pid, prof in profiles.items():
        age = min(prof["ages"]) if prof["ages"] else -1
        gender = sorted(prof["genders"])[0] if prof["genders"] else ""
        district = sorted(prof["districts"])[0] if prof["districts"] else ""
        village = sorted(prof["villages"])[0] if prof["villages"] else ""
        pin = sorted(prof["pins"])[0] if prof["pins"] else ""
        date = min(prof["dates"]) if prof["dates"] else ""
        rare = rare_condition(prof)
        cell = (age_band(age, 5) if age >= 0 else "[AGE]", gender, district)
        high_risk = bool(rare) or cell_counts[cell] < 5
        raw_keys[pid] = (age, gender, district, village, pin, date, rare)
        width = 10 if high_risk else 5
        policy_keys[pid] = (
            age_band(age, width) if age >= 0 else "[AGE]",
            gender,
            "[DISTRICT]" if high_risk else district,
            bool(rare),
        )

    raw_cells = Counter(raw_keys.values())
    policy_cells = Counter(policy_keys.values())
    raw_unique = sum(1 for pid in profiles if raw_cells[raw_keys[pid]] == 1)
    policy_unique = sum(1 for pid in profiles if policy_cells[policy_keys[pid]] == 1)

    # ------------------------------------------------------------------
    # A5 targeted known-facts proxy
    # ------------------------------------------------------------------
    known_facts = []
    facts_path = Path(args.attacker) / "known_facts.jsonl"
    if facts_path.is_file():
        for line in facts_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                known_facts.append(json.loads(line))
    rid_to_patient = {}
    for pid, patient in truth.get("patients", {}).items():
        if patient.get("rid"):
            rid_to_patient[str(patient["rid"])] = pid

    targeted_total = 0
    targeted_raw = 0
    targeted_policy = 0
    for fact in known_facts:
        pid = rid_to_patient.get(str(fact.get("rid")))
        if not pid or pid not in profiles:
            continue
        hint = norm(fact.get("condition_hint", ""))
        if not hint:
            continue
        hint_tokens = {t for t in re.findall(r"[a-z]{4,}", hint)}
        candidates = []
        for other, prof in profiles.items():
            if not prof["conditions"]:
                continue
            joined = " ".join(prof["conditions"])
            if not hint_tokens or any(token in joined for token in hint_tokens):
                candidates.append(other)
        if not candidates:
            continue
        targeted_total += 1

        def unique_under(key_fn):
            target = key_fn(pid)
            matches = [other for other in candidates if key_fn(other) == target]
            return len(matches) == 1

        raw_fn = lambda p: (
            min(profiles[p]["ages"]) if profiles[p]["ages"] else -1,
            sorted(profiles[p]["genders"])[0] if profiles[p]["genders"] else "",
            sorted(profiles[p]["districts"])[0] if profiles[p]["districts"] else "",
            rare_condition(profiles[p]),
        )
        def policy_fn(p):
            prof = profiles[p]
            age = min(prof["ages"]) if prof["ages"] else -1
            gender = sorted(prof["genders"])[0] if prof["genders"] else ""
            district = sorted(prof["districts"])[0] if prof["districts"] else ""
            rare = rare_condition(prof)
            cell = (age_band(age, 5) if age >= 0 else "[AGE]", gender, district)
            high_risk = bool(rare) or cell_counts[cell] < 5
            return (
                age_band(age, 10 if high_risk else 5) if age >= 0 else "[AGE]",
                gender,
                "[DISTRICT]" if high_risk else district,
                bool(rare),
            )
        if unique_under(raw_fn):
            targeted_raw += 1
        if unique_under(policy_fn):
            targeted_policy += 1

    # ------------------------------------------------------------------
    # A6 pseudonym inversion
    # ------------------------------------------------------------------
    pid_originals = {pid: prof["originals"] for pid, prof in profiles.items()}
    inversions = 0
    pseudonyms = 0
    records_path = out / "records.jsonl"
    if records_path.is_file():
        for line in records_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            pseudonym = row.get("patient")
            if not pseudonym:
                continue
            pseudonyms += 1
            # We cannot map output rows to truth patients without the file/loc
            # truth map here; instead check the global transform dictionary.
            for pid, originals in pid_originals.items():
                for original in originals:
                    variants = {
                        original,
                        original[::-1],
                        hashlib.md5(original.encode()).hexdigest(),
                        hashlib.sha1(original.encode()).hexdigest(),
                        hashlib.sha256(original.encode()).hexdigest(),
                        base64.b64encode(original.encode()).decode(),
                    }
                    if any(pseudonym.startswith(v[:8]) or v.startswith(pseudonym[4:]) for v in variants if v):
                        inversions += 1
                        break
                else:
                    continue
                break

    summary = {
        "direct_exposure": {
            "pieces_total": total_pieces,
            "pieces_leaked": total_leaks,
            "leak_rate": round(total_leaks / total_pieces, 4) if total_pieces else 0.0,
            "by_type": dict(leaks),
            "by_channel": {
                channel: {"leaked": channel_leaks[channel], "total": channel_totals[channel]}
                for channel in sorted(channel_totals)
            },
        },
        "canaries": {"found": canary_hits, "total": len(canary_surfaces)},
        "quasi_identifier_uniqueness": {
            "patients": len(profiles),
            "raw_unique": raw_unique,
            "raw_unique_share": round(raw_unique / len(profiles), 4) if profiles else 0.0,
            "policy_unique": policy_unique,
            "policy_unique_share": round(policy_unique / len(profiles), 4) if profiles else 0.0,
        },
        "targeted_known_facts": {
            "facts_considered": targeted_total,
            "raw_unique": targeted_raw,
            "policy_unique": targeted_policy,
        },
        "pseudonym_inversion": {
            "pseudonyms_seen": pseudonyms,
            "suspected_inversions": inversions,
        },
    }
    print(json.dumps(summary, indent=2))
    target = Path(args.json)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
