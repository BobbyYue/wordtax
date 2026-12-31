"""Freeze which missing checks prevent this task's score before reading results."""
import copy


DIAGNOSTIC = {"zh_char", "en_word", "zh_words", "function_words", "readability",
              "screen_chars", "block_lines", "screens", "line_chars", "spacing",
              "attention", "defensive", "voice", "structure_roles", "structure_units",
              "text", "sentence_zh", "sentence_en", "paragraph", "list", "cell", "repetition"}


def freeze(task, catalog):
    ids = {m["id"] for m in catalog["metrics"]}
    supplied = task.get("measurement_policy")
    if supplied is None:
        # Existing callers retain strict behavior; task-specific scope is explicit.
        return {"mode": "strict", "required_metrics": sorted(ids),
                "basis": "默认完整指标检查；任一适用缺测使整体分待评"}
    if not isinstance(supplied, dict) or set(supplied) != {"mode", "required_metrics", "basis"}:
        raise ValueError("measurement_policy needs mode, required_metrics and basis before review")
    if supplied["mode"] not in {"strict", "task"} or not isinstance(supplied["basis"], str) or not supplied["basis"].strip():
        raise ValueError("Declare a supported measurement policy and its task basis")
    requested = supplied["required_metrics"]
    if not isinstance(requested, list) or any(not isinstance(x, str) for x in requested) or len(requested) != len(set(requested)) or not set(requested) <= ids:
        raise ValueError("Unknown or duplicate required measurement")
    if supplied["mode"] == "strict":
        if set(requested) != ids:
            raise ValueError("Strict measurement scope includes every registered metric")
    else:
        minimum = ids - DIAGNOSTIC
        if not minimum <= set(requested):
            raise ValueError("Task policy cannot waive substantive, evidence, reader or applicable human checks")
    return copy.deepcopy(supplied)


def task_default(catalog, basis):
    return {"mode": "task", "required_metrics": sorted({m["id"] for m in catalog["metrics"]} - DIAGNOSTIC), "basis": basis}


def apply(coverage, policy):
    result = copy.deepcopy(coverage)
    pending = list(result["blocking_ids"])
    required = set(policy["required_metrics"])
    result["pending_ids"] = pending
    result["blocking_ids"] = [key for key in pending if key in required]
    result["diagnostic_pending_ids"] = [key for key in pending if key not in required]
    result["score_scope"] = policy["mode"]
    return result
