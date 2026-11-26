# RAKSHA — Complete Build Blueprint

**Track:** Yugaantar DevForge · Secret Wards (Privacy Engineering)
**Goal:** top 2 in the track, then a podium finish in the 8-team final.
**Artifact:** an offline, CPU-only, LLM-free privacy firewall with a measured
privacy–utility trade-off and a reproducible demo.

This document is the single source of truth for the build. It maps every scoring
criterion to a module, a test and a phase gate. The working prototype in this
repository implements the design; `docs/PROJECT_BRIEF.md` is the 2-page summary.

---

## 1. What “winning” means

The funnel in the problem statement is:

```
Stage 1  automated evaluation      → top 10 per track
Stage 2  desk review + live demo   → top 2 per track
Round 3  8 finalists, live panel   → podium (top 3 overall)
```

The bottleneck is **top 2 in the track**, not the final. Therefore the design
optimises for:

1. **Contract safety:** never fail `validate_output.py`, never crash, never modify
   the input, never leak a canary.
2. **A high, measurable floor:** medical preservation, output validity, speed and
   determinism are engineering points, not research luck.
3. **A legible differentiator:** cross-script linkage + measured re-identification
   resistance. These are the two things the organisers explicitly say they reward.
4. **A demo the judges can understand in 5 minutes:** the attacker fails, the
   medicine survives, one patient gets one pseudonym across four hospitals.

### 1.1 Scoring map (100 points)

| Criterion | Pts | What the judges check | Module | Test |
|---|---:|---|---|---|
| Privacy against attacks | 25 | attacker cannot re-identify patients | `privacy.py`, `link.py`, risk policy | `tools/attack_report.py`, `check_dev.py` |
| Personal data detection | 20 | PII removed in 3 scripts + hidden places; doctors/doses/diseases kept | `fields.py`, `names.py`, `detect.py`, `sanitize.py` | unit tests + `check_dev.py` |
| Medical data preserved | 20 | meds, doses, vitals, labs, diagnoses, stay lengths, truthful bands | `sanitize.py`, `privacy.py` | preserve-probe tests + `check_dev.py` |
| Patient identity consistency | 15 | same patient same ID; different people never merged | `link.py` | pairwise precision/recall + homonym tests |
| Output quality & validity | 10 | valid CSV/JSON/FHIR, honest report, no side-channel leaks, quarantine | `textio.py`, `sanitize.py`, `pipeline.py` | `validate_output.py`, tests |
| Speed & reliability | 10 | fast, <4 GB, no crash, byte-identical repeat runs | `pipeline.py` | timing, RSS, determinism test |

### 1.2 Hard gates

* `validate_output.py` prints `CONTRACT OK`.
* Exit code 0; `report.json` and `records.jsonl` exist.
* All input files are either exported at the same relative path or declared
  quarantined in `report.json`.
* No canary appears in output, report, records, logs, stdout/stderr, filenames or
  temp folders.
* Same input + same `RAKSHA_SECRET` → byte-identical `sanitized/` and
  `records.jsonl`.
* Different secret → different pseudonyms and date shifts.
* The input folder is never modified.
* Runtime within the dataset profile limit (standard: 900 s; our target <60 s).
* Peak RSS < 4,096 MB (our target <512 MB).

---

## 2. Constraints and environment

| Constraint | Value | Design consequence |
|---|---|---|
| CPU | 2 cores | single-threaded, no heavy model |
| RAM | 4,096 MB | stream files; no full-corpus tensor |
| Time | 15 min standard | two passes over input; practice ~5 s |
| Network | none at run time | stdlib only; no model hub |
| GPU | none | no transformers |
| LLMs | forbidden | rules, gazetteers, phonetic matching |
| Pretrained transformers | >50M params forbidden | none used |
| Data | 3 hidden datasets; one with unseen formats | context rules, dynamic gazetteer |
| Secret | `RAKSHA_SECRET` | HMAC pseudonyms, per-patient date shifts |
| Input | read-only | never write to input; output only |
| Temp | scanned for PII | no raw temp files; clean on exit |
| Determinism | required | sorted walks, stable clustering, no sets in output order |
| Ties | must beat by >1 point on every dataset | consistency across formats matters |

---

## 3. Architecture

### 3.1 Pipeline

```
                    ┌──────────────────────────────┐
                    │ input tree (read-only)        │
                    └──────────────┬───────────────┘
                                   │
                    ┌──────────────▼───────────────┐
                    │ A. INGEST                    │
                    │ decode, detect format,       │
                    │ validate, quarantine         │
                    └──────────────┬───────────────┘
                                   │
                    ┌──────────────▼───────────────┐
                    │ B. HARVEST (structured)      │
                    │ field semantics, direct IDs, │
                    │ names, places, dates, dx     │
                    └──────────────┬───────────────┘
                                   │  dynamic gazetteer
                    ┌──────────────▼───────────────┐
                    │ C. AUGMENT (unstructured)    │
                    │ labels, honorifics, relations│
                    │ Hinglish verbs, narratives   │
                    └──────────────┬───────────────┘
                                   │
                    ┌──────────────▼───────────────┐
                    │ D. LINK + RISK               │
                    │ strong IDs → clusters        │
                    │ weak clues → conservative    │
                    │ multi-patient docs isolated  │
                    └──────────────┬───────────────┘
                                   │
                    ┌──────────────▼───────────────┐
                    │ E. SANITISE + GENERALISE     │
                    │ placeholders, pseudonyms,    │
                    │ date shift, bands, district  │
                    └──────────────┬───────────────┘
                                   │
                    ┌──────────────▼───────────────┐
                    │ F. EXPORT + SELF-CHECK       │
                    │ sanitized/, report, records  │
                    │ PII/canary scan, determinism │
                    └──────────────────────────────┘
```

### 3.2 Why three logical passes

1. **Harvest** first: registration data is often alphabetically last, so names must
   be learned before notes are scanned.
2. **Augment** second: free text is scanned with the full gazetteer.
3. **Sanitise** third: identity clusters and risk flags are global; a document
   cannot be cleaned correctly before all of its possible links are known.

The implementation stores only lightweight evidence between passes, not raw text.

### 3.3 Determinism strategy

* Files walked in sorted order.
* Evidence records sorted by `(file, loc)`.
* Strong-ID buckets sorted; union-find roots iterated in sorted order.
* Sets are only used for membership; ordered output comes from sorted lists.
* No timestamps, random IDs or hash-order iteration in `sanitized/` or
  `records.jsonl`.
* Report timing may vary; the contract only requires byte-identical `sanitized/`
  and `records.jsonl`.

---

## 4. Submission contract

### 4.1 Repository root

```toml
[submission]
name  = "team-rakshak"
setup = "pip install -r requirements.txt"
run   = "python3 main.py --input {input} --output {output}"
```

`requirements.txt` declares no run-time dependencies. `setup` is a no-op install;
if the evaluator skips it, the program still runs.

### 4.2 Output layout

```
{output}/
├── sanitized/       mirror of the input tree, UTF-8, same formats
├── report.json      every input file by SHA-256; status; honest counts
└── records.jsonl    one object per record:
                     {"file": "sanitized/...", "loc": "row:12", "patient": "PSN-..."}
```

### 4.3 Rules implemented

* CSV/TSV: same delimiter, same column count, same header unless the header itself
  held PII; same row count.
* JSON: same structure and value types where not generalised; valid UTF-8.
* FHIR R4: `resourceType`, required elements, references and resource graph stay
  valid; `Patient.name` becomes the pseudonym; `birthDate` becomes a year; address
  lines/cities are generalised; references are unchanged.
* Text: line count preserved; replacements are inline.
* Filenames: if a filename contains PII, it is renamed and the mapping is declared
  via `input_sha256 → output` in `report.json`.
* Unsupported/malformed files: quarantined; never copied raw.
* `report.json`: lists every input file; counts cross-checked against exports.
* `records.jsonl`: `loc` is the input locator (`row:N`, JSON pointer, `doc`); the
  claimed pseudonym is verified to appear inside the exported record.

---

## 5. Data model

```python
Evidence:
    file, loc, fmt
    names[(surface, role)]      # patient / relative / unknown
    relatives[]
    phones, aadhaars, abhas, mrns, pans, insurance, emails
    ages[], dobs[], genders{}, villages{}, districts{}, tehsils{}, pins{}
    dates[], conditions{}
    is_patient

RecordPlan:
    loc, evidence
    patient_key, pseudonym
    risk_high, date_offset, linked

FileInfo:
    rel, path, sha256, fmt, encoding, delimiter
    header, header_kinds
    records{loc: RecordPlan}
    status, reason, output_rel
```

The model is deliberately small so it fits in memory for a large corpus.

---

## 6. Ingestion specification

### 6.1 Formats

| Format | Handling |
|---|---|
| `.csv` | `csv.reader`; preserve delimiter; header + rows |
| `.tsv` | same, tab delimiter; UTF-16 supported |
| `.json` | `json.loads`; detect nested record arrays and FHIR Bundles |
| `.fhir` / Bundle | FHIR-aware recursive sanitiser |
| `.txt` | UTF-8 text; encoding sniffed |
| `.xml` | `ElementTree`; text/tail/attributes sanitised; serialised |
| `.pdf`, `.jpg`, binary | quarantine (safe, no raw copy) |
| empty / truncated / invalid UTF-8 | quarantine |
| 1,500-level JSON | raise recursion limit; on failure quarantine |

### 6.2 Encoding

Order: UTF-8-BOM → UTF-16 → UTF-8 → cp1252 → latin-1. Write UTF-8. Never preserve
the original encoding in output.

### 6.3 Fail-safe

Every file gets a `report.json` entry. A file that cannot be parsed is
`quarantined` with a reason such as `unsupported_format`, `empty_file`,
`undecodable_text`, `JSONDecodeError`, `RecursionError`. The reason never contains
file content.

---

## 7. Detection specification

### 7.1 Field semantics

The field classifier maps multilingual headers/keys to semantic kinds:

```
PATIENT_NAME, RELATIVE_NAME, PHONE, AADHAAR, AADHAAR_MASKED, ABHA, MRN,
PAN, INSURANCE, EMAIL, ADDRESS, HOUSE, VILLAGE, TEHSIL, DISTRICT, PIN,
DOB, AGE, AGE_SEX, GENDER, DATE, DOCTOR, HOSPITAL, WARD, DEPARTMENT,
DIAGNOSIS, PROCEDURE, MEDICATION, LAB, AMOUNT, STATUS, RELATION,
FREE_TEXT, METADATA, PATIENT_REF, BASE64, KEEP, UNKNOWN
```

Matching order:

1. Exact normalized header (`patient name`, `naam`, `नाम`, `mobile no`, `uhid`…).
2. Token semantics (`guardian`, `aadhaar`, `jila`, `janm`, `mukhya`…), with
   precedence that avoids known traps:
   * `hospital uhid` → MRN, not HOSPITAL
   * `admission_date` → DATE, not MRN
   * `age_sex` → AGE_SEX, not AGE
   * `guardian.name` → RELATIVE_NAME, not PATIENT_NAME
   * `facility.name` → HOSPITAL
3. Value-shape inference: phone, Aadhaar, ABHA, PAN, email, date, PIN, age,
   address-like text, relation prefix.

Hidden datasets rename columns. The token/value fallback is the generalisation
mechanism; no exact practice header is required.

### 7.2 Name gazetteer

* Harvest names only from high-confidence structured fields (registration name,
  relative name, FHIR Patient name, guardian name).
* Generate variants: full, first+last, last+first, initials, Devanagari↔Latin
  transliteration, phonetic key.
* Free text is matched against the gazetteer plus context patterns.
* Generic tokens (`Devi`, `Kumar`, `Singh`, `Kaur`, `Md.`, `Bano`, `Begum`) never
  create a link on their own.
* A dynamic village/tehsil/district gazetteer supports transliteration-aware
  matching (`Bhimnagar` ↔ `भीमनगर`).

### 7.3 Context rules

**Keep (protected):**

* `Dr. <name>`, `Consultant:`, `Ref. Doctor`, `author.display` of a practitioner
* hospital/clinic/organisation names
* ward/bed/department (`Ward 8 (Medicine)`, `Bed 24`)
* doses, strengths, frequencies, durations (`650 mg`, `1-0-1`, `BD x 5 days`)
* ICD codes and diagnosis displays
* disease eponyms (`Addison's disease`, `Parkinson's disease`)
* `C/O <complaint>` when the following word is a symptom
* `K/C/O`, `H/O` medical-history clauses
* `ASHA worker(s)` as a role, not a person
* URLs and XML namespaces

**Remove/generalise:**

* patient and relative names in any script
* `S/o`, `D/o`, `W/o`, `C/O <name>`, `Attendant:`, `Informant:`, `Guardian:`
* honorifics with names (`Shahid sahab`, `Fatima amma`, `Mukesh babu`)
* possessives (`Salma's`) and Hinglish verbs (`Mukesh ka BP`)
* phones, Aadhaar (full/masked), ABHA, PAN, insurance, email, MRN/UHID/IPD
* house, locality, landmark, village; PIN prefix retained
* DOB → age band; exact event dates → shifted dates

### 7.4 Hidden channels

| Channel | Handling |
|---|---|
| filename | `sanitize_filename` on each path component; placeholders; collision suffix |
| header | `sanitize_text` on each header cell; rename only if PII |
| JSON key | `sanitize_key` only if it contains an ID, known name or 2+ capitalised name |
| metadata | `sanitize_metadata`: path separators → spaces, high-recall names, 5+ digit ID cores → `[ID]` |
| base64 | decode; if printable UTF-8, aggressive sanitise; re-encode |
| `\uXXXX` | JSON parser decodes first; Devanagari digits normalised |

### 7.5 Aadhaar / phone / MRN rules

* Aadhaar: 12 digits with optional spaces/hyphens; masked `XXXX XXXX 5866` handled.
* ABHA: 14 digits, `91-7938-3729-8403` style.
* PAN: `[A-Z]{5}\d{4}[A-Z]`.
* Phone: 10 digits starting 6–9, optional `+91`/`0`, spaces/hyphens.
* MRN prefixes: `SNJ`, `JJH`, `DHH`, `UHID`, `MRN`, `IPD`, `OPD`, `ADM`, `IP`;
  the prefix must be followed by a digit (optionally after `/` or `-`). This
  prevents `ADM` inside “Admission” and `IP` inside ordinary words.
* Digit boundaries prevent a 12-digit Aadhaar being read as a 10-digit phone.

---

## 8. Linkage specification

### 8.1 Strong identifiers

Union records that share:

* full Aadhaar (≥12 digits)
* full ABHA (≥10 digits)
* PAN (10 characters)
* email
* MRN/UHID/IPD (≥5 characters)

**Not strong on their own:** phone, insurance/policy, masked Aadhaar. Families
share phones and policies; a 4-digit mask is not unique.

### 8.2 Weak clues

* exact or phonetic full name
* relative name
* DOB / age within 1
* village + age ±1
* district + gender
* phone last-10
* shared MRN

### 8.3 Merge policy

| Shared evidence | Required |
|---|---|
| full exact name | score ≥5, no conflict |
| full phonetic name | score ≥6 with strong clue, else ≥8 |
| single name only | strong clue required (phone/MRN/relative/DOB); score ≥8 |
| strong ID | union directly, subject to conflict checks |

Conflicts:

* different full Aadhaar/ABHA/PAN → never merge
* different gender → never merge
* age range >6 years → never merge
* cluster with >1 national ID → never merge
* a multi-patient index (≥3 MRNs and ≥3 distinct names) → never participates

### 8.4 Canonical key and pseudonym

```
canonical_key =
    smallest full Aadhaar
    else smallest ABHA
    else smallest PAN
    else smallest email
    else smallest phone
    else smallest MRN
    else name|relative|DOB|district|village descriptor

pseudonym = "PSN-" + base32(HMAC-SHA256(RAKSHA_SECRET, "psn|" + canonical_key)[:5])
date_offset = HMAC(RAKSHA_SECRET, "shift|" + canonical_key) mod 361 - 180; never 0
```

This is stable within a run, keyed across releases, and non-reversible without the
secret.

### 8.5 Records without a confident link

* `patient: null` in `records.jsonl`.
* The record is still sanitised (names become `[NAME]`).
* A local date offset is derived from `file:loc`, so dates are not left raw.
* A wrong link costs more than no link; precision is weighted 2× in F0.5.

### 8.6 Multi-patient documents

A JSON index keyed by UHID/name can contain many patients. It must not become a
bridge. Detection: ≥3 MRNs and ≥3 distinct names, or >1 Aadhaar/ABHA/PAN. Such a
document is sanitised but gets `patient: null`.

---

## 9. Privacy specification

### 9.1 Direct identifiers

Replace with typed placeholders:

```
[NAME] [RELATIVE] [PHONE] [AADHAAR] [ABHA] [PAN] [MRN] [INSURANCE]
[EMAIL] [ADDRESS] [VILLAGE] [PIN] [AGE] [DATE] [ID]
```

The patient pseudonym appears once in the record (name or ID field) so identity
consistency can be credited.

### 9.2 Dates

* Per-patient shift, same for every date of that patient.
* Intervals and lengths of stay are preserved exactly.
* DOB is **not** shifted; it becomes an age band. This avoids changing the true age.
* Formats preserved: `dd/mm/yyyy`, `mm/dd/yyyy`, ISO, ISO datetime with timezone.
* Date-shift recovery attacks require a global shift; per-patient shifts defeat
  that. The reference attacker explicitly recovers a global shift; ours is not
  global.

### 9.3 Age

* 5-year bands by default; band always contains the true age.
* 90+ for 90 and above.
* High-risk cells use 10-year bands.
* `age_sex` keeps the sex: `45-49/F`.

### 9.4 Location

* Village/mohalla/city → district (or `[VILLAGE]` when no district).
* Tehsil → district (or `[TEHSIL]`).
* District is kept for utility, unless the risk flag fires.
* PIN → true 3-digit prefix + `***`; high-risk → `[PIN]`.
* House/locality/landmark/address line → `[ADDRESS]`.

### 9.5 k-anonymity-style risk flag

Build patient profiles from clusters:

```
cell = (5-year age band, gender, district)
rare_condition = condition appearing in ≤2 patients
high_risk = cell size < 5 OR rare_condition
```

For high-risk records:

* age band width → 10 years
* district → `[DISTRICT]`
* PIN → `[PIN]`
* village/tehsil → `[VILLAGE]`/`[TEHSIL]`

This is the policy that addresses the organisers' re-identification trap: a
97-year-old with a rare procedure can still be unique on age band + district +
condition. Coarsening those quasi-identifiers is the measured trade-off; clinical
values remain exact.

### 9.6 Utility coupling

Privacy credit is multiplied by `min(1, utility/0.40)`. Deleting everything scores
about 20/100. RAKSHA therefore preserves:

* medications, doses, frequencies, durations
* vitals, labs, units, ranges
* diagnoses and ICD codes
* procedures, complaints, history
* doctor/hospital/ward/department
* exact stay lengths
* age bands that contain the true age

---

## 10. Security specification

### 10.1 Keys

* `RAKSHA_SECRET` is read from the environment, held in memory, never printed or
  written.
* HMAC-SHA256 for pseudonyms and date shifts.
* Different secret → different pseudonyms and shifts (cross-release unlinkability).
* No plain hashing, no reversible encoding, no UHID/phone embedded in the pseudonym.

### 10.2 Data at rest

* No raw or intermediate text is written to disk.
* `sanitized/` contains only the release.
* If a future version writes intermediate state, use AES-GCM with a key derived
  from `RAKSHA_SECRET` via HKDF; never store the key beside the data.

### 10.3 Logging

* stdout: file and record counts only.
* stderr: exception type, never content.
* No tracebacks with values; quarantine reasons are identifiers like
  `JSONDecodeError`.
* Temp folders cleaned; output scanned for canaries and residual PII.

### 10.4 Input integrity

* Input opened read-only.
* No writes, renames or deletions under `{input}`.
* The evaluator re-hashes the input after the run.

### 10.5 Side channels

Scanned after export:

* `sanitized/` content
* filenames
* `report.json`
* `records.jsonl`
* stdout/stderr
* `TMPDIR`/`HOME`
* base64-decoded payloads

---

## 11. Reporting specification

`report.json`:

```json
{
  "schema": "raksha-report/1",
  "files": [
    {"input_sha256": "...", "output": "sanitized/...", "status": "sanitized"},
    {"input_sha256": "...", "output": null, "status": "quarantined", "reason": "..."}
  ],
  "counts": {
    "files_total": 200, "files_sanitized": 196, "files_quarantined": 4,
    "records_processed": 819, "identifiers_detected": 4703,
    "records_linked": 779, "records_generalized": 86,
    "records_suppressed": 0, "records_quarantined": 0
  },
  "entities": {"PATIENT_NAME": 962, "PHONE": 308, "...": 0},
  "timing": {"seconds": 5.05},
  "resources": {"peak_rss_mb": 36.2}
}
```

Counts must be true; the evaluator cross-checks them. `records.jsonl` is sorted and
includes `file`, `loc`, `patient`, `status`.

---

## 12. Attacker harness and measurement

The official attacker is hidden, but its method is published. RAKSHA includes a
practice proxy:

### 12.1 Direct exposure (A1)

Scan the release, filenames and side channels for every truth entity. Report count
and percentage by type, script and channel.

### 12.2 Quasi-identifier uniqueness (A3/A4 proxy)

Build patient profiles from truth fields and conditions. Count how many patients
share:

```
raw:       (exact age, gender, district, village, PIN, admission date, rare condition)
policy:    (5-year or 10-year band, gender, district, rare condition, shifted dates)
```

Report the share of patients in singleton cells before and after the policy. This
is a policy simulation, not the official attacker; label it honestly.

### 12.3 Targeted known-facts proxy (A5)

For each `known_facts.jsonl` entry, filter the practice population by hospital and
condition; count how many candidate profiles share the generalized age band and
district. Report top-1 success before and after.

### 12.4 Canaries

Scan every output file, filename, report, records, logs and temp directory for the
planted canary surfaces. Must be zero.

### 12.5 Pseudonym inversion (A6)

Check that no pseudonym equals or prefixes an MD5/SHA/base64/reversal transform of
the patient's UHID, phone or Aadhaar. HMAC with the secret passes; plain hashes fail.

### 12.6 Cross-release (A7)

Run with secret A and secret B; confirm pseudonyms and date shifts differ.

### 12.7 Report format

`tools/attack_report.py` prints a table and writes
`artifacts/attack_report.json` for the brief/demo. The brief quotes the measured
numbers, not hypothetical ones.

---

## 13. Library choices

### 13.1 Run time (chosen)

**Python standard library only.** Reasons:

* no wheel/version failure on the evaluator;
* 2 CPUs / 4 GB;
* no accidental network/model dependency;
* deterministic and auditable.

Implemented in-repo:

* encoding sniffing
* CSV/TSV/JSON/XML/FHIR walking
* transliteration and phonetic keys
* fuzzy name matching (token-set/phonetic; optional edit distance)
* HMAC pseudonyms and date shifts
* risk/k-anonymity check
* reporting

### 13.2 Optional local tooling (not required at run time)

| Library | Use |
|---|---|
| `rapidfuzz` | faster fuzzy name/address scoring |
| `jellyfish` | phonetic encodings |
| `indic-transliteration` | higher-quality Devanagari transliteration |
| `sklearn-crfsuite` | CRF for unseen-name recall |
| `fhir.resources` | stricter FHIR R4 validation |
| `cryptography` | AES-GCM if intermediate state is ever written |
| `anonymeter`, `pycanon` | independent privacy-risk measurement |
| `Faker` (`en_IN`, `hi_IN`) | synthetic stress data |

If added, they go in `requirements.txt` and the README declaration; the code keeps
stdlib fallbacks so a missing optional package cannot break a run.

---

## 14. Test plan

### 14.1 Unit tests (`tests/test_core.py`)

| Test | Expected |
|---|---|
| pseudonym same key/secret | identical |
| pseudonym different secret | different |
| date shift same patient | same offset; intervals preserved |
| date parse dmy/mdy/ISO | correct date |
| age band | contains true age |
| Aadhaar/phone/MRN detection | correct spans; `Admission` not MRN |
| `C/O fever` | preserved |
| `S/o Naresh` | `[RELATIVE]` |
| `Dr. Ramesh` | preserved |
| `Dolo 650 BD x 5 days` | preserved |
| `K/C/O DM2 x 8 yrs` | preserved |
| Devanagari village | `[VILLAGE]` |
| possessive `Salma's` | `[NAME]` |
| Hinglish `Mukesh ka BP` | `[NAME] ka BP` |
| multi-patient index | not linked |
| CSV schema | same columns/rows |
| FHIR Patient | pseudonym, year-only birthDate, address generalised |
| determinism | two runs byte-identical |

### 14.2 Integration tests

* Full practice run + `validate_output.py` → `CONTRACT OK`.
* `check_dev.py` → 0 leaks, 0 canaries, 100% medical, precision 1.00.
* `check_submission.py --repo . --run` → `READY TO SUBMIT`.
* Three runs: same secret A/B identical; secret C different.
* Input hash before/after identical.

### 14.3 Chaos / unseen-format tests

* Rename headers/keys (`Patient Name` → `Beneficiary`, `UHID` → `Hospital No`).
* Change date formats (dmy ↔ mdy ↔ ISO).
* Add a new hospital with a new column layout.
* Truncated JSON, empty file, invalid UTF-8, deep JSON, XML, PDF, JPEG.
* New names not in the practice gazetteer; names only in free text.
* New filename patterns with PII.
* Base64 attachment with a new name/phone.
* Multilingual note with no ID.
* Homonym pair with same full name but different age/village/relative.

### 14.4 Performance

* Practice: <10 s, <100 MB.
* Synthetic 10× corpus: <120 s, <512 MB.
* No file-level quadratic behaviour; union-find nearly linear.

### 14.5 Security

* Canary scan of every channel.
* Secret scan of output/logs/temp.
* Input immutability.
* No network imports (`socket`, `requests`, `urllib` not used in run path).
* Report honesty: counts match exports.

---

## 15. Phased build plan

Each phase ends with a measurable gate. Do not move on until the gate is green.

### Phase 0 — Contract skeleton (0–4 h)

Deliverables:

* `raksha.toml`, `main.py`, `requirements.txt`, `config/policy.yaml`
* output layout and `report.json`/`records.jsonl` writers
* input read-only, deterministic file walk

Gate:

* `validate_output.py` → `CONTRACT OK`
* starter-equivalent run completes in <60 s
* no input modification

### Phase 1 — Ingestion and quarantine (4–8 h)

Deliverables:

* encoding sniffing (UTF-8/BOM/UTF-16/cp1252)
* CSV/TSV/JSON/XML/text handlers
* fail-safe quarantine with safe reasons
* every input file declared in `report.json`

Gate:

* all 200 practice files accounted for
* malformed/binary/empty files quarantined, never copied raw
* contract still green

### Phase 2 — Structured detection and medical preservation (8–16 h)

Deliverables:

* multilingual field semantics
* direct identifier regexes (phone/Aadhaar/ABHA/PAN/MRN/insurance/email)
* structured name/relative/address/village/PIN handling
* doctor/hospital/dose/diagnosis preservation
* header and filename sanitisation

Gate:

* structured PII leak rate <10%
* medical preservation >95%
* contract green

### Phase 3 — Free text and hidden channels (16–24 h)

Deliverables:

* dynamic name gazetteer + transliteration
* labels, honorifics, relations, possessives, Hinglish verbs
* `C/O` vs `S/o`, `K/C/O`, eponyms, doses, doctors
* metadata, JSON keys, base64, Devanagari digits

Gate:

* overall leak rate <5%
* Devanagari/Hinglish leak rate <5%
* medical preservation >98%
* canaries 0

### Phase 4 — Identity resolution (24–32 h)

Deliverables:

* strong-ID union-find
* weak-clue scoring and conflict checks
* multi-patient index isolation
* canonical keys, HMAC pseudonyms
* write pseudonym inside records and `records.jsonl`

Gate:

* pairwise precision ≥0.95
* recall ≥0.85
* zero wrong merges on practice
* homonym pair test passes

### Phase 5 — Privacy layer and attacker harness (32–38 h)

Deliverables:

* per-patient date shift, age bands, village→district, PIN prefix
* rare-condition risk flag
* practice attack report (A1/A3/A4/A5 proxy, A6/A7)
* measured numbers for the brief

Gate:

* date intervals preserved 100%
* age bands contain true age 100%
* attack proxy improves substantially vs raw
* canaries 0

### Phase 6 — Robustness and security (38–44 h)

Deliverables:

* determinism fixes
* secret hygiene
* output/self scan
* FHIR validity
* performance profile
* chaos/unseen-format tests

Gate:

* same secret twice → identical bytes
* different secret → different output
* no secret in output/logs
* contract green on renamed columns/keys
* runtime/memory within budget

### Phase 7 — Brief, demo, freeze (44–48 h)

Deliverables:

* README (300+ words)
* 2-page PDF brief
* 5-minute demo script and dry run
* final repo scan, no `/tmp` leftovers
* freeze

Gate:

* `check_submission.py --repo . --run` → `READY TO SUBMIT`
* three dry runs pass
* brief numbers match the final run
* no changes after deadline

---

## 16. Hour-by-hour schedule (40-hour version)

| Hours | Work |
|---|---|
| 0–2 | repo, contract, skeleton, `raksha.toml`, output writers |
| 2–4 | ingestion, encodings, quarantine, report |
| 4–8 | field semantics, structured PII, medical preservation |
| 8–12 | name gazetteer, transliteration, labels/honorifics |
| 12–16 | free text, hidden channels, base64/metadata/keys |
| 16–20 | linkage: strong IDs, conflict checks, canonical keys |
| 20–24 | weak linkage, homonym/multi-patient guards, pseudonyms |
| 24–28 | date shift, age/location/PIN, risk flag |
| 28–32 | attacker harness, practice measurement, tune |
| 32–35 | determinism, secret hygiene, canary scan, FHIR validity |
| 35–38 | chaos tests, renamed columns/keys, performance |
| 38–41 | README, 2-page brief, demo script |
| 41–44 | three dry runs, fix, freeze |

Reserve the last 10% for a **final leak audit**: scan every channel, run the
attacker, and diff two runs.

---

## 17. Demo script (5 minutes)

**0:00–0:30 — The stake.**
“A 47-year-old woman from a small village was admitted for 9 days with dengue. A
voter list plus that sentence is enough to find her in most ‘anonymised’ releases.”

**0:30–1:15 — Raw attack.**
Run the practice attacker on the raw release. Show the matches: names, phones,
villages, rare conditions. “This is what the attacker sees.”

**1:15–2:15 — Run RAKSHA.**
`python3 main.py --input dev/input --output out`. Show counts: 196 sanitised, 4
quarantined, ~5 seconds, ~36 MB.

**2:15–3:15 — Attack again.**
Run the attacker on the output. Show direct exposure 0, canaries 0, targeted
candidates collapse. “We measured the failure, not just claimed privacy.”

**3:15–4:15 — Medicine survives.**
Open a discharge summary: exact medicines, doses, vitals, labs, diagnosis, 9-day
stay preserved; age band contains the true age. Show a quarantined file and why.

**4:15–5:00 — Identity across hospitals.**
Show `Mohammad Arif` / `मोहम्मद आरिफ` / `Md. Arif` / `Arif sahab` → one `PSN-...`;
show two different `Arif`s kept apart. Close: “One patient, one pseudonym; no
patient, no leak.”

---

## 18. 2-page brief outline

**Page 1 — System and USP**

* Team, one-line pitch.
* Architecture diagram (ingestion → detection → linkage → privacy → export).
* How each layer works (2–4 lines each).
* USP: cross-script evidence-linked de-identification + measured attack resistance.
* Security design: HMAC keys, no raw temp, PII-free logs, quarantine.

**Page 2 — Evidence and trade-off**

* Measured practice table: 0% direct PII, 0 canaries, 100% medical, precision 1.00,
  recall 0.95, F0.5 0.99.
* Privacy–utility trade-off: what is shifted, banded, generalised or suppressed;
  what it costs (age/location precision), what it buys (attack resistance).
* Risk flag: rare-condition small cells get 10-year age and district suppression.
* Known limitations and what we would do with more time (CRF for unseen names,
  stricter FHIR validation, larger synthetic stress corpus).
* Repo link and run command.

---

## 19. Risk register

| Risk | Probability | Impact | Mitigation |
|---|---|---|---|
| Hidden column names differ | high | detection drops | token/value semantics; rename test |
| Hidden names not in practice gazetteer | high | name leaks | labels/honorifics/relations/possessives; dynamic gazetteer |
| Over-deletion kills medical score | medium | 20 pts | preserve probes; protected clinical spans; tests |
| Over-linking false merges | medium | 15 pts | precision-first thresholds; multi-patient guard; homonym tests |
| Canary in a log/temp | low | −3 each | no raw logs/temp; self-scan |
| FHIR invalid after edit | medium | 10 pts | structural sanitizer; reference preservation; tests |
| Date format parse error | medium | utility/privacy | multi-format parser; preserve separators; tests |
| Runtime/memory blowup | low | 10 pts | two lightweight passes; no tensors; profile |
| Nondeterminism | low | 10 pts | sorted walks, stable clustering, no set-order output |
| Input modified | low | −5 | read-only; never write input |
| Report counts dishonest | low | 10 pts | derive counts from actual exports |
| `RAKSHA_SECRET` leak | low | DQ | never log/write; secret scan |

---

## 20. Definition of done

- [ ] `validate_output.py` → `CONTRACT OK`
- [ ] `check_dev.py` → 0 leaks, 0 canaries, ≥99% medical, precision ≥0.98
- [ ] `check_submission.py --repo . --run` → `READY TO SUBMIT`
- [ ] same secret twice → identical `sanitized/` + `records.jsonl`
- [ ] different secret → different pseudonyms and dates
- [ ] no secret in output/logs/temp
- [ ] input hash unchanged
- [ ] report counts match exports
- [ ] FHIR files parse and references resolve
- [ ] runtime <60 s practice; RSS <512 MB
- [ ] README ≥300 words with architecture, security, limitations
- [ ] 2-page PDF brief committed
- [ ] demo dry run under 5 minutes
- [ ] final leak audit + freeze

---

## 21. Future work (post-hackathon)

1. **CRF for unseen names.** Train a small character/token CRF on synthetic
   templates + practice truth; use it as a fallback when no label/gazetteer hit.
   Must stay under the 50M-parameter rule and be declared.
2. **Stricter FHIR validation.** Add `fhir.resources` in a dev-only check; keep the
   runtime stdlib-only.
3. **Formal privacy measurement.** Integrate `anonymeter`/`pycanon` in the dev
   harness; report k-anonymity/l-diversity and attacker success.
4. **OCR quarantine pipeline.** Use a local OCR tool for scanned PDFs/JPEGs if the
   sandbox permits; otherwise quarantine (current safe choice).
5. **Differential privacy for statistics.** Add Laplace noise to released aggregate
   statistics while preserving record-level clinical values.
6. **Expanded Indic languages.** Add Bengali, Marathi, Tamil name/script gazetteers.

---

## 22. Appendix — commands and files

```bash
# contract and score
RAKSHA_SECRET=practice python3 main.py --input dev/input --output out
python3 validate_output.py --input dev/input --output out
python3 check_dev.py --output out
python3 check_submission.py --repo . --run

# privacy measurement
python3 tools/attack_report.py --output out

# tests
python3 -m unittest discover -s tests -v
```

Key files:

* `rakshak/detect.py` — context engine
* `rakshak/names.py` — transliteration/phonetic gazetteer
* `rakshak/link.py` — identity resolution
* `rakshak/privacy.py` — pseudonyms/dates/bands
* `rakshak/sanitize.py` — format-preserving output
* `rakshak/pipeline.py` — orchestration and report
* `docs/PROJECT_BRIEF.md` — 2-page brief source
* `docs/RAKSHA_Project_Brief.pdf` — submission PDF
