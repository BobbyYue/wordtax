"""Deterministic aggregation of supplied annotations, not semantic truth.

aggregate(text, units, specifications, annotations, finding_ids=()) counts each
eligible unit once per metric. IDs are nonempty strings; all spans use original
Unicode character offsets and exact quotes. Annotation objects accept only
``groups`` and ``missing``; callers cannot supply counts, ratios, or states.
Every specification needs an annotation, even if it only records missing work.

``finding_ids`` accepts a list/tuple of known ID strings or finding objects of
the form ``{id, evidence: [{kind: 'quote', start, end, quote, file?: ...}]}``.
Only quotes from ``artifact.txt`` (the default file) prove original-text overlap.
Bare IDs establish identity but cannot substantiate a confirmed issue. Each
issue unit needs overlapping evidence from a linked finding, and each linked
finding must support at least one unit in its group. Pass/inapplicable groups
cannot link findings. Unrelated, unlinked findings do not establish which metric
they concern; deciding semantic relevance remains the caller's responsibility.

``checked`` includes all annotated units, including uncertain and inapplicable
ones. ``denominator = checked - excluded``; uncertain units stay in it. ``ratio``
is the confirmed numerator / denominator, a lower bound when uncertainty is
present, not an assertion of zero errors or complete success. The upper bound
assumes every uncertain unit would enter the numerator. Neither bound covers
missing units. Coverage is checked / eligible; a zero denominator gives None.
Missing work always prevents a measured state, even with full unit coverage.
Configured categories have no inferred good/bad meaning: only status 'issue'
confirms an issue; category_rate counts the explicitly configured positive.
For category_rate, optional denominator_categories selects the classified
categories in the denominator (e.g. ['active', 'passive']). Other categories and
uncertain units are then reported outside that ratio, never silently included.
The normal denominator, without this option, still includes uncertain units.
Issues count units; linked_finding_count counts distinct linked findings, not
error positions or error density. Catalog metadata (mode, units, profiles,
standard, presentation_only, excluded_reason) is accepted but never counted.

readability(text, masked, sentences, data=None, word_pattern=None) computes only
Flesch Reading Ease. ``masked`` must preserve offsets and only replace original
characters with spaces. ``sentences`` contains nonoverlapping original-text
spans covering every visible English token exactly once. Data must include
formula='flesch_reading_ease', a nonempty basis, and one exact syllable annotation
{start,end,quote,count} per token. No syllables or sentence counts are guessed.
An optional compiled/string word regex must preserve the standard token spans.
Returned score is formula arithmetic, with no proficiency/quality thresholds.
"""

from collections import Counter
from copy import deepcopy
import re
from bisect import bisect_right


WORD = re.compile(r"[A-Za-z]+(?:['\u2019-][A-Za-z]+)*")
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]")
STATUSES = {"pass", "issue", "uncertain", "not_applicable"}
MISSING_CODES = {"missing_input", "unavailable_tool", "requires_human"}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def _object(value, allowed, required, name):
    _require(isinstance(value, dict), name + " must be an object")
    _require(set(value) <= set(allowed), "Unknown " + name + " field")
    _require(set(required) <= set(value), "Missing " + name + " field")


def _ids(value, name, empty=True):
    _require(isinstance(value, list), name + " must be a list")
    _require(all(_nonempty(item) for item in value), name + " needs nonempty string IDs")
    _require(empty or bool(value), name + " must not be empty")
    _require(len(value) == len(set(value)), "Duplicate " + name)
    return set(value)


def _span(text, value, name):
    _require(isinstance(value, dict), name + " needs an original-text span")
    a, b = value.get("start"), value.get("end")
    _require(type(a) is int and type(b) is int and 0 <= a < b <= len(text),
             "Invalid " + name + " span")
    _require(value.get("quote") == text[a:b], name + " quote differs from original text")
    return a, b


def _overlap(left, right):
    return left[0] < right[1] and right[0] < left[1]


def _findings(text, findings):
    _require(isinstance(findings, (list, tuple)), "finding_ids must be a list/tuple of IDs or finding objects")
    known = {}
    for finding in findings:
        _require(isinstance(finding, (str, dict)), "Invalid known finding")
        key = finding if isinstance(finding, str) else finding.get("id")
        _require(_nonempty(key), "Known findings need nonempty IDs")
        _require(key not in known, "Duplicate known finding ID")
        spans = []
        if isinstance(finding, dict):
            evidence = finding.get("evidence", [])
            _require(isinstance(evidence, list), "Finding evidence must be a list")
            for item in evidence:
                _require(isinstance(item, dict), "Invalid finding evidence")
                if item.get("kind") == "quote" and item.get("file", "artifact.txt") == "artifact.txt":
                    spans.append(_span(text, item, "Finding evidence"))
        known[key] = spans
    return known


def _specification(value, units):
    _object(value, {"id", "label", "unit_ids", "formula", "categories", "positive", "denominator_categories",
                    "mode", "units", "profiles", "standard", "presentation_only", "excluded_reason"},
            {"id", "label", "unit_ids", "formula"}, "specification")
    _require(_nonempty(value["id"]) and _nonempty(value["label"]), "Specifications need an ID and label")
    eligible = _ids(value["unit_ids"], "eligible unit IDs")
    _require(eligible <= set(units), "Unknown eligible unit ID")
    formula = value["formula"]
    _require(isinstance(formula, str) and formula in {"issue_rate", "pass_rate", "category_rate"},
             "Unknown semantic formula")
    categories = set()
    if formula == "category_rate":
        categories = _ids(value.get("categories"), "categories", empty=False)
        _require(not categories & {"uncertain", "not_applicable"}, "Categories cannot redefine uncertainty or applicability")
        _require(_nonempty(value.get("positive")) and value["positive"] in categories,
                 "category_rate needs a configured positive category")
        if "denominator_categories" in value:
            denominator_categories = _ids(value["denominator_categories"], "denominator categories", empty=False)
            _require(denominator_categories <= categories, "Unknown denominator category")
            _require(value["positive"] in denominator_categories, "Positive category must enter the denominator")
    else:
        _require(not {"categories", "positive", "denominator_categories"} & set(value), "Categories apply only to category_rate")
    return eligible, categories


def aggregate(text, units, specifications, annotations, finding_ids=()):
    """Return freshly calculated rows; raise ValueError on incomplete/forged input."""
    _require(isinstance(text, str), "text must be a string")
    _require(isinstance(units, dict), "units must be an ID-to-span object")
    spans = {}
    for key, value in units.items():
        _require(_nonempty(key), "Units need nonempty IDs")
        spans[key] = _span(text, value, "Unit")
    _require(isinstance(specifications, list), "specifications must be a list")
    _require(isinstance(annotations, dict), "annotations must be an object")
    prepared, specification_ids = [], set()
    for specification in specifications:
        eligible, categories = _specification(specification, spans)
        key = specification["id"]
        _require(key not in specification_ids, "Duplicate specification ID")
        specification_ids.add(key)
        prepared.append((specification, eligible, categories))
    _require(set(annotations) <= specification_ids, "Unknown annotation metric ID")
    _require(specification_ids <= set(annotations), "Missing metric annotation; supply an explicit missing record")
    known = _findings(text, finding_ids)
    rows = []
    for specification, eligible, categories in prepared:
        key = specification["id"]
        annotation = annotations[key]
        _object(annotation, {"groups", "missing"}, set(), "annotation")
        groups = annotation.get("groups", [])
        _require(isinstance(groups, list), "Annotation groups must be a list")
        missing = annotation.get("missing")
        if "missing" in annotation:
            _object(missing, {"reason_code", "reason", "action"}, {"reason_code", "reason", "action"}, "missing record")
            _require(isinstance(missing["reason_code"], str) and missing["reason_code"] in MISSING_CODES,
                     "Unknown missing reason code")
            _require(_nonempty(missing["reason"]) and _nonempty(missing["action"]), "Explain missing work and next action")
        completed, counts, records, linked_issues = set(), Counter(), [], set()
        for group in groups:
            _object(group, {"unit_ids", "status", "reason", "finding_ids"},
                    {"unit_ids", "status", "reason"}, "annotation group")
            chosen = _ids(group["unit_ids"], "group unit IDs", empty=False)
            _require(chosen <= eligible, "Unknown or ineligible group unit ID")
            _require(not chosen & completed, "Unit annotated more than once")
            status = group["status"]
            allowed = categories | {"uncertain", "not_applicable"} if categories else STATUSES
            _require(isinstance(status, str) and status in allowed, "Unknown annotation status for this metric")
            _require(_nonempty(group["reason"]), "Every annotation group needs a reason")
            linked = _ids(group.get("finding_ids", []), "linked finding IDs")
            _require(linked <= set(known), "Unknown linked finding ID")
            _require(not linked or status not in {"pass", "not_applicable"}, "A pass/inapplicable group cannot link contradictory findings")
            if status == "issue":
                _require(bool(linked), "Confirmed issues need linked findings with original evidence")
                for unit_id in chosen:
                    _require(any(_overlap(spans[unit_id], evidence) for finding in linked for evidence in known[finding]),
                             "Each issue unit needs overlapping original finding evidence")
                for finding in linked:
                    _require(any(_overlap(spans[unit_id], evidence) for unit_id in chosen for evidence in known[finding]),
                             "Each linked issue finding needs overlapping original evidence")
                linked_issues.update(linked)
            completed.update(chosen)
            counts[status] += len(chosen)
            records.append({"unit_ids": list(group["unit_ids"]), "status": status,
                            "reason": group["reason"], "finding_ids": list(group.get("finding_ids", [])),
                            "spans": [{"unit_id": unit_id, "start": spans[unit_id][0], "end": spans[unit_id][1],
                                       "quote": text[slice(*spans[unit_id])]} for unit_id in group["unit_ids"]]})
        _require(completed == eligible or missing is not None, "Incomplete unit coverage requires an explicit missing record")
        checked, excluded, uncertain = len(completed), counts["not_applicable"], counts["uncertain"]
        denominator = checked - excluded
        denominator_uncertain = uncertain
        selected_categories = specification.get("denominator_categories")
        if selected_categories is not None:
            denominator = sum(counts[category] for category in selected_categories)
            denominator_uncertain = 0
        formula = specification["formula"]
        target = {"issue_rate": "issue", "pass_rate": "pass"}.get(formula, specification.get("positive"))
        numerator = counts[target]
        ratio = numerator / denominator if denominator else None
        if missing is not None:
            state = "partial" if checked else "unmeasured"
        elif not eligible or excluded == checked:
            state = "not_applicable"
        else:
            state = "partial" if uncertain else "measured"
        values = {"eligible": len(eligible), "checked": checked, "denominator": denominator,
                  "issues": counts["issue"], "passed": counts["pass"], "uncertain": uncertain,
                  "excluded": excluded, "unreviewed": len(eligible - completed), "numerator": numerator,
                  "applicable_checked": checked - excluded, "outside_denominator": checked - excluded - denominator,
                  "uncertain_in_denominator": denominator_uncertain, "linked_finding_count": len(linked_issues),
                  "ratio": ratio, "coverage": checked / len(eligible) if eligible else None,
                  "confirmed_lower_bound": ratio,
                  "possible_upper_bound": (numerator + denominator_uncertain) / denominator if denominator else None,
                  "uncertainty_ratio": denominator_uncertain / denominator if denominator else None,
                  "ratio_is_lower_bound": bool(denominator_uncertain and denominator),
                  "complete": missing is None and completed == eligible and not uncertain}
        if formula == "category_rate":
            values.update(categories={category: counts[category] for category in specification["categories"]},
                          positive=specification["positive"])
            if selected_categories is not None:
                values["denominator_categories"] = list(selected_categories)
        row = {"id": key, "label": specification["label"], "state": state, "formula": formula,
               "values": values, "review_records": records, "finding_ids": sorted(linked_issues),
               "scope": "Supplied AI semantic annotations, not verified semantic truth. Counts are per eligible unit; "
                        "ratios cover applicable checked units only. Uncertain units remain in the denominator; "
                        "bounds exclude missing work. Coverage is checked/eligible."}
        if selected_categories is not None:
            row["scope"] = ("Supplied AI category annotations, not verified semantic truth. Ratio denominator includes only "
                            + ", ".join(selected_categories)
                            + "; other categories and uncertain units are reported outside this ratio. "
                            "Bounds concern the classified subset only, not missing or uncertain classifications. "
                            "Coverage is checked/eligible; issues count units, not error positions.")
        if missing is not None:
            row["missing"] = deepcopy(missing)
        if state == "not_applicable":
            row["reasons"] = [record["reason"] for record in records] or ["No eligible units in the specified scope."]
        rows.append(row)
    return rows


def _visible_tokens(text, masked, word_pattern):
    _require(isinstance(text, str) and isinstance(masked, str), "text and masked must be strings")
    _require(len(masked) == len(text), "Masked text must preserve original offsets")
    _require(all(original == visible or visible == " " for original, visible in zip(text, masked)),
             "Masked text may only replace original characters with spaces")
    tokens = list(WORD.finditer(masked))
    if word_pattern is not None:
        _require(isinstance(word_pattern, (str, re.Pattern)), "word_pattern must be a string or compiled regex")
        try:
            supplied = list(re.finditer(word_pattern, masked))
        except (re.error, TypeError) as error:
            raise ValueError("Invalid English token regex") from error
        _require([match.span() for match in supplied] == [match.span() for match in tokens],
                 "English token regex must preserve all standard token spans")
    return tokens


def readability(text, masked, sentences, data=None, word_pattern=None, sentence_scope=False):
    """Calculate exact Flesch arithmetic only from complete supplied annotations."""
    tokens = _visible_tokens(text, masked, word_pattern)
    if sentence_scope:
        spans = sorted(_span(text, item, "Sentence") for item in sentences)
        starts = [a for a, _ in spans]
        _require(all(left[1] <= right[0] for left, right in zip(spans, spans[1:])),
                 "Sentence spans must not overlap or repeat")
        tokens = [m for m in tokens if (i := bisect_right(starts, m.start()) - 1) >= 0 and m.end() <= spans[i][1]]
        # Number-only and punctuation-only blocks are not English sentences.
        sentences = [item for item in sentences if WORD.search(masked[item["start"]:item["end"]])]
    row = {"id": "readability", "label": "Flesch Reading Ease", "state": "unmeasured",
           "values": {"formula": "flesch_reading_ease", "words": len(tokens), "sentences": None,
                      "syllables": None, "score": None, "checked": 0, "eligible": len(tokens),
                      "coverage": 0.0 if tokens else None}, "review_records": [],
           "scope": "English-only Flesch Reading Ease from supplied syllables and sentence spans; "
                    "visible English tokens only. No guessed syllables, Chinese formula, or quality thresholds."}
    if data is None:
        if not tokens:
            row.update(state="not_applicable", reasons=["No visible English tokens."])
        else:
            row["missing"] = {"reason_code": "missing_input", "reason": "No word-level syllable annotations supplied.",
                              "action": "Supply English-only formula data with a basis and exact syllables for every token."}
        return row
    _object(data, {"formula", "basis", "syllables"}, {"formula", "basis", "syllables"}, "readability data")
    _require(data["formula"] == "flesch_reading_ease", "Only flesch_reading_ease is supported")
    _require(not HAN.search(masked), "Flesch Reading Ease data is incompatible with visible Han characters")
    _require(_nonempty(data["basis"]), "Readability annotations need a basis")
    _require(isinstance(data["syllables"], list), "Syllable annotations must be a list")
    expected = {match.span() for match in tokens}
    observed, records = set(), []
    total = 0
    for item in data["syllables"]:
        _object(item, {"start", "end", "quote", "count"}, {"start", "end", "quote", "count"}, "syllable annotation")
        position = _span(text, item, "Syllable annotation")
        _require(position in expected, "Syllable annotation must match an exact visible English token")
        _require(position not in observed, "Duplicate syllable annotation")
        _require(type(item["count"]) is int and item["count"] >= 1, "Syllable count must be an integer >= 1")
        observed.add(position)
        total += item["count"]
        records.append(deepcopy(item))
    _require(observed == expected, "Syllable annotations must cover every English token")
    row["basis"] = data["basis"]
    if not tokens:
        row.update(state="not_applicable", reasons=["No visible English tokens."])
        return row
    _require(isinstance(sentences, (list, tuple)) and bool(sentences), "Sentence count must be greater than zero")
    sentence_spans = sorted(_span(text, item, "Sentence") for item in sentences)
    _require(all(left[1] <= right[0] for left, right in zip(sentence_spans, sentence_spans[1:])),
             "Sentence spans must not overlap or repeat")
    starts = [a for a, _ in sentence_spans]
    occupied = set()
    for a, b in expected:
        i = bisect_right(starts, a) - 1
        _require(i >= 0 and b <= sentence_spans[i][1], "Sentence spans must cover every visible English token")
        occupied.add(i)
    _require(len(occupied) == len(sentence_spans), "Each English sentence must contain a complete visible token")
    words, sentence_count = len(tokens), len(sentence_spans)
    row["state"] = "measured"
    row["values"].update(words=words, sentences=sentence_count, syllables=total, checked=words,
                         coverage=1.0, score=206.835 - 1.015 * words / sentence_count - 84.6 * total / words)
    row["review_records"] = sorted(records, key=lambda item: item["start"])
    return row
