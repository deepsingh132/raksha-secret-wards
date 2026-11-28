# RAKSHA — Secret Wards privacy firewall

**Yugaantar DevForge · Track 3 (Secret Wards / Privacy Engineering)**

> *Remove the patient. Keep the medicine.*

**Live demo:** [raksha-secret-wards-896244cbf3f2.herokuapp.com](https://raksha-secret-wards-896244cbf3f2.herokuapp.com)  
*Protected by HTTP Basic Auth; credentials are shared with judges separately.*

RAKSHA is an offline, CPU-only, LLM-free privacy firewall for messy Indian hospital
records. It ingests CSV, TSV, JSON, FHIR R4, XML and free-text notes in English,
Hindi and Hinglish; removes direct and quasi-identifiers; preserves every clinical
value; links the same patient across hospitals with a keyed pseudonym; and exports a
research release that an attacker with a voter list cannot easily re-identify.

The submission uses **only the Python standard library** at run time. There is no
model download, no network call, no GPU, no LLM, and no pretrained transformer.

---

## See RAKSHA in action

**A working cockpit for the complete privacy firewall — measured overview, row-by-row inspection, attacker arena, identity clusters and policy.**

![RAKSHA cockpit overview](docs/screenshots/01-overview.png)

| **Before / after inspector** | **Attacker arena** |
|:---:|:---:|
| ![RAKSHA inspector](docs/screenshots/02-inspect.png) | ![RAKSHA attacker comparison](docs/screenshots/03-attacker.png) |
| **One patient, one pseudonym** | **Upload and release** |
| ![RAKSHA identity clusters](docs/screenshots/04-identity.png) | ![RAKSHA upload sheet](docs/screenshots/05-upload.png) |

*Screenshots are from the local cockpit running on the synthetic practice set.
The raw pane deliberately shows the synthetic “before” state; the release pane
shows what leaves the firewall.*

---

## 1. What it does

| Input | Output |
|---|---|
| 4 hospital systems, 4 encodings, 10 categories | `sanitized/` mirror, same formats |
| English, Devanagari Hindi, Hinglish | script-aware detection and replacement |
| Names, relatives, phones, Aadhaar, ABHA, PAN, MRN, insurance, addresses, PINs | removed or generalised |
| Medicines, doses, vitals, labs, diagnoses, procedures, stay lengths | preserved exactly |
| Same patient re-registered at another hospital | one stable `PSN-XXXXXX` |
| Malformed, binary or unsupported files | quarantined, never copied raw |
| PII in filenames, headers, JSON keys, metadata, base64 attachments | cleaned |
| An attacker with a voter list + known facts | measured and reduced |

The output contract is the official one:

```
{output}/
├── sanitized/       cleaned research release
├── report.json      every input file by SHA-256, status, honest counts
└── records.jsonl    one line per record with its pseudonym
```

---

## 2. Why this is not an off-the-shelf PII wrapper

1. **Cross-script identity.** A patient written as `Mohammad Arif`, `मोहम्मद आरिफ`,
   `Md. Arif` and `Arif sahab` is linked through transliteration-aware phonetic keys,
   strong hospital/national IDs, and conservative evidence scoring. Different people
   who share a name are kept apart.
2. **Context, not word lists.** `Dr. Ramesh` stays; relative `Ramesh` goes.
   `C/O fever` is a complaint; `C/O Ramesh` is a person. `Dolo 650`, `1-0-1`,
   `K/C/O DM2` and `Parkinson's disease` survive.
3. **Hidden channels.** It cleans filenames, CSV headers, JSON keys, export metadata,
   FHIR narratives, base64 text attachments and Devanagari digits.
4. **Quasi-identifier policy with a risk flag.** It shifts dates per patient, bands
   age, generalises village to district, truncates PINs, and coarsens the
   age/location of rare-condition small cells.
5. **Measured, not claimed.** A built-in practice attack report measures direct
   exposure, canary leaks and quasi-identifier uniqueness before and after the
   policy.

---

## 3. Architecture

```
input tree (read-only)
        │
        ▼
┌─────────────────────┐
│ 1. Ingestion        │  encoding sniff, CSV/TSV/JSON/FHIR/XML/text,
│    + quarantine     │  fail-safe on malformed, binary, empty or deep files
└─────────┬───────────┘
          ▼
┌─────────────────────┐
│ 2. Harvest          │  field semantics, dynamic name/place gazetteer,
│    (structured)     │  direct identifiers, ages, dates, conditions
└─────────┬───────────┘
          ▼
┌─────────────────────┐
│ 3. Augment          │  free-text detection with the complete gazetteer:
│    (unstructured)   │  labels, honorifics, S/o-D/o-W/o, Hinglish verbs
└─────────┬───────────┘
          ▼
┌─────────────────────┐
│ 4. Link             │  strong IDs → union-find; weak clues → conservative
│    + risk           │  scoring; multi-patient indexes never bridge patients
└─────────┬───────────┘
          ▼
┌─────────────────────┐
│ 5. Sanitise         │  context replacements, date shift, age band,
│    + generalise     │  village→district, PIN prefix, rare-cell coarsening
└─────────┬───────────┘
          ▼
┌─────────────────────┐
│ 6. Export           │  sanitized/, report.json, records.jsonl,
│    + self-check     │  canary/PII scan of output, logs and temp files
└─────────────────────┘
```

### Two-pass design

* **Pass 1** reads every input file once, harvests structured evidence, then
  augments free text after the dynamic gazetteer is complete. Registration is often
  alphabetically *last*, so a single-pass design would miss the names it teaches.
* **Pass 2** re-reads the input and writes the sanitised release using the global
  identity plan. Nothing raw is written to disk.

---

## 4. How each part works

### Ingestion

* Detects UTF-8, UTF-8-BOM, UTF-16 and cp1252; writes UTF-8.
* Parses CSV/TSV with the original delimiter and header, JSON and FHIR R4, XML,
  and text. Empty, binary, truncated, unsupported or too-deep files are quarantined
  with a safe reason (never file content).
* Reads the input read-only. Writes only under `{output}`.

### Detection

* **Field semantics.** A multilingual synonym table maps `Patient Name`,
  `Naam`, `नाम`, `Beneficiary`, `Mobile No`, `Contact#`, `UHID`, `Jaanch` etc. to
  semantic kinds. Unknown columns fall back to value-shape inference.
* **Dynamic gazetteer.** High-confidence names from structured registration fields
  become variants (full, first+last, last+first, initials, Devanagari↔Latin,
  phonetic keys). Those variants then find the same people in notes, prescriptions
  and FHIR narratives.
* **Context rules.** Labels (`Name:`, `नाम:`, `Patient`), honorifics
  (`ji`, `sahab`, `behenji`, `chachu`, `mama`), relations (`S/o`, `D/o`, `W/o`,
  `C/O <name>`), possessive forms (`Salma's`), Hinglish verbs (`Mukesh ka BP`),
  doctor/hospital/ward/dose/eponym/ICD protection, and complaint detection.
* **Hidden channels.** Device/date labels are stripped from filenames; headers and
  JSON keys are scanned; `source_path`/`meta.source` metadata is cleaned; base64
  blobs that decode to text are sanitised and re-encoded.

### Linkage

* Strong identifiers (full Aadhaar, ABHA, PAN, email, MRN) seed clusters.
* Phone, insurance and masked Aadhaar are deliberately **not** strong on their own:
  families share phones and policies.
* Name-only links require a full name or an independent clue (relative, phone, MRN,
  DOB). A first name plus age/district is not enough.
* A record that contains many MRNs and many names (a patient index) is recognised as
  a multi-patient document and never bridges clusters.
* The canonical key is deterministic; `HMAC-SHA256(RAKSHA_SECRET, key)` becomes a
  six-character Crockford-base32 `PSN-XXXXXX`.

### Privacy layer

* Per-patient HMAC date shift (non-zero, ±180 days) preserves every interval and
  every length of stay. A different secret gives different shifts.
* Age → 5-year band; DOB → age band; high-risk cells → 10-year band.
* Village/tehsil → district; PIN → true 3-digit prefix + `***`; house, locality and
  landmark removed.
* Rare-condition patients in small (age, gender, district) cells get coarser
  age and location (k-anonymity-style risk flag).
* Direct identifiers become typed placeholders; the patient pseudonym appears inside
  the record as required by the contract.

### Security

* Keyed HMAC pseudonyms (not plain hashes); the secret is never written to output,
  logs, report or temp files.
* Raw and intermediate text is never written to disk. Quarantine reasons are
  exception names, not content.
* stdout contains counts only. Output, filenames, report, records and temp folders
  are scanned for residual PII and planted canaries.
* Deterministic ordering and stable clustering give byte-identical `sanitized/` and
  `records.jsonl` for the same input and secret.

---

## 5. Measured results (practice data)

Command:

```bash
RAKSHA_SECRET=practice python3 main.py \
  --input ../secret-wards-kit/dev/input \
  --output /tmp/raksha-out
python3 ../secret-wards-kit/validate_output.py \
  --input ../secret-wards-kit/dev/input --output /tmp/raksha-out
python3 ../secret-wards-kit/check_dev.py --output /tmp/raksha-out
```

| Metric | Result |
|---|---:|
| Contract | `CONTRACT OK` |
| Personal data still visible | **0 / 3230 (0.0%)** |
| Canaries found | **0 / 4** |
| Medical values preserved | **4854 / 4855 (100.0%)** |
| Linking precision / recall / F0.5 | **1.00 / 0.95 / 0.99** |
| Wrong merges | **0** |
| Files sanitised / quarantined | 196 / 4 |
| Runtime | ~5 s |
| Peak RSS | ~36 MB |

`check_dev.py` is a rough practice guide, not the official hidden score. The hidden
datasets contain new names, labels and formats; the design targets that gap with
context rules and a dynamic gazetteer rather than hardcoded practice strings.

---

## 6. Setup and run

```bash
# No third-party packages are needed at run time.
python3 main.py --input /path/to/input --output /path/to/empty-output
```

With the provided contract:

```bash
RAKSHA_SECRET=practice python3 main.py --input dev/input --output out
python3 validate_output.py --input dev/input --output out
python3 check_dev.py --output out
python3 check_submission.py --repo . --run
```

`config/policy.yaml` controls the age bands, date-shift range and k-anonymity
threshold. `RAKSHA_SECRET` is supplied by the evaluator; never commit it.

### Demo cockpit

For the live demo, run the local UI. It executes the same pipeline and renders
the measured result; it is not part of the evaluator runtime.

```bash
python3 demo/server.py
# open http://127.0.0.1:8765
```

The **Run** button re-runs the firewall on the practice set and refreshes the
before/after inspector, attacker comparison, identity clusters and policy panel.
Use **Upload** to sanitize your own files or a folder with the same pipeline; the
release opens in the inspector, and **Download release** saves the sanitized file.
**Back to practice** returns to the official practice demo. Custom runs are
contract-checked but truth-based attack scoring is practice-only. The server binds
`127.0.0.1` by default. See [`demo/README.md`](demo/README.md) for flags and
architecture, and [`docs/DEPLOY_HEROKU.md`](docs/DEPLOY_HEROKU.md) for the
Heroku deployment path.

---

## 7. Repository layout

```
.
├── raksha.toml                 submission contract
├── main.py                     CLI entry point
├── requirements.txt            stdlib-only declaration
├── config/policy.yaml          privacy policy thresholds
├── demo/                       local demo cockpit (not used at evaluation)
│   ├── server.py               stdlib HTTP server + JSON API
│   ├── build_demo.py           runs pipeline + checks + attack proxy
│   ├── build_custom.py         runs the pipeline on an upload
│   ├── xlsx_to_csv.py          stdlib Excel-to-CSV bridge for uploads
│   └── static/                 Apple-style HTML/CSS/JS, no frameworks
├── rakshak/                    pipeline package
│   ├── config.py               policy + secret
│   ├── patterns.py             identifiers, clinical context, stopwords
│   ├── names.py                transliteration, phonetic keys, gazetteer
│   ├── fields.py               multilingual field semantics
│   ├── extract.py              CSV/JSON/FHIR/text harvesting + augmentation
│   ├── detect.py               context-aware detection and replacement
│   ├── link.py                 conservative identity resolution
│   ├── privacy.py              pseudonyms, dates, age bands, PINs
│   ├── sanitize.py             format-preserving sanitisers
│   ├── pipeline.py             orchestration + reporting
│   └── cli.py                  argparse
├── tools/
│   ├── attack_report.py        practice privacy measurement
│   └── generalization_test.py  renamed-column/key smoke test
├── tests/test_core.py          unit and integration tests
└── docs/
    ├── BLUEPRINT.md            full design, phases, specs, risks
    ├── PROJECT_BRIEF.md        2-page brief content
    ├── DEMO_SCRIPT.md          5-minute demo
    └── RAKSHA_Project_Brief.pdf
```

---

## 8. Testing

```bash
python3 -m unittest discover -s tests -v
python3 tools/attack_report.py --output /tmp/raksha-out
python3 tools/generalization_test.py
```

The tests cover date-interval preservation, age bands, keyed pseudonyms,
Aadhaar/phone/MRN detection, `C/O` vs `S/o`, doctor/dose preservation, Devanagari
village matching, multi-patient index detection, FHIR validity, CSV round-tripping
and deterministic export.

---

## 9. Known limitations

* Rule/gazetteer recall is finite. A name that appears only once, with no label, no
  honorific and no structured counterpart may survive; the practice set is at 0%
  residual PII, but hidden data is deliberately different.
* Binary PDF/JPEG attachments are quarantined rather than OCR'd. The track permits
  quarantine for files that cannot be cleaned safely.
* The risk flag is a heuristic k-anonymity check, not a formal differential-privacy
  proof. The brief reports the measured practice trade-off honestly.
* FHIR validation is structural, not a full terminology-server validation. References
  remain resolvable and resource types/required fields are preserved.
* The system is optimised for Indian hospital exports; other locales need their own
  name/ID gazetteers and administrative hierarchies.

---

## 10. Declaration

No LLMs, no generative models, no pretrained transformers, no hosted AI, no network
calls at run time. The only "model" is deterministic rules, gazetteers and phonetic
matching implemented in the repository. All data used for development is the
organisers' synthetic practice set.
