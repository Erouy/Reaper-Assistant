"""clock: tells the time, runs simple timers, and announces each new minute.

A Soul Block written with the Python SDK (docs/python-sdk.md).
"""

import datetime as dt
import threading
import time

from reaper_sdk import ActionError, action, emit, log, run

MAX_TIMER_SECONDS = 3600


def local_now() -> dt.datetime:
    """The current local time, with its UTC offset."""
    return dt.datetime.now().astimezone()


def stamp(moment: dt.datetime) -> str:
    """ISO 8601 to the second, with offset: 2026-11-08T14:03:00-08:00."""
    return moment.isoformat(timespec="seconds")


@action
def now() -> dict:
    """The current local date and time."""
    moment = local_now()
    return {
        "time": stamp(moment),
        "timezone": moment.tzname(),
        "weekday": moment.strftime("%A"),
    }


@action
def timer(seconds: float) -> dict:
    """Wait ``seconds``, then report when it started and finished."""
    if isinstance(seconds, bool) or not isinstance(seconds, int | float):
        raise ActionError(f"seconds must be a number, got {seconds!r}.")
    if not 0 <= seconds <= MAX_TIMER_SECONDS:
        raise ActionError(f"seconds must be between 0 and {MAX_TIMER_SECONDS}, got {seconds:g}.")
    started = local_now()
    time.sleep(seconds)
    return {"seconds": seconds, "started": stamp(started), "finished": stamp(local_now())}


# --- The minute event ----------------------------------------------------------


def next_minute(moment: dt.datetime) -> dt.datetime:
    """The start of the minute after ``moment``."""
    return moment.replace(second=0, microsecond=0) + dt.timedelta(minutes=1)


def wait_for_next_minute(last: dt.datetime | None) -> dt.datetime | None:
    """Sleep until the next minute starts, emit ``minute``, and return that minute.

    Sleeps in short steps rather than one long sleep, so a computer waking up
    from sleep, or a clock change, is noticed within a second. Never emits the
    same minute twice (``last`` is the one emitted before).
    """
    target = next_minute(local_now())
    while (remaining := (target - local_now()).total_seconds()) > 0:
        time.sleep(min(remaining, 1.0))
    if target == last:
        return last
    emit("minute", {"time": stamp(target)})
    return target


def tick_forever() -> None:
    last = None
    while True:
        last = wait_for_next_minute(last)


if __name__ == "__main__":
    threading.Thread(target=tick_forever, name="minute-ticker", daemon=True).start()
    log.info("clock started, time zone %s", local_now().tzname())
    run()
