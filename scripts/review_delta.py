"""Lossless review transport: reuse frozen judgments and exact evidence."""
import copy
import json


def require(ok, message):
    if not ok:
        raise ValueError(message)


def registry(*reviews):
    found = {}
    def visit(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key == "evidence" and isinstance(child, list):
                    for item in child:
                        if isinstance(item, dict) and item.get("kind") in {"quote", "absence", "presentation"}:
                            found.setdefault(json.dumps(item, ensure_ascii=False, sort_keys=True), copy.deepcopy(item))
                else:
                    visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)
    for review in reviews:
        visit(review)
    return {f"E{i:04d}": item for i, item in enumerate(found.values(), 1)}


def evidence_view(value, evidence):
    lookup = {json.dumps(item, ensure_ascii=False, sort_keys=True): key for key, item in evidence.items()}
    def visit(current):
        if isinstance(current, list):
            return [visit(item) for item in current]
        if not isinstance(current, dict):
            return current
        result = {}
        for key, child in current.items():
            if key == "evidence" and isinstance(child, list):
                result[key] = []
                for item in child:
                    reference = lookup.get(json.dumps(item, ensure_ascii=False, sort_keys=True))
                    result[key].append({"ref": reference} if reference else copy.deepcopy(item))
            else:
                result[key] = visit(child)
        return result
    return visit(value)


def expand_evidence(value, evidence):
    def visit(current):
        if isinstance(current, list):
            return [visit(item) for item in current]
        if not isinstance(current, dict):
            return current
        result = {}
        for key, child in current.items():
            if key == "evidence" and isinstance(child, list):
                items = []
                for item in child:
                    if isinstance(item, dict) and "ref" in item:
                        require(set(item) == {"ref"} and isinstance(item["ref"], str) and item["ref"] in evidence,
                                "Unknown or mixed evidence reference")
                        items.append(copy.deepcopy(evidence[item["ref"]]))
                    else:
                        items.append(copy.deepcopy(item))
                result[key] = items
            else:
                result[key] = visit(child)
        return result
    return visit(value)


def apply(value, previous, previous_sha256):
    result = copy.deepcopy(value)
    if "professional_delta" not in result:
        return result
    change = result.pop("professional_delta")
    require(isinstance(change, dict) and change.get("base_sha256") == previous_sha256,
            "Professional delta belongs to another frozen review")
    allowed = {"base_sha256", "dimensions", "upsert_findings", "remove_findings", "strengths", "limits"}
    require(set(change) <= allowed, "Unknown professional delta field")
    require(not ({"dimensions", "findings", "strengths", "limits"} & set(result)),
            "Do not mix complete professional fields with professional_delta")
    dimensions = change.get("dimensions", [])
    upserts, removals = change.get("upsert_findings", []), change.get("remove_findings", [])
    for items in (dimensions, upserts):
        require(isinstance(items, list) and all(isinstance(item, dict) and isinstance(item.get("id"), str) for item in items),
                "Delta replacements need identified objects")
        require(len({item["id"] for item in items}) == len(items), "Duplicate delta replacement")
    known = {item["id"] for item in previous["dimensions"]}
    require({item["id"] for item in dimensions} <= known, "Unknown dimension replacement")
    require(isinstance(removals, list) and all(isinstance(item, str) for item in removals)
            and len(set(removals)) == len(removals), "Invalid finding removals")
    require(set(removals) <= {item["id"] for item in previous["findings"]}, "Cannot remove an unknown finding")
    require(not (set(removals) & {item["id"] for item in upserts}), "Cannot remove and upsert the same finding")
    replacements = {item["id"]: item for item in dimensions}
    result["dimensions"] = [copy.deepcopy(replacements.get(item["id"], item)) for item in previous["dimensions"]]
    remaining = {item["id"]: copy.deepcopy(item) for item in previous["findings"] if item["id"] not in removals}
    remaining.update({item["id"]: copy.deepcopy(item) for item in upserts})
    result["findings"] = list(remaining.values())
    for key in ("strengths", "limits"):
        result[key] = copy.deepcopy(change.get(key, previous[key]))
    return result
