# 5-minute demo script

**Before the demo**

```bash
rm -rf /tmp/raksha-demo && mkdir -p /tmp/raksha-demo
export RAKSHA_SECRET=practice
python3 main.py --input ../secret-wards-kit/dev/input --output /tmp/raksha-demo
python3 ../secret-wards-kit/validate_output.py --input ../secret-wards-kit/dev/input --output /tmp/raksha-demo
python3 ../secret-wards-kit/check_dev.py --output /tmp/raksha-demo
```

Have three windows ready: (1) raw record, (2) sanitized record, (3) self-check.

---

## 0:00–0:30 — The stake

“A 47-year-old woman from a small village was admitted for 9 days with dengue.
A voter list plus that sentence is enough to find her in most ‘anonymised’
releases. Our job is to make that sentence useless without destroying the
medicine.”

## 0:30–1:15 — The raw attack

Open a raw discharge summary. Point at the name, phone, Aadhaar, village, PIN,
admission/discharge dates and rare diagnosis. Run the practice attacker or show
the raw leak table.

“This is what the attacker sees. Names are the easy part; the quasi-identifiers
are the real problem.”

## 1:15–2:15 — Run the firewall

Run:

```bash
python3 main.py --input dev/input --output /tmp/raksha-demo
```

Show the output:

```
files 200 sanitized 196 quarantined 4 records 819
```

“No network, no GPU, no LLM. About five seconds on the practice set, 36 MB peak.”

## 2:15–3:15 — The attack fails

Run `check_dev.py`. Point at:

* `0 / 3230` personal data pieces visible
* `0 / 4` canaries
* `0` raw copies
* precision `1.00`, recall `0.95`, F0.5 `0.99`

“We measured the failure of the attacker, not just claimed privacy.”

## 3:15–4:15 — The medicine survives

Open the sanitized discharge summary. Show:

* exact medicine, dose, frequency, duration
* exact vitals and labs
* exact diagnosis and ICD code
* 9-day stay still 9 days
* age band contains the true age

“We shifted the dates per patient and generalised the village to the district.
The clinical values are untouched.”

## 4:15–4:30 — Hidden channels

Show a renamed file (`7148988804_report_0047.json` → `[PHONE]_report_0047.json`),
a cleaned `source_path`, a sanitized base64 attachment, and a quarantined PDF.

“PII hides in filenames, metadata, keys and attachments. We clean them or
quarantine the file; we never copy it raw.”

## 4:30–5:00 — Identity across hospitals

Show four records:

```
Mohammad Arif      (Sanjeevani)
मोहम्मद आरिफ       (Jeevan Jyoti)
Md. Arif           (District Hospital)
Arif sahab         (nursing note)
```

All four carry the same `PSN-...`. Then show two different `Arif`s with different
age/village/relative kept apart.

“One patient, one pseudonym. Different people never share one. Remove the patient.
Keep the medicine.”

---

## Q&A prompts to rehearse

**“Why not just delete everything?”**
Deleting everything scores about 20/100 because utility is coupled to privacy and
the research release becomes useless. We preserve clinical values and generalise
only quasi-identifiers.

**“Why not use an LLM?”**
Forbidden by the track, and unnecessary: the hard work is identity resolution and
context, not language generation. Rules, gazetteers and phonetic matching are
auditable and deterministic.

**“How do you avoid merging two people with the same name?”**
Precision-first thresholds, conflict checks on national IDs/gender/age, full-name
or independent-clue requirements, and a multi-patient-index guard. A missed link
costs less than a false merge.

**“What happens on unseen formats?”**
Field semantics use tokens and value shapes, not exact headers; names come from
context labels and a dynamic gazetteer; unknown names in free text have label/
honorific/relation/possessive fallbacks. We deliberately test renamed columns and
keys.

**“What is still weak?”**
Rare names with no label and no structured counterpart; binary attachments; formal
privacy proof. We state these honestly in the brief.
