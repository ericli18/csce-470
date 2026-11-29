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

Stop the API before updating the index. To collect an inclusive date range and
index all downloaded daily files, run from the repository root:

```sh
uv run --directory src python refresh.py 2026-10-26 2026-10-27
uv run --directory src uvicorn api:app --reload
```

The dates above are examples: choose the dates you need. The collector skips
daily files already present, and the indexer skips files already indexed, so
rerunning the same range resumes an interrupted collection. Existing daily
files are not refreshed or corrected, so collect completed days rather than the
current day. This does not run on a schedule yet.
Only run one refresh at a time; restart the API after it finishes because the
index and paper metadata are loaded at startup. If an interrupted index swap
leaves an `index.previous` directory, the next run restores it when the index
is missing, or asks you to inspect and remove the backup if both exist.

## Run the frontend

You need Node 20+. Start the API first (see above), then in another terminal:

```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. In dev, Vite forwards `/api/*` to the API at http://127.0.0.1:8000.

## Run the evaluation

```sh
uv run --directory src python evaluate.py judge --start 2026-08-01 --end 2026-10-25 --topics t01,t02  # label papers by hand
uv run --directory src python evaluate.py run --start 2026-08-01 --end 2026-10-25                     # print P@5 per topic
```
