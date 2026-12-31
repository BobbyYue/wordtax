#!/usr/bin/env python3
"""Lossless professional-packet transport and bounded review-record editing."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path
import re
import sys

AUTO_BYTES = 256 * 1024
MAX_CHARS = 40000
IDENTITY = {"schema_version", "role", "packet_sha256", "artifact_sha256", "context_id"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pack(expert, plan_sha256, encode, mode="auto"):
    require(mode in {"auto", "full", "indexed"}, "Unknown professional packet mode")
    if mode == "full" or (mode == "auto" and len(encode(expert)) <= AUTO_BYTES):
        return expert
    result = copy.deepcopy(expert)
    for asset in result["assets"]:
        if "text" in asset:
            asset["text_chars"] = len(asset.pop("text"))
            asset["text_external"] = True
    units = result["metric_plan"].pop("units")
    result["metric_plan"]["unit_index"] = {
        "file": "metric-plan.json", "sha256": plan_sha256,
        "counts": {prefix: sum(key.startswith(prefix) for key in units) for prefix in sorted({k[0] for k in units})}}
    result["packet_mode"] = "indexed"
    result["indexed_reading"] = (
        "Full artifact_text, all metric specifications, eligible unit ranges and priority signals remain here. "
        "Source/benchmark text and exact unit spans are bound files, NOT omitted work or summaries. "
        "Read applicable sources and every eligible unit using scripts/review_io.py source/units; "
        "paginate until next_start is null. Source quote offsets refer to the complete source. "
        "Return unchanged response fields and complete coverage. This tool belongs to the professional/coordinator, "
        "not the blind reader. Use --professional-packet-mode full at prepare if the reviewer cannot read files.")
    return result


def full_assets(assets, read_text):
    result = copy.deepcopy(assets)
    for asset in result:
        if asset.pop("text_external", False):
            asset.pop("text_chars", None)
            asset["text"] = read_text(asset["file"])
    return result


def bound(g, run, relative):
    """Check selected records for inspection; final read_run still revalidates everything."""
    seals = g.load(run / "seals.json")
    manifest_raw = g.inside(run, "manifest.json").read_bytes()
    require(g.digest(manifest_raw) == seals.get("manifest.json"), "Manifest changed")
    manifest = g.parse(manifest_raw)
    records = {f["snapshot"]: f for f in manifest["files"]}
    raw = g.inside(run, relative).read_bytes()
    expected = seals.get(relative) or records.get(relative, {}).get("sha256")
    require(expected is not None and g.digest(raw) == expected, "Unbound or changed record: " + relative)
    if relative in records:
        require(g.digest(Path(records[relative]["original"]).read_bytes()) == expected, "Original input changed")
    return raw


def source(g, args):
    run = args.run.absolute()
    packet = g.parse(bound(g, run, "packets/professional.json"))
    assets = {a["file"]: a for a in packet["assets"] if a["role"] in {"source", "benchmark"}}
    require(args.file in assets, "Select a bound source or benchmark from the professional packet")
    raw = bound(g, run, args.file)
    require(g.digest(raw) == assets[args.file]["sha256"], "Source and packet disagree")
    text = raw.decode("utf-8")
    require(type(args.start) is int and 0 <= args.start <= len(text), "Invalid start offset")
    require(0 < args.count <= MAX_CHARS, "Read 1..40000 characters per slice")
    end = min(len(text), args.start + args.count)
    return {"file": args.file, "sha256": g.digest(raw), "start": args.start, "end": end,
            "total_chars": len(text), "next_start": end if end < len(text) else None, "text": text[args.start:end]}


def units(g, args):
    run = args.run.absolute()
    packet = g.parse(bound(g, run, "packets/professional.json"))
    raw = bound(g, run, "metric-plan.json")
    plan = g.parse(raw)
    index = packet["metric_plan"].get("unit_index")
    require(not index or g.digest(raw) == index["sha256"], "Unit index changed")
    require(plan["plan_sha256"] == packet["metric_plan"]["plan_sha256"], "Metric plans disagree")
    ids = g.unit_refs.expand(args.ids, plan["units"])
    selected = {key: plan["units"][key] for key in ids}
    if getattr(args, "spans_only", False):
        selected = {key: {k: unit[k] for k in ("start", "end")} for key, unit in selected.items()}
    return {"plan_sha256": plan["plan_sha256"], "artifact_sha256": plan["text_sha256"],
            "text_location": "artifact_text[start:end] in the professional packet; codepoint offsets", "units": selected}


def parts(pointer):
    require(isinstance(pointer, str) and (pointer == "" or pointer.startswith("/")), "Use a JSON pointer")
    require(re.search(r"~(?![01])", pointer) is None, "Invalid JSON pointer escape")
    return [p.replace("~1", "/").replace("~0", "~") for p in pointer[1:].split("/")] if pointer else []


def child(value, key):
    if isinstance(value, list):
        require(re.fullmatch(r"0|[1-9][0-9]*", key) is not None and int(key) < len(value), "Invalid list index")
        return value[int(key)]
    require(isinstance(value, dict) and key in value, "JSON pointer does not exist: " + key)
    return value[key]


def inspect(g, args):
    raw = args.input.read_bytes()
    value = g.parse(raw)
    for key in parts(args.pointer):
        value = child(value, key)
    result = {"input_sha256": g.digest(raw), "pointer": args.pointer, "type": type(value).__name__}
    if args.summary:
        result["summary"] = ({key: {"type": type(item).__name__, "size": len(item) if isinstance(item, (str, list, dict)) else None}
                              for key, item in value.items()} if isinstance(value, dict)
                             else {"size": len(value) if isinstance(value, (str, list)) else None})
    elif isinstance(value, (list, str)):
        count = args.count if args.count is not None else (8000 if isinstance(value, str) else 10)
        require(0 <= args.start <= len(value) and 0 < count <= MAX_CHARS, "Invalid slice")
        end = min(len(value), args.start + count)
        result.update(start=args.start, end=end, total=len(value), next_start=end if end < len(value) else None,
                      value=value[args.start:end])
    else:
        require(args.start == 0, "Offsets require a list or string")
        result["value"] = value
    return result


def gap(g, args):
    run = args.run.absolute()
    packet = g.parse(bound(g, run, "packets/verdict.json"))
    raw = bound(g, run, "gap-details.json")
    require(g.digest(raw) == packet["gap_details_sha256"], "Gap details changed")
    row = g.parse(raw).get(args.id)
    require(row and any(x["id"] == args.id and x["sha256"] == row["sha256"] for x in packet["gap_candidates"]), "Unknown or changed gap row")
    records = row["review_records"]
    require(0 <= args.start <= len(records) and 0 < args.count <= 100, "Invalid gap-review slice")
    end = min(len(records), args.start + args.count)
    selected = copy.deepcopy(records[args.start:end])
    if not args.full_quotes:
        for item in selected:
            for span in item.get("spans", []): span.pop("quote", None)
    return {"id": row["id"], "sha256": row["sha256"], "values": row["values"], "missing": row["missing"],
        "start": args.start, "end": end, "total": len(records), "next_start": end if end < len(records) else None,
        "review_records": selected, "boundary": "Exact spans refer to the already-read frozen artifact; full records remain available. This is not a substitute for reading required material."}


def compact(g, args):
    run, manifest = g.read_run(args.run)
    raw = args.input.read_bytes()
    value = g.parse(raw)
    require(value.get("role") in {"professional", "verdict"}, "Do not route blind-reader returns through professional transport")
    files = g.review_transport.files(g, run, manifest)
    compacted, count = g.review_transport.compact(value, files)
    require(g.review_transport.expand(compacted, files, g.load(run / "metric-plan.json")["units"]) == value,
            "Compact response differs after expansion")
    output = args.output.absolute()
    require(output != args.input.absolute() and run != output and run not in output.parents and not output.exists(), "Keep raw drafts and frozen runs unchanged")
    encoded = g.encoded(compacted)
    g.write_once(output, encoded)
    return {"status": "transport-only-not-reviewed", "replacements": count, "before_bytes": len(raw), "after_bytes": len(encoded),
            "output": str(output), "lossless": True}


def patch(g, args):
    raw = args.base.read_bytes()
    require(g.digest(raw) == args.expect_sha256, "Review base changed; inspect the current record before editing")
    value = g.parse(raw)
    require(isinstance(value, dict) and IDENTITY <= set(value), "Patch a structured reviewer response, not arbitrary data")
    changes = g.load(args.changes)
    require(isinstance(changes, list) and changes, "Provide nonempty replacement operations")
    paths = []
    for operation in changes:
        require(isinstance(operation, dict) and set(operation) == {"path", "value"}, "Replacement needs only path and value")
        path = parts(operation["path"])
        require(path and path[0] not in IDENTITY, "Cannot replace response identity or the whole response")
        require(all(path[:len(old)] != old and old[:len(path)] != path for old in paths), "Overlapping replacement paths")
        parent = value
        for key in path[:-1]:
            parent = child(parent, key)
        child(parent, path[-1])
        parent[int(path[-1]) if isinstance(parent, list) else path[-1]] = operation["value"]
        paths.append(path)
    require(not args.output.is_symlink(), "Cannot write through a symlink")
    output = args.output.resolve()
    require(not output.exists(), "Use a new output file; never overwrite a reviewer record")
    require(not any((p / "manifest.json").exists() and (p / "seals.json").exists() for p in output.parents),
            "Write reviewer drafts outside the frozen run")
    require(args.base.read_bytes() == raw, "Review base changed during editing")
    result = g.encoded(value)
    g.write_once(output, result)
    return {"status": "draft-written-not-validated", "base_sha256": g.digest(raw), "output": str(output),
            "output_sha256": g.digest(result), "replaced": [op["path"] for op in changes],
            "next": "Submit through the existing grader phase; this edit does not certify coverage or judgments."}


def main(argv=None):
    spec = importlib.util.spec_from_file_location("review_io_grader", Path(__file__).with_name("grader.py"))
    g = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(g)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("source", allow_abbrev=False)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--file", required=True)
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--count", type=int, default=8000)
    p.set_defaults(func=source)
    p = sub.add_parser("units", allow_abbrev=False)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--ids", nargs="+", required=True)
    p.add_argument("--spans-only", action="store_true", help="Return exact offsets into the already supplied artifact instead of repeating long unit text")
    p.set_defaults(func=units)
    p = sub.add_parser("inspect", allow_abbrev=False)
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--pointer", default="")
    p.add_argument("--summary", action="store_true")
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--count", type=int, help="Slice size; defaults to 10 list items or 8000 string characters. Follow next_start until null.")
    p.set_defaults(func=inspect)
    p = sub.add_parser("gap", allow_abbrev=False)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--full-quotes", action="store_true")
    p.set_defaults(func=gap)
    p = sub.add_parser("compact", allow_abbrev=False)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--input", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.set_defaults(func=compact)
    p = sub.add_parser("patch", allow_abbrev=False)
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--expect-sha256", required=True)
    p.add_argument("--changes", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.set_defaults(func=patch)
    args = parser.parse_args(argv)
    try:
        result = args.func(g, args)
        output = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False)
        require(len(output) <= MAX_CHARS, "Selection exceeds 40000 output characters; use a smaller slice or deeper pointer. Nothing was truncated.")
        print(output)
        return 0
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(json.dumps({"status": "blocked", "reason": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
