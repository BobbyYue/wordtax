"""Reuse a verified same-text blind read, never fabricate a fresh reader trial."""
import copy
import json
from pathlib import Path
import subprocess
import sys


def require(value, message):
    if not value:
        raise ValueError(message)


def mapping(old, new, policy_reassessment=None):
    require(old["artifact_sha256"] == new["artifact_sha256"], "Changed text requires a fresh blind read")
    a, b = copy.deepcopy(old["task"]), copy.deepcopy(new["task"])
    if policy_reassessment is not None:
        require(isinstance(policy_reassessment, str) and policy_reassessment.strip(), "Explain the authorized policy reassessment")
        a.pop("measurement_policy", None); b.pop("measurement_policy", None)
    require(a == b, "Changed task, audience, scope or policy requires a fresh evaluation")
    old_pages = [f["sha256"] for f in old["files"] if f["role"] == "presentation"]
    new_pages = [f["sha256"] for f in new["files"] if f["role"] == "presentation"]
    require(old_pages == new_pages, "Changed presentation requires a fresh presentation reader trial")
    files = {"artifact.txt": "artifact.txt"}
    for item in old["files"]:
        if item["role"] not in {"source", "presentation", "benchmark"}:
            continue
        matches = [f for f in new["files"] if f["role"] == item["role"] and f["sha256"] == item["sha256"]]
        require(bool(matches), "Keep every earlier source and presentation unchanged; append new evidence")
        files[item["snapshot"]] = matches[0]["snapshot"]
    new_sources = [f["snapshot"] for f in new["files"] if f["role"] == "source"]
    source_indexes = {index: new_sources.index(files[f["snapshot"]])
                      for index, f in enumerate(f for f in old["files"] if f["role"] == "source")}
    return files, source_indexes


def rebase(value, files, indexes):
    if isinstance(value, list):
        return [rebase(item, files, indexes) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key == "file" and isinstance(item, str) and item in files:
            result[key] = files[item]
        elif key == "source_index" and item is not None:
            require(type(item) is int and item in indexes, "Unknown earlier source index")
            result[key] = indexes[item]
        else:
            result[key] = rebase(item, files, indexes)
    return result


def start(g, args):
    run, current = g.read_run(args.run)
    base = args.base_run.absolute()
    package = args.base_skill.absolute()
    require(not (run / "reviews/reader-free.json").exists(), "Reuse must be selected before the reader phase")
    checked = subprocess.run([sys.executable, "-B", str(package / "scripts/grader.py"), "verify", "--run", str(base)],
                             text=True, capture_output=True, timeout=120)
    require(checked.returncode == 0, "Earlier evaluation failed its original verifier: " + checked.stderr[-1200:])
    old = g.load(base / "manifest.json")
    policy_reason = getattr(args, "policy_reassessment", None)
    files, indexes = mapping(old, current, policy_reason)
    for name in ("metric-standards.json", "metrics.json"):
        require(g.load(package / "config" / name) == g.load(g.ROOT / "config" / name), "Changed metric standards require fresh checks")
    for name in ("scoring.json", "profiles.json"):
        a, b = g.load(package / "config" / name), g.load(g.ROOT / "config" / name)
        a.pop("version", None); b.pop("version", None)
        require(a == b, "Changed scoring or profiles require a fresh evaluation")
    require(g.load(base / "metric-plan.json")["units"] == g.load(run / "metric-plan.json")["units"],
            "Changed counting units require fresh measurements")
    require(g.load(base / "metrics.json")["signals"] == g.load(run / "metrics.json")["signals"],
            "Changed screening candidates require a fresh measurement review")
    source_metrics = {"sources", "quotes", "numbers", "event_facts"}
    stable = lambda path: [row for row in g.load(path)["rows"] if row["id"] not in source_metrics]
    require(stable(base / "metrics.json") == stable(run / "metrics.json"),
            "Changed non-source measurements require fresh affected checks")
    raw_files = {name: (base / name).read_bytes() for name in
                 ("reviews/reader-free.json", "reviews/reader-tasks.json", "reviews/professional.json", "reviews/verdict-resolved.json")}
    old_professional = json.loads(raw_files["reviews/professional.json"])
    previous = json.loads(raw_files["reviews/verdict-resolved.json"])
    receipt = {"version": 1, "base_run": str(base), "base_skill": str(package),
               "base_manifest_sha256": g.digest((base / "manifest.json").read_bytes()),
               "base_grade_sha256": g.digest((base / "grade.json").read_bytes()),
               "professional_context": previous["context_id"],
               "reader_context": json.loads(raw_files["reviews/reader-free.json"])["context_id"],
               "reused_files": {name: g.digest(raw) for name, raw in raw_files.items()},
               "new_sources": [f["snapshot"] for f in current["files"] if f["role"] == "source" and f["snapshot"] not in files.values()],
               "scope": "Same artifact, task, reader material and measurement standards; reused earlier raw blind reading, not a new trial"}
    if policy_reason:
        receipt["policy_reassessment"] = {"reason": policy_reason,
            "old_policy": old["task"]["measurement_policy"], "new_policy": current["task"]["measurement_policy"],
            "old_version": old["version"], "new_version": current["version"],
            "boundary": "Reader evidence is reused unchanged. The original professional must reassess score-blocking effects; no fresh reader-effect claim."}
    for name, raw in raw_files.items():
        g.seal(run, "continuation/base/" + Path(name).name, raw)
    g.seal(run, "continuation/receipt.json", g.encoded(receipt))
    free = rebase(json.loads(raw_files["reviews/reader-free.json"]), files, indexes)
    free["packet_sha256"] = g.packet(run, "reader-free")[1]
    free["reuse_provenance"] = receipt["reused_files"]["reviews/reader-free.json"]
    g.seal(run, "continuation/reader-free.json", g.encoded(free))
    g.questions(type("Args", (), {"run": run, "free_result": run / "continuation/reader-free.json"})())
    reader = rebase(json.loads(raw_files["reviews/reader-tasks.json"]), files, indexes)
    reader["packet_sha256"] = g.packet(run, "reader-tasks")[1]
    reader["free_response_sha256"] = g.digest((run / "continuation/reader-free.json").read_bytes())
    reader["reuse_provenance"] = receipt["reused_files"]["reviews/reader-tasks.json"]
    g.seal(run, "continuation/reader-tasks.json", g.encoded(reader))
    seed = rebase({key: previous.get(key, old_professional.get(key)) for key in
                   ("dimensions", "findings", "strengths", "limits", "metric_review", "measurement_completion")}, files, indexes)
    seed.update(schema_version=g.SCHEMA_VERSION, role="professional", artifact_sha256=current["artifact_sha256"],
                context_id=receipt["professional_context"], packet_sha256=g.packet(run, "professional")[1])
    g.seal(run, "continuation/professional-seed.json", g.encoded(seed))
    instruction = {"receipt_sha256": g.digest((run / "continuation/receipt.json").read_bytes()),
                   "required_context_id": receipt["professional_context"], "new_sources": receipt["new_sources"],
                   "seed": "continuation/professional-seed.json",
                   "instruction": "Return to the same professional context. Reuse unchanged checks explicitly; inspect each new source and update only affected source, numerical, event and support judgments. Do not claim a new initial blind review. Preserve real unknowns. Return a complete professional result and continuation_ack with this receipt hash, inspected_sources and reason."}
    g.seal(run, "continuation/packet.json", g.encoded(instruction))
    return {"status": "same-text-continuation", "packet": str(run / "continuation/packet.json"),
            "reader": str(run / "continuation/reader-tasks.json"), "fresh_reader_trial": False}


def validate_ack(g, run, value):
    path = run / "continuation/receipt.json"
    if not path.exists():
        return
    receipt = g.load(path)
    ack = value.get("continuation_ack", {})
    require(value["context_id"] == receipt["professional_context"], "Continue in the original professional context")
    require(ack.get("receipt_sha256") == g.digest(path.read_bytes()), "Acknowledge exact continuation provenance")
    inspected = ack.get("inspected_sources")
    require(isinstance(inspected, list) and len(inspected) == len(set(inspected)) and set(inspected) == set(receipt["new_sources"]),
            "Account for every newly bound source")
    require(isinstance(ack.get("reason"), str) and ack["reason"].strip(), "Explain the scope of reused and refreshed checks")
