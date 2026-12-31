"""Unresolved response forms: supply structure, never an assessment."""
def observation():
    return {"status": "pending", "rationale": "", "evidence": []}


def initial(head, dimensions, plan, supplied, references):
    completion = {"inputs": {}, "inventory_audits": {}, "annotations": {}, "dispositions": {}}
    for field in ("terms", "names", "claims", "numeric_fields", "dates", "time_order", "events"):
        if field in supplied:
            completion["inventory_audits"][field] = {"groups": [
                {"unit_ids": references.compact(plan["inventory_unit_ids"]), "reason": "", "entry_ids": []}
            ] if plan["inventory_unit_ids"] else []}
    for spec in plan["metrics"]:
        if spec["mode"] != "semantic" or spec["excluded_reason"]:
            continue
        eligible = spec["unit_ids"]
        field = spec["units"]
        if field in {"terms", "claims", "events"}:
            if field not in supplied:
                completion["annotations"][spec["id"]] = {"groups": [], "missing": {
                    "reason_code": "", "reason": "", "action": ""}}
                continue
            prefix = {"terms": "T", "claims": "C", "events": "E"}[field]
            eligible = [f"{prefix}{i:05d}" for i in range(1, len(supplied[field]) + 1)]
        completion["annotations"][spec["id"]] = {"groups": [
            {"unit_ids": references.compact(eligible), "status": "pending", "reason": "", "finding_ids": []}
        ] if eligible else []}
    return {**head, "dimensions": [{"id": key, **observation(), "score": None} for key in sorted(dimensions)],
            "findings": [], "strengths": [], "limits": [], "measurement_completion": completion,
            "metric_review": {"groups": []}}


def reader_free(head):
    return {**head, "summary": "", "experience": {"entry": "", "body": "", "use": ""}}


def reader_tasks(head, questions, free_sha):
    return {**head, "free_response_sha256": free_sha,
            "answers": [{"id": q["id"], "answer": "", "evidence": []} for q in questions]}


def final(head, task, base_sha, v2_template=None):
    form = {**head, "professional_delta": {"base_sha256": base_sha}, "withdrawals": [],
            "tasks": [{"id": r["id"], **observation(), "reader_answer_quote": ""} for r in task["requirements"]],
            "paths": {key: observation() for key in ("entry", "body", "use")},
            "constraints": [{"id": c["id"], **observation()} for c in task.get("constraints", [])],
            "ratings": {key: observation() for key in ("validity", "completion_quality", "failure_disclosure")},
            "reader_limits": [], "overall_reason": ""}
    if v2_template is not None:
        form["v2_assessment"] = v2_template
    return form
