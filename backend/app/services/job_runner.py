import threading
import uuid

_jobs: dict[str, dict] = {}


def start_job(fn, *args, **kwargs):
    job_id = str(uuid.uuid4())
    _jobs[job_id] = {"status": "running", "result": None, "error": None}

    def target():
        try:
            result = fn(*args, **kwargs)
            _jobs[job_id] = {"status": "succeeded", "result": result, "error": None}
        except Exception as error:
            _jobs[job_id] = {"status": "failed", "result": None, "error": str(error)}

    threading.Thread(target=target, daemon=True).start()
    return job_id


def get_job(job_id):
    return _jobs.get(job_id)
