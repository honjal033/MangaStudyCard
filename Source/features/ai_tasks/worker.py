"""One child process per job. Preserve usage events even while cancelling."""
import json
import os
import subprocess
from core.worker_runtime import WorkerRuntime
from features.ai_tasks import usage


def start(job, script, log, env=None):
    app = job.reader
    proc = subprocess.Popen(
        WorkerRuntime(app.APP).command(app.ROOT / script),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=log,
        text=True, encoding="utf-8",
        env=env if env is not None else dict(os.environ, PYTHONIOENCODING="utf-8"),
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    with job.lock:
        job.process = proc
        if job.cancelled:
            proc.terminate()
    return proc


def events(job, proc, request):
    if job.cancelled:
        return
    proc.stdin.write(json.dumps(request) + "\n")
    proc.stdin.close()
    for line in proc.stdout:
        event = json.loads(line)
        if event.get("type") == "usage":
            usage.record(job.reader, event)
            continue
        with job.lock:
            if job.cancelled:
                break
        yield event
