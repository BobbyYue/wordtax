"""Link measured candidates to contextual review, then render readable details."""
import copy
import csv
import io
import importlib.util
import json
from pathlib import Path


_spec = importlib.util.spec_from_file_location("grading_measurement_status", Path(__file__).with_name("measurement_status.py"))
status_display = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(status_display)
_reading_spec = importlib.util.spec_from_file_location("grading_metric_reading", Path(__file__).with_name("metric_reading.py"))
reading = importlib.util.module_from_spec(_reading_spec)
_reading_spec.loader.exec_module(reading)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def overlap(a, b):
    return a[0] < b[1] and b[0] < a[1]


def reviewed(text, measurement, review, findings):
    require(isinstance(review, dict) and isinstance(review.get("groups"), list), "Provide the metric candidate review, including an empty groups list when none")
    result = copy.deepcopy(measurement)
    known = {s["id"]: s for s in result["signals"]}
    issues = {f["id"]: f for f in findings}
    completed, redundant, excessive = set(), set(), []
    for group in review["groups"]:
        ids, decision, reason = group.get("signal_ids"), group.get("decision"), group.get("reason")
        require(isinstance(ids, list) and ids and len(ids) == len(set(ids)) and set(ids) <= set(known), "Metric review references unknown or duplicate candidates")
        require(not (completed & set(ids)), "Metric candidates reviewed twice")
        require(decision in {"issue", "retain", "uncertain"} and isinstance(reason, str) and reason.strip(), "Explain contextual disposition of metric candidates")
        linked = group.get("finding_ids", [])
        require(isinstance(linked, list) and len(linked) == len(set(linked)) and set(linked) <= set(issues), "Metric review refers to an unknown finding")
        if decision == "issue":
            require(linked, "Confirmed metric problems must reference an evidenced finding; no automatic penalty")
            for signal_id in ids:
                context = known[signal_id]["context"]
                require(any(e.get("kind") == "quote" and e.get("file", "artifact.txt") == "artifact.txt"
                            and overlap((context["start"], context["end"]), (e["start"], e["end"]))
                            for finding_id in linked for e in issues[finding_id]["evidence"]), "Metric problem must link to evidence at the actual candidate, not an unrelated issue")
        spans = group.get("excessive_spans", [])
        require(isinstance(spans, list), "List confirmed unnecessary expression spans")
        for item in spans:
            a, b = item.get("start"), item.get("end")
            require(decision == "issue" and type(a) is int and type(b) is int and 0 <= a < b <= len(text)
                    and item.get("quote") == text[a:b], "Only confirmed issues can provide exact unnecessary spans")
            matched = [s for s in ids if known[s]["kind"] == "defensive"
                       and known[s]["context"]["start"] <= a < b <= known[s]["context"]["end"]
                       and overlap((a, b), (known[s]["match"]["start"], known[s]["match"]["end"]))]
            require(matched, "Unnecessary expression span must overlap a reviewed defensive candidate")
            redundant.update(matched)
            excessive.append((a, b))
        if decision == "issue":
            require(all(known[s]["kind"] != "defensive" or s in redundant for s in ids),
                    "Confirmed unnecessary defensive wording needs an exact excessive_span per candidate")
        for signal_id in ids:
            known[signal_id].update(review_decision=decision, review_reason=reason, finding_ids=linked)
        completed.update(ids)
    require(set(result["review_signal_ids"]) <= completed, "Priority metric candidates have no contextual review")
    for item in result["signals"]:
        item.setdefault("review_decision", "unreviewed")
        item.setdefault("review_reason", "本次未逐项复核；保留为筛查候选")
        item.setdefault("finding_ids", [])
    merged = []
    for a, b in sorted(set(excessive)):
        if merged and a < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    excess_chars = sum(sum(not c.isspace() for c in measurement["counting_text"][a:b]) for a, b in merged)
    result.pop("counting_text", None)
    defensive = [s for s in result["signals"] if s["kind"] == "defensive"]
    checked = [s for s in defensive if s["review_decision"] != "unreviewed"]
    pending = sum(s["review_decision"] in {"unreviewed", "uncertain"} for s in defensive)
    available = bool(checked) or not defensive
    denominator = result["visible_characters"]
    result["rows"].append({"id": "defensive_review", "label": "限定或否定表达的复核", "state": "partial" if pending else "measured" if denominator else "not_applicable",
        "values": {"candidates": len(defensive), "reviewed": len(checked), "confirmed_unnecessary": len(redundant) if available else None,
                   "pending": pending, "unnecessary_characters": excess_chars if available else None,
                   "ratio": excess_chars / denominator if available and denominator else None},
        "scope": "D只数当前候选中确认多余的表达；R为已确认多余片段的字符并集占比。未复核不当作没问题，零命中也不代表全文没有废话"})
    result["review_summary"] = {"candidates": len(known), "priority": len(result["review_signal_ids"]), "reviewed": len(completed),
                                "unreviewed": len(known) - len(completed), "confirmed": sum(s["review_decision"] == "issue" for s in known.values()),
                                "retained": sum(s["review_decision"] == "retain" for s in known.values()),
                                "uncertain": sum(s["review_decision"] == "uncertain" for s in known.values())}
    return result


def task_statistics(details, task, assessments):
    result = copy.deepcopy(details)
    ids = {r["id"] for r in task["requirements"] if r["critical"]}
    chosen = [a for a in assessments if a["id"] in ids]
    counts = {state: sum(a["status"] == state for a in chosen) for state in ("met", "partial", "failed", "unassessed")}
    result["rows"].append({"id": "reader_tasks", "label": "AI试读关键问题的核对", "state": "partial" if counts["unassessed"] else "measured",
        "values": {"met": counts["met"], "partial": counts["partial"], "failed": counts["failed"], "unassessed": counts["unassessed"],
                   "denominator": len(ids), "ratio": counts["met"] / len(ids) if ids else None},
        "scope": "汇总写前关键问题的评审标注；不是真人理解率，也不是客观语义真值"})
    all_counts = {state: sum(a["status"] == state for a in assessments) for state in ("met", "partial", "failed", "unassessed")}
    result["rows"].append({"id": "all_required_answers", "label": "全部必答内容覆盖", "state": "partial" if all_counts["unassessed"] else "measured",
        "values": {**all_counts, "denominator": len(task["requirements"]), "ratio": all_counts["met"] / len(task["requirements"])},
        "scope": "全部预定问题，包含非关键项；依据独立读者原始回答与正文支持逐项核对"})
    return result


def number(value):
    if value is None:
        return "未测"
    if type(value) is float:
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return str(value)


def percentage(value):
    return f"{value * 100:.1f}%" if value is not None else "无比例"


def values_text(row):
    v, key = row["values"], row["id"]
    if v is None:
        return "未测"
    if row["state"] == "not_applicable":
        return "无适用内容"
    if key == "claim_support":
        return (f"登记命题{v['eligible']}项；外部事实{v['denominator']}项；已有证据支持{v['passed']}项；"
                f"待核{v['uncertain']}项；另{v['excluded']}项为提案或示例等，不进入事实支持比例")
    if key == "visual_obstacles":
        return (f"登记{v['eligible']}块；有页面依据可判断{v['passed'] + v['issues']}块；"
                f"待核{v['uncertain']}块；确认问题{v['issues']}项")
    if key == "professional_checks":
        return f"适用{v['denominator']}题；通过{v['passed']}题；确认问题{v['issues']}题；待核{v['uncertain']}题"
    if key == "text":
        return f"{v['characters']}字符；中文{v['han_characters']}字；英文{v['english_words']}词"
    if "p90" in v:
        return f"共{v['count']}项；均值{number(v['mean'])}；中位数{number(v['median'])}；90%位置{number(v['p90'])}；最长{number(v['max'])}"
    if key == "repetition":
        return f"重复{v['repeated']}/{v['sentences']}句（{percentage(v['ratio'])}）"
    if key in {"attention", "defensive"}:
        return f"{v['occurrences']}处；每千字符{number(v['per_1000_characters'])}处"
    if key in {"zh_char", "en_word", "zh_words"}:
        if v.get("reference_mode") == "frequency":
            return (f"词频参照{v['provider']} {v['version']}；查询{v['denominator']}词次；查得{v['known']}；"
                    f"低频{v['low']}/{v['known']}（{percentage(v['ratio'])}）；未查得{v['unknown']}；筛查起点Zipf<{number(v['low_below'])}")
        return f"表外{v['outside']}/{v['denominator']}次（{percentage(v['ratio'])}）；去重{v['unique']}项；词表{v['version']}"
    if key in {"terms", "sources", "quotes", "numbers", "opening"}:
        numerator = next(v[name] for name in ("explained", "bound", "matched", "covered") if name in v)
        pending = f"；缺来源证据{v['pending']}项" if key == "numbers" and v.get("pending") else ""
        return f"{numerator}/{v['denominator']}（{percentage(v['ratio'])}）" + pending
    if key in {"names", "delimiters"}:
        return f"{v['occurrences']}处提示"
    if key == "dates":
        if "unsupported" not in v:
            return f"已查{v['checked']}项；旧版解析失败{v['invalid']}项（不等于非法日期）"
        return f"已查{v['checked']}项；日历错误{v['invalid']}项；格式待核{v['unsupported']}项"
    if key == "numeric_consistency":
        return f"适用算式{v['eligible']}项；已算{v['checked']}；一致{v['matched']}；不一致{v['mismatched']}；分母为零{v['undefined']}；待补{v['pending']}"
    if key == "event_facts":
        return f"历史事件{v['eligible']}项；已绑定证据{v['checked']}；待核{v['pending']}"
    if key == "date_order":
        return f"共{v['denominator']}项；冲突{v['conflicts']}；未核{v['unchecked']}"
    if key == "defensive_review":
        return f"候选C={v['candidates']}；已复核{v['reviewed']}；确认多余D={number(v['confirmed_unnecessary'])}；待核{v['pending']}；已确认多余字符占比R={percentage(v['ratio'])}"
    if key in {"reader_tasks", "all_required_answers"}:
        return f"正确{v['met']}/{v['denominator']}（{percentage(v['ratio'])}）；部分{v['partial']}；失败{v['failed']}；未测{v['unassessed']}"
    if isinstance(v, dict):
        if key == "reading_burden":
            return f"关键障碍{v['barriers']}项；额外负担{v['extra_burden']}项；待分类{len(v['pending_finding_ids'])}项；路径待核{len(v['pending_paths'])}项"
        if key == "material_findings":
            return f"关键问题{v['critical']}项；实质问题{v['material']}项（按问题编号去重）"
        if key == "structure_units":
            return f"标题{v['heading']}；段落{v['paragraph']}；列表项{v['list']}；表格单元格{v['cell']}"
        if key.startswith("human_"):
            suffix = f"；缺记录{number(v.get('missing_records'))}"
            if key in {"human_comprehension", "human_delayed_recall"}:
                return f"答对{number(v.get('correct'))}/{number(v.get('denominator'))}（{percentage(v.get('ratio'))}）；未答{number(v.get('unanswered'))}" + suffix
            if key == "human_effort":
                return f"实际评分{number(v.get('n'))}人；中位{number(v.get('median'))}；范围{v.get('range')}（1—7）" + suffix
            if key == "human_locating":
                return f"定位成功{number(v.get('success'))}/{number(v.get('denominator'))}；成功者中位{number(v.get('median_seconds'))}秒；P90={number(v.get('p90_seconds'))}秒" + suffix
            if key == "human_preference":
                return f"胜{number(v.get('win'))}、平{number(v.get('tie'))}、负{number(v.get('loss'))}；偏好{percentage(v.get('ratio'))}；不可评{number(v.get('unassessable'))}" + suffix
            if key == "human_rework":
                return f"完成{number(v.get('completed'))}/{number(v.get('denominator'))}；主动中位{number(v.get('median_active_seconds'))}秒；等待中位{number(v.get('median_waiting_seconds'))}秒" + suffix
            return f"完成{number(v.get('completed', v.get('continued')))}/{number(v.get('denominator'))}（{percentage(v.get('ratio'))}）" + suffix
        if key == "readability":
            return f"Flesch Reading Ease={number(v.get('score'))}；词{v.get('words')}；句{v.get('sentences')}；音节{v.get('syllables')}；覆盖{percentage(v.get('coverage'))}"
        if "coverage" in v:
            if key == "voice":
                categories = v["categories"]
                return (f"主动{categories['active']}；被动{categories['passive']}；混合{categories['mixed']}；其他{categories['other']}；"
                        f"待确认{v['uncertain']}；被动/(主动+被动)={percentage(v['ratio'])}")
            if key == "structure_roles":
                labels = {"prose": "正文", "heading": "标题", "list": "列表", "cell": "表格单元格", "dialogue": "对话", "verse": "诗行单元", "stanza": "诗节单元", "other": "其他"}
                return "；".join(labels[k] + str(n) for k, n in v["categories"].items()) + f"；已查{v['checked']}/{v['eligible']}"
            if key in {"grammar", "copyediting"}:
                return (f"错误单元{v['issues']}/{v['denominator']}（{percentage(v['ratio'])}）；"
                        f"去重错误位置{v.get('error_positions', 0)}；每千字符{number(v.get('errors_per_1000_characters'))}处；"
                        f"待确认{v['uncertain']}；覆盖{percentage(v['coverage'])}")
            return (f"已检查{v.get('checked', 0)}/{v.get('eligible', v.get('denominator', 0))}；覆盖{percentage(v['coverage'])}；"
                    f"确认问题{v.get('issues', 0)}；待确认{v.get('uncertain', 0)}；比例{percentage(v.get('ratio'))}")
        if key == "function_words":
            return f"虚词{v['function']}/{v['denominator']}（{percentage(v['function_ratio'])}）；介词{v['preposition']}/{v['denominator']}（{percentage(v['preposition_ratio'])}）"
        return json.dumps(v, ensure_ascii=False, sort_keys=True)
    parts = []
    for page in v:
        state = "默认显示" if page["state"] == "default" else "全部展开"
        if key == "screen_chars":
            text = f"首屏{number(page['first'])}；中位数{number(page['median'])}；最多{page['max']}字符"
            if "observed_screens" in page:
                text += f"；观测{page['observed_screens']}/{page['total_screen_bins']}屏"
        elif key == "block_lines":
            text = f"最长{page['max']}行"
        elif key == "screens":
            text = f"{number(page['screens'])}屏"
        elif key == "line_chars":
            text = f"每行中位数{number(page['median'])}；最多{page['max']}字符"
        else:
            gap = "无适用段落边界" if page.get("spacing_complete") and page["paragraph_ratio_median"] is None else number(page["paragraph_ratio_median"])
            text = f"行高/字号{number(page['line_ratio_median'])}；段距/行高{gap}"
        if page.get("text_coverage") != 1:
            text += f"；正文行框覆盖{percentage(page.get('text_coverage'))}"
        if page.get("capture_complete") is False:
            text += "；采集范围未完整核对"
        if key == "spacing" and page.get("missing_paragraph_pairs"):
            text += f"；缺{len(page['missing_paragraph_pairs'])}处适用段距"
        parts.append(state + "：" + text)
    return "；".join(parts)


def escape(text):
    value = str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for char in ("\\", "|", "*", "_", "`", "[", "]"):
        value = value.replace(char, "\\" + char)
    return value.replace("\n", " ")


def statistics_table(details, compact=False, context=None):
    lines = ["| 检查项 | 查到了什么 | 怎样理解 | 是否需要处理 |", "|---|---|---|---|"]
    for row in details["rows"]:
        view = reading.explain(row, context)
        lines.append("| " + escape(row["label"]) + " | " + escape(view["result"]) + " | " + escape(view["meaning"])
                     + " | " + escape(view["action"]) + " |")
    return "\n".join(lines)


def coverage_text(details):
    coverage = details.get("coverage")
    if coverage is None:
        return "本记录尚未提供全指标执行覆盖统计。"
    missing = coverage.get("blocking_ids", [])
    names = {row["id"]: row["label"] for row in details["rows"]}
    pending = coverage.get("pending_ids", missing)
    result = (f"指标执行：登记{coverage['registered']}项；适用{coverage['applicable']}项，"
              f"已测完{coverage['execution_complete']}项，尚待核{len(pending)}项；不适用{coverage['not_applicable']}项。")
    if missing:
        result += "整体分待评；尚需补齐：" + "、".join(names[key] for key in missing) + "。"
    diagnostic = coverage.get("diagnostic_pending_ids", [])
    if diagnostic:
        result += "按写前任务范围单列的诊断缺测：" + "、".join(names[key] for key in diagnostic) + "；仍保留缺口，不记为通过。"
    return result


def sentence_rows(text, details):
    grouped = {}
    priority = set(details["review_signal_ids"])
    for item in details["signals"]:
        c = item["context"]
        key = (c["start"], c["end"])
        row = grouped.setdefault(key, {"context": c, "signals": [], "priority": False})
        row["signals"].append(item)
        row["priority"] |= item["id"] in priority
    return sorted(grouped.values(), key=lambda r: (not r["priority"], r["context"]["start"]))


def marked_quote(row):
    context = row["context"]
    spans = []
    for item in row["signals"]:
        for h in item["highlights"]:
            a, b = max(h["start"], context["start"]), min(h["end"], context["end"])
            if a < b:
                spans.append((a, b))
    merged = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    position, parts = context["start"], []
    raw = context["quote"]
    base = context["start"]
    for a, b in merged:
        parts.extend([escape(raw[position - base:a - base]), "**" + escape(raw[a - base:b - base]) + "**"])
        position = b
    parts.append(escape(raw[position - base:context["end"] - base]))
    return "".join(parts)


def sentence_table(details, limit=None):
    rows = sentence_rows("", details)
    if not rows:
        return "本次规则没有筛选出重点原句；这不代替全文语义检查。"
    lines = ["| 原文位置 | 重点原句 | 筛选原因 | 复核结果 |", "|---|---|---|---|"]
    decisions = {"issue": "确认需要调整", "retain": "保留", "uncertain": "待确认", "unreviewed": "未逐项复核"}
    for row in rows if limit is None else rows[:limit]:
        items, c = row["signals"], row["context"]
        location = c.get("heading", "正文") + "，第" + str(min(i["line"] for i in items)) + "行"
        reasons = list(dict.fromkeys(i["reason"] for i in items))
        results = list(dict.fromkeys(decisions[i["review_decision"]] + "：" + i["review_reason"] for i in items))
        display = copy.deepcopy(row)
        if limit is not None and len(c["quote"]) > 200:
            first = min(h["start"] for i in items for h in i["highlights"])
            start = max(c["start"], first - 40)
            end = min(c["end"], start + 200)
            display["context"] = {**c, "start": start, "end": end, "quote": c["quote"][start - c["start"]:end - c["start"]]}
        quote = marked_quote(display)
        if display["context"] != c:
            quote += "…（完整原句见明细）"
        lines.append("| " + escape(location) + " | " + quote + " | " + escape("；".join(reasons)) + " | " + escape("；".join(results)) + " |")
    if limit is not None and len(rows) > limit:
        lines.append(f"\n此处显示{limit}/{len(rows)}条原句，完整原句及复核状态见[完整量化明细](metrics-details.md)。")
    return "\n".join(lines)


def appendix(details, preview_limit=None, context=None):
    summary = details["review_summary"]
    lines = ["## 量化检查明细", "", coverage_text(details), "", "统计用于定位，不直接决定分数；未测和不适用项目同样逐项列出。", "",
             statistics_table(details, compact=preview_limit is not None, context=context), "", "## 需要重点复核的原句", "",
             f"筛选{summary['candidates']}处候选；已复核{summary['reviewed']}处，未逐项复核{summary['unreviewed']}处。原句中加粗的是触发筛查的部分。", "",
             sentence_table(details, preview_limit), ""]
    if preview_limit is None and all("formula" in row for row in details["rows"]):
        lines.extend(["## 原始统计、计算方法与评分关系", "", "| 检查项 | 原始统计值 | 计算方法 | 判定标准 | 评分关系 |", "|---|---|---|---|---|"])
        lines.extend("| " + escape(row["label"]) + " | " + escape(values_text(row)) + " | " + escape(row.get("calculation", row["formula"]))
                     + " | " + escape(row["standard"]) + " | " + escape(reading.explain(row, context)["score_effect"]) + " |" for row in details["rows"])
    return "\n".join(lines)


def csv_files(details, context=None):
    def csv_bytes(rows):
        handle = io.StringIO(newline="")
        writer = csv.writer(handle)
        for row in rows:
            writer.writerow(["'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value for value in row])
        return handle.getvalue().encode("utf-8-sig")
    states = {"measured": "已统计", "partial": "部分统计", "unmeasured": "未测", "not_applicable": "不适用"}
    decisions = {"issue": "确认需要调整", "retain": "保留", "uncertain": "待确认", "unreviewed": "未逐项复核"}
    metrics = [["检查项", "统计值", "执行状态", "范围", "计算方法", "判定标准", "执行完整", "方法", "判定",
                "查到了什么", "怎样理解", "是否需要处理", "评分关系"]]
    for row in details["rows"]:
        view = reading.explain(row, context)
        metrics.append([row["label"], values_text(row), status_display.execution(row), row["scope"],
                        row.get("calculation", row.get("formula", "")), row.get("standard", ""),
                        row.get("execution_complete", ""), status_display.method(row), status_display.judgment(row),
                        *[view[key] for key in ("result", "meaning", "action", "score_effect")]])
    sentences = [["原文位置", "完整原句", "触发片段", "筛选原因", "复核结果", "复核理由"]]
    for row in sentence_rows("", details):
        items, c = row["signals"], row["context"]
        sentences.append([c.get("heading", "正文") + "，第" + str(min(i["line"] for i in items)) + "行", c["quote"],
                          "；".join(dict.fromkeys(i["match"]["quote"] for i in items)), "；".join(dict.fromkeys(i["reason"] for i in items)),
                          "；".join(dict.fromkeys(decisions[i["review_decision"]] for i in items)), "；".join(dict.fromkeys(i["review_reason"] for i in items))])
    return {"metrics.csv": csv_bytes(metrics), "sentences.csv": csv_bytes(sentences)}
