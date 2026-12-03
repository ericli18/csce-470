# Alertr

Finds and ranks new PubMed papers that match a plain-English question.

## Setup

You need Python 3.13+ and [uv](https://docs.astral.sh/uv/).

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh   # install uv (macOS/Linux)
uv sync                                           # install dependencies
```

## Get the data

The data isn't in the repo (it's a few GB) Either run the scripts below or ask Eric for the files.

```sh
cd src
uv run scripts/collect_mesh.py                          # a few minutes
uv run scripts/collect_pubmed.py 2026-08-01 2026-10-25  # I would change this to be just a few days if you are testing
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

## Run the frontend

You need Node 20+. Start the API first (see above), then in another terminal:

```sh
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. In dev, Vite forwards `/api/*` to the API at http://127.0.0.1:8000. This should allow you to see and use the app.


## Run the tests

```sh
uv run pytest
```

## Run the evaluation

```sh
uv run --directory src python evaluate.py judge --start 2026-11-22 --end 2026-11-29 --topics t01,t02  # judge papers manually
uv run --directory src python evaluate.py run --start 2026-11-22 --end 2026-11-29 --topics t01,t02  # report P@5
