"""Report multiple response-shape errors together; final validators remain mandatory."""
def issues(value):
    errors = []
    def add(path, reason): errors.append({"path": path, "reason": reason})
    completion = value.get("measurement_completion", {})
    supplied = completion.get("inputs", {}) if isinstance(completion, dict) else {}
    if not isinstance(supplied, dict):
        add("/measurement_completion/inputs", "Use an object of documented input fields")
        return errors
    opening = supplied.get("opening")
    if opening is not None:
        path = "/measurement_completion/inputs/opening"
        if not isinstance(opening, dict): add(path, "Use {end,basis,answers:[{id,span}]} for the actual opening")
        else:
            for key in ("end", "basis", "answers"):
                if key not in opening: add(path + "/" + key, "Required opening field")
            if "answers" in opening and not isinstance(opening["answers"], list): add(path + "/answers", "Use an array of {id,span}, not an ID-keyed object")
    for i, event in enumerate(supplied.get("events", [])):
        path = "/measurement_completion/inputs/events/" + str(i)
        if not isinstance(event, dict):
            add(path, "Use an event object"); continue
        for key in ("event_time", "reference_time", "report_time", "status", "condition", "basis"):
            if key not in event: add(path + "/" + key, "Required event field; unknown values must remain explicit")
    allowed = {"source_binding", "numeric_field", "date", "date_order", "term", "name"}
    for i, group in enumerate(completion.get("added_signal_review", {}).get("groups", [])):
        for j, match in enumerate(group.get("matches", [])):
            if match.get("kind") not in allowed:
                add(f"/measurement_completion/added_signal_review/groups/{i}/matches/{j}/kind", "Use the registered anomaly kind: " + ", ".join(sorted(allowed)))
    return errors


def templates():
    return {"rule": "These are shapes, not completed inputs. Supply only applicable missing inputs; do not insert empty inventories or pass judgments automatically.",
        "opening": {"end": "exclusive codepoint offset", "basis": "actual chosen opening scope, not guessed screen/time", "answers": [{"id": "frozen critical requirement ID", "span": "exact {start,end,quote} or null for an absent answer"}]},
        "event": {"id": "unique ID", "span": "exact span or {$unit:S00001}", "event_time": "known time or unknown", "reference_time": "known anchor or unknown", "report_time": "known report time or unknown", "status": "stated state or unknown", "condition": "stated condition or unknown", "basis": "source|internal|unknown", "language_basis": "optional {rationale,anchors:[exact spans]}; language consistency is distinct from historical truth"},
        "exact_references": {"span": {"$unit": "S00001"}, "source_quote": {"$text": {"file": "actual bound source snapshot", "start": "integer", "end": "integer"}}}}
