"""Private timings: shared batches are not fabricated per-metric LLM durations."""
import functools
import json
import time
from datetime import datetime, timezone

_active = None


def timed(label, function):
    @functools.wraps(function)
    def wrapped(*args, **kwargs):
        if _active is None: return function(*args, **kwargs)
        started, cpu = time.perf_counter(), time.process_time()
        try: return function(*args, **kwargs)
        finally:
            row = _active["checks"].setdefault(label, {"calls": 0, "wall_seconds": 0.0, "cpu_seconds": 0.0})
            row["calls"] += 1
            row["wall_seconds"] += time.perf_counter() - started
            row["cpu_seconds"] += time.process_time() - cpu
    return wrapped


def start(command):
    global _active
    _active = {"command": command, "started_at": datetime.now(timezone.utc).isoformat(), "checks": {}, "start": time.perf_counter()}


def finish(run, status):
    global _active
    record, _active = _active, None
    if not record: return
    record["wall_seconds"] = time.perf_counter() - record.pop("start")
    record.update(status=status, finished_at=datetime.now(timezone.utc).isoformat(),
        boundary="Nested check timers overlap; never sum them as wall-time shares. Semantic checks share one reviewer pass; this records program time, not model thinking time.")
    if run and run.is_dir():
        try:
            directory = run / "performance"
            directory.mkdir(exist_ok=True)
            with (directory / "commands.jsonl").open("a", encoding="utf-8") as output:
                output.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            return {"status": "timing-unavailable", "boundary": "Telemetry is not an acceptance gate."}


def handoff(run, name):
    try:
        directory = run / "performance"
        directory.mkdir(exist_ok=True)
        with (directory / "handoffs.jsonl").open("a", encoding="utf-8") as output:
            output.write(json.dumps({"event": name, "at": datetime.now(timezone.utc).isoformat(),
                "boundary": "Packet-ready to accepted-result includes host scheduling, model work and handoff delay, not pure model latency."}) + "\n")
    except OSError:
        return {"status": "timing-unavailable", "boundary": "Telemetry is not an acceptance gate."}
