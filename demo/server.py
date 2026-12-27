#!/usr/bin/env python3
"""Local demo server for the RAKSHA cockpit.

Standard library only.  It serves the static Apple-style front end and a tiny
JSON API that wraps the real pipeline build.  The same server accepts small
local uploads and runs the pipeline on them.

    python3 demo/server.py
    open http://127.0.0.1:8765
"""
from __future__ import annotations

import argparse
import base64
import binascii
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, quote, urlparse

try:
    from xlsx_to_csv import convert_xlsx
except ImportError:  # when imported as demo.server
    from demo.xlsx_to_csv import convert_xlsx

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo"
STATIC = DEMO / "static"
RUN_DIR = DEMO / "runs" / "latest"
BUILD = DEMO / "build_demo.py"
CUSTOM_BUILD = DEMO / "build_custom.py"
UPLOADS = DEMO / "uploads"

KIT = ROOT.parent / "secret-wards-kit"
DEFAULT_INPUT = KIT / "dev" / "input"
DEFAULT_TRUTH = KIT / "dev" / "truth" / "truth.json"

MAX_UPLOAD_FILES = 50
MAX_UPLOAD_BYTES = 20 * 1024 * 1024

PLACEHOLDER_RE = re.compile(
    r"\[(?:NAME|RELATIVE|PHONE|AADHAAR|ABHA|PAN|MRN|INSURANCE|EMAIL|"
    r"ADDRESS|VILLAGE|TEHSIL|DISTRICT|PIN|AGE|DATE|ID|PII)\]"
)
PSEUDONYM_RE = re.compile(r"\bPSN-[A-Z0-9]{5,8}\b")

STATE_LOCK = threading.Lock()
STATE: dict = {
    "state": "idle",
    "message": "",
    "error": None,
    "started": None,
    "finished": None,
    "build_seconds": None,
    "mode": "practice",
    "input_dir": None,
    "upload_id": None,
}


# ---------------------------------------------------------------------------
# data access
# ---------------------------------------------------------------------------
def summary_path() -> Path:
    return RUN_DIR / "summary.json"


def load_summary() -> dict | None:
    try:
        return json.loads(summary_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def load_truth(truth_path: Path) -> dict:
    try:
        return json.loads(truth_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"files": {}}


def upload_meta(upload_id: str) -> dict:
    if not upload_id or "/" in upload_id or "\\" in upload_id or ".." in upload_id:
        return {}
    path = UPLOADS / upload_id / "meta.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def practice_spec(args: argparse.Namespace) -> dict:
    return {
        "mode": "practice",
        "input": str(Path(args.input).resolve()),
        "truth": str(Path(args.truth).resolve()),
        "kit": str(Path(args.kit).resolve()),
        "secret": "practice",
        "upload_id": "",
    }


def current_spec(args: argparse.Namespace) -> dict:
    summary = load_summary()
    if summary and summary.get("mode") == "custom":
        source = summary.get("source") or {}
        upload_id = str(source.get("upload_id") or "")
        input_dir = UPLOADS / upload_id / "input"
        meta = upload_meta(upload_id)
        if upload_id and input_dir.is_dir():
            return {
                "mode": "custom",
                "input": str(input_dir.resolve()),
                "kit": str(Path(args.kit).resolve()),
                "secret": str(meta.get("secret") or "custom-demo"),
                "upload_id": upload_id,
            }
    return practice_spec(args)


def summary_input_dir(summary: dict, fallback: Path) -> Path:
    source = summary.get("source") or {}
    if source.get("mode") == "custom":
        candidate = (ROOT / str(source.get("input", ""))).resolve()
        if ROOT in candidate.parents and candidate.is_dir():
            return candidate
    return fallback


def summary_truth(summary: dict, truth_path: Path) -> dict:
    if summary.get("mode") == "custom":
        return {"files": {}}
    return load_truth(truth_path)


def decode_text(path: Path, preferred: str | None = None) -> str:
    raw = path.read_bytes()
    encodings: list[str] = []
    if preferred:
        encodings.append(preferred)
    encodings.extend(["utf-8-sig", "utf-16", "utf-8", "cp1252", "latin-1"])
    seen: set[str] = set()
    for encoding in encodings:
        if not encoding or encoding in seen:
            continue
        seen.add(encoding)
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def pretty_json(text: str) -> str:
    try:
        value = json.loads(text)
    except ValueError:
        return text
    return json.dumps(value, indent=2, ensure_ascii=False)


def find_spans(text: str, surfaces: list[dict], limit: int = 400) -> list[dict]:
    spans: list[dict] = []
    for item in surfaces:
        surface = (item.get("surface") or "").strip()
        if not surface or len(surface) < 2:
            continue
        start = 0
        while len(spans) < limit:
            index = text.find(surface, start)
            if index < 0:
                break
            spans.append({
                "start": index,
                "end": index + len(surface),
                "type": item.get("type", "PII"),
                "script": item.get("script", "latin"),
                "channel": item.get("channel", "content"),
                "role": item.get("role", ""),
            })
            start = index + len(surface)
        if len(spans) >= limit:
            break

    spans.sort(key=lambda s: (s["start"], -(s["end"] - s["start"])))
    merged: list[dict] = []
    cursor = -1
    for span in spans:
        if span["start"] < cursor:
            continue
        merged.append(span)
        cursor = span["end"]
    return merged


def placeholder_spans(text: str) -> list[dict]:
    spans = []
    for match in PLACEHOLDER_RE.finditer(text):
        spans.append({
            "start": match.start(),
            "end": match.end(),
            "type": "PLACEHOLDER",
            "script": "",
            "channel": "content",
            "role": "",
        })
    for match in PSEUDONYM_RE.finditer(text):
        if any(span["start"] <= match.start() < span["end"] for span in spans):
            continue
        spans.append({
            "start": match.start(),
            "end": match.end(),
            "type": "PSEUDONYM",
            "script": "",
            "channel": "content",
            "role": "",
        })
    spans.sort(key=lambda s: s["start"])
    return spans


def build_file_payload(entry: dict, truth: dict, input_dir: Path) -> dict:
    rel = entry.get("path", "")
    file_truth = (truth.get("files") or {}).get(rel, {})
    payload = {
        "path": rel,
        "out_path": entry.get("out_path"),
        "status": entry.get("status", "sanitized"),
        "reason": entry.get("reason"),
        "format": entry.get("format"),
        "category": entry.get("category"),
        "size": entry.get("size"),
        "records": entry.get("records"),
        "entities": entry.get("entities"),
        "redactions": entry.get("redactions", 0),
        "medical_probes": entry.get("medical_probes"),
        "channels": entry.get("channels") or {},
        "types": entry.get("types") or {},
        "clean": entry.get("clean"),
        "renamed": entry.get("renamed"),
        "raw": None,
        "sanitized": None,
        "raw_spans": [],
        "sanitized_spans": [],
        "truncated": False,
    }
    if entry.get("status") == "quarantined":
        return payload

    truncate_at = 180_000
    encoding = file_truth.get("encoding")
    raw_path = input_dir / rel
    if raw_path.is_file():
        raw_text = decode_text(raw_path, encoding)
        if entry.get("format") in {"json", "fhir"}:
            raw_text = pretty_json(raw_text)
        if len(raw_text) > truncate_at:
            raw_text = raw_text[:truncate_at]
            payload["truncated"] = True
        payload["raw"] = raw_text

        surfaces = [
            entity
            for unit in (file_truth.get("units") or {}).values()
            for entity in (unit.get("entities") or [])
            if entity.get("channel") in {"content", "header", "key", "metadata"}
        ]
        payload["raw_spans"] = find_spans(raw_text, surfaces)

    out_path = entry.get("out_path")
    if out_path:
        sanitized_path = RUN_DIR / out_path
        if sanitized_path.is_file():
            clean_text = sanitized_path.read_text(encoding="utf-8", errors="replace")
            if entry.get("format") in {"json", "fhir"}:
                clean_text = pretty_json(clean_text)
            if len(clean_text) > truncate_at:
                clean_text = clean_text[:truncate_at]
                payload["truncated"] = True
            payload["sanitized"] = clean_text
            payload["sanitized_spans"] = placeholder_spans(clean_text)
    return payload


# ---------------------------------------------------------------------------
# pipeline build
# ---------------------------------------------------------------------------
def run_build(args: argparse.Namespace, spec: dict | None = None) -> None:
    spec = spec or practice_spec(args)
    mode = spec.get("mode", "practice")
    with STATE_LOCK:
        if STATE["state"] == "running":
            return
        STATE.update({
            "state": "running",
            "message": ("Running the firewall on your upload"
                        if mode == "custom" else
                        "Running the firewall on the practice set"),
            "error": None,
            "started": time.time(),
            "finished": None,
            "build_seconds": None,
            "mode": mode,
            "input_dir": spec.get("input"),
            "upload_id": spec.get("upload_id") or None,
        })

    if mode == "custom":
        cmd = [
            sys.executable, str(CUSTOM_BUILD),
            "--out", str(RUN_DIR),
            "--input", str(spec["input"]),
            "--kit", str(spec["kit"]),
            "--secret", str(spec.get("secret") or "custom-demo"),
            "--upload-id", str(spec.get("upload_id") or ""),
        ]
    else:
        cmd = [
            sys.executable, str(BUILD),
            "--out", str(RUN_DIR),
            "--input", str(spec["input"]),
            "--truth", str(spec["truth"]),
            "--kit", str(spec["kit"]),
            "--secret", "practice",
        ]
    started = time.monotonic()
    try:
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                              timeout=900)
        seconds = time.monotonic() - started
        if proc.returncode != 0:
            with STATE_LOCK:
                STATE.update({
                    "state": "error",
                    "message": "The build failed",
                    "error": (proc.stderr or proc.stdout or "")[-3000:],
                    "finished": time.time(),
                    "build_seconds": round(seconds, 2),
                })
            return
        with STATE_LOCK:
            STATE.update({
                "state": "ready",
                "message": "Build complete",
                "error": None,
                "finished": time.time(),
                "build_seconds": round(seconds, 2),
            })
    except subprocess.TimeoutExpired:
        with STATE_LOCK:
            STATE.update({
                "state": "error",
                "message": "The build timed out",
                "error": "Pipeline exceeded 900 seconds.",
                "finished": time.time(),
            })
    except Exception as exc:  # noqa: BLE001
        with STATE_LOCK:
            STATE.update({
                "state": "error",
                "message": "The build failed",
                "error": "".join(traceback.format_exception_only(type(exc), exc)),
                "finished": time.time(),
            })


def start_build(args: argparse.Namespace, spec: dict | None = None) -> bool:
    with STATE_LOCK:
        if STATE["state"] == "running":
            return False
    thread = threading.Thread(target=run_build, args=(args, spec), daemon=True)
    thread.start()
    return True


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    server_version = "RAKSHA-Demo/1.0"

    def log_message(self, fmt: str, *args) -> None:  # quiet, PII-free
        # Never echo a query string: /api/file carries the raw relative path,
        # which can contain a patient name in the practice data.
        try:
            path = urlparse(self.path).path
            sys.stderr.write("%s %s %s\n" % (self.address_string(), self.command, path))
        except Exception:  # noqa: BLE001
            pass

    # -- helpers -------------------------------------------------------
    def send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def authorized(self) -> bool:
        password = getattr(self.server, "demo_password", "")
        public_password = getattr(self.server, "demo_public_password", "")
        if not password and not public_password:
            return True
        header = self.headers.get("Authorization", "")
        if not header.lower().startswith("basic "):
            return False
        try:
            decoded = base64.b64decode(header.split(None, 1)[1]).decode("utf-8")
            user, supplied = decoded.split(":", 1)
        except (ValueError, UnicodeDecodeError, binascii.Error):
            return False
        # The original shared credential can stay private for judges while a
        # second, clearly-labelled portfolio demo credential is also accepted.
        pairs = []
        if password:
            pairs.append((getattr(self.server, "demo_user", "raksha"), password))
        if public_password:
            pairs.append((getattr(self.server, "demo_public_user", "demo"), public_password))
        return any(
            secrets.compare_digest(user, expected_user) and secrets.compare_digest(supplied, expected_password)
            for expected_user, expected_password in pairs
        )

    def require_auth(self) -> bool:
        if self.authorized():
            return True
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="RAKSHA demo"')
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        return False

    def send_download(self, path: Path, download_name: str) -> None:
        try:
            body = path.read_bytes()
        except OSError:
            self.send_error(404, "Not found")
            return
        ascii_name = download_name.encode("ascii", "ignore").decode() or "release"
        ascii_name = re.sub(r'["\\\\\r\n]', "_", ascii_name)
        disposition = (
            f'attachment; filename="{ascii_name}"; '
            f"filename*=UTF-8''{quote(download_name)}"
        )
        ctype, _ = mimetypes.guess_type(str(path))
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Disposition", disposition)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self, limit: int) -> dict:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0:
            raise ValueError("Empty request body.")
        if length > limit:
            raise ValueError("Request body is too large.")
        raw = self.rfile.read(length)
        value = json.loads(raw.decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("Expected a JSON object.")
        return value

    def safe_upload_path(self, value: str) -> PurePosixPath:
        text = str(value or "").replace("\\", "/").strip()
        if not text or text.startswith("/") or "\x00" in text:
            raise ValueError("Invalid file path.")
        parts = PurePosixPath(text).parts
        if not parts or any(part in {"", ".", ".."} or ":" in part for part in parts):
            raise ValueError("Invalid file path.")
        return PurePosixPath(*parts)

    def prune_uploads(self, keep: int = 5) -> None:
        try:
            folders = sorted(
                (p for p in UPLOADS.iterdir() if p.is_dir()),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
        except OSError:
            return
        for folder in folders[keep:]:
            try:
                shutil.rmtree(folder)
            except OSError:
                pass

    def send_static(self, path: Path) -> None:
        if not path.is_file():
            self.send_error(404, "Not found")
            return
        ctype, _ = mimetypes.guess_type(str(path))
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    # -- routes --------------------------------------------------------
    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if path != "/api/health" and not self.require_auth():
            return

        if path in {"/", "/index.html"}:
            self.send_static(STATIC / "index.html")
            return

        if path == "/api/health":
            self.send_json({"ok": True, "state": STATE["state"]})
            return

        if path == "/api/status":
            with STATE_LOCK:
                payload = dict(STATE)
            summary = load_summary()
            payload["has_summary"] = bool(summary and summary.get("status") == "ok")
            if summary:
                payload["generated_at"] = summary.get("generated_at")
            self.send_json(payload)
            return

        if path == "/api/summary":
            summary = load_summary()
            if not summary or summary.get("status") != "ok":
                with STATE_LOCK:
                    state = STATE["state"]
                    error = STATE.get("error")
                self.send_json({"status": "building" if state == "running" else "missing",
                                "state": state, "error": error}, 202)
                return
            self.send_json(summary)
            return

        if path == "/api/download":
            with STATE_LOCK:
                if STATE["state"] == "running":
                    self.send_error(503, "A build is running")
                    return
            summary = load_summary()
            if not summary or summary.get("status") != "ok":
                self.send_error(404, "No completed build")
                return
            query = parse_qs(parsed.query)
            rel = (query.get("path") or [""])[0]
            entry = next((f for f in summary.get("files", []) if f.get("path") == rel), None)
            if entry is None or entry.get("status") == "quarantined" or not entry.get("out_path"):
                self.send_error(404, "Not found")
                return
            target = (RUN_DIR / str(entry["out_path"])).resolve()
            if RUN_DIR not in target.parents or not target.is_file():
                self.send_error(404, "Not found")
                return
            self.send_download(target, Path(entry["out_path"]).name)
            return

        if path == "/api/file":
            with STATE_LOCK:
                if STATE["state"] == "running":
                    self.send_json({"error": "A build is running."}, 503)
                    return
            summary = load_summary()
            if not summary or summary.get("status") != "ok":
                self.send_json({"error": "No completed build."}, 503)
                return
            query = parse_qs(parsed.query)
            rel = (query.get("path") or [""])[0]
            entry = next((f for f in summary.get("files", []) if f.get("path") == rel), None)
            if entry is None:
                self.send_json({"error": "Unknown file."}, 404)
                return
            truth = summary_truth(summary, self.server.truth_path)  # type: ignore[attr-defined]
            input_dir = summary_input_dir(summary, self.server.input_dir)  # type: ignore[attr-defined]
            payload = build_file_payload(entry, truth, input_dir)
            self.send_json(payload)
            return

        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            target = (STATIC / rel).resolve()
            if STATIC not in target.parents and target != STATIC:
                self.send_error(403, "Forbidden")
                return
            self.send_static(target)
            return

        # convenience static routes
        target = (STATIC / path.lstrip("/")).resolve()
        if STATIC in target.parents and target.is_file():
            self.send_static(target)
            return

        self.send_error(404, "Not found")

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if not self.require_auth():
            return
        args = self.server.build_args  # type: ignore[attr-defined]

        if parsed.path == "/api/run":
            started = start_build(args, current_spec(args))
            if not started:
                self.send_json({"status": "running", "started": False}, 409)
                return
            self.send_json({"status": "running", "started": True}, 202)
            return

        if parsed.path == "/api/practice":
            started = start_build(args, practice_spec(args))
            if not started:
                self.send_json({"status": "running", "started": False}, 409)
                return
            self.send_json({"status": "running", "mode": "practice", "started": True}, 202)
            return

        if parsed.path == "/api/upload":
            self.handle_upload(args)
            return

        self.send_json({"error": "Not found"}, 404)

    def handle_upload(self, args: argparse.Namespace) -> None:
        with STATE_LOCK:
            if STATE["state"] == "running":
                self.send_json({"error": "A build is already running."}, 409)
                return
        try:
            body = self.read_json_body(30 * 1024 * 1024)
        except (ValueError, json.JSONDecodeError) as exc:
            self.send_json({"error": str(exc)}, 400)
            return

        incoming = body.get("files")
        if not isinstance(incoming, list) or not incoming:
            self.send_json({"error": "No files were uploaded."}, 400)
            return
        if len(incoming) > MAX_UPLOAD_FILES:
            self.send_json({"error": f"At most {MAX_UPLOAD_FILES} files are allowed."}, 413)
            return

        upload_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(3)
        root = UPLOADS / upload_id
        input_dir = root / "input"
        input_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(root, 0o700)
            os.chmod(input_dir, 0o700)
        except OSError:
            pass

        written: list[dict] = []
        conversions: list[dict] = []
        total = 0
        try:
            for item in incoming:
                if not isinstance(item, dict):
                    raise ValueError("Invalid file entry.")
                rel = self.safe_upload_path(item.get("path", ""))
                encoded = item.get("data", "")
                if not isinstance(encoded, str):
                    raise ValueError("Invalid file data.")
                try:
                    raw = base64.b64decode(encoded, validate=True)
                except (binascii.Error, ValueError) as exc:
                    raise ValueError(f"Invalid base64 for {rel}.") from exc
                total += len(raw)
                if total > MAX_UPLOAD_BYTES:
                    raise ValueError("Upload exceeds the 20 MB limit.")

                if rel.suffix.lower() in {".xlsx", ".xlsm"}:
                    try:
                        sheets = convert_xlsx(raw, rel.name)
                    except ValueError as exc:
                        raise ValueError(f"Could not read {rel}: {exc}") from exc
                    for csv_name, csv_bytes in sheets:
                        out_rel = rel.parent / csv_name
                        target = input_dir.joinpath(*out_rel.parts)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(csv_bytes)
                        try:
                            os.chmod(target, 0o600)
                        except OSError:
                            pass
                        written.append({
                            "path": out_rel.as_posix(),
                            "bytes": len(csv_bytes),
                            "converted_from": rel.as_posix(),
                        })
                        conversions.append({"from": rel.as_posix(), "to": out_rel.as_posix()})
                    continue

                target = input_dir.joinpath(*rel.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
                try:
                    os.chmod(target, 0o600)
                except OSError:
                    pass
                written.append({"path": rel.as_posix(), "bytes": len(raw)})
        except (OSError, ValueError) as exc:
            shutil.rmtree(root, ignore_errors=True)
            self.send_json({"error": str(exc)}, 400)
            return

        meta = {
            "id": upload_id,
            "created": datetime.now(timezone.utc).isoformat(),
            "secret": secrets.token_hex(16),
            "files": written,
            "conversions": conversions,
            "bytes": total,
        }
        meta_path = root / "meta.json"
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        try:
            os.chmod(meta_path, 0o600)
        except OSError:
            pass
        self.prune_uploads(keep=5)

        spec = {
            "mode": "custom",
            "input": str(input_dir),
            "kit": str(Path(args.kit).resolve()),
            "secret": meta["secret"],
            "upload_id": upload_id,
        }
        started = start_build(args, spec)
        if not started:
            self.send_json({"error": "A build is already running."}, 409)
            return
        self.send_json({
            "status": "running",
            "mode": "custom",
            "upload_id": upload_id,
            "files": len(written),
            "bytes": total,
        }, 202)


class DemoServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler, *, input_dir: Path, truth_path: Path,
                 kit: Path, build_args: argparse.Namespace, demo_user: str = "raksha",
                 demo_password: str = "", demo_public_user: str = "demo",
                 demo_public_password: str = ""):
        super().__init__(address, handler)
        self.input_dir = input_dir
        self.truth_path = truth_path
        self.kit = kit
        self.build_args = build_args
        self.demo_user = demo_user
        self.demo_password = demo_password
        self.demo_public_user = demo_public_user
        self.demo_public_password = demo_public_password


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--input", default=str(DEFAULT_INPUT))
    parser.add_argument("--truth", default=str(DEFAULT_TRUTH))
    parser.add_argument("--kit", default=str(KIT))
    parser.add_argument("--no-build", action="store_true",
                        help="serve an existing run without rebuilding")
    parser.add_argument("--open", action="store_true", help="open the browser")
    parser.add_argument("--demo-user", default=os.environ.get("DEMO_USER", "raksha"),
                        help="basic-auth username when DEMO_PASSWORD is set")
    parser.add_argument("--demo-password", default=os.environ.get("DEMO_PASSWORD", ""),
                        help="basic-auth password; empty disables auth")
    parser.add_argument("--demo-public-user", default=os.environ.get("DEMO_PUBLIC_USER", "demo"),
                        help="optional second basic-auth username for the public portfolio demo")
    parser.add_argument("--demo-public-password", default=os.environ.get("DEMO_PUBLIC_PASSWORD", ""),
                        help="optional second basic-auth password; empty disables the public credential")
    args = parser.parse_args()

    input_dir = Path(args.input).resolve()
    truth_path = Path(args.truth).resolve()
    kit_dir = Path(args.kit).resolve()

    if not input_dir.is_dir():
        print(f"input directory not found: {input_dir}", file=sys.stderr)
        print("Pass --input /path/to/secret-wards-kit/dev/input", file=sys.stderr)
        return 2

    existing = load_summary()
    if existing and existing.get("mode") == "custom":
        source = existing.get("source") or {}
        STATE.update({
            "mode": "custom",
            "input_dir": str((ROOT / str(source.get("input", ""))).resolve()),
            "upload_id": source.get("upload_id"),
        })

    if not args.no_build and not summary_path().is_file():
        start_build(args)

    try:
        server = DemoServer((args.host, args.port), Handler, input_dir=input_dir,
                            truth_path=truth_path, kit=kit_dir, build_args=args,
                            demo_user=args.demo_user,
                            demo_password=args.demo_password,
                            demo_public_user=args.demo_public_user,
                            demo_public_password=args.demo_public_password)
    except OSError as exc:
        print(f"Could not bind {args.host}:{args.port}: {exc}", file=sys.stderr)
        print("Try another port with --port 8766.", file=sys.stderr)
        return 2
    if args.host not in {"127.0.0.1", "localhost"} and not args.demo_password:
        print("WARNING: DEMO_PASSWORD is empty; the cockpit is publicly accessible.",
              file=sys.stderr)
    url = f"http://{args.host}:{args.port}"
    print(f"RAKSHA demo cockpit  ·  {url}")
    print("Ctrl-C to stop.")
    if args.open:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
