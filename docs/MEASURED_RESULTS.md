# Measured results — practice dataset

All commands below were run against the organisers' practice data
(`secret-wards-kit/dev/input`). The hidden datasets are different; these numbers
are a development signal, not a guarantee.

---

## 1. Contract and self-check

```bash
rm -rf /tmp/raksha-final && mkdir -p /tmp/raksha-final
RAKSHA_SECRET=practice python3 main.py \
  --input ../secret-wards-kit/dev/input --output /tmp/raksha-final
python3 ../secret-wards-kit/validate_output.py \
  --input ../secret-wards-kit/dev/input --output /tmp/raksha-final
python3 ../secret-wards-kit/check_dev.py --output /tmp/raksha-final
```

Observed:

| Metric | Result |
|---|---:|
| Contract | `CONTRACT OK` |
| Files total / sanitised / quarantined | 200 / 196 / 4 |
| Records processed | 819 |
| Identifiers detected | 4,608 |
| Records linked | 778 |
| Records generalised | 86 |
| Personal data still visible | **0 / 3230 (0.0%)** |
| Canaries found | **0 / 4** |
| Medical values preserved | **4854 / 4855 (100.0%)** |
| Linking precision / recall / F0.5 | **1.00 / 0.95 / 0.99** |
| Wrong merges | **0** |
| Raw copies | **0** |
| Runtime | **~5 s** |
| Peak RSS | **~36 MB** |

The only missing preserve probe is one `district` field (`Rae Bareli`) on a
high-risk record that was deliberately coarsened to `[DISTRICT]`. This is the
privacy–utility trade-off described in the brief.

---

## 2. Determinism and secret keying

```bash
python3 ../secret-wards-kit/check_submission.py --repo . --run
```

Observed:

```
✅ exit code 0 in 5.1s
✅ output contract: CONTRACT OK
✅ same secret twice → identical sanitized/ and records.jsonl
✅ different secret → different output (pseudonyms / date shifts are keyed)
✅ RAKSHA_SECRET is never written to output or logs
✅ input folder left unchanged
READY TO SUBMIT
```

---

## 3. Privacy proxy

```bash
python3 tools/attack_report.py --output /tmp/raksha-final
```

Observed:

| Proxy | Raw | After RAKSHA |
|---|---:|---:|
| Direct exposure | 100% | **0.0%** |
| Canary leaks | 4 / 4 | **0 / 4** |
| Quasi-identifier singleton cells | 48 / 48 (100%) | **12 / 48 (25%)** |
| Targeted known-fact top-1 | 9 / 9 | **6 / 9** |
| Pseudonym inversion | — | **0** |

The targeted proxy is deliberately conservative: it ignores the per-patient date
shifts and uses condition + age/gender/district only. The official A5 attacker also
uses visit dates and length of stay; per-patient shifts are designed to defeat
global-shift recovery. The proxy is a development signal, not the official score.

---

## 4. Generalisation smoke test

```bash
python3 tools/generalization_test.py
```

This copies the practice input, renames clinical headers and JSON keys to unseen
synonyms (`Patient Name` → `Beneficiary Full Name`, `UHID` → `Hospital Record No`,
`visits` → `encounters`, `patient_ref` → `subject_ref`, `mobile` → `contact_no`,
`village` → `gram_panchayat`, `district` → `zila`, `doctor` → `physician`, etc.),
changes free-text labels, then runs the firewall.

Observed:

```json
{
  "contract_ok": true,
  "leaks": 0,
  "canaries": 0,
  "files_total": 200,
  "files_sanitized": 196,
  "runtime_s": 5.0,
  "peak_rss_mb": 48.0
}
```

This is the intended hidden-data behaviour: context and value shapes survive
renamed labels.

---

## 5. Unit tests

```bash
python3 -m unittest discover -s tests -v
```

Observed: **15 tests, OK**. Coverage includes keyed pseudonyms, date-interval
preservation, age bands, multi-date parsing, `C/O` vs `S/o`, doctor/dose
preservation, Aadhaar/phone detection, MRN vs “Admission”, Devanagari village
matching, possessives, Hinglish verbs, FHIR Patient sanitisation, deterministic
pipeline output and CSV round-tripping.

---

## 6. Interpreting the numbers honestly

* The practice self-check is a rough guide; the official evaluator uses three
  hidden datasets and an automated attacker.
* The hidden data has new names, labels and formats. The renamed-key test is the
  closest local proxy; it remains contract-clean and leak-free.
* The privacy proxy is not the official attacker. It is included so the team can
  measure the effect of the policy instead of claiming privacy without evidence.
* Binary PDF/JPEG attachments are quarantined, not OCR'd. The track permits safe
  quarantine.
