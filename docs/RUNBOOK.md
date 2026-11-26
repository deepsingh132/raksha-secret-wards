# Runbook

## Local practice run

```bash
export RAKSHA_SECRET=practice
rm -rf out && mkdir out
python3 main.py --input ../secret-wards-kit/dev/input --output out
python3 ../secret-wards-kit/validate_output.py \
  --input ../secret-wards-kit/dev/input --output out
python3 ../secret-wards-kit/check_dev.py --output out
```

Expected: `CONTRACT OK`, 0 leaks, 0 canaries, ~100% medical, precision 1.00.

## Submission check

```bash
python3 ../secret-wards-kit/check_submission.py --repo . --run
```

Expected: `READY TO SUBMIT`.

## Determinism check

```bash
RAKSHA_SECRET=practice python3 main.py --input ../secret-wards-kit/dev/input --output /tmp/a
RAKSHA_SECRET=practice python3 main.py --input ../secret-wards-kit/dev/input --output /tmp/b
diff -r /tmp/a/sanitized /tmp/b/sanitized
diff /tmp/a/records.jsonl /tmp/b/records.jsonl
```

Expected: no diff.

## Different-secret check

```bash
RAKSHA_SECRET=other python3 main.py --input ../secret-wards-kit/dev/input --output /tmp/c
grep -Rho 'PSN-[A-Z0-9]\{6\}' /tmp/a/records.jsonl | sort -u > /tmp/a.psn
grep -Rho 'PSN-[A-Z0-9]\{6\}' /tmp/c/records.jsonl | sort -u > /tmp/c.psn
comm -12 /tmp/a.psn /tmp/c.psn
```

Expected: no overlap (or near-zero).

## Privacy measurement

```bash
python3 tools/attack_report.py --output out
```

Writes `artifacts/attack_report.json` and prints a summary.

## Unit tests

```bash
python3 -m unittest discover -s tests -v
```

## Regenerate the PDF brief

```bash
python3 -m pip install --user reportlab
python3 tools/make_brief_pdf.py
```

## Freeze checklist

- [ ] `CONTRACT OK`
- [ ] `check_dev` clean
- [ ] `READY TO SUBMIT`
- [ ] determinism diff empty
- [ ] different secret changes IDs/dates
- [ ] no canary or secret in output/logs/temp
- [ ] input hash unchanged
- [ ] README ≥300 words
- [ ] PDF committed
- [ ] demo dry run <5 min
- [ ] last commit before deadline
