"""Inventory measurement dependencies before roles start; one bounded repair plan."""


SOURCE_METRICS = {"sources", "quotes", "numbers", "claim_support", "event_facts"}
PAGE_METRICS = {"screen_chars", "block_lines", "screens", "line_chars", "spacing"}
LEXICAL_INPUTS = {
    "zh_char": ("wordlists.zh_char", "缺wordlists.zh_char：需版本及实际汉字条目，可按任务范围配置包内完整字表"),
    "en_word": ("wordlists.en_word", "缺wordlists.en_word：需版本及实际英文词条；无适用英文时由完整测量确认不适用"),
    "zh_words": ("tokenization", "缺tokenization：需覆盖全文的分词位置、方法和版本，并提供词表或逐词词频查询记录"),
    "function_words": ("pos_tokens", "缺pos_tokens：需覆盖适用全文的词元位置、词性、方法和版本，以及虚词与介词分类映射")
}


def build(plan, supplied, source_records, resource_records, measurement=None):
    measured = {row["id"]: row for row in (measurement or {}).get("rows", [])}
    rows = []
    for spec in plan["metrics"]:
        key = spec["id"]
        if spec["excluded_reason"]:
            state, reason = "not_applicable", spec["excluded_reason"]
        elif spec["mode"] == "geometry" or spec.get("presentation_only"):
            pages = supplied.get("geometry", [])
            values = measured.get(key, {}).get("values")
            complete = bool(pages) and isinstance(values, list) and all(
                page.get("text_coverage") == 1 and not page.get("unmeasured_content") and
                page.get("capture_complete") is True and
                (key != "spacing" or page.get("spacing_complete") is True) for page in values)
            if complete and any(page.get("hidden_characters") for page in values):
                complete = any(page["state"] == "expanded" for page in values)
            state = "ready" if complete else "partial" if pages else "unavailable"
            reason = ("实际行框覆盖完整；最终仍核对呈现判断" if complete else
                      "已有局部实页行框，但覆盖、展开状态或段距仍不完整" if pages else
                      "未提供原载体的完整行框；截图只能支持已查看范围的视觉判断")
        elif key in SOURCE_METRICS:
            value = measured.get(key, {}).get("values")
            complete = isinstance(value, dict) and value.get("complete") is True
            if complete:
                state, reason = "ready", "登记条目的来源依赖已满足；支持程度仍由专业角色判断"
            elif value is not None:
                state, reason = "partial", "逐项来源绑定或字面对齐仍有缺口，不能用任意一份可读来源代替"
            else:
                state, reason = "awaiting_review", "先建立逐项主张、数字或事件清单，再检查各自来源；现有来源数量不证明依赖完整"
        elif spec["mode"] in {"input", "formula"}:
            field = spec.get("input", "readability")
            ready = supplied.get(field) is not None
            if key in {"zh_char", "en_word"}:
                ready = key in supplied.get("wordlists", {})
            state = "ready" if ready else "unavailable"
            reason = ("所需结构化资源已准备，仍须复算及覆盖检查" if ready else
                      LEXICAL_INPUTS[key][1] if key in LEXICAL_INPUTS else
                      "缺结构化输入" + field + "；按该指标的计算标准补齐原始记录，不能直接填统计结果")
            if key == "opening":
                state, reason = "awaiting_review", "由专业角色明确开头范围及必答位置，不默认字数等于首屏"
        elif spec["mode"] == "human":
            state, reason = ("ready", "已提供真人记录，仍须检查协议与缺项") if supplied.get("human") else ("unavailable", "未提供实际真人记录，不模拟数据")
        else:
            state, reason = "awaiting_review", "本轮程序或专业、独立读者角色执行"
        owner = "page_collector" if key in PAGE_METRICS else "source_collector" if key in SOURCE_METRICS else "professional"
        entry = {"id": key, "label": spec["label"], "state": state, "reason": reason, "owner": owner}
        if key in LEXICAL_INPUTS and state == "unavailable":
            entry["required_input"] = LEXICAL_INPUTS[key][0]
        if key in PAGE_METRICS and isinstance(measured.get(key, {}).get("values"), list):
            entry["page_dependency"] = "page_capture"
        rows.append(entry)
    page_values = measured.get("screen_chars", {}).get("values")
    page_evidence_complete = isinstance(page_values, list) and bool(page_values) and all(
        p.get("capture_complete") is True and p.get("text_coverage") == 1
        and p.get("presentation_complete") is True and not p.get("unmeasured_content") for p in page_values)
    return {"version": 2, "text_sha256": plan["text_sha256"], "metrics": rows,
            "page_evidence_complete": page_evidence_complete,
            "page_capture": [{field: page.get(field) for field in
                ("state", "text_coverage", "missing_text_spans", "missing_scroll_ranges", "missing_paragraph_pairs", "capture_gaps")}
                for page in page_values or []],
            "sources": source_records, "resources": resource_records,
            "repair_limit": 1, "rule": "依赖缺失不算不适用；一次定向补测不改原文、范围或评分政策，不重跑全部角色"}


def repairable(details, preflight, plan):
    dependencies = {r["id"]: r["state"] for r in preflight["metrics"]}
    specs = {r["id"]: r for r in plan["metrics"]}
    candidates, blocked = [], []
    pending = details["coverage"].get("pending_ids", details["coverage"]["blocking_ids"])
    for key in pending:
        row = next(r for r in details["rows"] if r["id"] == key)
        entry = {"id": key, "label": row["label"], "missing": row.get("missing")}
        if row.get("awaiting_reader"):
            entry["reason"] = "等待同轮独立读者及终评汇总，不属于专业漏做"
            blocked.append(entry)
            continue
        source_dependent = key in SOURCE_METRICS
        readable_sources = any(s["usable"] for s in preflight["sources"])
        entry["owner"] = "professional"
        page_dependency = key in PAGE_METRICS or key == "visual_obstacles"
        page_incomplete = any(dependencies.get(k) in {"partial", "unavailable"} for k in PAGE_METRICS)
        page_incomplete |= preflight.get("page_evidence_complete") is False
        input_missing = (row.get("missing") or {}).get("reason_code") in {"missing_input", "unavailable_tool"}
        source_values_missing = isinstance(row.get("values"), dict) and row["values"].get("complete") is False
        if page_dependency and page_incomplete and input_missing:
            entry.update(owner="page_collector", reason="缺实际页面覆盖或操作证据；审稿角色不能用文字复核补出行框")
            blocked.append(entry)
        elif source_dependent and input_missing and (source_values_missing or dependencies[key] == "partial" or
                (row.get("values") is not None and row.get("review_records"))):
            entry.update(owner="source_collector", reason="逐项已核后仍缺对应来源；先补来源，不向同一审稿角色重复派发材料缺口")
            blocked.append(entry)
        elif dependencies.get(key) == "unavailable" or (source_dependent and not readable_sources):
            entry["owner"] = "source_collector" if source_dependent else "page_collector" if page_dependency else "host"
            blocked.append(entry)
        elif specs[key]["mode"] == "human":
            blocked.append(entry)
        else:
            candidates.append(entry)
    return {"candidates": candidates, "unavailable": blocked}
