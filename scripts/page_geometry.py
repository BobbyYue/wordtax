#!/usr/bin/env python3
"""Plan and merge authorized DOM captures. Never open, scroll or edit a page."""
import argparse
import copy
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
from functools import lru_cache


@lru_cache(maxsize=2)
def sibling(name):
    spec=importlib.util.spec_from_file_location('page_'+name,Path(__file__).with_name(name+'.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def finite(value, positive=False):
    return type(value) in {int, float} and math.isfinite(value) and (not positive or value > 0)


def span(text, item):
    a, b = item.get("start"), item.get("end")
    require(type(a) is int and type(b) is int and 0 <= a < b <= len(text)
            and item.get("quote") == text[a:b], "Page scope differs from the frozen original text")
    return a, b


def intervals_missing(intervals, total):
    end, missing = 0, []
    for a, b in sorted(intervals):
        if a > end:
            missing.append({"start": end, "end": a})
        end = max(end, b)
    if end < total:
        missing.append({"start": end, "end": total})
    return missing


def bound_files(pages, base):
    paths = []
    for page in pages:
        for item in page.get("capture_audit", {}).get("provenance", []):
            path = (base / item["path"]).resolve()
            require(hashlib.sha256(path.read_bytes()).hexdigest() == item.get("sha256"), "Original page capture file changed: " + str(path))
            if path not in paths:
                paths.append(path)
    return paths


def text_gaps(text, masked, covered, hidden=()):
    missing = {i for i, char in enumerate(masked) if not char.isspace()} - set(covered) - set(hidden)
    runs = []
    for i in sorted(missing):
        if runs and i == runs[-1][1]:
            runs[-1][1] += 1
        else:
            runs.append([i, i + 1])
    return [{"start": a, "end": b} for a, b in runs]


def audit(page, presentation_count, text_complete=False, text=None, masked=None):
    """Recompute readiness from raw capture records, not a caller's ready flag."""
    record = page.get("capture_audit")
    empty = {"capture_complete": False, "spacing_complete": False, "presentation_complete": False,
             "capture_gaps": ["缺分段采集记录、折叠清单和完整段距范围"], "missing_scroll_ranges": []}
    if record is None:
        return empty
    require(isinstance(record, dict) and record.get("version") == 1, "Invalid page capture audit")
    require(isinstance(record.get("document_url"), str) and record["document_url"].strip()
            and record.get("revision_id") is not None and str(record["revision_id"]).strip(), "Bind the original page URL and revision")
    def evidence(index):
        require(type(index) is int and 0 <= index < presentation_count, "Page observation needs bound presentation evidence")
    intervals, issues = [], []
    seen = set()
    snapshots = record.get("snapshots")
    require(isinstance(snapshots, list) and snapshots, "Retain the actual scroll snapshots")
    revisions={str(s.get('observed_revision_id',record['revision_id'])) for s in snapshots}
    if record.get('revision_equivalence') or revisions != {str(record['revision_id'])}:
        validate=sibling('native_equivalence').validate
        proof=record.get('revision_equivalence') or {}
        validate(proof,record.get('document_id'),revisions | {str(record['revision_id'])},text)
    line_map = {line["id"]: line for line in page["lines"]}
    hidden_positions = {i for item in page.get("hidden_spans", []) for i in range(item["start"], item["end"])}
    eligible = {i for i, char in enumerate(masked if masked is not None else text or "") if not char.isspace()} - hidden_positions
    full_dom = False
    for snapshot in snapshots:
        require(isinstance(snapshot.get("id"), str) and snapshot["id"].strip() and snapshot["id"] not in seen, "Duplicate or missing capture ID")
        seen.add(snapshot["id"])
        evidence(snapshot.get("presentation_index"))
        top = snapshot.get("scroll_top")
        require(finite(top) and 0 <= top <= max(0, page["content_height"] - page["viewport_height"]) + 1,
                "Invalid actual scroll position")
        intervals.append((top, min(top + page["viewport_height"], page["content_height"])))
        line_ids = snapshot.get("line_ids", [])
        require(isinstance(line_ids, list) and len(line_ids) == len(set(line_ids)) and set(line_ids) <= set(line_map),
                "Snapshot lines must refer to the merged physical lines")
        observed = {i for key in line_ids for i in range(line_map[key]["span"]["start"], line_map[key]["span"]["end"])}
        full_dom |= bool(eligible) and eligible <= observed
    scroll_gaps = intervals_missing(intervals, page["content_height"])
    full_dom &= text_complete
    if scroll_gaps and not full_dom:
        issues.append("尚有未实际经过的滚动区间")
    folds = record.get("fold_inventory", {})
    require(isinstance(folds, dict) and isinstance(folds.get("items", []), list), "Provide a fold inventory")
    fold_checked = folds.get("checked") is True and bool(folds.get("basis"))
    fold_ids, collapsed = set(), set()
    for item in folds.get("items", []):
        require(isinstance(item.get("id"), str) and item["id"] not in fold_ids
                and type(item.get("default_collapsed")) is bool, "Identify each fold and its observed default state")
        fold_ids.add(item["id"])
        if text is not None:
            a, b = span(text, item["span"])
            if item["default_collapsed"]:
                collapsed.add((a, b))
    if page["state"] == "default" and text is not None:
        actual_hidden = {span(text, item) for item in page.get("hidden_spans", [])}
        if collapsed != actual_hidden:
            fold_checked = False
    if not fold_checked:
        issues.append("折叠内容是否完整尚未核对")
    if not text_complete:
        issues.append("计数范围内仍有未绑定的正文行框")
    expected = ["default", "expanded"] if any(f.get("default_collapsed", True) for f in folds.get("items", [])) else ["default"]
    require(record.get("expected_states") == expected, "Capture states disagree with the fold inventory")
    gaps = record.get("gap_inventory", {})
    require(isinstance(gaps, dict) and isinstance(gaps.get("pairs", []), list), "Provide paragraph-boundary scope")
    pairs = [(item.get("from_block"), item.get("to_block")) for item in gaps.get("pairs", [])]
    require(len(set(pairs)) == len(pairs) and all(all(isinstance(s, str) and s for s in pair) for pair in pairs),
            "Invalid or duplicate paragraph boundary")
    measured = {}
    for item in record.get("paragraph_gaps", []):
        pair = item.get("from_block"), item.get("to_block")
        require(pair in pairs and pair not in measured, "Unknown or repeated measured paragraph boundary")
        require(finite(item.get("gap")) and item["gap"] >= 0 and finite(item.get("line_height"), True)
                and bool(item.get("method")), "Paragraph spacing needs actual dimensions and method")
        evidence(item.get("presentation_index"))
        measured[pair] = item
    missing_pairs = [dict(from_block=a, to_block=b) for a, b in pairs if (a, b) not in measured]
    spacing = gaps.get("checked") is True and bool(gaps.get("basis")) and not missing_pairs
    if not spacing:
        issues.append("段落边界范围未核对或部分段距未测")
    presentation = True
    for name in ("visual_inventory", "navigation_inventory"):
        inventory = record.get(name, {})
        require(isinstance(inventory, dict) and isinstance(inventory.get("items", []), list), "Invalid page object inventory")
        complete = inventory.get("checked") is True and bool(inventory.get("basis"))
        ids = set()
        for item in inventory.get("items", []):
            require(isinstance(item.get("id"), str) and item["id"] not in ids, "Unknown or duplicate page object")
            ids.add(item["id"])
            if item.get("status") == "observed":
                evidence(item.get("presentation_index"))
                require(bool(item.get("observation")), "Describe the actual page or navigation observation")
            else:
                complete = False
        presentation &= complete
        if not complete:
            issues.append("图表等非文字对象尚未全部观察" if name == "visual_inventory" else "所需目录或锚点使用尚未核对")
    return {"capture_complete": (not scroll_gaps or full_dom) and fold_checked and text_complete,
            "spacing_complete": spacing, "presentation_complete": presentation,
            "capture_gaps": issues, "missing_scroll_ranges": [] if full_dom else scroll_gaps,
            "collection_mode": "full_dom_capture" if full_dom else "scroll_snapshots",
            "missing_paragraph_pairs": missing_pairs, "expected_states": expected,
            "paragraph_ratios": [item["gap"] / item["line_height"] for item in measured.values()]}


def plan(text, masked, native, url):
    require(len(text) == len(masked), "Counting mask must retain original codepoint positions")
    require(native.get("document_id") and native.get("revision_id") is not None, "Use a versioned native document import")
    blocks = []
    for item in native.get("blocks", []):
        if len(item.get("starts", [])) == 1 and item.get("length", 0) > 0:
            a, b = item["starts"][0], item["starts"][0] + item["length"]
            require(0 <= a < b <= len(text), "Native block mapping is stale")
            blocks.append({"id": item["id"], "type": item["type"], "start": a, "end": b, "quote": text[a:b]})
    paragraphs = sorted((b for b in blocks if b["type"] == "p"), key=lambda b: b["start"])
    pairs = [{"from_block": left["id"], "to_block": right["id"]} for left, right in zip(paragraphs, paragraphs[1:])
             if left["end"] <= right["start"] and not masked[left["end"]:right["start"]].strip()
             and "<!-- resource " not in text[left["end"]:right["start"]]]
    resources = [{"id": item.get("id") or "resource-%d" % i,
                  "kind": item["type"], "native_locator": copy.deepcopy(item), "status": "unobserved"}
                 for i, item in enumerate(native.get("resources", []), 1)]
    return {"version": 1, "document_url": url, "document_id": native["document_id"],
            "revision_id": str(native["revision_id"]), "text_sha256": sha(text), "text": text, "counting_text": masked,
            "blocks": blocks, "fold_inventory": {"checked": False, "basis": "", "items": []},
            "gap_inventory": {"checked": False, "basis": "核对原页实际段落邻接后确认；原文候选不能证明DOM相邻", "pairs": pairs},
            "visual_inventory": {"checked": not resources, "basis": "原生资源清单；有资源须逐项登记实际观察", "items": resources},
            "navigation_inventory": {"checked": False, "basis": "", "items": []},
            "stopping_rule": "同一版式每个状态一趟有重叠的采集；只补未覆盖区间一次。拒绝访问立即停止，版式或修订变化不混合。"}


def merge(capture_plan, frames, presentation_count):
    require(capture_plan.get("version") == 1 and isinstance(frames, list) and frames, "Provide a page plan and actual snapshots")
    text, masked = capture_plan["text"], capture_plan["counting_text"]
    require(sha(text) == capture_plan["text_sha256"] and len(text) == len(masked), "Page plan text changed")
    folds = capture_plan["fold_inventory"]
    for fold in folds.get("items", []):
        span(text, fold["span"])
    expected = ["default", "expanded"] if any(f.get("default_collapsed", True) for f in folds.get("items", [])) else ["default"]
    states, ids = {}, set()
    equivalence=capture_plan.get('revision_equivalence')
    observed_revisions={str(f.get('revision_id')) for f in frames}
    if equivalence or observed_revisions != {str(capture_plan['revision_id'])}:
        validate=sibling('native_equivalence').validate
        validate(equivalence or {},capture_plan['document_id'],observed_revisions | {str(capture_plan['revision_id'])},text)
    for frame in frames:
        require(frame.get("state") in expected, "Capture state is outside the declared page scope")
        require(frame.get("text_sha256") == capture_plan["text_sha256"]
                and frame.get("document_url") == capture_plan["document_url"]
                and (str(frame.get("revision_id")) == str(capture_plan["revision_id"]) or equivalence), "Do not merge other URLs, revisions or texts")
        require(isinstance(frame.get("capture_id"), str) and frame["capture_id"] and frame["capture_id"] not in ids,
                "Each snapshot needs a unique actual capture ID")
        ids.add(frame["capture_id"])
        require(isinstance(frame.get("lines"), list), "Snapshot lines are required")
        require(all(finite(frame.get(k), True) for k in ("viewport_width", "viewport_height", "content_height")),
                "Capture the actual viewport and content dimensions")
        require(all(abs(frame[k] - frames[0][k]) <= .5 for k in ("viewport_width", "viewport_height")),
                "Keep default and expanded captures in the same viewport layout")
        state = states.setdefault(frame["state"], [])
        if state:
            require(all(finite(frame.get(k), True) and abs(frame[k] - state[0][k]) <= .5
                        for k in ("viewport_width", "viewport_height", "content_height")),
                    "Page layout changed during capture; recapture the affected state, not a hybrid layout")
        state.append(frame)
    pages = []
    for state, snapshots in states.items():
        first = snapshots[0]
        page = {k: copy.deepcopy(first[k]) for k in ("state", "text_sha256", "presentation_index", "viewport_width", "viewport_height", "content_height")}
        page["capture_method"] = "Merged original DOM Range captures; per-snapshot evidence retained; no local rerender"
        unique, gaps, missing, hidden, used = {}, {}, [], {}, set()
        captured_blocks = {line["block_id"] for frame in snapshots for line in frame["lines"]}
        captured_positions = {}
        for frame in snapshots:
            for line in frame["lines"]:
                a, b = span(text, line["span"])
                captured_positions.setdefault(line["block_id"], set()).update(range(a, b))
        for frame in snapshots:
            for line in frame["lines"]:
                a, b = span(text, line["span"])
                key = a, b, line["block_id"]
                if key in unique:
                    require(all(abs(line[k] - unique[key][k]) <= .5 for k in ("y", "height", "font_size", "line_height")),
                            "Repeated text has conflicting line geometry; layout is not stable")
                else:
                    require(not used.intersection(range(a, b)), "Different line wraps overlap original text")
                    used.update(range(a, b))
                    unique[key] = copy.deepcopy(line)
            for item in frame.get("paragraph_gaps", []):
                key = item["from_block"], item["to_block"]
                if key in gaps:
                    require(abs(gaps[key]["gap"] - item["gap"]) <= .5, "Paragraph gap changed during capture")
                else:
                    gaps[key] = copy.deepcopy(item)
            for item in frame.get("unmeasured_content", []):
                if isinstance(item, dict) and item.get("reason_code") == "not_loaded" and item.get("block") in captured_blocks:
                    continue
                if isinstance(item, dict) and item.get("reason_code") == "text_mismatch" and "span" in item:
                    a, b = span(text, item["span"])
                    expected_positions = {i for i in range(a, b) if not masked[i].isspace()}
                    if expected_positions and expected_positions <= captured_positions.get(item.get("block"), set()):
                        continue
                if item not in missing:
                    missing.append(copy.deepcopy(item))
            for item in frame.get("hidden_spans", []):
                a, b = span(text, item)
                require(state == "default" and any(fold["span"] == {k: item[k] for k in ("start", "end", "quote")}
                        for fold in folds.get("items", [])), "Hidden text must belong to an observed default-state fold")
                require(bool(item.get("reason")) and not used.intersection(range(a, b)), "Explain actual hidden content, never hide visible rows")
                hidden[(a, b)] = copy.deepcopy(item)
        page["lines"] = sorted(unique.values(), key=lambda line: (line["span"]["start"], line["y"]))
        for i, line in enumerate(page["lines"], 1):
            line["id"] = "L%d" % i
        line_ids = {(line["span"]["start"], line["span"]["end"], line["block_id"]): line["id"] for line in page["lines"]}
        page["hidden_spans"] = list(hidden.values())
        page["unmeasured_content"] = missing
        record = {"version": 1, "document_url": capture_plan["document_url"], "document_id":capture_plan['document_id'], "revision_id": capture_plan["revision_id"],
                  "expected_states": expected, "snapshots": [{"id": f["capture_id"], "scroll_top": f.get("scroll_top"),
                      "presentation_index": f["presentation_index"], "line_ids": [line_ids[(line["span"]["start"], line["span"]["end"], line["block_id"])]
                          for line in f["lines"]], "observed_revision_id":str(f['revision_id'])} for f in snapshots],
                  "fold_inventory": copy.deepcopy(folds), "gap_inventory": copy.deepcopy(capture_plan["gap_inventory"]),
                  "paragraph_gaps": list(gaps.values()), "visual_inventory": copy.deepcopy(capture_plan["visual_inventory"]),
                  "navigation_inventory": copy.deepcopy(capture_plan["navigation_inventory"])}
        if equivalence:
            record['revision_equivalence']=copy.deepcopy(equivalence)
        hidden_blocks = {b["id"] for b in capture_plan.get("blocks", []) if any(
            a <= b["start"] and b["end"] <= z for a, z in hidden)}
        state_scope = capture_plan.get("state_gap_inventories", {}).get(state)
        if state_scope is not None:
            record["gap_inventory"] = copy.deepcopy(state_scope)
        elif hidden_blocks:
            successors = {pair["from_block"]: pair["to_block"] for pair in record["gap_inventory"]["pairs"]}
            require(len(successors) == len(record["gap_inventory"]["pairs"]), "Paragraph flow must be unambiguous")
            visible_pairs = []
            for start, end in successors.items():
                if start in hidden_blocks:
                    continue
                visited = {start}
                while end in hidden_blocks and end in successors:
                    require(end not in visited, "Paragraph flow contains a cycle")
                    visited.add(end)
                    end = successors[end]
                if end not in hidden_blocks:
                    visible_pairs.append({"from_block": start, "to_block": end})
            record["gap_inventory"]["pairs"] = visible_pairs
        record["paragraph_gaps"] = [gap for gap in record["paragraph_gaps"] if any(
            (gap["from_block"], gap["to_block"]) == (pair["from_block"], pair["to_block"])
            for pair in record["gap_inventory"]["pairs"])]
        page["capture_audit"] = record
        hidden_positions = {i for a, b in hidden for i in range(a, b)}
        uncovered = text_gaps(text, masked, used, hidden_positions)
        if uncovered:
            page["unmeasured_content"].append({"reason_code": "missing_text", "spans": uncovered})
        page["capture_summary"] = audit(page, presentation_count, not uncovered, text, masked)
        pages.append(page)
    absent = [state for state in expected if state not in states]
    for page in pages:
        page["capture_summary"]["missing_states"] = absent
        if absent:
            page["capture_summary"]["capture_complete"] = False
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--artifact", type=Path, required=True)
    p.add_argument("--metrics-input", type=Path, required=True)
    p.add_argument("--native-import", type=Path, required=True)
    p.add_argument("--native-source", type=Path, help="Authorized full native JSON; resolve repeated labels, table leaves and ordered lists")
    p.add_argument("--revision-proof", type=Path, help="Exact native content equivalence for explicitly observed revision IDs")
    p.add_argument("--url", required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("merge")
    p.add_argument("--plan", type=Path, required=True)
    p.add_argument("--capture", type=Path, action="append", required=True)
    p.add_argument("--presentation", type=Path, action="append", required=True)
    p.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "plan":
            spec = importlib.util.spec_from_file_location("page_plan_metrics", Path(__file__).with_name("metrics.py"))
            metrics = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(metrics)
            text = args.artifact.read_text("utf-8")
            inputs = json.loads(args.metrics_input.read_bytes())
            masked = metrics.visible_mask(text, args.artifact.suffix.lower() in {".md", ".markdown"}, inputs.get("exclude_spans", []))
            value = plan(text, masked, json.loads(args.native_import.read_bytes()), args.url)
            if args.native_source:
                extend=sibling('lark_page_bindings').extend
                envelope=json.loads(args.native_source.read_bytes())
                require(envelope.get('ok') is True,'Native fetch was unsuccessful')
                document=envelope['data']['document']
                require(document['document_id']==value['document_id'] and str(document['revision_id'])==value['revision_id'],'Native mapping belongs to another revision')
                value=extend(value,document['content'])
                value['native_source']={'path':str(args.native_source.resolve()),'sha256':hashlib.sha256(args.native_source.read_bytes()).hexdigest()}
            value["base_metrics_input"] = inputs
            if args.revision_proof:
                validate=sibling('native_equivalence').validate
                value['revision_equivalence']=json.loads(args.revision_proof.read_bytes())
                validate(value['revision_equivalence'],value['document_id'],{value['revision_id']},text)
            with args.out.open("x", encoding="utf-8") as handle:
                json.dump(value, handle, ensure_ascii=False, indent=2)
            result = {"status": "planned", "path": str(args.out), "blocks": len(value["blocks"])}
        else:
            require(not args.out_dir.exists(), "Use a new capture output directory")
            value = json.loads(args.plan.read_bytes())
            frames = []
            for path in args.capture:
                frame = json.loads(path.read_bytes())
                frames.extend(frame if isinstance(frame, list) else [frame])
            pages = merge(value, frames, len(args.presentation))
            result = {"status": "merged", "states": [p["state"] for p in pages],
                      "observations": [p["capture_summary"] for p in pages],
                      "presentations": [{"index": i, "path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                                        for i, path in enumerate(args.presentation)]}
            args.out_dir.mkdir(parents=True)
            retained = {"raw-captures.json": frames, "plan.json": value}
            provenance = []
            for name, content in retained.items():
                raw = (json.dumps(content, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
                destination = args.out_dir / name
                destination.write_bytes(raw)
                provenance.append({"path": str(destination.resolve()), "sha256": hashlib.sha256(raw).hexdigest()})
            if value.get('revision_equivalence'):
                validate=sibling('native_equivalence').validate
                for path in validate(value['revision_equivalence'],value['document_id'],{str(f['revision_id']) for f in frames}|{str(value['revision_id'])},value['text']):
                    provenance.append({'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
            for page in pages:
                page["capture_audit"]["provenance"] = provenance
            inputs = {**value.get("base_metrics_input", {}), "geometry": pages}
            for name, content in (("metrics-input.json", inputs), ("capture-report.json", result)):
                (args.out_dir / name).write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"status": "blocked", "reason": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
