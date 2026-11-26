#!/usr/bin/env python3
"""Generate the 2-page Project Brief PDF with reportlab (dev-only dependency)."""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "RAKSHA_Project_Brief.pdf"

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(
    name="RTitle", parent=styles["Title"], fontName="Helvetica-Bold",
    fontSize=19, leading=22, spaceAfter=2, textColor=colors.HexColor("#17365D"),
))
styles.add(ParagraphStyle(
    name="RSub", parent=styles["Normal"], fontName="Helvetica",
    fontSize=9, leading=11, textColor=colors.HexColor("#555555"), spaceAfter=8,
))
styles.add(ParagraphStyle(
    name="RH", parent=styles["Heading2"], fontName="Helvetica-Bold",
    fontSize=11.5, leading=14, spaceBefore=7, spaceAfter=3,
    textColor=colors.HexColor("#17365D"),
))
styles.add(ParagraphStyle(
    name="RBody", parent=styles["Normal"], fontName="Helvetica",
    fontSize=8.7, leading=11.2, spaceAfter=3,
))
styles.add(ParagraphStyle(
    name="RBullet", parent=styles["RBody"], leftIndent=10, bulletIndent=2,
    spaceAfter=1.5,
))
styles.add(ParagraphStyle(
    name="RSmall", parent=styles["Normal"], fontName="Helvetica",
    fontSize=7.6, leading=9.4, textColor=colors.HexColor("#444444"),
))


def bullet(text: str) -> Paragraph:
    return Paragraph(text, styles["RBullet"], bulletText="•")


def build() -> None:
    doc = SimpleDocTemplate(
        str(OUT), pagesize=A4,
        leftMargin=16 * mm, rightMargin=16 * mm,
        topMargin=13 * mm, bottomMargin=13 * mm,
        title="RAKSHA — Secret Wards Project Brief",
        author="Team RAKSHA",
    )
    story = []
    story.append(Paragraph("RAKSHA — Remove the patient. Keep the medicine.", styles["RTitle"]))
    story.append(Paragraph(
        "Yugaantar DevForge · Secret Wards (Privacy Engineering) · Team RAKSHA · "
        "offline · CPU-only · LLM-free · public repo: &lt;your-github-url&gt;",
        styles["RSub"],
    ))

    story.append(Paragraph("1. The problem", styles["RH"]))
    story.append(Paragraph(
        "Hospitals merging into a research database receive the same patient as "
        "<b>Mohammad Arif</b>, <b>the same name in Devanagari</b>, <b>Md. Arif</b> and <b>Arif sahab</b>, "
        "with different phones, half-written addresses and different hospital IDs. Names hide in "
        "CSV headers, JSON keys, filenames, export metadata, FHIR narratives and base64 attachments. "
        "Deleting everything destroys the research value; deleting names alone leaves a patient "
        "re-identifiable from age, village, dates, length of stay and a rare diagnosis. The attacker "
        "holds a voter-list register and a sentence such as <i>“a 47-year-old woman from this village "
        "was admitted for 9 days with dengue.”</i>", styles["RBody"]))

    story.append(Paragraph("2. What RAKSHA does", styles["RH"]))
    story.append(Paragraph(
        "<b>Ingest → Harvest → Augment → Link + risk → Sanitise → Export.</b> "
        "The firewall reads the input read-only, quarantines what it cannot clean safely, and writes "
        "a mirror release in the original formats plus <font face='Courier'>report.json</font> and "
        "<font face='Courier'>records.jsonl</font>.", styles["RBody"]))
    story.append(bullet(
        "<b>Ingestion.</b> UTF-8/BOM/UTF-16/cp1252; CSV, TSV, JSON, FHIR R4, XML, text. Empty, binary, "
        "truncated or too-deep files are quarantined with a safe reason, never copied raw."))
    story.append(bullet(
        "<b>Detection.</b> A multilingual field-semantics table maps <i>Patient Name, Naam, name in "
        "Devanagari, Beneficiary, Contact#, UHID, Jila, Janm Tithi</i> and unseen variants. Value-shape fallback "
        "catches renamed columns. A dynamic gazetteer learns names from registration and expands them "
        "with Devanagari/Latin transliteration and phonetic keys, then finds them in notes and FHIR."))
    story.append(bullet(
        "<b>Meaning traps.</b> <i>Dr. Ramesh</i> stays; relative <i>Ramesh</i> goes. <i>C/O fever</i> is a "
        "complaint; <i>C/O Ramesh</i> is a person. <i>Dolo 650</i>, <i>1-0-1</i>, <i>K/C/O DM2</i> and "
        "<i>Addison’s disease</i> survive."))
    story.append(bullet(
        "<b>Hidden channels.</b> Filenames, headers, JSON keys, <font face='Courier'>source_path</font>/"
        "<font face='Courier'>meta.source</font>, base64 text attachments and Devanagari digits."))
    story.append(bullet(
        "<b>Linkage.</b> Full Aadhaar/ABHA/PAN/email/MRN seed union-find. Phone, insurance and masked "
        "Aadhaar are not strong: families share them. A first name plus age/district is not enough; a "
        "multi-patient index never bridges clusters. Canonical key → <font face='Courier'>PSN-XXXXXX</font> "
        "= HMAC-SHA256(RAKSHA_SECRET, key)."))
    story.append(bullet(
        "<b>Privacy layer.</b> Per-patient date shift (intervals and stay lengths exact); 5-year age "
        "bands (10-year for high-risk cells); village/tehsil → district; PIN → true 3-digit prefix; "
        "rare-condition small cells lose age/location precision. Clinical values stay exact."))
    story.append(bullet(
        "<b>Security.</b> Keyed HMAC, no raw/intermediate text on disk, PII-free logs, quarantine, "
        "output/filename/report/records/temp canary scan, deterministic ordering, secret never written."))

    story.append(Paragraph("3. Why this is not an off-the-shelf PII wrapper", styles["RH"]))
    story.append(Paragraph(
        "Cross-script evidence-linked identity + contextual meaning traps + hidden-channel coverage + "
        "a measured risk policy + contract-first engineering. The organiser’s slide explicitly says "
        "off-the-shelf PII tools score poorly; the hard parts are linkage, quasi-identifiers and "
        "unseen formats. RAKSHA builds those parts.", styles["RBody"]))

    story.append(PageBreak())

    story.append(Paragraph("4. Measured practice results", styles["RH"]))
    data = [
        ["Metric", "Result"],
        ["Contract", "CONTRACT OK"],
        ["Personal data still visible", "0 / 3230 (0.0%)"],
        ["Canaries found", "0 / 4"],
        ["Medical values preserved", "4854 / 4855 (100.0%)"],
        ["Linking precision / recall / F0.5", "1.00 / 0.95 / 0.99"],
        ["Wrong merges", "0"],
        ["Files sanitised / quarantined", "196 / 4"],
        ["Runtime / peak RSS", "~5 s / ~36 MB"],
    ]
    table = Table(data, colWidths=[78 * mm, 92 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B7C7D9")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F7FB")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(table)
    story.append(Spacer(1, 3))
    story.append(Paragraph(
        "Practice numbers from the organisers’ self-check, not the hidden score. The hidden datasets "
        "contain new names, labels and formats; RAKSHA targets that gap with context rules and a dynamic "
        "gazetteer rather than hardcoded practice strings.", styles["RSmall"]))

    story.append(Paragraph("5. Privacy–utility trade-off", styles["RH"]))
    trade = [
        ["Transformation", "Utility", "Privacy effect"],
        ["Per-patient date shift", "intervals exact", "defeats global-shift recovery"],
        ["Age band 5 years", "0.9", "removes exact age"],
        ["DOB → age band", "0.9", "removes exact birth date"],
        ["Village → district", "0.7", "removes village uniqueness"],
        ["PIN → 3-digit prefix", "0.7", "removes full postal code"],
        ["High-risk 10-year band + district suppression", "lower for a few", "defeats rare-condition small cells"],
        ["Direct IDs → placeholders", "no clinical loss", "removes direct identifiers"],
    ]
    t2 = Table(trade, colWidths=[62 * mm, 40 * mm, 68 * mm])
    t2.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B7C7D9")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F7FB")]),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
    ]))
    story.append(t2)
    story.append(Paragraph(
        "The practice attacker proxy reduces quasi-identifier singleton cells from 100% of patients "
        "to 25%, and direct exposure to 0. The policy is a heuristic k-anonymity check, not a formal "
        "differential-privacy proof; the brief reports what was measured, not what is hoped.", styles["RSmall"]))

    story.append(Paragraph("6. Security design", styles["RH"]))
    story.append(Paragraph(
        "HMAC-SHA256 pseudonyms and date shifts from <font face='Courier'>RAKSHA_SECRET</font>; no "
        "plain hashing, no reversible encoding. Raw/intermediate text is never written to disk. Logs "
        "contain counts only; quarantine reasons are exception names. Output, filenames, report, "
        "records, stdout/stderr and temp folders are scanned for canaries and residual PII. The input "
        "is read-only and re-hashed by the evaluator.", styles["RBody"]))

    story.append(Paragraph("7. Known limitations", styles["RH"]))
    story.append(bullet(
        "Rule/gazetteer recall is finite: a name appearing once with no label, honorific or structured "
        "counterpart may survive. Hidden data is deliberately different."))
    story.append(bullet(
        "Binary PDF/JPEG attachments are quarantined rather than OCR’d; the track permits safe quarantine."))
    story.append(bullet(
        "The risk flag is a heuristic k-anonymity check, not a formal differential-privacy proof."))
    story.append(bullet(
        "FHIR validation is structural; references remain resolvable, but a full terminology-server "
        "validation is out of scope."))

    story.append(Paragraph("8. Run", styles["RH"]))
    story.append(Paragraph(
        "<font face='Courier'>python3 main.py --input &lt;input-dir&gt; --output &lt;empty-output-dir&gt;</font><br/>"
        "No network, no GPU, no LLM, stdlib only. <font face='Courier'>config/policy.yaml</font> controls "
        "bands, date shift and k-anonymity. <font face='Courier'>RAKSHA_SECRET</font> is supplied by the "
        "evaluator.", styles["RBody"]))
    story.append(Paragraph(
        "Repo: &lt;your-public-github-url&gt; · Brief: docs/RAKSHA_Project_Brief.pdf · "
        "Blueprint: docs/BLUEPRINT.md", styles["RSmall"]))

    doc.build(story)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    build()
