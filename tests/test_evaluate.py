import datetime

from evaluate import TOPICS, alerts, evaluate, load_json, pool, weeks

D = datetime.date


def test_weeks_cover_range_and_end_is_exclusive():
    assert list(weeks(D(2026, 8, 1), D(2026, 8, 17))) == [
        (D(2026, 8, 1), D(2026, 8, 8)),
        (D(2026, 8, 8), D(2026, 8, 15)),
        (D(2026, 8, 15), D(2026, 8, 17)),
    ]


START, END = D(2026, 8, 1), D(2026, 8, 22)
W1, W2, W3 = weeks(START, END)

# a fake system's ranking of the whole index, and when each paper entered PubMed
RANKING = ["a", "old", "b", "c", "x", "y", "z", "late"]
DATES = {
    "a": D(2026, 8, 2), "b": D(2026, 8, 3), "x": D(2026, 8, 7),  # week 1
    "c": D(2026, 8, 9), "y": D(2026, 8, 14),  # week 2
    "z": D(2026, 8, 15),  # week 3
    "old": D(2026, 7, 31), "late": D(2026, 8, 22),  # outside the window
}


def fake_rank(query):
    return RANKING


def test_alerts_split_ranking_into_weekly_top_k():
    assert alerts(RANKING, DATES, START, END, k=2) == {W1: ["a", "b"], W2: ["c", "y"], W3: ["z"]}


TOPIC = [{"id": "t", "query": "q", "audience": "lay"}]


def test_precision_includes_fully_judged_weeks_without_relevant_papers():
    qrels = {"t": {"a": 1, "b": 0, "c": 1, "y": 0, "z": 0}}
    r = evaluate(fake_rank, TOPIC, qrels, DATES, START, END, k=2)["t"]
    # The third week is judged and has no relevant papers: its precision is 0.
    assert r["p_at_k"] == 1 / 3
    assert r["weeks"] == 3
    assert r["unjudged"] == 0.0


def test_unjudged_alerts_exclude_week_from_scoring():
    qrels = {"t": {"a": 1}}
    r = evaluate(fake_rank, TOPIC, qrels, DATES, START, END, k=2)["t"]
    assert r["p_at_k"] is None
    assert r["weeks"] == 0
    assert r["unjudged"] == 4 / 5  # b, c, y, z


def test_topic_without_judgments_has_no_score():
    r = evaluate(fake_rank, TOPIC, {}, DATES, START, END, k=2)["t"]
    assert r["p_at_k"] is None


def test_report_does_not_claim_zero_without_judgments(capsys):
    from evaluate import report
    report({"system": fake_rank}, TOPIC, {}, DATES, START, END, 2)
    assert "not available" in capsys.readouterr().out


def test_production_ranking_applies_prior_and_excludes_retracted(monkeypatch):
    import evaluate as module
    monkeypatch.setattr(module, "load_mesh", lambda: [])
    monkeypatch.setattr(module, "load_features", lambda: {
        "a": {"pub_types": ["Case Reports"], "mesh": set(), "title_words": set()},
        "b": {"pub_types": ["Meta-Analysis"], "mesh": set(), "title_words": set()},
        "c": {"pub_types": ["Retracted Publication"], "mesh": set(), "title_words": set()},
    })
    monkeypatch.setattr(module, "search", lambda *_: [("a", 1.0), ("b", 1.0), ("c", 1.0)])
    rankings = module.systems(None)
    assert rankings["bm25+mesh+prior"]("query") == ["b", "a"]


def test_save_qrels_to_selected_file_preserves_other_files(tmp_path):
    from evaluate import save_qrels
    other = tmp_path / "original.json"
    other.write_text('{"existing": {}}')
    selected = tmp_path / "selected.json"
    save_qrels({"t": {"123": 1}}, selected)
    assert load_json(selected) == {"t": {"123": 1}}
    assert load_json(other) == {"existing": {}}


def test_pool_merges_systems_and_skips_judged():
    other = lambda query: ["x", "a"]
    ranks = {"one": fake_rank, "two": other}
    assert pool(ranks, TOPIC[0], {"a": 1}, DATES, START, END, k=2) == ["b", "x", "c", "y", "z"]


def test_topics_file_is_well_formed():
    topics = load_json(TOPICS)
    assert len({t["id"] for t in topics}) == len(topics)
    for t in topics:
        assert t["query"] and t["narrative"] and t["audience"] in ("lay", "researcher")
