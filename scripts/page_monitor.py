"""Close an explicit original-page acquisition checklist, not a scroll count."""
import hashlib


def require(ok, message):
    if not ok:
        raise ValueError(message)


def required_checks(plan):
    checks = {"reading-flow": "正文阅读流、顶部至末尾的实际已看范围",
              "fold-states": "默认折叠、必要展开及隐藏范围",
              "navigation": "任务需要的目录、锚点及内部跳转"}
    for item in plan.get("visual_inventory", {}).get("items", []):
        checks[item["id"] + ":view"] = "原页对象：" + item["kind"]
        if item["kind"] in {"sheet", "table"}:
            checks[item["id"] + ":horizontal"] = "横向全部列及必要行范围"
    # Native Docx tables are not embedded resource tokens; include both inventories.
    for block in plan.get("blocks", []):
        if block.get("type") == "table":
            checks[block["id"] + ":view"] = "原生正文表格：" + str(block.get("start")) + "～" + str(block.get("end"))
            checks[block["id"] + ":horizontal"] = "原生正文表格的全部横向列及必要行范围"
    return checks


def inspect(plan, record, text, presentations):
    require(plan.get("text_sha256") == hashlib.sha256(text.encode()).hexdigest(), "Page acquisition plan belongs to different text")
    require(isinstance(record, dict) and set(record) == {"plan_sha256", "attempt", "checks", "stopping_reason"}, "Page monitor needs its frozen plan, checks and stopping reason")
    require(type(record["attempt"]) is int and record["attempt"] in {1, 2}, "Allow initial collection and at most one targeted recovery")
    require(isinstance(record["stopping_reason"], str) and record["stopping_reason"].strip(), "Explain why collection stopped")
    expected = required_checks(plan)
    rows = record["checks"]
    require(isinstance(rows, list) and len(rows) == len(expected) and {r.get("id") for r in rows} == set(expected), "Do not drop horizontal, fold, navigation or resource checks from the page plan")
    gaps, observed, excluded = [], [], []
    for row in rows:
        key, status = row["id"], row.get("status")
        require(status in {"observed", "incomplete", "unavailable", "not_applicable"}
                and isinstance(row.get("basis"), str) and row["basis"].strip(), "Every page check needs its actual state and observation or remaining gap")
        if status == "not_applicable":
            require(key in {"fold-states", "navigation"}, "Native content and tables cannot disappear as not applicable")
            excluded.append(key)
        if status == "observed":
            indexes = row.get("presentation_indexes")
            require(isinstance(indexes, list) and indexes and all(type(i) is int and 0 <= i < len(presentations) for i in indexes), "Observed page checks need bound actual-page evidence")
            if key.endswith(":horizontal"):
                columns = row.get("columns", {})
                count, ranges = columns.get("total"), columns.get("observed_ranges")
                require(type(count) is int and count > 0 and isinstance(ranges, list), "Horizontal inspection needs actual column coverage, including a fitting table")
                covered = set()
                for pair in ranges:
                    require(isinstance(pair, list) and len(pair) == 2 and all(type(i) is int for i in pair)
                            and 1 <= pair[0] <= pair[1] <= count, "Invalid observed table column range")
                    covered.update(range(pair[0], pair[1] + 1))
                require(covered == set(range(1, count + 1)), "A table's right-hand columns remain unseen")
            observed.append(key)
        if status in {"incomplete", "unavailable"}:
            require(isinstance(row.get("next_action"), str) and row["next_action"].strip(), "Preserve a located gap and its next action")
            gaps.append(row)
    return {"version": 1, "artifact_sha256": plan["text_sha256"], "plan_sha256": record["plan_sha256"],
            "attempt": record["attempt"], "closed": True, "complete": not gaps,
            "expected_checks": len(expected), "observed_ids": observed, "not_applicable_ids": excluded,
            "gaps": gaps, "checks": rows, "stopping_reason": record["stopping_reason"],
            "boundary": "Closed means every acquisition item is accounted for, not all are observed. Geometry and full-page acceptance remain separate."}
