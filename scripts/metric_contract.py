"""Metric coverage contract: every registered check must produce an accountable result."""
import copy
import hashlib
import json
import math
import re
import statistics


def require(ok, message):
    if not ok:
        raise ValueError(message)


INPUT_FIELDS = {"basis", "exclude_spans", "wordlists", "terms", "names", "claims", "numeric_fields", "dates",
                "time_order", "opening", "geometry", "tokenization", "pos_tokens", "readability", "human", "events"}
INVENTORIES = ("terms", "names", "claims", "numeric_fields", "dates", "time_order", "events")
CHECKS = {
    "Q05": "关键主体、动作、条件、因果、否定和指代能否准确还原？",
    "Q08": "标题是否兑现，段落是否各有作用且前后承接？",
    "Q09": "删除或替换可疑表达后，是否保留必要内容且降低成本？",
    "Q10": "语气、声音、视角、责任和所知范围是否合适？",
    "Q11": "句法关系和节奏是否服务理解或所选文学效果？",
    "Q12": "例子、细节和意象是否对这篇内容有具体作用？",
    "Q13": "情绪和判断是否有文中依据，或属于有用的表达？",
    "Q14": "表达是否具有本作品的具体选择，而非可任意移植的套语？",
    "Q16": "最终载体在声明范围内能否阅读、定位和使用？"
}
RESPONSE = {
    "inputs": "Only missing structured metric inputs; frozen inputs cannot be replaced. See references/metric-calculations.md.",
    "inventory_audits": "For EACH of terms/names/claims/numeric_fields/dates/time_order/events: {groups:[{unit_ids:[B IDs],reason,entry_ids:[registered IDs]}]}. Account for every block once, including blocks with no applicable items. Link every inventory entry at least once. Missing inventory requires a missing-input disposition instead, never a fabricated empty list.",
    "annotations": "For EACH selected semantic metric: {groups:[{unit_ids:[IDs],status:pass|issue|uncertain|not_applicable,reason,finding_ids:[]}]}. Category metrics use their declared categories plus uncertain/not_applicable only. Cover every eligible unit exactly once or give explicit missing:{reason_code,reason,action}. Issue must link overlapping evidence. Never supply values or rates.",
    "dispositions": "For EVERY still unmeasured metric: {metric_id:{reason_code:missing_input|unavailable_tool|requires_human,reason,action}}. Missing core measurements withhold the overall score. Do not claim not_applicable to avoid missing inputs.",
    "added_signal_review": "When newly supplied inventories produce source/numeric/date/term/name anomalies: {groups:[{matches:[{kind,start,end,quote}],decision:issue|retain|uncertain,reason,finding_ids:[]}]}. Original positions identify new matches without needing generated signal IDs. Same-location issue findings are required; unresolved anomalies withhold the overall score.",
    "error_spans": "For grammar/copyediting issues: {metric_id:[{start,end,quote,finding_id}]}. Every issue unit needs an exact error location; contextual evidence quotes are not error counts.",
    "inheritance": "Final review may omit measurement_completion to reuse the frozen initial result; any change requires a complete replacement. Inputs and annotations stay bound to this artifact and plan."
}


def build(text, measurement, task, catalog):
    specs = catalog["metrics"]
    ids = [s["id"] for s in specs]
    require(len(ids) == len(set(ids)) and all(s.get("formula") and s.get("standard") and
            (s["mode"] != "semantic" or s.get("calculation")) for s in specs), "Incomplete or duplicate metric specification")
    require(set(ids) == {key for values in catalog["original_groups"].values() for key in values}, "Original metric groups and registered implementation diverged")
    units = {}
    for prefix, items in (("S", measurement["sentence_units"]), ("B", measurement["block_units"])):
        for i, item in enumerate(items, 1):
            units[f"{prefix}{i:05d}"] = {k: item[k] for k in ("start", "end", "quote")}
    opening_blocks = measurement["block_units"][:1]
    if opening_blocks and opening_blocks[0].get("kind") == "heading":
        opening_blocks = measurement["block_units"][:2]
    end = opening_blocks[-1]["end"] if opening_blocks else 0
    if end:
        units["O00001"] = {"start": 0, "end": end, "quote": text[:end]}
    if text:
        for key in CHECKS:
            units[key] = {"start": 0, "end": len(text), "quote": text}
    entries = []
    for spec in specs:
        entry = copy.deepcopy(spec)
        exclusion = None
        if spec.get("profiles") and task["profile"] not in spec["profiles"]:
            exclusion = "本指标不适用于当前文体；功能性开头与文学阅读线索分别检查"
        if (spec["mode"] == "geometry" or spec.get("presentation_only")) and task["presentation"] == "not_applicable":
            exclusion = "任务写前明确只评文字，不评价实页呈现"
        if spec["mode"] == "human" and not task.get("human_evaluation", False):
            exclusion = "本次为AI预评，未安排真人实验；真人指标不在本次范围"
        if spec["mode"] == "formula" and not measurement.get("readability_applicable", True):
            exclusion = "本次语言范围不适用包内已实现的英文Flesch公式；未声称测量中文可读性"
        entry["excluded_reason"] = exclusion
        if spec["mode"] == "semantic":
            prefix = {"sentences": "S", "blocks": "B", "opening": "O", "checks": "Q",
                      "terms": "T", "claims": "C", "events": "E"}[spec["units"]]
            entry["unit_ids"] = [key for key in units if key.startswith(prefix)] if not exclusion else []
        entries.append(entry)
    body = {"version": catalog["version"], "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "profile": task["profile"], "presentation": task["presentation"], "metrics": entries, "units": units,
            "measurement_policy": copy.deepcopy(task.get("measurement_policy", {"mode": "strict"})),
            "inventory_unit_ids": [key for key in units if key.startswith("B")], "professional_check_questions": CHECKS,
            "dynamic_unit_rule": "After supplying terms/claims/events, generate T/C/E + five-digit 1-based list index as annotation IDs. Term positions use first visible exact match, not the first match in raw markup. Missing inventory needs explicit missing; empty requires complete audit.",
            "semantic_rate_rule": "按原文单元各标一次。普通比例=确认分子÷已标适用单元（含待核、排除有理由的不适用）；未标单元不入局部比例但计覆盖缺口。零分母留空。语态仅以纯主动和纯被动为分母。语义标注可复算，不是客观真值。",
            "response_contract": RESPONSE}
    body["plan_sha256"] = hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return body


def packet_view(plan):
    result = copy.deepcopy(plan)
    result["units"] = {key: {"start": unit["start"], "end": unit["end"]} for key, unit in plan["units"].items()}
    result["unit_text_rule"] = "All units refer to artifact_text[start:end]. Do not repeat the document for each question or annotation. Full exact spans are frozen in metric-plan.json."
    return result


def compact_view(plan, references):
    result = packet_view(plan)
    for metric in result["metrics"]:
        if "unit_ids" in metric:
            metric["unit_ids"] = references.compact(metric["unit_ids"])
    result["inventory_unit_ids"] = references.compact(result["inventory_unit_ids"])
    result["unit_reference_rule"] = (
        "A list item S00001..S00003 selects exactly S00001,S00002,S00003, inclusively. "
        "Ranges preserve explicit coverage, not a default pass; read each selected unit. "
        "Use separate groups for different judgments. No wildcards, unknown IDs, holes, overlaps or implied statuses. "
        "Complete explicit lists remain accepted. Exact full units remain in metric-plan.json."
    )
    return result


def expand_completion(completion, plan, supplied, references):
    """Expand transport only; the existing coverage and evidence checks still run."""
    result = copy.deepcopy(completion)
    audits = result.get("inventory_audits", {})
    require(isinstance(audits, dict), "Provide inventory_audits as an object")
    for audit in audits.values():
        require(isinstance(audit, dict) and isinstance(audit.get("groups"), list), "Invalid inventory audit")
        for group in audit["groups"]:
            require(isinstance(group, dict), "Invalid inventory audit group")
            group["unit_ids"] = references.expand(group.get("unit_ids"), plan["inventory_unit_ids"])
    annotations = result.get("annotations", {})
    require(isinstance(annotations, dict), "Provide structured semantic annotations")
    specs = {s["id"]: s for s in plan["metrics"] if s["mode"] == "semantic" and not s["excluded_reason"]}
    for key, annotation in annotations.items():
        require(key in specs and isinstance(annotation, dict), "Unknown semantic metric annotation")
        spec = specs[key]
        field = spec["units"]
        if field in {"terms", "claims", "events"}:
            prefix = {"terms": "T", "claims": "C", "events": "E"}[field]
            eligible = ([f"{prefix}{i:05d}" for i in range(1, len(supplied[field]) + 1)]
                        if field in supplied else [u for u in plan["units"] if u.startswith("S")])
        else:
            eligible = spec["unit_ids"]
        require(isinstance(annotation.get("groups", []), list), "Invalid annotation groups")
        for group in annotation.get("groups", []):
            require(isinstance(group, dict), "Invalid annotation group")
            group["unit_ids"] = references.expand(group.get("unit_ids"), eligible)
    return result


def merge_inputs(frozen, completion):
    require(isinstance(completion, dict) and set(completion) <= {"inputs", "annotations", "dispositions", "inventory_audits", "added_signal_review", "error_spans"},
            "Provide measurement_completion with only documented fields")
    extra = completion.get("inputs", {})
    require(isinstance(extra, dict) and set(extra) <= INPUT_FIELDS, "Unknown metric completion input")
    require("exclude_spans" not in extra or extra["exclude_spans"] == frozen.get("exclude_spans"),
            "Freeze text exclusions at prepare; late exclusions change the counting scope")
    combined = copy.deepcopy(frozen)
    for key, value in extra.items():
        require(key not in combined or combined[key] == value, "Frozen metric inputs cannot be replaced: " + key)
        combined[key] = value
    return combined


def validate_inventory(text, plan, supplied, completion, term_locations):
    audits = completion.get("inventory_audits")
    require(isinstance(audits, dict) and set(audits) <= set(INVENTORIES), "Provide inventory_audits for the seven input inventories")
    blocks = set(plan["inventory_unit_ids"])
    for key in INVENTORIES:
        if key not in supplied:
            require(key not in audits, "Cannot audit an inventory that was not supplied: " + key)
            continue
        inventory = supplied[key]
        require(isinstance(inventory, list) and all(isinstance(x, dict) for x in inventory), "Invalid inventory: " + key)
        ids = [item.get("id") for item in inventory]
        require(all(isinstance(i, str) and i for i in ids) and len(ids) == len(set(ids)), "Every inventory entry needs a unique id: " + key)
        audit = audits.get(key)
        require(isinstance(audit, dict) and set(audit) == {"groups"} and isinstance(audit["groups"], list), "Inventory was not reviewed across the evaluated scope: " + key)
        checked, linked = set(), set()
        for group in audit["groups"]:
            require(set(group) <= {"unit_ids", "reason", "entry_ids"}, "Unknown inventory audit field")
            unit_ids, entry_ids = group.get("unit_ids"), group.get("entry_ids")
            require(isinstance(unit_ids, list) and unit_ids and len(unit_ids) == len(set(unit_ids)) and set(unit_ids) <= blocks
                    and not checked.intersection(unit_ids), "Duplicate or unknown inventory audit block: " + key)
            require(isinstance(group.get("reason"), str) and group["reason"].strip(), "Explain inventory inclusions and exclusions")
            require(isinstance(entry_ids, list) and len(entry_ids) == len(set(entry_ids)) and set(entry_ids) <= set(ids), "Unknown inventory entry reference: " + key)
            checked.update(unit_ids)
            linked.update(entry_ids)
            for entry_id in entry_ids:
                item = inventory[ids.index(entry_id)]
                location = item.get("span")
                if key == "terms":
                    location = term_locations[ids.index(entry_id)]
                if location is not None:
                    require(any(plan["units"][u]["start"] <= location["start"] < location["end"] <= plan["units"][u]["end"] for u in unit_ids),
                            "Inventory entry belongs to another audited block: " + key)
        require(checked == blocks and linked == set(ids), "Inventory audit omitted blocks or entries: " + key)


def complete(text, task, plan, base, supplied, completion, findings, measure, semantic, lexical, human_module, config, sources, presentation_count, markdown, references=None, policy=None, factual=None):
    supplied = merge_inputs(supplied, completion)
    if references is not None:
        completion = expand_completion(completion, plan, supplied, references)
    measured = measure(text, config, supplied, sources=sources, presentation_count=presentation_count, markdown=markdown)
    term_locations = (next(row["values"] for row in measured["rows"] if row["id"] == "terms") or {}).get("locations", [])
    validate_inventory(text, plan, supplied, completion, term_locations)
    annotations = completion.get("annotations", {})
    require(isinstance(annotations, dict), "Provide structured semantic annotations")
    require(isinstance(completion.get("error_spans", {}), dict) and set(completion.get("error_spans", {})) <= {"grammar", "copyediting"}, "Unknown confirmed-error span metric")
    specs = [copy.deepcopy(s) for s in plan["metrics"] if s["mode"] == "semantic" and not s["excluded_reason"]]
    units = copy.deepcopy(plan["units"])
    for spec in specs:
        field = spec["units"]
        if field not in {"terms", "claims", "events"}:
            continue
        prefix = {"terms": "T", "claims": "C", "events": "E"}[field]
        if field not in supplied:
            require(isinstance(annotations.get(spec["id"], {}).get("missing"), dict), "Missing semantic inventory needs explicit missing work: " + field)
            spec["unit_ids"] = [u for u in units if u.startswith("S")]
            continue
        spec["unit_ids"] = []
        for i, item in enumerate(supplied[field], 1):
            location = item.get("span")
            if field == "terms":
                location = term_locations[i - 1]
            if field == "events":
                require({"event_time", "reference_time", "report_time", "status", "condition", "basis"} <= set(item)
                        and item["basis"] in {"source", "internal", "unknown"}, "Declare event time, reference, report time, state, condition and evidence basis")
            unit_id = f"{prefix}{i:05d}"
            units[unit_id] = location
            spec["unit_ids"].append(unit_id)
    require(set(annotations) == {s["id"] for s in specs}, "Missing or unexpected semantic metric annotations")
    old_matches = {(s["kind"], s["match"]["start"], s["match"]["end"]) for s in base["signals"]}
    added = [copy.deepcopy(s) for s in measured["signals"] if (s["kind"], s["match"]["start"], s["match"]["end"]) not in old_matches]
    lookup = {(s["kind"], s["match"]["start"], s["match"]["end"]): s for s in added}
    reviewed_matches = set()
    extra_review = completion.get("added_signal_review", {"groups": []})
    require(isinstance(extra_review, dict) and set(extra_review) == {"groups"} and isinstance(extra_review["groups"], list), "Invalid added-signal review")
    for group in extra_review["groups"]:
        matches = group.get("matches")
        require(isinstance(matches, list) and matches and group.get("decision") in {"issue", "retain", "uncertain"}
                and isinstance(group.get("reason"), str) and group["reason"].strip(), "Explain each additional anomaly review")
        links = group.get("finding_ids", [])
        require(isinstance(links, list) and len(links) == len(set(links)) and set(links) <= {f["id"] for f in findings}, "Unknown additional-anomaly finding")
        for match in matches:
            key = (match.get("kind"), match.get("start"), match.get("end"))
            require(key in lookup and key not in reviewed_matches and match.get("quote") == lookup[key]["match"]["quote"], "Unknown, duplicate or stale added anomaly")
            signal = lookup[key]
            if group["decision"] == "issue":
                require(links and any(e.get("kind") == "quote" and e.get("file", "artifact.txt") == "artifact.txt"
                    and signal["context"]["start"] < e["end"] and e["start"] < signal["context"]["end"]
                    for f in findings if f["id"] in links for e in f["evidence"]), "Additional anomaly issue needs overlapping finding evidence")
            signal.update(review_decision=group["decision"], review_reason=group["reason"], finding_ids=links)
            reviewed_matches.add(key)
    anomaly_metrics = {"source_binding": ("sources", "quotes"), "numeric_field": ("numbers",), "date": ("dates",),
                       "date_order": ("date_order",), "term": ("terms",), "name": ("names",)}
    pending_anomalies = {metric for s in added if s["kind"] in anomaly_metrics and s.get("review_decision") not in {"retain", "issue"}
                         for metric in s.get("metric_ids", anomaly_metrics[s["kind"]])}
    rows = {row["id"]: copy.deepcopy(row) for row in measured["rows"]}
    for row in base["rows"]:
        if row["id"] in {"defensive_review", "reader_tasks", "all_required_answers"}:
            rows[row["id"]] = copy.deepcopy(row)
    for spec in specs:
        if spec["id"] == "voice":
            spec["denominator_categories"] = ["active", "passive"]
    simple_specs = [{k: v for k, v in spec.items() if k in {"id", "label", "unit_ids", "formula", "categories", "positive", "denominator_categories"}} for spec in specs]
    for row in semantic.aggregate(text, units, simple_specs, annotations, findings):
        rows[row["id"]] = row
        row["scope"] = "由本轮AI专业角色逐单元标注，程序复算；确认问题、待确认和未查分开，比例不代表真人理解或客观语义真值"
        if row["id"] == "claim_support" and "claims" in supplied:
            for record in row["review_records"]:
                for unit_id in record["unit_ids"]:
                    claim = supplied["claims"][int(unit_id[1:]) - 1]
                    if factual and factual.claim_kind(claim) != "external_fact":
                        require(record["status"] == "not_applicable", "Proposals and authorized examples are excluded from external fact support, not counted as verified facts")
                    elif record["status"] == "pass":
                        if factual and "derivation" in claim:
                            require(factual.derived(claim["derivation"], sources)["status"] == "match", "A supported derived claim needs a matching source-bound calculation")
                            continue
                        index, quote = claim.get("source_index"), claim.get("source_quote")
                        require(type(index) is int and 0 <= index < len(sources) and isinstance(sources[index], str)
                                and isinstance(quote, str) and quote and quote in sources[index],
                                "A supported claim needs readable bound source evidence, not an ungrounded pass")
        if row["id"] == "tense" and "events" in supplied:
            for record in row["review_records"]:
                if record["status"] == "pass":
                    for unit_id in record["unit_ids"]:
                        event = supplied["events"][int(unit_id[1:]) - 1]
                        linguistic = event.get("language_basis")
                        if linguistic is not None:
                            require(isinstance(linguistic, dict) and set(linguistic) == {"rationale", "anchors"}
                                    and isinstance(linguistic["rationale"], str) and linguistic["rationale"].strip()
                                    and isinstance(linguistic["anchors"], list) and linguistic["anchors"], "Language consistency needs explicit contextual evidence")
                            for anchor in linguistic["anchors"]:
                                a, b = anchor.get("start"), anchor.get("end")
                                require(type(a) is int and type(b) is int and 0 <= a < b <= len(text) and anchor.get("quote") == text[a:b], "Language evidence must match the current text")
                            require(any(a["start"] < event["span"]["end"] and event["span"]["start"] < a["end"] for a in linguistic["anchors"]), "Language evidence must overlap its event")
                            continue
                        unresolved = {"", "unknown", "未知", "待确认", "待定", "未提供", "未注明", "n/a", "null", "none", "unspecified"}
                        require(event["basis"] != "unknown" and isinstance(event.get("status"), str)
                                and event["status"].strip().casefold() not in unresolved
                                and all(isinstance(event.get(k), str) and event[k].strip().casefold() not in unresolved for k in ("event_time", "reference_time", "report_time")),
                                "Unresolved event time/state must remain uncertain, not pass")
                        if event["basis"] == "source":
                            index, quote = event.get("source_index"), event.get("source_quote")
                            require(type(index) is int and 0 <= index < len(sources) and isinstance(sources[index], str)
                                    and isinstance(quote, str) and quote and quote in sources[index], "Source-based event consistency needs bound source evidence")
        error_positions = set()
        if row["id"] in {"grammar", "copyediting"} and isinstance(row.get("values"), dict):
            declared = completion.get("error_spans", {}).get(row["id"], [])
            require(isinstance(declared, list), "List exact confirmed error spans separately from context quotes")
            issue_units = {u for record in row["review_records"] if record["status"] == "issue" for u in record["unit_ids"]}
            covered_error_units = set()
            for error in declared:
                a, b = error.get("start"), error.get("end")
                require(type(a) is int and type(b) is int and 0 <= a < b <= len(text) and error.get("quote") == text[a:b], "Confirmed error span differs from original")
                affected = {u for u in issue_units if units[u]["start"] <= a < b <= units[u]["end"]}
                require(affected, "Confirmed error must be inside an actual issue unit, not contextual evidence")
                require(error.get("finding_id") in row["finding_ids"], "Error span needs the linked issue finding")
                require(any(e.get("kind") == "quote" and e.get("file", "artifact.txt") == "artifact.txt"
                            and e["start"] < b and a < e["end"] for f in findings if f["id"] == error["finding_id"] for e in f["evidence"]),
                        "Confirmed error span must overlap its own finding evidence")
                error_positions.add((a, b))
                covered_error_units.update(affected)
            require(covered_error_units == issue_units, "Every erroneous unit needs an exact error span")
            row["values"].update(error_positions=len(error_positions), visible_characters=measured["visible_characters"],
                errors_per_1000_characters=1000 * len(error_positions) / measured["visible_characters"] if measured["visible_characters"] else None)
    rows["structure_units"] = dict(id="structure_units", label="结构单元数量", state="measured",
        values={kind: sum(b["kind"] == kind for b in measured["block_units"]) for kind in ("heading", "paragraph", "list", "cell")},
        scope="按提取后的显式结构分别计数；文学对话和诗体角色另由完整标注统计")
    rows["material_findings"] = dict(id="material_findings", label="重大问题去重数", state="measured",
        values={"critical": sum(f["severity"] == "critical" for f in findings), "material": sum(f["severity"] == "material" for f in findings),
                "finding_ids": [f["id"] for f in findings if f["severity"] in {"critical", "material"}]}, scope="复用原问题编号；同一问题不因命中多指标重复计数")
    if "reading_paths" in base:
        paths = base["reading_paths"]
        rows["reading_burden"] = dict(id="reading_burden", label="关键障碍与额外阅读负担", state="partial" if any(p["status"] == "unassessed" for p in paths.values()) else "measured",
            values={"blocked_paths": [key for key, p in paths.items() if p["status"] == "blocked"],
                    "extra_burden_paths": [key for key, p in paths.items() if p["status"] in {"minor_friction", "material_barrier"}],
                    "pending_paths": [key for key, p in paths.items() if p["status"] == "unassessed"],
                    "barriers": sum(f["reading_effect"] == "barrier" for f in findings),
                    "extra_burden": sum(f["reading_effect"] == "extra_burden" for f in findings),
                    "barrier_finding_ids": [f["id"] for f in findings if f["reading_effect"] == "barrier"],
                    "extra_burden_finding_ids": [f["id"] for f in findings if f["reading_effect"] == "extra_burden"],
                    "pending_finding_ids": [f["id"] for f in findings if f["reading_effect"] == "unassessed"]},
            scope="开头、必要正文、实际使用分开核对；路径次数不当作独立问题数，问题按原编号去重；必要推理和文学慢读不计额外负担")
    for row in lexical.lexical(text, measured["counting_text"], {k: v for k, v in supplied.items() if k != "tokenization"}, measured["sentence_units"]):
        if row["id"] == "zh_words":
            continue
        rows[row["id"]] = row
    if task.get("human_evaluation", False):
        human_rows = human_module.aggregate(supplied.get("human"), [r["id"] for r in task["requirements"]])
        for row in human_rows:
            rows[row["id"]] = row
        complete_count = sum(r["state"] in {"measured", "not_applicable"} for r in human_rows)
        people = (supplied.get("human") or {}).get("participants", [])
        elapsed = [p["elapsed_seconds"] for p in people if "elapsed_seconds" in p]
        time_complete = bool(people) and len(elapsed) == len(people)
        rows["human"] = dict(id="human", label="真人测量汇总", state="measured" if complete_count == len(human_rows) and time_complete else "partial" if complete_count or elapsed else "unmeasured",
            values={"methods": len(human_rows), "completed_methods": complete_count,
                    "reading_seconds": {"n": len(elapsed), "median": statistics.median(elapsed) if elapsed else None,
                                        "p90": sorted(elapsed)[math.ceil(len(elapsed) * .9) - 1] if elapsed else None},
                    "missing_records": len(human_rows) - complete_count + (0 if time_complete else 1)},
            scope="真人理解、完成、定位、费力、续读、延时复述、偏好和返工分别记录，不能用一种结果替代另一种")
    if not next(s for s in plan["metrics"] if s["id"] == "readability")["excluded_reason"]:
        rows["readability"] = semantic.readability(text, measured["counting_text"], measured["sentence_units"], supplied.get("readability"), sentence_scope=True)
    if task["profile"] in {"functional", "message"} and "opening" in supplied:
        require({a.get("id") for a in supplied["opening"]["answers"]} == {r["id"] for r in task["requirements"] if r["critical"]}
                and len(supplied["opening"]["answers"]) == sum(r["critical"] for r in task["requirements"]),
                "Opening denominator must include every frozen critical requirement exactly once")
    dispositions = completion.get("dispositions", {})
    require(isinstance(dispositions, dict) and set(dispositions) <= {s["id"] for s in plan["metrics"]}, "Unknown missing-metric disposition")
    final, used, missing = [], set(), []
    for spec in plan["metrics"]:
        key = spec["id"]
        if spec["excluded_reason"]:
            row = dict(id=key, label=spec["label"], state="not_applicable", values=None, scope=spec["excluded_reason"])
        else:
            row = rows.get(key, dict(id=key, label=spec["label"], state="unmeasured", values=None, scope="缺少本次输入"))
        if key in {"reader_tasks", "all_required_answers", "reading_burden"} and key not in rows:
            row = dict(id=key, label=spec["label"], state="partial", values=None,
                       scope="专业初检阶段尚未接收读者续答；终评必须由已封存的读者回答自动补齐", awaiting_reader=True)
        if key == "function_words" and not re.search(r"[A-Za-z\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]", measured["counting_text"]):
            row = dict(id=key, label=spec["label"], state="not_applicable", values=None, scope="没有可进行词性统计的语言内容")
        row["formula"], row["standard"], row["mode"] = spec["formula"], spec["standard"], spec["mode"]
        if "calculation" in spec:
            row["calculation"] = spec["calculation"]
        row["label"] = spec["label"]
        incomplete = row["state"] == "unmeasured"
        incomplete |= bool(row.get("awaiting_reader"))
        incomplete |= key in pending_anomalies
        values = row.get("values")
        if isinstance(values, dict) and values.get("coverage") is not None:
            incomplete |= values["coverage"] < 1 or values.get("uncertain", 0) > 0
        if isinstance(values, dict) and values.get("complete") is False:
            incomplete = True
        if key == "date_order" and isinstance(values, dict):
            incomplete |= values.get("unchecked", 0) > 0
        if key in {"reader_tasks", "all_required_answers"} and isinstance(values, dict):
            incomplete |= values.get("unassessed", 0) > 0
        if key == "reading_burden" and isinstance(values, dict):
            incomplete |= bool(values.get("pending_paths")) or bool(values.get("pending_finding_ids"))
        if key == "defensive_review" and isinstance(values, dict):
            incomplete |= values.get("pending", 0) > 0
        if spec["mode"] == "geometry" and row["state"] != "not_applicable" and isinstance(values, list):
            incomplete |= any(p.get("unmeasured_content") for p in values)
            incomplete |= any(p.get("text_coverage") != 1 for p in values)
            incomplete |= any(p.get("capture_complete") is not True for p in values)
            incomplete |= any(p.get("hidden_characters") for p in values) and not any(p["state"] == "expanded" for p in values)
            if key == "spacing":
                incomplete |= any(p.get("spacing_complete") is not True for p in values)
        if key == "visual_obstacles" and row["state"] != "not_applicable" and task["presentation"] != "not_applicable":
            pages = next((r.get("values") for r in measured["rows"] if r["id"] == "screen_chars"), None)
            incomplete |= not pages or any(p.get("capture_complete") is not True or
                p.get("text_coverage") != 1 or p.get("presentation_complete") is not True or
                p.get("unmeasured_content") for p in pages)
        if spec["mode"] == "human" and isinstance(values, dict):
            incomplete |= (values.get("missing_records") or 0) > 0
        if incomplete:
            disposition = dispositions.get(key)
            annotation_missing = annotations.get(key, {}).get("missing")
            if disposition is None and annotation_missing:
                disposition = annotation_missing
            if disposition is None and key in {"reader_tasks", "all_required_answers", "reading_burden"}:
                disposition = {"reason_code": "missing_input", "reason": row["scope"], "action": "补齐本次读者回答或未评阅读路径的依据后，重新核对同一稿件"}
            if disposition is None and key in pending_anomalies:
                disposition = {"reason_code": "missing_input", "reason": "补充清单定位到尚未确认的原文异常。", "action": "对照原文和来源补齐added_signal_review，确认保留、有问题或待确认。"}
            if disposition is None and (key in {"numeric_consistency", "event_facts"} or key == "numbers" and isinstance(values, dict)):
                disposition = {"reason_code": "missing_input", "reason": row["scope"], "action": "补齐本轮数字算式或历史事件证据；语言一致性与外部真实性分别核对"}
            require(isinstance(disposition, dict) and set(disposition) == {"reason_code", "reason", "action"}
                    and disposition["reason_code"] in {"missing_input", "unavailable_tool", "requires_human"}
                    and all(isinstance(disposition[k], str) and disposition[k].strip() for k in ("reason", "action")),
                    "Missing metric needs a concrete cause and next action: " + key)
            require(disposition["reason_code"] != "requires_human" or spec["mode"] == "human", "AI-executable metric cannot be deferred as human-only: " + key)
            row["missing"] = disposition
            row["scope"] += "；" + disposition["reason"] + "；补齐方式：" + disposition["action"]
            missing.append(key)
            if key in dispositions:
                used.add(key)
        row["execution_complete"] = not incomplete
        row["method_state"] = row["state"]
        if not incomplete and row["state"] == "partial":
            row["state"] = "measured"
        if row["state"] == "not_applicable":
            row["assessment"] = "not_applicable"
        elif incomplete:
            row["assessment"] = "needs_input"
        elif spec["mode"] == "semantic" and spec["formula"] != "category_rate":
            target = values["issues"] == 0 if spec["formula"] == "issue_rate" else values["numerator"] == values["denominator"]
            row["assessment"] = "pass" if target else "fail"
        else:
            row["assessment"] = "observed"
        final.append(row)
    require(set(dispositions) == used, "Disposition cannot suppress a completed or out-of-scope metric")
    result = copy.deepcopy(base)
    result["rows"] = final
    result["metric_plan_sha256"] = plan["plan_sha256"]
    result["coverage"] = coverage(final)
    result["coverage"]["blocking_ids"] = missing
    if policy is not None:
        result["coverage"] = policy.apply(result["coverage"], task["measurement_policy"])
    result["inventory_audits"] = completion.get("inventory_audits", {})
    # Preserve new input anomalies even though the original candidate IDs were frozen before expert review.
    for item in added:
        item["id"] = "X" + str(len(result["signals"]) + 1).zfill(5)
        item.setdefault("review_decision", "unreviewed")
        item.setdefault("review_reason", "补充输入后新定位的提示，尚未逐项确认")
        item.setdefault("finding_ids", [])
        result["signals"].append(item)
    result["review_summary"].update(candidates=len(result["signals"]),
        reviewed=sum(s.get("review_decision") != "unreviewed" for s in result["signals"]),
        unreviewed=sum(s.get("review_decision") == "unreviewed" for s in result["signals"]),
        confirmed=sum(s.get("review_decision") == "issue" for s in result["signals"]),
        retained=sum(s.get("review_decision") == "retain" for s in result["signals"]),
        uncertain=sum(s.get("review_decision") == "uncertain" for s in result["signals"]))
    return result


def coverage(rows):
    states = {name: sum(row["state"] == name for row in rows) for name in ("measured", "partial", "unmeasured", "not_applicable")}
    applicable = [row for row in rows if row["state"] != "not_applicable"]
    done = sum(row.get("execution_complete", False) for row in applicable)
    return {"registered": len(rows), **states, "applicable": len(applicable), "execution_complete": done,
            "execution_ratio": done / len(applicable) if applicable else None}
