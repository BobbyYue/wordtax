"""Optional per-run evaluator copy; do not rebind reviews after package upgrades."""
from pathlib import Path
import json
import shutil
import subprocess
import sys


def prepare(root, run, argv):
    runtime = Path(str(run.absolute()) + ".evaluator")
    if runtime.exists() or run.exists(): raise ValueError("Choose a new run and evaluator directory")
    runtime.mkdir(parents=True)
    for name in ("SKILL.md", "config", "references", "scripts", "assets", "agents"):
        source = root / name
        if source.is_dir(): shutil.copytree(source, runtime / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        elif source.is_file(): shutil.copy2(source, runtime / name)
    child_args = [a for a in argv if a != "--freeze-runtime"]
    command = [sys.executable, "-B", str(runtime / "scripts/grader.py"), *child_args]
    result = subprocess.run(command, text=True, capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr or result.stdout)
    value = json.loads(result.stdout)
    value["evaluator"] = str(runtime / "scripts/grader.py")
    value["evaluator_dir"] = str(runtime)
    value["boundary"] = "Use this evaluator for all later phases. Original source/artifact changes still invalidate checks; frozen code does not certify new inputs."
    return value
