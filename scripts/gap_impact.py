"""Separate unfinished evidence collection from an unjudgeable reader task."""
import copy
import hashlib
import json


CONDITIONAL = {"sources", "quotes", "numbers", "event_facts", "claim_support", "visual_obstacles"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def fingerprint(row):
    return hashlib.sha256(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def candidates(details, full=False):
    return [{"id": row["id"], "sha256": fingerprint(row), "values": row.get("values"),
             "missing": row.get("missing"),
             **({"review_records": row.get("review_records", [])} if full else {
                 "review_record_count": len(row.get("review_records", [])),
                 "details_pointer": "/" + row["id"], "details_file": "gap-details.json"})}
            for row in details["rows"] if row["id"] in CONDITIONAL
            and row["id"] in details["coverage"]["blocking_ids"]]


CONTRACT = {
    "rule": "Optional in task mode only. Missing checks stay missing. No waiver by a generic claim of low risk. Account for the exact candidate row hashes and every frozen requirement in each group. Existing missing evidence is not automatically a document error; a documented lack of adequate evidence can itself be judged as a weakness. Unread critical evidence remains unresolved.",
    "groups": "Array of {metrics:[{id,sha256}],cause:artifact_omission|reviewer_unavailable|mixed,rationale,requirements:[{id,status:judged|unresolved,rationale,evidence:[]}]}. Group only gaps with the same effect. Cover every requirement exactly once per group, including unaffected ones with a specific explanation and exact evidence. The program also checks each judgment against fresh task/path/dimension/rating results.",
    "page": "For visual_obstacles also supply page_monitor_sha256 from this packet; inspect all remaining page gaps. Full-page clearance still requires full capture; a scoped score never certifies full-page readability.",
    "boundary": "Do not turn pending facts into truth, falsity, zero or not_applicable. Confirmed critical findings and score limits remain unchanged. Strict audits do not accept exceptions. Omit this field to retain conservative blocking."
}


def apply(details, task, value, check_evidence, page_monitor=None):
    result = copy.deepcopy(details)
    supplied = value.get("gap_impact")
    result["coverage"]["scoped_pending_ids"] = []
    if supplied is None:
        return result
    require(task["measurement_policy"]["mode"] == "task", "Strict audits cannot waive unfinished measurements")
    require(isinstance(supplied, dict) and set(supplied) == {"groups"} and isinstance(supplied["groups"], list), "Invalid gap-impact review")
    rows = {row["id"]: row for row in candidates(details)}
    requirements = {r["id"]: r for r in task["requirements"]}
    outcomes = {r["id"]: r["status"] for r in value["tasks"]}
    seen, scoped, unresolved = set(), [], []
    for group in supplied["groups"]:
        require(isinstance(group, dict) and set(group) <= {"metrics", "cause", "rationale", "requirements", "page_monitor_sha256"}, "Unknown gap-impact field")
        require(group.get("cause") in {"artifact_omission", "reviewer_unavailable", "mixed"}
                and isinstance(group.get("rationale"), str) and group["rationale"].strip(), "Explain whether evidence is absent in the artifact or unavailable to the reviewer")
        entries = group.get("metrics")
        require(isinstance(entries, list) and entries, "Identify affected pending measurements")
        keys = []
        for entry in entries:
            key = entry.get("id")
            require(key in rows and key not in seen and entry.get("sha256") == rows[key]["sha256"], "Gap review must bind each current pending row exactly once")
            seen.add(key); keys.append(key)
        if "visual_obstacles" in keys:
            require(page_monitor and page_monitor["closed"] is True
                    and group.get("page_monitor_sha256") == fingerprint(page_monitor), "Visual scope needs a bound, explicitly closed page-acquisition record")
        items = group.get("requirements")
        require(isinstance(items, list) and len(items) == len(requirements)
                and {r.get("id") for r in items} == set(requirements), "Assess the gap against every frozen reader requirement")
        critical_pending = []
        for item in items:
            require(item.get("status") in {"judged", "unresolved"} and isinstance(item.get("rationale"), str)
                    and item["rationale"].strip(), "Explain each requirement-level evidence impact")
            if item["status"] == "judged":
                require(outcomes[item["id"]] != "unassessed", "Cannot waive a gap while its task is unassessed")
                check_evidence(item.get("evidence"))
            elif requirements[item["id"]]["critical"]:
                require(outcomes[item["id"]] == "unassessed", "Unresolved critical evidence must remain an unassessed task")
                critical_pending.append(item["id"])
        (unresolved if critical_pending else scoped).extend(keys)
    result["coverage"]["blocking_ids"] = [key for key in details["coverage"]["blocking_ids"] if key not in scoped]
    result["coverage"]["scoped_pending_ids"] = scoped
    result["gap_impact"] = {"groups": copy.deepcopy(supplied["groups"]), "unresolved_metric_ids": unresolved,
        "rule": "Scoped pending measurements remain unfinished; only their effect on this task's score was assessed."}
    return result
