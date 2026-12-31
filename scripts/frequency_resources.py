"""Explicit local wordfreq lookup, with task-scoped, integrity-checked caching."""
import hashlib
import importlib
import importlib.metadata
import json
import math
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value):
    return hashlib.sha256(value).hexdigest()


def valid_frequency(value):
    return type(value) in {int, float} and math.isfinite(value) and 0 <= value <= 10


def prepare(tagged, method, tokenizer_version, spec, base):
    required = ("provider", "version", "language", "wordlist", "threshold_basis", "audience", "permission_basis", "replaces")
    require(isinstance(spec, dict) and all(isinstance(spec.get(k), str) and spec[k].strip() for k in required),
            "Frequency reference needs provider/version/language/list, threshold basis, audience, permission and replaced reference")
    require(spec["provider"] == "wordfreq" and spec["language"] == "zh" and spec["wordlist"] in {"small", "large"},
            "This adapter supports explicit wordfreq Chinese references; English uses a configured word list")
    threshold = spec.get("low_below")
    require(valid_frequency(threshold) and threshold > 0, "Declare a finite positive frequency screening threshold, not a quality cutoff")
    version = importlib.metadata.version("wordfreq")
    require(version == spec["version"], "Frequency provider version differs from configuration")
    module = importlib.import_module("wordfreq")
    root = Path(module.__file__).resolve().parent
    data_path = root / "data" / (spec["wordlist"] + "_zh.msgpack.gz")
    require(data_path.is_file(), "The configured local frequency data file is unavailable")
    files = [data_path, root / "data/_chinese_mapping.msgpack.gz", root / "data/jieba_zh.txt", *sorted(root.rglob("*.py"))]
    require(all(path.is_file() for path in files), "Frequency normalization or segmentation resources are missing")
    provider_hash = digest(canonical({str(path.relative_to(root)): digest(path.read_bytes()) for path in files}))
    dependencies = {name: importlib.metadata.version(name) for name in ("jieba", "regex", "ftfy", "langcodes")}
    identity = {"provider": "wordfreq", "version": version, "dependencies": dependencies, "language": "zh", "wordlist": spec["wordlist"], "provider_sha256": provider_hash}
    cache_key = digest(canonical(identity))
    cache = {}
    cache_path = None
    cache_status = "disabled"
    if spec.get("cache_path"):
        cache_path = (base / spec["cache_path"]).resolve()
        require(base.resolve() in cache_path.parents, "Keep an opted-in word cache inside the authorized resource directory")
        if cache_path.exists():
            try:
                saved = json.loads(cache_path.read_text("utf-8"))
                entries = saved.get("entries")
                if (saved.get("key") == cache_key and isinstance(entries, dict)
                        and all(isinstance(k, str) and k and valid_frequency(v) for k, v in entries.items())
                        and saved.get("entries_sha256") == digest(canonical(entries))):
                    cache, cache_status = entries, "reused"
                else:
                    cache_status = "invalidated"
            except (OSError, ValueError, TypeError):
                cache_status = "invalidated"
        else:
            cache_status = "cold"
    queries = sorted({token["quote"] for token in tagged})
    records, hits = [], 0
    for word in queries:
        if word in cache:
            hits += 1
        else:
            value = module.zipf_frequency(word, "zh", wordlist=spec["wordlist"])
            require(valid_frequency(value), "Frequency provider returned an invalid number")
            cache[word] = value
        value = cache[word]
        records.append({"word": word, "zipf": value if value > 0 else None,
                        "status": "estimated" if value > 0 else "not_found_or_below_floor"})
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache_path.with_name(cache_path.name + ".tmp")
        temporary.write_bytes(canonical({"key": cache_key, "entries": cache, "entries_sha256": digest(canonical(cache))}))
        temporary.replace(cache_path)
    reference = {**identity, "reference_mode": "frequency", "low_below": threshold,
                 "threshold_basis": spec["threshold_basis"], "audience": spec["audience"], "replaces": spec["replaces"],
                 "permission_basis": spec["permission_basis"], "records": records,
                 "source": "https://github.com/rspeer/wordfreq", "data_through": "about 2021",
                 "attribution": "Robyn Speer; included source credits and licenses are retained with the installed wordfreq distribution"}
    data = {"method": method, "version": tokenizer_version,
            "tokens": [{k: token[k] for k in ("start", "end", "quote")} for token in tagged], "frequency_reference": reference}
    receipt = {"resource": "zh_words", "status": "ready", **identity, "reference_mode": "frequency", "replaces": spec["replaces"],
               "cache_status": cache_status, "unique_queries": len(queries), "cache_hits": hits, "fresh_queries": len(queries) - hits}
    return data, receipt, files
