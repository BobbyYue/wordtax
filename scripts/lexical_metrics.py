"""Recompute supplied lexical annotations; never invent dictionaries or POS tags."""
import re
import math
from bisect import bisect_left


HAN_RANGE = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def tokens(text, masked, data, pattern, label):
    require(isinstance(data, dict) and isinstance(data.get("method"), str) and data["method"].strip()
            and isinstance(data.get("version"), str) and data["version"].strip(), label + " needs method and version")
    values = data.get("tokens")
    require(isinstance(values, list), label + " needs original token spans")
    occupied, output = set(), []
    for item in values:
        a, b = item.get("start"), item.get("end")
        require(type(a) is int and type(b) is int and 0 <= a < b <= len(text)
                and item.get("quote") == text[a:b] and masked[a:b].strip(), "Invalid " + label + " token")
        require(re.fullmatch(r"[A-Za-z]+(?:['’-][A-Za-z]+)*|[" + HAN_RANGE + "]+", masked[a:b]) is not None,
                label + " tokens cannot span whitespace, punctuation or mixed token boundaries")
        points = {i for i in range(a, b) if pattern.fullmatch(masked[i])}
        require(points and not occupied.intersection(range(a, b)), "Overlapping or inapplicable " + label + " tokens")
        occupied.update(range(a, b))
        output.append(item)
    expected = {m.start() for m in pattern.finditer(masked)}
    require(expected <= occupied, label + " annotation omitted applicable text")
    if label == "POS":
        english = {m.span() for m in re.finditer(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", masked)}
        actual = {(t["start"], t["end"]) for t in output if re.search(r"[A-Za-z]", t["quote"])}
        require(actual == english, "POS English tokens must match actual complete word boundaries")
    return output


def lexical(text, masked, supplied, sentence_units=()):
    han = re.compile("[" + HAN_RANGE + "]")
    rows = []
    if not han.search(masked):
        rows.append(dict(id="zh_words", label="中文词语表外情况", state="not_applicable", values=None, scope="没有适用中文词语"))
    elif supplied.get("tokenization") is not None:
        data = supplied["tokenization"]
        tagged = tokens(text, masked, data, han, "Chinese segmentation")
        if data.get("frequency_reference") is not None:
            rows.append(frequency_row(text, masked, data, tagged))
        else:
            rows.append(wordlist_row(data, tagged))
    if supplied.get("pos_tokens") is not None:
        data = supplied["pos_tokens"]
        tagged = tokens(text, masked, data, re.compile("[A-Za-z" + HAN_RANGE + "]"), "POS")
        categories = data.get("categories")
        require(isinstance(categories, dict) and set(categories) == {"function", "preposition"}
                and all(isinstance(v, list) and all(isinstance(t, str) and t for t in v) for v in categories.values()), "Declare the POS category mapping")
        counts = {key: 0 for key in categories}
        for item in tagged:
            require(isinstance(item.get("tag"), str) and item["tag"], "Every POS token needs a tag")
            for key, tags in categories.items():
                counts[key] += item["tag"] in tags
        n = len(tagged)
        ordered = sorted(tagged, key=lambda token: token["start"])
        starts = [token["start"] for token in ordered]
        per_sentence = []
        for unit in sentence_units:
            # Units may overlap or arrive out of order; preserve containment, not a moving cursor.
            lo, hi = bisect_left(starts, unit["start"]), bisect_left(starts, unit["end"])
            items = [t for t in ordered[lo:hi] if t["end"] <= unit["end"]]
            per_sentence.append({"start": unit["start"], "end": unit["end"], "quote": unit["quote"], "tokens": len(items),
                **{key: sum(t["tag"] in tags for t in items) for key, tags in categories.items()}})
        rows.append(dict(id="function_words", label="虚词与介词统计", state="measured" if n else "not_applicable",
            values={"denominator": n, **counts, "function_ratio": counts["function"] / n if n else None,
                    "preposition_ratio": counts["preposition"] / n if n else None, "method": data["method"], "version": data["version"],
                    "per_sentence": per_sentence},
            scope="按绑定词性方案复算；两类可能重叠，不能相加作为错误率"))
    return rows


def wordlist_row(data, tagged):
    wordlist = data.get("wordlist")
    require(isinstance(wordlist, dict) and isinstance(wordlist.get("version"), str) and wordlist["version"].strip()
            and isinstance(wordlist.get("entries"), list) and wordlist["entries"]
            and all(isinstance(x, str) and x for x in wordlist["entries"]), "Supply a versioned Chinese word list")
    entries = set(wordlist["entries"])
    outside = [t for t in tagged if t["quote"] not in entries]
    return dict(id="zh_words", label="中文词语表外情况", state="measured", values={"outside": len(outside),
        "denominator": len(tagged), "unique": len({t["quote"] for t in outside}),
        "ratio": len(outside) / len(tagged) if tagged else None, "version": wordlist["version"],
        "method": data["method"], "tokenizer_version": data["version"]}, scope="对所交完整分词与适用词表复算；表外不是生僻或错误的确认")


def frequency_row(text, masked, data, tagged=None):
    require("wordlist" not in data, "Do not silently combine a word list and a frequency reference")
    tagged = tagged if tagged is not None else tokens(text, masked, data,
        re.compile("[" + HAN_RANGE + "]"), "Chinese segmentation")
    ref = data["frequency_reference"]
    require(isinstance(ref, dict) and ref.get("reference_mode") == "frequency" and ref.get("language") == "zh", "Declare the Chinese frequency reference")
    for key in ("provider", "version", "provider_sha256", "wordlist", "threshold_basis", "audience", "replaces", "permission_basis", "source", "attribution"):
        require(isinstance(ref.get(key), str) and ref[key].strip(), "Missing frequency reference metadata: " + key)
    threshold = ref.get("low_below")
    require(type(threshold) in {int, float} and math.isfinite(threshold) and 0 < threshold <= 10, "Invalid frequency threshold")
    records = ref.get("records")
    require(isinstance(records, list), "Provide actual query records")
    lookup = {}
    for record in records:
        word, value, status = record.get("word"), record.get("zipf"), record.get("status")
        require(isinstance(word, str) and word and word not in lookup, "Duplicate or invalid frequency query")
        require(status in {"estimated", "not_found_or_below_floor"}, "Unknown frequency lookup status")
        require((status == "estimated" and type(value) in {int, float} and math.isfinite(value) and 0 < value <= 10)
                or (status == "not_found_or_below_floor" and value is None), "Unrecorded frequency must be null, never zero")
        lookup[word] = record
    require(set(lookup) == {token["quote"] for token in tagged}, "Frequency queries must cover exactly the unique segmented words")
    low = unknown = 0
    candidates = []
    for token in tagged:
        record = lookup[token["quote"]]
        unavailable = record["status"] == "not_found_or_below_floor"
        is_low = not unavailable and record["zipf"] < threshold
        unknown += unavailable
        low += is_low
        if unavailable or is_low:
            candidates.append({**token, "zipf": record["zipf"], "status": "not_found_or_below_floor" if unavailable else "low_frequency"})
    n = len(tagged)
    known = n - unknown
    return dict(id="zh_words", label="中文词频参照统计", state="measured" if n else "not_applicable",
        values={"reference_mode": "frequency", "denominator": n, "known": known, "low": low, "unknown": unknown,
                "ratio": low / known if known else None, "lookup_ratio": known / n if n else None,
                "unique_candidates": len({c["quote"] for c in candidates}), "candidates": candidates,
                "provider": ref["provider"], "version": ref["version"], "low_below": threshold,
                "threshold_basis": ref["threshold_basis"], "replaces": ref["replaces"], "source": ref["source"]},
        scope="词频替代参照：低频数÷已查得词频的词次；未查得单列。阈值仅筛查，不是生僻或错误率；不与旧词表外率直接比较")


