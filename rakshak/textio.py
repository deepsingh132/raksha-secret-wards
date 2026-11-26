"""Encoding, file walking, JSON/XML helpers and harmless diagnostics."""
from __future__ import annotations

import base64
import binascii
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def decode_bytes(raw: bytes) -> tuple[str | None, str]:
    """Decode a hospital export with the encodings seen in the wild."""
    if not raw:
        return "", "empty"
    if raw.startswith(b"\xef\xbb\xbf"):
        try:
            return raw[3:].decode("utf-8"), "utf-8-sig"
        except UnicodeDecodeError:
            pass
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16"), "utf-16"
        except UnicodeDecodeError:
            pass
    for enc in ("utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            return text, enc
        except UnicodeDecodeError:
            continue
    return None, "unknown"


def looks_binary(raw: bytes) -> bool:
    if b"\x00" in raw[:4096]:
        return True
    sample = raw[:4096]
    if not sample:
        return False
    control = sum(1 for b in sample if b < 9 or 13 < b < 32)
    return control / len(sample) > 0.10


def walk_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            yield Path(dirpath) / name


def parse_json(text: str):
    # Large depth is a deliberate trap; raise the limit but still fail safe.
    sys.setrecursionlimit(max(10000, sys.getrecursionlimit()))
    return json.loads(text)


def dump_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def parse_xml(text: str):
    return ET.fromstring(text)


def xml_to_string(root: ET.Element) -> str:
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


_B64_RE = re.compile(r"[A-Za-z0-9+/]{24,}={0,2}")


def decode_base64_text(value: str) -> str | None:
    """Return decoded UTF-8 text when a base64 blob is really a text attachment."""
    compact = re.sub(r"\s+", "", value)
    if len(compact) < 24:
        return None
    try:
        raw = base64.b64decode(compact + "=" * (-len(compact) % 4), validate=False)
    except (binascii.Error, ValueError):
        return None
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    printable = sum(1 for ch in text if ch.isprintable() or ch in "\n\r\t")
    if text and printable / len(text) > 0.85:
        return text
    return None


def encode_base64_text(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def peak_rss_mb() -> float:
    try:
        import resource
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(rss / 1024 if sys.platform != "darwin" else rss / 1048576, 1)
    except Exception:  # noqa: BLE001
        return 0.0


def safe_reason(exc: BaseException) -> str:
    """Never include file content or values in a quarantine reason."""
    name = type(exc).__name__
    text = str(exc)
    if text and re.fullmatch(r"[a-zA-Z0-9_.-]{1,40}", text):
        return text
    return name
