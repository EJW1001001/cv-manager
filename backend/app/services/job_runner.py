"""Minimal in-process background job runner for long LLM tasks.

Each job runs in a daemon thread with its own stop event bound through
:mod:`ai.cancellation`. Jobs are kept in a module-level dict, so they are lost on server
restart (the frontend handles the resulting 404) and only work with a single worker
process - fine for a local single-user app, see the README's limitations.
"""

import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

from ai import cancellation

_jobs: dict[str, dict] = {}
_stop_events: dict[str, threading.Event] = {}


def start_job(fn: Callable[..., Any], *args: Any, time_limit: float | None = None, **kwargs: Any) -> str:
    """Run ``fn(*args, **kwargs)`` in a background thread and return the job id.

    Args:
        fn: The work to run. Its return value becomes the job ``result``.
        time_limit: Seconds after which the job is marked failed and asked to stop.

    The job status moves from ``running`` to ``succeeded``, ``failed`` or ``cancelled``.
    Any exception in ``fn`` is captured as ``failed`` with its message, so the poller
    can show it; the broad ``except`` below is deliberate for that reason.
    """
    job_id = str(uuid.uuid4())
    stop_event = threading.Event()
    _stop_events[job_id] = stop_event
    _jobs[job_id] = {
        "status": "running",
        "result": None,
        "error": None,
        "started_at": time.time(),
        "time_limit": time_limit,
    }

    timer = None
    if time_limit is not None:
        timer = threading.Timer(time_limit, _expire_job, args=(job_id, time_limit))
        timer.daemon = True
        timer.start()

    def target():
        cancellation.bind(stop_event)
        try:
            result = fn(*args, **kwargs)
            outcome = {"status": "succeeded", "result": result, "error": None}
        except cancellation.Cancelled:
            outcome = {"status": "cancelled", "result": None, "error": None}
        except Exception as error:  # noqa: BLE001 - reported to the user via the job status
            outcome = {"status": "failed", "result": None, "error": str(error)}
        finally:
            if timer is not None:
                timer.cancel()
            _stop_events.pop(job_id, None)
        # A job the user stopped or that timed out keeps that outcome even if it finished meanwhile.
        if _jobs[job_id]["status"] == "running":
            _jobs[job_id] = {**_jobs[job_id], **outcome}

    threading.Thread(target=target, daemon=True).start()
    return job_id


def _expire_job(job_id: str, time_limit: float) -> None:
    """Timer callback: mark a still-running job as failed and signal it to stop."""
    job = _jobs.get(job_id)
    if not job or job["status"] != "running":
        return
    stop_event = _stop_events.get(job_id)
    if stop_event is not None:
        stop_event.set()
    minutes = round(time_limit / 60)
    _jobs[job_id] = {
        **job,
        "status": "failed",
        "error": f"Stopped: the task exceeded the {minutes}-minute time limit. Nothing was saved — please try again.",
    }


def cancel_job(job_id: str) -> bool:
    """Request a job to stop. Returns ``False`` for unknown ids (already-finished is ``True``)."""
    job = _jobs.get(job_id)
    if not job:
        return False
    if job["status"] == "running":
        stop_event = _stop_events.get(job_id)
        if stop_event is not None:
            stop_event.set()
        _jobs[job_id] = {**job, "status": "cancelled", "result": None, "error": None}
    return True


def get_job(job_id: str) -> dict[str, Any] | None:
    """Return the job record (``status``, ``result``, ``error``, timing) or ``None``."""
    return _jobs.get(job_id)
