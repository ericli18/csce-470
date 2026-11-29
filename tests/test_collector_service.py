import datetime as dt
import threading

import collector_service


def test_collector_retries_failures_then_uses_normal_interval(monkeypatch):
    calls, waits = [], []

    class Stop:
        def is_set(self):
            return len(waits) >= 2

        def wait(self, seconds):
            waits.append(seconds)

    def refresh(start, end):
        calls.append((start, end))
        if len(calls) == 1:
            raise OSError("temporary failure")

    monkeypatch.setattr(collector_service, "completed_range", lambda days: (dt.date(2026, 11, 26), dt.date(2026, 11, 27)))
    monkeypatch.setattr(collector_service, "refresh", refresh)
    collector_service.run(Stop(), days=2, interval=100, retry=10)
    assert len(calls) == 2
    assert waits == [10, 100]


def test_collector_stops_when_signalled_during_refresh(monkeypatch):
    stop = threading.Event()
    calls = []
    monkeypatch.setattr(collector_service, "completed_range", lambda days: (dt.date(2026, 11, 27), dt.date(2026, 11, 27)))

    def refresh(*args):
        calls.append(args)
        stop.set()

    monkeypatch.setattr(collector_service, "refresh", refresh)
    collector_service.run(stop, days=1, interval=100, retry=10)
    assert len(calls) == 1
