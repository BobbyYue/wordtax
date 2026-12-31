"""Aggregate consented observations, not simulated readers or pass/fail scores.

The caller supplies the complete started cohort and binds it to an authorized
roster; no external participant roster is available to this function. Task IDs
must match the frozen requirements exactly. Omitted task slots stay pending.
The nonempty protocol must describe the actual testing procedures, including
delayed recall when used; delayed_seconds is each person's observed delay.
"""
import math


SPECS = (
    ("human_comprehension", "Human comprehension",
     "answers for every frozen task; explicit unanswered statuses are observations",
     "Correct / all frozen participant-task slots; missing slots stay in the denominator."),
    ("human_completion", "Human task completion",
     "completed boolean for every started participant",
     "Completed / all started participants; failures, timeouts and abandonment remain."),
    ("human_locating", "Human correct locating time",
     "locating status for every participant and seconds for every success",
     "Successful-only median/P90 seconds and successes / the entire locating cohort."),
    ("human_effort", "Human reported effort",
     "actual effort rating from 1 to 7 for every participant",
     "Median, range and sample size of reported effort, not fatigue or objective load."),
    ("human_continuation", "Human actual continuation",
     "continuation_eligible for everyone; actual continued boolean for eligible people",
     "Actually continued / eligible participants; unknown eligibility stays pending."),
    ("human_delayed_recall", "Human delayed recall",
     "protocol describing delay, delayed_seconds and all frozen delayed_answers per person",
     "Correct delayed answers / all frozen slots; absent delays or answers stay pending."),
    ("human_preference", "Human blind preference",
     "win, tie, loss or unassessable for every participant under the stated protocol",
     "(Wins + 0.5 * ties) / (wins + ties + losses); unassessable and missing are separate."),
    ("human_rework", "Human active rework",
     "rework status, active_seconds and waiting_seconds for every started participant",
     "Completed-only active-time median; completed / all started; waiting time separate."),
)
SPEC_BY_ID = {item[0]: item for item in SPECS}
ANSWER_STATUSES = {"correct", "incorrect", "unanswered"}
PARTICIPANT_FIELDS = {
    "id", "answers", "completed", "elapsed_seconds", "continuation_eligible", "continued",
    "effort", "locating", "delayed_answers", "delayed_seconds", "preference", "rework",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _object(value, allowed, context):
    require(isinstance(value, dict) and set(value) <= allowed, "Invalid or unknown fields: " + context)


def _identifier(value, context):
    require(isinstance(value, str) and bool(value.strip()), "Expected a nonempty ID: " + context)


def _number(value, context, low=0, high=None):
    try:
        valid = type(value) in (int, float) and math.isfinite(value) and value >= low
        valid = valid and (high is None or value <= high)
    except (OverflowError, TypeError, ValueError):
        valid = False
    require(valid, "Expected a finite number in range, not a boolean: " + context)


def _answers(value, requirement_ids, context):
    require(isinstance(value, list), "Expected answer records: " + context)
    seen = set()
    for answer in value:
        _object(answer, {"id", "status"}, context)
        key = answer.get("id")
        _identifier(key, context)
        require(key in requirement_ids and key not in seen, "Duplicate or unknown task ID: " + context)
        require(isinstance(answer.get("status"), str) and answer["status"] in ANSWER_STATUSES,
                "Invalid answer status: " + context)
        seen.add(key)


def _validate(data, requirement_ids):
    _object(data, {"consented", "protocol", "participants"}, "human data")
    require(data.get("consented") is True, "Human observations require explicit consent")
    require(isinstance(data.get("protocol"), str) and bool(data["protocol"].strip()),
            "Provide the actual human test protocol, including the delay protocol when used")
    participants = data.get("participants")
    require(isinstance(participants, list), "Provide the complete started participant cohort")
    seen = set()
    for person in participants:
        _object(person, PARTICIPANT_FIELDS, "participant")
        key = person.get("id")
        _identifier(key, "participant")
        require(key not in seen, "Duplicate participant ID")
        seen.add(key)
        for name in ("answers", "delayed_answers"):
            if name in person:
                _answers(person[name], requirement_ids, name)
        for name in ("completed", "continuation_eligible", "continued"):
            if name in person:
                require(type(person[name]) is bool, "Expected a boolean: " + name)
        for name in ("elapsed_seconds", "delayed_seconds"):
            if name in person:
                _number(person[name], name)
        if "effort" in person:
            _number(person["effort"], "effort", low=1, high=7)
        require(not (person.get("continuation_eligible") is False and person.get("continued") is True),
                "Ineligible participants cannot be recorded as continued")
        if "preference" in person:
            require(isinstance(person["preference"], str)
                    and person["preference"] in {"win", "tie", "loss", "unassessable"},
                    "Invalid preference")
        if "locating" in person:
            locating = person["locating"]
            _object(locating, {"status", "seconds"}, "locating")
            if "status" in locating:
                require(isinstance(locating["status"], str)
                        and locating["status"] in {"success", "failed", "timeout", "abandoned"},
                        "Invalid locating status")
            if "seconds" in locating:
                _number(locating["seconds"], "locating seconds")
        if "rework" in person:
            rework = person["rework"]
            _object(rework, {"status", "active_seconds", "waiting_seconds"}, "rework")
            if "status" in rework:
                require(isinstance(rework["status"], str)
                        and rework["status"] in {"completed", "incomplete", "abandoned"},
                        "Invalid rework status")
            for name in ("active_seconds", "waiting_seconds"):
                if name in rework:
                    _number(rework[name], "rework " + name)
    return participants


def _distribution(values):
    ordered = sorted(values)
    n = len(ordered)
    middle = n // 2
    median = None
    if n:
        # All values are nonnegative; this midpoint avoids overflowing a + b.
        median = ordered[middle] if n % 2 else ordered[middle - 1] + (ordered[middle] - ordered[middle - 1]) / 2
    return {"n": n, "median": median, "p90": ordered[math.ceil(.9 * n) - 1] if n else None,
            "range": [ordered[0], ordered[-1]] if n else None}


def _row(key, cohort, checked, denominator, missing, ratio, observed, not_applicable=False, **particulars):
    _, label, needed, method = SPEC_BY_ID[key]
    if not_applicable and cohort:
        state = "not_applicable"
    elif not cohort or not observed:
        state = "unmeasured"
    else:
        state = "partial" if missing else "measured"
    scope = method + " No automatic success threshold or pass judgment."
    if state in {"unmeasured", "partial"}:
        scope += " Needed input: explicit consent, nonempty protocol, complete started cohort, and " + needed + "."
    if state == "partial":
        scope += " Any displayed ratio is provisional; missing records remain pending."
    return {"id": key, "label": label, "state": state,
            "values": {"checked": checked, "denominator": denominator, "missing_records": missing,
                       "ratio": ratio, "participants": cohort, **particulars}, "scope": scope}


def _recall(participants, requirement_ids, delayed=False):
    key = "human_delayed_recall" if delayed else "human_comprehension"
    field = "delayed_answers" if delayed else "answers"
    n, tasks = len(participants), len(requirement_ids)
    counts = dict.fromkeys(ANSWER_STATUSES, 0)
    missing = observed = checked = all_correct = missing_delays = provided_slots = 0
    delays = []
    for person in participants:
        answers = person.get(field, [])
        provided_slots += len(answers)
        observed += len(answers)
        delay_valid = not delayed or "delayed_seconds" in person
        if delayed and tasks:
            missing_delays += not delay_valid
            if delay_valid:
                delays.append(person["delayed_seconds"])
                observed += 1
        missing += bool(tasks and (not delay_valid or len(answers) != tasks))
        if not delay_valid:
            continue
        checked += len(answers)
        for answer in answers:
            counts[answer["status"]] += 1
        all_correct += bool(tasks and len(answers) == tasks and all(a["status"] == "correct" for a in answers))
    denominator = n * tasks
    values = {"correct": counts["correct"], "incorrect": counts["incorrect"], "unanswered": counts["unanswered"],
              "attempted": counts["correct"] + counts["incorrect"], "missing_slots": denominator - checked,
              "provided_slots": provided_slots, "frozen_tasks": tasks,
              "whole_person_all_correct": all_correct,
              "whole_person_ratio": all_correct / n if n and checked else None, "checked_unit": "task slots"}
    if delayed:
        values.update(missing_delay_records=missing_delays, delay_seconds=_distribution(delays))
    return _row(key, n, checked, denominator, missing,
                counts["correct"] / denominator if denominator and checked else None, observed,
                not_applicable=not tasks, **values)


def _completion(participants):
    n = len(participants)
    checked = sum("completed" in p for p in participants)
    observed = sum("completed" in p or "elapsed_seconds" in p for p in participants)
    completed = sum(p.get("completed") is True for p in participants)
    times = [p["elapsed_seconds"] for p in participants if p.get("completed") is True and "elapsed_seconds" in p]
    row = _row("human_completion", n, checked, n, n - checked, completed / n if checked else None, observed,
               completed=completed, failed=sum(p.get("completed") is False for p in participants),
               elapsed_seconds_successful=_distribution(times), missing_elapsed_records=completed - len(times))
    row["scope"] += " Optional elapsed time is descriptive, successful-only and not required for the completion ratio."
    return row


def _locating(participants):
    n = len(participants)
    statuses = {name: 0 for name in ("success", "failed", "timeout", "abandoned")}
    checked = missing_status = missing_seconds = 0
    times = []
    for person in participants:
        item = person.get("locating", {})
        status = item.get("status")
        if status is None:
            missing_status += 1
            continue
        statuses[status] += 1
        if status == "success":
            if "seconds" not in item:
                missing_seconds += 1
                continue
            times.append(item["seconds"])
        checked += 1
    observed = sum(bool(p.get("locating")) for p in participants)
    timing = _distribution(times)
    return _row("human_locating", n, checked, n, n - checked,
                statuses["success"] / n if n - missing_status else None, observed,
                **statuses, missing_status_records=missing_status, missing_success_seconds=missing_seconds,
                seconds_successful=timing, median_seconds=timing["median"], p90_seconds=timing["p90"])


def _effort(participants):
    values = [p["effort"] for p in participants if "effort" in p]
    n, checked = len(participants), len(values)
    return _row("human_effort", n, checked, n, n - checked, None, checked, **_distribution(values))


def _continuation(participants):
    n = len(participants)
    eligible = ineligible = continued = outcomes = missing_eligibility = missing_continued = observed = 0
    for person in participants:
        observed += "continuation_eligible" in person or "continued" in person
        if "continuation_eligible" not in person:
            missing_eligibility += 1
        elif not person["continuation_eligible"]:
            ineligible += 1
        else:
            eligible += 1
            if "continued" not in person:
                missing_continued += 1
            else:
                outcomes += 1
                continued += person["continued"]
    missing = missing_eligibility + missing_continued
    return _row("human_continuation", n, n - missing, eligible, missing,
                continued / eligible if eligible and outcomes else None, observed,
                not_applicable=bool(n and not eligible and not missing_eligibility),
                eligible=eligible, ineligible=ineligible, continued=continued,
                observed_eligible_outcomes=outcomes, missing_eligibility=missing_eligibility,
                missing_continued=missing_continued)


def _preference(participants):
    n = len(participants)
    counts = {key: sum(p.get("preference") == key for p in participants)
              for key in ("win", "tie", "loss", "unassessable")}
    checked = sum(counts.values())
    denominator = checked - counts["unassessable"]
    return _row("human_preference", n, checked, denominator, n - checked,
                (counts["win"] + .5 * counts["tie"]) / denominator if denominator else None,
                checked, **counts)


def _rework(participants):
    n = len(participants)
    counts = {key: 0 for key in ("completed", "incomplete", "abandoned")}
    missing_status = missing_active = missing_waiting = checked = observed = 0
    active, waiting = [], []
    for person in participants:
        item = person.get("rework", {})
        observed += bool(item)
        status = item.get("status")
        missing_status += status is None
        missing_active += "active_seconds" not in item
        missing_waiting += "waiting_seconds" not in item
        if status is not None:
            counts[status] += 1
        if status == "completed" and "active_seconds" in item:
            active.append(item["active_seconds"])
        if "waiting_seconds" in item:
            waiting.append(item["waiting_seconds"])
        checked += all(name in item for name in ("status", "active_seconds", "waiting_seconds"))
    active_stats, waiting_stats = _distribution(active), _distribution(waiting)
    return _row("human_rework", n, checked, n, n - checked,
                counts["completed"] / n if n - missing_status else None, observed,
                **counts, active_seconds_completed=active_stats, waiting_seconds=waiting_stats,
                median_active_seconds=active_stats["median"], median_waiting_seconds=waiting_stats["median"],
                missing_status_records=missing_status, missing_active_records=missing_active,
                missing_waiting_records=missing_waiting)


def aggregate(data, requirement_ids):
    """Return eight rows without mutation, collection, file access or thresholds.

    checked counts observed task slots for recall, complete records for locating
    and rework, and annotated participants otherwise. missing_records counts
    people lacking required observations, not failures or explicit unanswered
    slots. Partial ratios retain the stated denominator and are not final cohort
    results. Empty cohorts are unmeasured, never successful or inapplicable.
    """
    require(isinstance(requirement_ids, (list, tuple)), "Provide frozen requirement IDs")
    for key in requirement_ids:
        _identifier(key, "requirement")
    require(len(requirement_ids) == len(set(requirement_ids)), "Duplicate frozen requirement ID")
    requirements = set(requirement_ids)
    if data is None:
        return [_row(key, None, 0, None, None, None, 0) for key, _, _, _ in SPECS]
    participants = _validate(data, requirements)
    return [_recall(participants, requirements), _completion(participants), _locating(participants),
            _effort(participants), _continuation(participants), _recall(participants, requirements, delayed=True),
            _preference(participants), _rework(participants)]
