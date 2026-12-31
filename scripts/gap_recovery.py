"""Turn missing measurements into bounded, located work instead of repeated reviews."""
import copy

SOURCE = {"sources", "quotes", "numbers", "claim_support", "event_facts"}
PAGE = {"screen_chars", "block_lines", "screens", "line_chars", "spacing", "visual_obstacles"}


def build(details, plan, inputs):
    groups = {}
    pending = details["coverage"].get("pending_ids", details["coverage"]["blocking_ids"])
    for row in details["rows"]:
        if row["id"] not in pending:
            continue
        key = row["id"]
        cause = "source_evidence" if key in SOURCE else "native_presentation" if key in PAGE else "unfinished_review"
        owner = "source_collector" if key in SOURCE else "page_collector" if key in PAGE else "professional"
        group = groups.setdefault(cause, {"cause": cause, "owner": owner, "metric_ids": [], "items": []})
        group["metric_ids"].append(key)
        locations = []
        for review in row.get("review_records", []):
            if review.get("status") not in {"uncertain", "unreviewed"}:
                continue
            for span in review.get("spans", []):
                locations.append({k: span[k] for k in ("unit_id", "start", "end") if k in span})
        group["items"].append({"metric_id": key, "label": row["label"], "missing": copy.deepcopy(row.get("missing")),
                               "locations": locations, "scope": "完整原文与原句仍见冻结材料；此处只列定位，不复制全文"})
    if "source_evidence" in groups:
        groups["source_evidence"]["recovery_order"] = {
            "catalog": "config/source-catalog.json",
            "steps": ["定位同版原始资料的相关完整段落；核对标题、版次、内容与格式",
                      "原文不可得时明确选择支持同一具体判断的独立来源；记录新归属和覆盖范围",
                      "按主张、数字、事件分别绑定证据并交专业复核，不凭下载成功或主题相关自动通过"],
            "budget": "一次恢复计划：一个原始候选、一个独立替代候选；已可读缓存复用，不循环找资料",
            "access_rule": "拒绝访问后不找同内容镜像或代理绕过；可用独立编写的其他依据，不能认证原引用",
            "limits": "历史执行和原页观测缺口仍需原始记录，不能用一般性公开指南替代"}
        groups["source_evidence"]["dependencies"] = {
            "claims": [{"id": item["id"], "span": item["span"], "source_index": item.get("source_index")}
                       for item in inputs.get("claims", []) if item.get("kind", "external_fact") == "external_fact" and
                       (item.get("source_index") is None or item.get("source_quote") is None)],
            "events": [{"id": item["id"], "span": item["span"]} for item in inputs.get("events", [])
                       if item.get("kind", "external_fact") == "external_fact" and item.get("source_index") is None]
        }
    if "native_presentation" in groups:
        page_group = groups["native_presentation"]
        page_group["recovery_order"] = {
            "adapter": "scripts/page_geometry.py",
            "steps": ["从同版飞书原生正文与块清单建立plan，核对实际折叠、段落邻接、资源及所需导航",
                      "在获准原页面分段采集，按同一状态、修订与版式合并去重；只补仍未覆盖的位置一次",
                      "以完整正文跨度、滚动区间和段落边界复算，不拿局部数据或本地重排冒充全页"],
            "stopping_rule": "拒绝访问立即停止；修订或版式变化不混合；一次定向补采后仍缺就列出位置，不重启全文评审"}
        pages = next((row.get("values") for row in details["rows"] if row["id"] == "screen_chars"), None)
        page_group["page_gaps"] = [{field: page.get(field) for field in
            ("state", "text_coverage", "missing_text_spans", "missing_scroll_ranges", "missing_paragraph_pairs", "capture_gaps")}
            for page in pages or []]
    return {"version": 1, "artifact_sha256": plan["text_sha256"], "pending_metrics": len(pending),
            "cause_count": len(groups), "groups": list(groups.values()),
            "stopping_rule": "每个依赖只做一次有界恢复计划；来源可在原始候选后选一个独立替代，不绕过访问拒绝。页面能力缺失不重试。新材料进入新run，不修改旧封存记录。"}
