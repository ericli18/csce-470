import datetime
import asyncio
import hashlib
import logging
import sqlite3
from contextlib import asynccontextmanager, closing
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response

from indexer.index import INDEX_DIR, InvertedIndex
from models import Alert, AlertCreate, Result, SearchResponse
from rerank import load_features, rerank
from scorer import load_mesh, search

DB_PATH = Path(__file__).resolve().parent / "data" / "alerts.db"

# The feed uses the last FEED_DAYS collection days, not the current date.
FEED_DAYS = 14
RELOAD_INTERVAL_SECONDS = 30
logger = logging.getLogger(__name__)


def latest_collection_day(index: InvertedIndex) -> datetime.date | None:
    """Find the newest indexed daily file, ignoring non-date file names."""
    days = []
    for name in index.files:
        if not name.endswith(".jsonl.gz"):
            continue
        try:
            days.append(datetime.date.fromisoformat(name.removesuffix(".jsonl.gz")))
        except ValueError:
            continue
    return max(days, default=None)


def db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with closing(db()) as conn, conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS alerts (
                id INTEGER PRIMARY KEY,
                query TEXT NOT NULL,
                created_at TEXT NOT NULL,
                owner TEXT
            )"""
        )
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(alerts)")}
        if "owner" not in columns:
            conn.execute("ALTER TABLE alerts ADD COLUMN owner TEXT")


def alert_owner(token: Annotated[str, Header(alias="X-Alertr-Key", pattern=r"^[0-9a-f]{64}$")]) -> str:
    """Hash the browser's bearer key and claim any pre-migration alerts once."""
    owner = hashlib.sha256(token.encode("ascii")).hexdigest()
    with closing(db()) as conn, conn:
        conn.execute("UPDATE alerts SET owner = ? WHERE owner IS NULL", (owner,))
    return owner


Owner = Annotated[str, Depends(alert_owner)]


@dataclass
class Engine:
    """Everything a search needs, loaded together as a snapshot."""

    index: InvertedIndex
    descriptors: list[dict]
    features: dict[str, dict]

    @classmethod
    def load(cls) -> "Engine":
        return cls(InvertedIndex.load(), load_mesh(), load_features())


def index_signature():
    stat = (INDEX_DIR / "state.pkl").stat()
    return stat.st_dev, stat.st_ino, stat.st_mtime_ns, stat.st_size


def reload_if_changed(app: FastAPI):
    """Publish a new snapshot only if loading succeeds and the index stays stable."""
    signature = index_signature()
    if signature == app.state.index_signature:
        return False
    engine = Engine.load()
    if index_signature() != signature:
        raise RuntimeError("index changed while loading; retrying on the next check")
    app.state.engine = engine
    app.state.index_signature = signature
    logger.info("Loaded updated index with %s documents", len(engine.index))
    return True


async def watch_index(app: FastAPI):
    while True:
        await asyncio.sleep(RELOAD_INTERVAL_SECONDS)
        try:
            await asyncio.to_thread(reload_if_changed, app)
        except Exception:
            logger.exception("Could not reload index; keeping the previous snapshot")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    signature = index_signature()
    app.state.engine = Engine.load()
    if signature != index_signature():
        raise RuntimeError("index changed during startup; restart the API")
    app.state.index_signature = signature
    watcher = asyncio.create_task(watch_index(app))
    try:
        yield
    finally:
        watcher.cancel()
        try:
            await watcher
        except asyncio.CancelledError:
            pass


app = FastAPI(title="Alertr", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok", "documents": len(app.state.engine.index)}


@app.get("/search", response_model=SearchResponse)
def search_papers(
    q: str = Query(min_length=1, description="plain-English question"),
    limit: int = Query(20, ge=1, le=100),
    since: datetime.date | None = Query(None, description="only papers added on or after this date"),
    until: datetime.date | None = Query(None, description="only papers added on or before this date"),
    mesh: bool = Query(True, description="expand the query with MeSH synonyms"),
    use_rerank: bool = Query(True, alias="rerank", description="boost stronger study types"),
):
    return search_with_engine(app.state.engine, q, limit, since, until, mesh, use_rerank)


def search_with_engine(eng: Engine, q, limit, since, until, mesh, use_rerank):
    idx = eng.index

    results = search(idx, q, eng.descriptors if mesh else None)
    if use_rerank:
        results = rerank(results, eng.features)
        # retracted papers get a prior of 0; don't show them at all
        results = [(pmid, score) for pmid, score in results if score > 0]

    matches = []
    for pmid, score in results:
        date = idx.dates[idx.rows[pmid]]
        if since is not None and date < since:
            continue
        if until is not None and date > until:
            continue
        matches.append((pmid, score, date))

    out = []
    for pmid, score, date in matches[:limit]:
        f = eng.features.get(pmid, {})
        out.append(
            Result(
                pmid=pmid,
                title=idx.titles[idx.rows[pmid]],
                date=date,
                score=round(score, 4),
                pub_types=f.get("pub_types", []),
                url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                abstract=f.get("abstract", ""),
                journal=f.get("journal"),
                keywords=f.get("keywords", []),
                mesh=sorted(f.get("mesh", [])),
                n_authors=f.get("n_authors"),
                doi=f.get("doi"),
            )
        )
    return SearchResponse(query=q, total=len(matches), results=out)


# --- alerts ---


def get_alert(alert_id: int, owner: str) -> Alert:
    with closing(db()) as conn:
        row = conn.execute("SELECT id, query, created_at FROM alerts WHERE id = ? AND owner = ?", (alert_id, owner)).fetchone()
    if row is None:
        raise HTTPException(404, "alert not found")
    return Alert(**row)


@app.post("/alerts", response_model=Alert, status_code=201)
def create_alert(body: AlertCreate, owner: Owner):
    created_at = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
    with closing(db()) as conn, conn:
        cur = conn.execute(
            "INSERT INTO alerts (query, created_at, owner) VALUES (?, ?, ?)", (body.query, created_at, owner)
        )
    return get_alert(cur.lastrowid, owner)


@app.get("/alerts", response_model=list[Alert])
def list_alerts(owner: Owner):
    with closing(db()) as conn:
        rows = conn.execute("SELECT id, query, created_at FROM alerts WHERE owner = ? ORDER BY id DESC", (owner,)).fetchall()
    return [Alert(**r) for r in rows]


@app.delete("/alerts/{alert_id}", status_code=204)
def delete_alert(alert_id: int, owner: Owner):
    with closing(db()) as conn, conn:
        cur = conn.execute("DELETE FROM alerts WHERE id = ? AND owner = ?", (alert_id, owner))
    if cur.rowcount == 0:
        raise HTTPException(404, "alert not found")
    return Response(status_code=204)


@app.get("/alerts/{alert_id}/feed", response_model=SearchResponse)
def alert_feed(
    alert_id: int,
    owner: Owner,
    limit: int = Query(20, ge=1, le=100),
    since: datetime.date | None = Query(
        None, description=f"defaults to the last {FEED_DAYS} days of data"
    ),
):
    alert = get_alert(alert_id, owner)
    engine: Engine = app.state.engine
    latest = latest_collection_day(engine.index)
    until = None
    if since is None and latest is not None:
        since = latest - datetime.timedelta(days=FEED_DAYS - 1)
        until = latest
    return search_with_engine(
        engine, q=alert.query, limit=limit, since=since, until=until, mesh=True, use_rerank=True
    )
