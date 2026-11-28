# Deploying the RAKSHA cockpit on Heroku

This guide deploys the **demo cockpit** only. The hackathon evaluator still runs
`raksha.toml` → `main.py` and does not use Heroku.

## Current deployment

| Item | Value |
|---|---|
| App | `raksha-secret-wards` |
| Region | `eu` |
| Dyno | Basic (512 MB) |
| URL | https://raksha.mandeep.app |
| Heroku URL | https://raksha-secret-wards-896244cbf3f2.herokuapp.com |
| Custom domain | `raksha.mandeep.app` → `vascular-stoat-2fk1cuc3wtml2kyx4vkpcpyo.herokudns.com` |
| DNS | Name.com, CNAME `raksha`, TTL 300 |
| Auth | HTTP Basic Auth (`DEMO_USER` / `DEMO_PASSWORD` config vars) |

The running app is on the practice set. The 55,500-row demo needs a Standard-2X
dyno; see the sizing table below.

## What is already wired

| File | Purpose |
|---|---|
| `Procfile` | Starts the stdlib cockpit on Heroku's `$PORT` with the kit paths |
| `bin/post_compile` | Fetches the organiser kit into `/app/secret-wards-kit` at build time |
| `demo/server.py` | Serves the UI/API; supports `DEMO_USER` / `DEMO_PASSWORD` basic auth |
| `demo/runs/`, `demo/uploads/` | Ephemeral runtime data; gitignored |

The server binds `0.0.0.0` only through the Procfile. It defaults to
`127.0.0.1` locally.

## 1. Create the app

Through the Heroku dashboard:

1. **New → Create new app**
2. Name: `raksha-secret-wards` (or your own)
3. Region: `eu` (or `us`)
4. Deploy → GitHub → connect `deepsingh132/raksha-secret-wards`
5. Enable automatic deploys from `master`

Or with the CLI after `heroku login`:

```bash
heroku create raksha-secret-wards --region eu
heroku stack:set heroku-24
git push heroku master
```

## 2. Set auth and runtime config

The UI serves raw input in the before/after inspector. Do not leave it public
without a password.

```bash
heroku config:set \
  DEMO_USER=raksha \
  DEMO_PASSWORD='choose-a-long-random-password' \
  --app raksha-secret-wards
```

The browser will prompt for HTTP Basic Auth. `/api/health` stays public for
platform health checks.

Optional:

```bash
heroku config:set DEMO_PASSWORD='...' --app raksha-secret-wards
heroku ps:scale web=1 --app raksha-secret-wards
```

## 3. Pick a dyno

| Demo | Recommended dyno | Why |
|---|---|---|
| Practice set + small uploads | **Basic** (512 MB) | Practice peak is ~37 MB |
| The 55,500-row CSV | **Standard-2X** (1 GB) | That run peaked at ~546 MB |
| Only a few small files | Basic | Cheapest, but sleeps after inactivity |

For a public judging link, a Standard dyno avoids cold-start delays. Check your
student credit in the Heroku dashboard before choosing.

## 4. What happens on boot

1. Heroku builds the slug and runs `bin/post_compile`.
2. The kit is cloned to `/app/secret-wards-kit` (no `.git`).
3. `demo/server.py` gets `--kit`, `--input` and `--truth` pointing into that kit.
4. If `demo/runs/latest/summary.json` is missing, the server rebuilds the
   practice run automatically.

The dyno filesystem is **ephemeral**. Uploads and generated runs disappear on
restart, which is the safer default for patient-like data.

## 5. Test the deployment

```bash
curl -i https://<app>.herokuapp.com/api/health
curl -u raksha:<password> -I https://<app>.herokuapp.com/
curl -u raksha:<password> https://<app>.herokuapp.com/api/summary
heroku logs --tail --app <app>
```

In the UI:

1. Open the app and sign in.
2. Confirm the practice scorecard and inspect a discharge note.
3. Upload a small text/CSV file and download the release.
4. Click **Back to practice**.

## 6. Limits and caveats

- Heroku's router has a **30-second request timeout**. `/api/upload` returns
  `202` immediately and the build runs in a background thread, so long
  sanitisation is not tied to the upload request.
- The upload payload is JSON + base64; keep the browser limit at **20 MB** and
  use **one web dyno**. For Basic, consider a smaller cap.
- A single web dyno handles both the UI and the pipeline subprocess. Do not use
  multiple workers; they each have separate in-memory state.
- Raw uploads and the before/after viewer are protected by basic auth. For a
  public portfolio demo, use **synthetic data only** or put Cloudflare Access in
  front and disable uploads.
- The 55,500-row upload took about **93 seconds** and **546 MB**; size the dyno
  for that only if you plan to demo it.
- A dyno restart loses uploads/releases. That is intentional and safer than
  persistent raw patient data.

## 7. Rollback

```bash
heroku releases --app <app>
heroku rollback v<N> --app <app>
```

Or redeploy the previous commit from GitHub.

## 8. If the kit clone fails at build

The build network must be able to reach GitHub. If not, vendor the required kit
files into the image/repo, or set `KIT_REPO_URL` and update
`bin/post_compile`. At minimum, custom uploads need the kit's
`validate_output.py`; the full practice demo also needs `dev/` and the attacker
harness.
