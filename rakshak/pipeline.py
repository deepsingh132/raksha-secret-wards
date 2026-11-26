"""End-to-end orchestration: harvest, augment, link, generalise, export."""
from __future__ import annotations

import datetime as dt
import hashlib
import os
import time
from collections import Counter
from pathlib import Path

from .config import Settings
from .detect import Detector, SanitizeContext
from .extract import augment_file, harvest_file
from .link import link_records, mark_risk
from .model import FileInfo
from .names import NameIndex
from .privacy import age_band  # noqa: F401 - keeps the privacy module on the dependency path
from .sanitize import Sanitiser
from .textio import decode_bytes, dump_json, peak_rss_mb, safe_reason, walk_files


def _sanitize_rel(rel: str, detector: Detector, sha: str, used: set[str]) -> str:
    parts = rel.split("/")
    out: list[str] = []
    for index, part in enumerate(parts):
        stem, ext = os.path.splitext(part)
        ctx = SanitizeContext(ref_date=detector.ref_date)
        cleaned = detector.sanitize_filename(stem, ctx)
        if cleaned != stem:
            cleaned = cleaned.strip(" ._-") or f"file_{sha[:8]}"
        if not cleaned:
            cleaned = f"file_{sha[:8]}"
        out.append(cleaned + ext)
    candidate = "/".join(out)
    if candidate in used:
        last = out[-1]
        stem, ext = os.path.splitext(last)
        n = 2
        while True:
            trial = "/".join(out[:-1] + [f"{stem}__{n}{ext}"])
            if trial not in used:
                candidate = trial
                break
            n += 1
    used.add(candidate)
    return candidate


def _entity_counts(infos: list[FileInfo]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for info in infos:
        if info.status != "sanitized":
            continue
        for record in info.records.values():
            ev = record.evidence
            counts["PATIENT_NAME"] += len(ev.names)
            counts["RELATIVE_NAME"] += len(ev.relatives)
            counts["PHONE"] += len(ev.phones)
            counts["AADHAAR"] += len(ev.aadhaars)
            counts["ABHA_NUMBER"] += len(ev.abhas)
            counts["MRN"] += len(ev.mrns)
            counts["PAN"] += len(ev.pans)
            counts["INSURANCE_ID"] += len(ev.insurance)
            counts["EMAIL"] += len(ev.emails)
            counts["VILLAGE"] += len(ev.villages)
            counts["TEHSIL"] += len(ev.tehsils)
            counts["DISTRICT"] += len(ev.districts)
            counts["PIN"] += len(ev.pins)
            counts["AGE"] += len(ev.ages)
            counts["DOB"] += len(ev.dobs)
            counts["DATE"] += len(ev.dates)
    return dict(sorted(counts.items()))


def run(input_dir: str, output_dir: str) -> int:
    t0 = time.monotonic()
    inp = Path(input_dir)
    out = Path(output_dir)
    sanitized_root = out / "sanitized"
    sanitized_root.mkdir(parents=True, exist_ok=True)

    settings = Settings.from_env()
    names = NameIndex()
    detector = Detector(names, ref_date=dt.date(2026, 11, 20))

    infos: list[FileInfo] = []
    for path in walk_files(inp):
        rel = path.relative_to(inp).as_posix()
        info = harvest_file(path, rel, detector)
        infos.append(info)

    for info in infos:
        if info.status != "quarantined":
            try:
                augment_file(info, Path(info.path), detector)
            except Exception as exc:  # noqa: BLE001
                info.status = "quarantined"
                info.reason = safe_reason(exc)

    records = [
        record
        for info in infos
        if info.status != "quarantined"
        for record in info.records.values()
    ]
    all_dates = [d for record in records for d in (record.evidence.dates + record.evidence.dobs)]
    ref_date = max(all_dates) if all_dates else dt.date(2026, 11, 20)
    detector.ref_date = ref_date

    clusters = link_records(records, settings.secret, settings.date_shift_max_days)
    mark_risk(clusters, records, settings.min_group_size, settings.rare_condition_max)

    sanitiser = Sanitiser(detector, settings, ref_date, clusters)
    used_paths: set[str] = set()
    for info in infos:
        info.output_rel = _sanitize_rel(info.rel, detector, info.sha256, used_paths)

    for info in infos:
        if info.status == "quarantined":
            continue
        raw = Path(info.path).read_bytes()
        text, _ = decode_bytes(raw)
        if text is None:
            info.status = "quarantined"
            info.reason = "undecodable_text"
            continue
        try:
            if info.fmt in {"csv", "tsv"}:
                cleaned = sanitiser.process_csv(info, text)
            elif info.fmt in {"json", "fhir"}:
                cleaned = sanitiser.process_json(info, text)
            elif info.fmt == "xml":
                cleaned, _ = sanitiser.process_xml(info, text)
            else:
                cleaned, _ = sanitiser.process_text(info, text)
            # Consistency: a claimed pseudonym must really appear in the record.
            for record in info.records.values():
                if record.pseudonym and record.pseudonym not in cleaned:
                    record.pseudonym = None
                    record.linked = False
            dest = sanitized_root / info.output_rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(cleaned, encoding="utf-8", newline="")
            info.status = "sanitized"
        except Exception as exc:  # noqa: BLE001
            info.status = "quarantined"
            info.reason = safe_reason(exc)
            info.output_rel = None

    # Records are sorted for byte-identical repeated runs.
    exported = [info for info in infos if info.status == "sanitized"]
    records_out: list[dict] = []
    for info in sorted(exported, key=lambda i: i.rel):
        for record in sorted(info.records.values(), key=lambda r: r.loc):
            # A JSON pointer can itself contain a PII key (a dict keyed by a
            # patient name).  Never leak the locator; fall back to "doc".
            loc = record.loc
            if loc not in {"doc"} and not loc.startswith("row:"):
                probe = detector.sanitize_text(
                    loc, SanitizeContext(ref_date=ref_date, hint=info.extra.get("hint"))
                )
                if probe != loc:
                    loc = "doc"
            records_out.append({
                "file": f"sanitized/{info.output_rel}",
                "loc": loc,
                "patient": record.pseudonym,
                "status": "generalized" if record.risk_high else "sanitized",
            })
    with open(out / "records.jsonl", "w", encoding="utf-8") as handle:
        for row in records_out:
            handle.write(__import__("json").dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

    file_entries = []
    for info in sorted(infos, key=lambda i: i.rel):
        entry = {
            "input_sha256": info.sha256,
            "output": f"sanitized/{info.output_rel}" if info.status == "sanitized" else None,
            "status": info.status,
        }
        if info.status == "quarantined":
            entry["reason"] = info.reason or "unprocessed"
        file_entries.append(entry)

    records_processed = sum(len(info.records) for info in exported)
    records_linked = sum(1 for info in exported for r in info.records.values() if r.pseudonym)
    records_generalized = sum(1 for info in exported for r in info.records.values() if r.risk_high)
    report = {
        "schema": "raksha-report/1",
        "files": file_entries,
        "counts": {
            "files_total": len(infos),
            "files_sanitized": len(exported),
            "files_quarantined": len(infos) - len(exported),
            "records_processed": records_processed,
            "identifiers_detected": sum(_entity_counts(infos).values()),
            "records_linked": records_linked,
            "records_generalized": records_generalized,
            "records_suppressed": 0,
            "records_quarantined": 0,
        },
        "entities": _entity_counts(infos),
        "timing": {"seconds": round(time.monotonic() - t0, 2)},
        "resources": {"peak_rss_mb": peak_rss_mb()},
    }
    (out / "report.json").write_text(dump_json(report), encoding="utf-8")
    print(
        f"files {len(infos)} sanitized {len(exported)} "
        f"quarantined {len(infos) - len(exported)} records {records_processed}"
    )
    return 0
