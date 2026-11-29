"""Periodically collect completed PubMed days and update the search index."""

import argparse
import logging
import signal
import threading

from refresh import completed_range, refresh

log = logging.getLogger("alertr.collector")


def run(stop: threading.Event, days: int, interval: float, retry: float):
    while not stop.is_set():
        try:
            start, end = completed_range(days)
            log.info("Refreshing completed days %s through %s", start, end)
            refresh(start, end)
            log.info("Refresh completed")
            delay = interval
        except Exception:
            log.exception("Refresh failed; retrying in %.0f seconds", retry)
            delay = retry
        stop.wait(delay)
    log.info("Collector stopped")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=14, help="completed US Eastern days to check (1-365, default 14)")
    parser.add_argument("--interval-hours", type=float, default=6, help="hours between successful checks (default 6)")
    parser.add_argument("--retry-minutes", type=float, default=15, help="minutes between failed checks (default 15)")
    args = parser.parse_args()
    if not 1 <= args.days <= 365 or not 0 < args.interval_hours <= 8760 or not 0 < args.retry_minutes <= 525600:
        parser.error("days must be 1-365; interval and retry must be positive finite values")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = threading.Event()

    def shutdown(signum, _frame):
        log.info("Received signal %s; stopping after the current refresh", signum)
        stop.set()

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    run(stop, args.days, args.interval_hours * 3600, args.retry_minutes * 60)


if __name__ == "__main__":
    main()
