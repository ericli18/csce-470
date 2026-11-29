import datetime

import api
import rerank
from indexer.index import InvertedIndex
from models import Alert, Document, MeshHeading


def test_search_and_feed_include_paper_metadata(monkeypatch):
    doc = Document(
        doc_id="123", title="Heart health", abstract="A study of heart health.",
        date=datetime.date(2026, 8, 1),
        mesh=[MeshHeading(descriptor_id="D1", name="Humans", major_topic=True)],
        meta={"journal": "Test Journal", "keywords": ["heart"], "n_authors": 3,
              "doi": "10.1234/example", "pub_types": ["Clinical Trial"]},
    )
    missing = Document(doc_id="456", title="Heart research", abstract="",
                       date=doc.date, mesh=[], meta={})
    idx = InvertedIndex()
    idx.add([doc, missing])
    monkeypatch.setattr(rerank, "iter_documents", lambda: iter([doc, missing]))
    monkeypatch.setattr(api.app.state, "engine", api.Engine(idx, [], rerank.load_features()), raising=False)
    monkeypatch.setattr(api.app.state, "latest", doc.date, raising=False)
    monkeypatch.setattr(api, "get_alert", lambda _: Alert(id=1, query="heart", created_at="2026-08-01T00:00:00Z"))

    search = api.search_papers(q="heart", limit=20, since=None, until=None, mesh=False, use_rerank=True)
    feed = api.alert_feed(alert_id=1, limit=20, since=None)
    for response in (search, feed):
        results = {result.pmid: result for result in response.results}
        paper = results["123"]
        assert (paper.abstract, paper.journal, paper.keywords, paper.mesh, paper.n_authors, paper.doi) == (
            doc.abstract, "Test Journal", ["heart"], ["Humans"], 3, "10.1234/example"
        )
        empty = results["456"]
        assert (empty.abstract, empty.journal, empty.keywords, empty.mesh, empty.n_authors, empty.doi) == (
            "", None, [], [], None, None
        )


def test_feed_uses_indexed_collection_day_and_excludes_outlier(monkeypatch):
    latest = datetime.date(2024, 2, 16)
    idx = InvertedIndex()
    idx.add([
        Document(doc_id="1", title="Heart study", abstract="", date=latest, mesh=[], meta={}),
        Document(doc_id="2", title="Heart outlier", abstract="", date=datetime.date(2026, 10, 24), mesh=[], meta={}),
        Document(doc_id="3", title="Heart old", abstract="", date=latest - datetime.timedelta(days=14), mesh=[], meta={}),
    ])
    idx.files = {"2024-02-16.jsonl.gz", "not-a-date.jsonl.gz"}
    assert api.latest_collection_day(idx) == latest
    monkeypatch.setattr(api.app.state, "engine", api.Engine(idx, [], {}), raising=False)
    monkeypatch.setattr(api.app.state, "latest", api.latest_collection_day(idx), raising=False)
    monkeypatch.setattr(api, "get_alert", lambda _: Alert(id=1, query="heart", created_at="2024-02-16T00:00:00Z"))
    feed = api.alert_feed(alert_id=1, limit=20, since=None)
    assert [result.pmid for result in feed.results] == ["1"]
