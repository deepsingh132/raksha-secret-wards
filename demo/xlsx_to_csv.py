"""Convert an .xlsx workbook to CSV using only the standard library.

The submission contract does not include Excel, so this conversion lives in the
demo layer: an uploaded workbook is expanded into one CSV per sheet before the
real pipeline sees it.  Values are preserved; date-styled numeric cells become
ISO dates/times where the style is recognisable.
"""
from __future__ import annotations

import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import PurePosixPath

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PKG_REL_NS = "{http://schemas.openxmlformats.org/package/2006/relationships}"

MAX_UNCOMPRESSED = 120 * 1024 * 1024
MAX_ENTRIES = 500
MAX_ROWS = 200_000
MAX_COLS = 256

_BUILTIN_DATE_FORMATS = set(range(14, 23)) | set(range(27, 37)) | {45, 46, 47, 50, 51, 52, 53, 54, 55, 56, 57, 58}


def _xml(zf: zipfile.ZipFile, name: str) -> ET.Element:
    return ET.fromstring(zf.read(name))


def _shared_strings(zf: zipfile.ZipFile) -> list[str]:
    try:
        root = _xml(zf, "xl/sharedStrings.xml")
    except KeyError:
        return []
    values: list[str] = []
    for si in root.findall(f"{NS}si"):
        values.append("".join(si.itertext()))
    return values


def _date_styles(zf: zipfile.ZipFile) -> tuple[list[bool], bool]:
    date1904 = False
    try:
        workbook = _xml(zf, "xl/workbook.xml")
        props = workbook.find(f"{NS}workbookPr")
        if props is not None and props.get("date1904") in {"1", "true", "TRUE"}:
            date1904 = True
    except KeyError:
        pass

    formats: dict[int, str] = {}
    try:
        styles = _xml(zf, "xl/styles.xml")
        for fmt in styles.findall(f".//{NS}numFmt"):
            try:
                formats[int(fmt.get("numFmtId", ""))] = fmt.get("formatCode", "")
            except ValueError:
                continue
        cell_xfs = styles.find(f"{NS}cellXfs")
        result: list[bool] = []
        if cell_xfs is not None:
            for xf in cell_xfs.findall(f"{NS}xf"):
                try:
                    fmt_id = int(xf.get("numFmtId", "0"))
                except ValueError:
                    fmt_id = 0
                code = formats.get(fmt_id, "")
                if fmt_id in _BUILTIN_DATE_FORMATS:
                    result.append(True)
                    continue
                clean = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.', "", code).lower()
                result.append(bool(re.search(r"[ymdhs]", clean)) and not clean.isdigit())
        return result, date1904
    except KeyError:
        return [], date1904


def _column_index(ref: str) -> int | None:
    match = re.match(r"([A-Z]+)", ref or "")
    if not match:
        return None
    value = 0
    for char in match.group(1):
        value = value * 26 + (ord(char) - 64)
    return value - 1


def _serial_to_text(value: str, date: bool, date1904: bool = False) -> str:
    if not date:
        return value
    try:
        serial = float(value)
    except ValueError:
        return value
    if serial < 0:
        return value
    days = int(serial)
    fraction = serial - days
    if 0 < serial < 1:
        total = round(serial * 86400)
        return f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"
    epoch = datetime(1904, 1, 1) if date1904 else datetime(1899, 12, 30)
    moment = epoch + timedelta(days=days)
    if fraction > 0:
        total = round(fraction * 86400)
        return f"{moment:%Y-%m-%d} {total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"
    return f"{moment:%Y-%m-%d}"


def _cell_value(cell: ET.Element, shared: list[str], date_styles: list[bool],
                date1904: bool) -> str:
    kind = cell.get("t")
    if kind == "inlineStr":
        node = cell.find(f"{NS}is")
        return "".join(node.itertext()) if node is not None else ""
    value_node = cell.find(f"{NS}v")
    value = value_node.text if value_node is not None and value_node.text is not None else ""
    if kind == "s":
        try:
            return shared[int(value)]
        except (ValueError, IndexError):
            return ""
    if kind == "b":
        return "TRUE" if value.strip() in {"1", "true", "TRUE"} else "FALSE"
    if kind in {"str", "e"}:
        return value
    try:
        style_index = int(cell.get("s", "-1"))
    except ValueError:
        style_index = -1
    is_date = 0 <= style_index < len(date_styles) and date_styles[style_index]
    return _serial_to_text(value, is_date, date1904)


def _sheet_rows(root: ET.Element, shared: list[str], date_styles: list[bool],
                date1904: bool) -> list[list[str]]:
    sheet_data = root.find(f"{NS}sheetData")
    if sheet_data is None:
        return []
    collected: list[dict[int, str]] = []
    max_col = 0
    for row in sheet_data.findall(f"{NS}row"):
        cells: dict[int, str] = {}
        next_index = 0
        for cell in row.findall(f"{NS}c"):
            index = _column_index(cell.get("r", ""))
            if index is None:
                index = next_index
            next_index = index + 1
            if index >= MAX_COLS:
                continue
            value = _cell_value(cell, shared, date_styles, date1904)
            if value != "":
                cells[index] = value
            max_col = max(max_col, index + 1)
        collected.append(cells)
        if len(collected) >= MAX_ROWS:
            break
    rows: list[list[str]] = []
    for cells in collected:
        rows.append([cells.get(i, "") for i in range(max_col)])
    return rows


def convert_xlsx(data: bytes, filename: str) -> list[tuple[str, bytes]]:
    """Return ``[(relative_csv_name, bytes), ...]`` for every sheet."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ValueError("Not a valid .xlsx workbook.") from exc

    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_ENTRIES:
            raise ValueError("Workbook has too many parts.")
        if sum(info.file_size for info in infos) > MAX_UNCOMPRESSED:
            raise ValueError("Workbook expands beyond the 120 MB safety limit.")

        try:
            workbook = _xml(archive, "xl/workbook.xml")
            rels = _xml(archive, "xl/_rels/workbook.xml.rels")
        except KeyError as exc:
            raise ValueError("Workbook is missing its sheet index.") from exc

        targets: dict[str, str] = {}
        for relation in rels.findall(f"{PKG_REL_NS}Relationship"):
            target = relation.get("Target", "")
            if target.startswith("/"):
                target = target[1:]
            elif not target.startswith("xl/"):
                target = "xl/" + target
            targets[relation.get("Id", "")] = target

        shared = _shared_strings(archive)
        date_styles, date1904 = _date_styles(archive)
        stem = PurePosixPath(filename).stem or "workbook"
        sheets: list[tuple[str, str]] = []
        for sheet in workbook.findall(f".//{NS}sheet"):
            rel_id = sheet.get(f"{REL_NS}id", "")
            target = targets.get(rel_id, "")
            if target:
                sheets.append((sheet.get("name", "sheet"), target))
        if not sheets:
            raise ValueError("Workbook contains no readable sheets.")

        output: list[tuple[str, bytes]] = []
        for index, (name, target) in enumerate(sheets, 1):
            try:
                root = _xml(archive, target)
            except KeyError:
                continue
            rows = _sheet_rows(root, shared, date_styles, date1904)
            if not rows:
                continue
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer, lineterminator="\n")
            writer.writerows(rows)
            slug = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or f"sheet{index}"
            csv_name = f"{stem}.csv" if len(sheets) == 1 else f"{stem}--{slug}.csv"
            output.append((csv_name, buffer.getvalue().encode("utf-8")))

    if not output:
        raise ValueError("No sheet contained rows.")
    return output
