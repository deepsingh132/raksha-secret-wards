# RAKSHA — Project Brief (2 pages)

**Track:** Secret Wards — Privacy Engineering
**Team:** Team RAKSHA (replace with your members)
**Repo:** `<your-public-github-url>`
**One-line pitch:** *Remove the patient. Keep the medicine.*

---

## 1. The problem

Hospitals merging into a research database receive the same patient as
`Mohammad Arif`, `मोहम्मद आरिफ`, `Md. Arif` and `Arif sahab`, with different
phones, half-written addresses and different hospital IDs. Names hide in CSV
headers, JSON keys, filenames, export metadata, FHIR narratives and base64
attachments. Deleting everything destroys the research value; deleting names
alone leaves a patient re-identifiable from age, village, dates, length of stay
and a rare diagnosis.

The attacker holds a voter-list-style registry and a few known facts: *“a
47-year-old woman from this village was admitted for 9 days with dengue.”*
If only one record fits, the patient is found.

## 2. What RAKSHA does

RAKSHA is an offline, CPU-only, LLM-free privacy firewall. It produces a mirror
release in the original formats, plus an honest report and a record-to-pseudonym
map.

```
input tree (read-only)
   │
   ▼
Ingest ──► Harvest ──► Augment ──► Link + risk ──► Sanitise ──► Export
(encodings,  (structured  (free text:  (strong IDs,     (dates,      (contract,
 quarantine)  fields, IDs)  labels,      conservative    bands,       report,
                            relations)   clustering)     location)    records)
```

### Ingestion

UTF-8/BOM/UTF-16/cp1252; CSV, TSV, JSON, FHIR R4, XML, text; malformed, binary,
empty and too-deep files are quarantined with a safe reason. Input is read-only.

### Detection

A multilingual field-semantics table maps `Patient Name`, `Naam`, `नाम`,
`Beneficiary`, `Contact#`, `UHID`, `Jila`, `Janm Tithi` and unseen variants to
semantic kinds. Value-shape fallback catches renamed columns. A dynamic gazetteer
learns names from registration and expands them with transliteration, Latin/
Devanagari variants and phonetic keys, then finds them in notes, prescriptions and
FHIR.

Context protects what must survive: `Dr. Ramesh`, hospitals, wards, doses
(`650 mg`, `1-0-1`, `BD x 5 days`), ICD codes, eponyms (`Addison's disease`),
`C/O fever`, `K/C/O DM2`. It removes relatives (`S/o`, `D/o`, `W/o`,
`C/O <name>`), honorifics (`Shahid sahab`, `Fatima amma`), possessives
(`Salma's`) and Hinglish verbs (`Mukesh ka BP`). It cleans filenames, headers,
JSON keys, metadata, base64 text attachments and Devanagari digits.

### Linkage

Strong identifiers (full Aadhaar, ABHA, PAN, email, MRN) seed union-find clusters.
Phone, insurance and masked Aadhaar are **not** strong: families share phones and
policies. A name-only link requires a full name or an independent clue (relative,
phone, MRN, DOB); a first name plus age/district is not enough. A multi-patient
index (many MRNs and names) never bridges clusters. Canonical keys become
`PSN-XXXXXX = HMAC-SHA256(RAKSHA_SECRET, key)`.

### Privacy layer

* Per-patient HMAC date shift (non-zero, ±180 days); all intervals and lengths of
  stay preserved.
* Age → 5-year band; DOB → age band; high-risk → 10-year band.
* Village/tehsil → district; PIN → true 3-digit prefix + `***`; house/locality/
  landmark removed.
* k-anonymity-style risk flag: rare-condition patients in small
  (age, gender, district) cells get coarser age and location.
* Direct identifiers become typed placeholders; the pseudonym is placed inside the
  record.

### Security

Keyed HMAC (not plain hashes), no raw/intermediate text on disk, PII-free logs,
quarantine for unsafe files, output/filename/report/records/temp canary scan,
deterministic ordering. A different secret produces different pseudonyms and dates.

---

## 3. Measured practice results

| Metric | Result |
|---|---:|
| Contract | `CONTRACT OK` |
| Personal data still visible | **0 / 3230 (0.0%)** |
| Canaries found | **0 / 4** |
| Medical values preserved | **4854 / 4855 (100.0%)** |
| Linking precision / recall / F0.5 | **1.00 / 0.95 / 0.99** |
| Wrong merges | **0** |
| Files sanitised / quarantined | 196 / 4 |
| Runtime / peak RSS | ~5 s / ~36 MB |

These are practice numbers from the organisers' self-check, not the hidden score.
The hidden datasets contain new names, labels and formats; the design targets that
gap with context rules and a dynamic gazetteer rather than hardcoded practice
strings.

---

## 4. Privacy–utility trade-off

We do not delete clinical content. We generalise quasi-identifiers and measure the
cost:

| Transformation | Utility retained | Privacy effect |
|---|---|---|
| Per-patient date shift | intervals exact | defeats global-shift recovery |
| Age band 5 years | 0.9 (band contains true age) | removes exact age |
| DOB → age band | 0.9 | removes exact birth date |
| Village → district | 0.7 | removes village-level uniqueness |
| PIN → prefix | 0.7 | removes full postal code |
| High-risk 10-year band + district suppression | lower for a few records | defeats rare-condition small cells |
| Direct IDs → placeholders | no clinical loss | removes direct identifiers |

The attacker harness reports direct exposure, canary leaks, quasi-identifier
uniqueness and targeted known-fact success before and after the policy. The brief
quotes measured numbers, not claims.

---

## 5. Why this is different from an off-the-shelf PII tool

1. **Cross-script, evidence-linked identity**, not name deletion.
2. **Contextual meaning traps**: doctor vs relative, `C/O` complaint vs person,
   doses vs phones, eponyms vs names.
3. **Hidden-channel coverage**: filenames, headers, keys, metadata, base64.
4. **A measured risk policy**, not a promise.
5. **Contract-first engineering**: valid formats, honest report, deterministic,
   quarantine, zero canary leaks.

---

## 6. Known limitations

* Rule/gazetteer recall is finite; a name appearing once with no label, honorific
  or structured counterpart may survive. Hidden data is deliberately different.
* Binary PDF/JPEG files are quarantined rather than OCR'd; the track permits safe
  quarantine.
* The risk flag is a heuristic k-anonymity check, not a formal differential-privacy
  proof.
* FHIR validation is structural; references remain resolvable and required fields
  preserved, but a full terminology-server validation is out of scope.

## 7. Run

```bash
python3 main.py --input <input-dir> --output <empty-output-dir>
```

No network, no GPU, no LLM, stdlib only. `config/policy.yaml` controls bands, date
shift and k-anonymity threshold. `RAKSHA_SECRET` is supplied by the evaluator.

**Repo:** `<your-public-github-url>` · **Brief PDF:** `docs/RAKSHA_Project_Brief.pdf`
