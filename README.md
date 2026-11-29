# Alertr

Finds and ranks new PubMed papers that match a plain-English question.

## Setup

You need Python 3.13+ and [uv](https://docs.astral.sh/uv/).

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh   # install uv (macOS/Linux)
uv sync                                           # install dependencies
```

## Run the tests

```sh
uv run pytest
cd frontend && npm test   # frontend tests; needs Node 22.18+
```

## Get the data

The data isn't in the repo (it's a few hundred MB) Either run the scripts below or ask Eric for the files.

```sh
cd src
uv run scripts/collect_mesh.py                          # a few minutes
uv run scripts/collect_pubmed.py 2026-08-01 2026-10-25  # 1-3 hours, safe to stop and resume
cd ..
uv run --directory src python -m indexer                # build the index; add --rebuild to start over
```

## Run the search API

```sh
uv run --directory src uvicorn api:app --reload
```

Startup takes about 10 seconds. API docs are at http://127.0.0.1:8000/docs.

```sh
curl 'http://127.0.0.1:8000/search?q=effects+of+creatine+on+human+bodies&limit=5'
```

## Refresh PubMed papers

To collect an inclusive date range and index all downloaded daily files, run
from the repository root:

```sh
uv run --directory src python refresh.py 2026-10-26 2026-10-27
```

The dates above are examples: choose the dates you need. The collector skips
daily files already present, and the indexer skips files already indexed, so
rerunning the same range resumes an interrupted collection. Existing daily
files are not refreshed or corrected, so collect completed days rather than the
current day. To check the last 7 completed days (US Eastern time,
which PubMed uses for Entrez dates) for missing files instead:

```sh
uv run --directory src python refresh.py --recent-days 7
```

For automatic updates, run the collector in a separate terminal:

```sh
uv run --directory src python collector_service.py
```

It checks the last 14 completed US Eastern days on startup and every six hours, and
retries failures after 15 minutes. It runs only while that process is running;
press Ctrl+C to stop after the current refresh. Use `--help` for options. The
collector and `refresh.py` share a lock to prevent overlapping refreshes. Do
not run the older collector or indexer commands at the same time as either.
This uses POSIX file locking (macOS/Linux). A running API checks for a new
index every 30 seconds and reloads it after a successful update; if loading
fails, it keeps the previous index and retries. If an interrupted index swap
leaves an `index.previous` directory, the next run restores it when the index
is missing, or asks you to inspect and remove the backup if both exist.

## Run the frontend

You need Node 22.18+ (the frontend tests import TypeScript files directly). Start the API first (see above), then in another terminal:

```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. In dev, Vite forwards `/api/*` to the API at http://127.0.0.1:8000.

Alerts are associated with a random key stored in the browser. They do not sync
between browsers or devices, and clearing browser storage loses access to them.
The key is a bearer credential: anyone who obtains it can access those alerts.
When upgrading an existing alerts database, the first browser to make an alert
request claims all pre-upgrade alerts. Open the app in the intended browser
before exposing an existing database to anyone else. This is not account-based
authentication; use HTTPS for any public deployment.

## Run the evaluation

```sh
uv run --directory src python evaluate.py judge --start 2026-11-22 --end 2026-11-29 --topics t01,t02  # judge papers manually
uv run --directory src python evaluate.py run --start 2026-11-22 --end 2026-11-29 --topics t01,t02  # report P@5
```

The end date is exclusive. Results are scored only for weeks with indexed data
and fully judged top-k results. See `evaluation/results.md` for the pilot pool,
reproducible commands, and limitations.
