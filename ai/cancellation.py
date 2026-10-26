import threading

# The job runner binds a stop event to the worker thread; long agent flows call
# check() between steps so a user's "Stop" takes effect at the next safe point.
_local = threading.local()


class Cancelled(Exception):
    pass


def bind(event):
    _local.event = event


def current_event():
    return getattr(_local, "event", None)


def check():
    event = getattr(_local, "event", None)
    if event is not None and event.is_set():
        raise Cancelled("Stopped by user.")
