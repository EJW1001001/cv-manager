"""Cooperative cancellation for background jobs.

Python threads cannot be killed, so a "Stop" request sets a ``threading.Event`` and
long-running code calls :func:`check` at safe points (before/after each LLM request,
before writing to the database). The event is stored in thread-local storage so deep
call stacks do not need to pass it around.
"""

import threading

# The job runner binds a stop event to the worker thread; long agent flows call
# check() between steps so a user's "Stop" takes effect at the next safe point.
_local = threading.local()


class Cancelled(Exception):
    """Raised by :func:`check` when the current job has been stopped."""


def bind(event: threading.Event | None) -> None:
    """Attach ``event`` to the current thread (call at the start of a worker thread)."""
    _local.event = event


def current_event() -> threading.Event | None:
    """Return the event bound to this thread, to hand it to child threads."""
    return getattr(_local, "event", None)


def check() -> None:
    """Raise :class:`Cancelled` if this thread's stop event is set; no-op otherwise.

    Safe to call from code that is not running inside a job (no event bound).
    """
    event = getattr(_local, "event", None)
    if event is not None and event.is_set():
        raise Cancelled("Stopped by user.")
