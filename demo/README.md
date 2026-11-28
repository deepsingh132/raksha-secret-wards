# RAKSHA demo cockpit

A local, dependency-free web UI for the Secret Wards submission. It runs the
real firewall on the organisers' practice set and turns the output into a
five-minute demo:

- **Overview** — the measured scorecard, the six-pass pipeline, and the contract proof.
- **Inspect** — every file side by side: raw dump with PII marked in red, release
  with placeholders and pseudonyms in blue. Filenames that were cleaned are shown
  as a before/after banner.
- **Attacker** — the published attack model as a practice proxy: direct exposure,
  quasi-identifier uniqueness, targeted candidate profiles, inversion, canaries,
  and every hiding place (content, filename, header, JSON key, metadata, base64).
- **Identity** — real clusters from `records.jsonl`: one patient across hospitals
  and scripts, plus homonym pairs that were deliberately kept apart.
- **Policy** — the transformations and their measured privacy–utility trade-off,
  reading the actual `config/policy.yaml`.

The UI is a demo layer only. The submission still runs through
`raksha.toml` → `main.py`; none of this code is imported at evaluation time.

**Hosted demo:** [raksha-secret-wards-896244cbf3f2.herokuapp.com](https://raksha-secret-wards-896244cbf3f2.herokuapp.com)  
Protected by HTTP Basic Auth; credentials are shared with judges separately.

## Run

```bash
cd secret-wards
python3 demo/server.py
# open http://127.0.0.1:8765
```

On first start the server builds a run into `demo/runs/latest` (ignored by git).
The **Run** button re-runs the real pipeline and refreshes every panel.

## Upload your own records

Use **Upload** in the nav or hero, then choose files or a folder. The same
offline pipeline runs on the upload and the release opens in the inspector.

- Up to **50 files / 20 MB** per upload; CSV, TSV, JSON, FHIR, text and XML are
  accepted, and unsupported or malformed files are quarantined. Excel `.xlsx`
  workbooks are converted to one CSV per sheet in the demo layer before the
  pipeline runs.
- Uploads are written to `demo/uploads/<id>/` with a per-upload secret; the
  directory is gitignored. Only the sanitized mirror is written to
  `demo/runs/latest/`.
- The **Back to practice** banner returns to the official practice dataset.
- Custom runs report contract validity, files, records, protected values
  (placeholders + keyed pseudonyms) and pseudonym clusters. The attacker arena,
  truth-based utility and homonym checks are practice-only because the
  organisers' registry and `truth.json` do not exist for an arbitrary upload.
- Use synthetic records only. Raw uploads are kept unencrypted under
  `demo/uploads/` for the before/after view, with a per-upload secret for
  pseudonyms, and old uploads are pruned to the five most recent.

The UI calls `POST /api/upload` with a JSON file list (base64 payloads), and
`POST /api/practice` to reset. `GET /api/file` reads the raw upload for the
before/after view only while that run is current.

The practice kit is expected at `../secret-wards-kit`. Override it if needed:

```bash
python3 demo/server.py \
  --input ../secret-wards-kit/dev/input \
  --truth ../secret-wards-kit/dev/truth/truth.json \
  --kit ../secret-wards-kit \
  --port 8765
```

Useful flags:

| Flag | Meaning |
|---|---|
| `--no-build` | serve the last completed run, never build on startup |
| `--open` | open the browser after the server is up |
| `--host 127.0.0.1` | bind address (keep it on localhost) |
| `--port 8765` | port |
| `--demo-user` / `--demo-password` | HTTP Basic Auth for a shared deployment; also `DEMO_USER` / `DEMO_PASSWORD` |

For a screenshot or a clean URL, add `?static=1` to disable animation and
`?upload=1` to open the upload sheet:

```text
http://127.0.0.1:8765/?static=1#overview
http://127.0.0.1:8765/?static=1&upload=1
```

Heroku deployment is documented in [`../docs/DEPLOY_HEROKU.md`](../docs/DEPLOY_HEROKU.md).

## How it works

```
demo/server.py          stdlib HTTP server + JSON API
  └── POST /api/run     re-runs the current mode
  └── POST /api/practice  rebuilds the official practice run
  └── POST /api/upload  writes an upload and starts a custom run
        ├── demo/xlsx_to_csv.py        Excel workbook -> one CSV per sheet
        ├── demo/build_custom.py       the real firewall on uploaded files
        │     └── main.py
        └── demo/build_demo.py         the practice run
              ├── main.py
              ├── validate_output.py
              ├── check_dev.py
              └── tools/attack_report.py
  └── GET /api/summary  the assembled scorecard, files, clusters, policy
  └── GET /api/file     raw + sanitized text with PII spans for the inspector
  └── GET /api/download returns the sanitized release file as an attachment
demo/static/            index.html, styles.css, app.js (no frameworks)
demo/runs/latest/       generated output, summary.json, attack.json (gitignored)
demo/uploads/           raw uploads + per-upload secret metadata (gitignored)
```

`build_demo.py` also keeps the honest numbers: `check_dev.py` is parsed for the
practice score, `report.json` supplies the run counts, and `records.jsonl` plus
`truth.json` supply the identity clusters and highlight spans. Nothing is
invented for the UI.

## Design notes

- Apple-inspired minimal system: system font stack, 8-pt spacing, hairline
  borders, restrained blue accent, translucent sticky navigation, light/dark mode,
  and reduced-motion support.
- The hero document is a live scan: the line touches each row and swaps the raw
  value to the release value (placeholders, pseudonym, age band), while clinical
  rows keep their value and get a preserved check.
- No webfonts, icon packs, CDNs or build step. It works offline.
- The server binds `127.0.0.1` by default because the inspector intentionally
  serves the synthetic raw input for the before/after demo. Do not expose it on a
  public interface.

## Test

```bash
python3 -m unittest discover -s tests -v
python3 demo/build_demo.py --out /tmp/raksha-demo-run
```

The generated run is checked by the organisers' `validate_output.py` and
`check_dev.py` before the UI is allowed to show a scorecard.
