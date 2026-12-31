"""Exact source/span references for review transport, never inferred judgments."""
import copy

IDENTITY = {"schema_version", "role", "context_id", "packet_sha256", "artifact_sha256"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def expand(value, text_files, units):
    def visit(item):
        if isinstance(item, list): return [visit(x) for x in item]
        if not isinstance(item, dict): return item
        if "$text" in item:
            require(set(item) == {"$text"} and isinstance(item["$text"], dict), "Invalid exact-text reference")
            ref = item["$text"]
            require(set(ref) == {"file", "start", "end"} and ref["file"] in text_files, "Text reference must use this reviewer's bound readable input")
            a, b, text = ref["start"], ref["end"], text_files[ref["file"]]
            require(type(a) is int and type(b) is int and 0 <= a < b <= len(text), "Invalid exact-text offsets")
            return text[a:b]
        if "$unit" in item:
            require(set(item) == {"$unit"} and item["$unit"] in units, "Unknown exact unit reference")
            return copy.deepcopy(units[item["$unit"]])
        return {key: visit(child) for key, child in item.items()}
    require(all(not isinstance(value.get(k), (dict, list)) for k in IDENTITY), "Identity fields cannot be supplied through source references")
    return visit(value)


def compact(value, text_files, minimum=80):
    """Mechanical replay helper; live reviewers can write the same markers directly."""
    replacements = [0]
    def visit(item, key=None):
        if isinstance(item, list): return [visit(x) for x in item]
        if isinstance(item, dict): return {k: visit(v, k) for k, v in item.items()}
        if isinstance(item, str) and key not in IDENTITY and len(item) >= minimum:
            for name, source in text_files.items():
                start = source.find(item)
                if start >= 0:
                    replacements[0] += 1
                    return {"$text": {"file": name, "start": start, "end": start + len(item)}}
        return item
    return visit(value), replacements[0]


def files(g, run, manifest):
    result = {"artifact.txt": (run / "artifact.txt").read_text("utf-8")}
    for item in manifest["files"]:
        if item["role"] in {"source", "benchmark"}:
            try: result[item["snapshot"]] = g.inside(run, item["snapshot"]).read_text("utf-8")
            except UnicodeError: pass
    return result


def normalize(g, run, manifest, raw, role):
    value = g.parse(raw)
    require(value.get("role") == role and role in {"professional", "verdict"}, "Compact transport is only for professional review, never hidden reader inputs")
    if b'"$text"' not in raw and b'"$unit"' not in raw:
        return value, raw
    expanded = expand(value, files(g, run, manifest), g.load(run / "metric-plan.json")["units"])
    return expanded, raw if expanded == value else g.encoded(expanded)
