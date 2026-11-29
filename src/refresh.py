"""Collect a date range and add all available PubMed files to the index."""

import argparse
import datetime as dt
import shutil
import tempfile
from pathlib import Path

from indexer.index import INDEX_DIR, InvertedIndex
from indexer.normalize import RAW_DIR
from scripts import collect_pubmed


def refresh(start: dt.date, end: dt.date, raw_dir: Path = RAW_DIR, index_dir: Path = INDEX_DIR):
    if start > end:
        raise ValueError("start date must be on or before end date")

    # A previous interruption between the two directory renames leaves the
    # old index here; restore it before doing any work.
    backup = index_dir.with_name(index_dir.name + ".previous")
    if not index_dir.exists() and backup.exists():
        backup.rename(index_dir)
    if backup.exists():
        raise RuntimeError(f"Remove or move the previous index backup after checking it: {backup}")

    before = {p.name for p in raw_dir.glob("*.jsonl.gz")}
    collect_pubmed.main(start.isoformat(), end.isoformat())
    paths = sorted(raw_dir.glob("*.jsonl.gz"))
    print(f"Collected {len({p.name for p in paths} - before)} new daily files.")

    if index_dir.exists() and not (index_dir / "state.pkl").exists() and any(index_dir.iterdir()):
        raise RuntimeError(f"Index directory exists without state.pkl; inspect it before continuing: {index_dir}")
    idx = InvertedIndex.load(index_dir) if (index_dir / "state.pkl").exists() else InvertedIndex()
    previous_files = len(idx.files)
    rows = idx.add_files(paths)
    new_files = len(idx.files) - previous_files
    print(f"Indexed {len(rows):,} new papers from {new_files} new files; {len(idx):,} papers total.")
    if not new_files:
        print("Index is already up to date.")
        return

    index_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="index-refresh-", dir=index_dir.parent) as tmp:
        staged = Path(tmp) / "index"
        idx.save(staged)
        had_index = index_dir.exists()
        if had_index:
            index_dir.rename(backup)
        try:
            staged.rename(index_dir)
        except BaseException:
            if had_index:
                backup.rename(index_dir)
            raise
        if had_index:
            shutil.rmtree(backup)
    print("Index saved. Restart the API to load the updated data.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=dt.date.fromisoformat, help="first Entrez date (YYYY-MM-DD)")
    parser.add_argument("end", type=dt.date.fromisoformat, help="last Entrez date, inclusive (YYYY-MM-DD)")
    args = parser.parse_args()
    if args.start > args.end:
        parser.error("start date must be on or before end date")
    refresh(args.start, args.end)


if __name__ == "__main__":
    main()
