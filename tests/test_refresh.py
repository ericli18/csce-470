import datetime as dt
import gzip
import json
import sys

import pytest

import refresh
from indexer.index import InvertedIndex


def test_refresh_collects_indexes_and_can_run_again(tmp_path, monkeypatch, capsys):
    raw = tmp_path / "raw"
    index = tmp_path / "index"

    def collect(start, end):
        assert (start, end) == ("2026-08-01", "2026-08-01")
        raw.mkdir(exist_ok=True)
        path = raw / "2026-08-01.jsonl.gz"
        if not path.exists():
            with gzip.open(path, "wt") as f:
                f.write(json.dumps({"pmid": "123", "title": "Heart health", "abstract": "Study",
                                    "entrez_date": start, "mesh": []}) + "\n")

    monkeypatch.setattr(refresh.collect_pubmed, "main", collect)
    day = dt.date(2026, 8, 1)
    refresh.refresh(day, day, raw, index)
    assert InvertedIndex.load(index).doc_ids == ["123"]
    refresh.refresh(day, day, raw, index)
    assert InvertedIndex.load(index).doc_ids == ["123"]
    assert "Index is already up to date" in capsys.readouterr().out


def test_invalid_range_does_not_collect(tmp_path, monkeypatch):
    monkeypatch.setattr(refresh.collect_pubmed, "main", lambda *_: pytest.fail("should not collect"))
    with pytest.raises(ValueError):
        refresh.refresh(dt.date(2026, 8, 2), dt.date(2026, 8, 1), tmp_path / "raw", tmp_path / "index")


def test_failed_staging_keeps_old_index(tmp_path, monkeypatch):
    raw = tmp_path / "raw"
    raw.mkdir()
    index = tmp_path / "index"
    InvertedIndex().save(index)
    with gzip.open(raw / "new.jsonl.gz", "wt") as f:
        f.write(json.dumps({"pmid": "123", "title": "Heart", "entrez_date": "2026-08-01"}) + "\n")
    monkeypatch.setattr(refresh.collect_pubmed, "main", lambda *_: None)
    monkeypatch.setattr(InvertedIndex, "save", lambda *_: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError, match="disk full"):
        refresh.refresh(dt.date(2026, 8, 1), dt.date(2026, 8, 1), raw, index)
    assert len(InvertedIndex.load(index)) == 0


def test_recent_days_chooses_completed_eastern_days(monkeypatch):
    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 28, 12, tzinfo=dt.UTC).astimezone(tz)

    calls = []
    monkeypatch.setattr(refresh.dt, "datetime", Clock)
    monkeypatch.setattr(refresh, "refresh", lambda start, end: calls.append((start, end)))
    monkeypatch.setattr(sys, "argv", ["refresh.py", "--recent-days", "3"])
    refresh.main()
    assert calls == [(dt.date(2026, 11, 25), dt.date(2026, 11, 27))]


def test_completed_range_waits_for_the_eastern_day_to_end(monkeypatch):
    # 02:00 UTC on Nov 28 is still Nov 27 in New York, where PubMed assigns
    # Entrez dates, so Nov 27 is not complete yet.
    class Clock(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 11, 28, 2, tzinfo=dt.UTC).astimezone(tz)

    monkeypatch.setattr(refresh.dt, "datetime", Clock)
    assert refresh.completed_range(2) == (dt.date(2026, 11, 25), dt.date(2026, 11, 26))


def test_refresh_lock_rejects_overlap_and_releases(tmp_path):
    index = tmp_path / "index"
    with refresh.refresh_lock(index):
        with pytest.raises(RuntimeError, match="already running"):
            with refresh.refresh_lock(index):
                pass
    with refresh.refresh_lock(index):
        pass
