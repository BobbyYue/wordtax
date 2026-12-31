"""Load only explicitly configured resources; never download models or invent lists."""
import hashlib
import gzip
import importlib
import importlib.metadata
import io
import json
from pathlib import Path
import re
import zipfile


def frequency_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("grader_frequency_resources", Path(__file__).with_name("frequency_resources.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


WORD = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]+")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def wordlist(spec, base):
    require(isinstance(spec, dict) and all(isinstance(spec.get(k), str) and spec[k].strip() for k in
            ("path", "sha256", "version", "audience", "permission_basis")), "Resource needs path, digest, version, audience and permission basis")
    path = (base / spec["path"]).resolve()
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == spec["sha256"], "Resource digest changed: " + str(path))
    values = json.loads(raw) if spec.get("format", "lines") == "json" else [s.strip() for s in raw.decode("utf-8-sig").splitlines() if s.strip()]
    require(isinstance(values, list) and values and all(isinstance(s, str) and s for s in values), "Resource must contain real word entries")
    metadata = {key: spec[key] for key in ("replaces", "source", "license", "attribution", "lemma_basis") if key in spec}
    require(all(isinstance(value, str) and value.strip() for value in metadata.values()), "Reference attribution and replacement metadata must be explicit strings")
    if "lemma_map" in spec:
        metadata["lemma_map"] = spec["lemma_map"]
    return {"version": spec["version"], "entries": values, **metadata}, path


def reference_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("grader_reference_sources", Path(__file__).with_name("reference_sources.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def annotate(masked, provider):
    require(provider.get("name") in {"jieba", "spacy"}, "Supported providers are installed jieba or spaCy; no arbitrary commands")
    name = provider["name"]
    version = importlib.metadata.version(name)
    require(version == provider.get("version"), "Tokenizer package version differs from declared resource")
    tokens = []
    if name == "jieba":
        module = importlib.import_module("jieba.posseg")
        offset = 0
        for token in module.cut(masked):
            start, end = offset, offset + len(token.word)
            offset = end
            if HAN.fullmatch(token.word):
                tokens.append({"start": start, "end": end, "quote": token.word, "tag": token.flag})
        mapping = {"function": ["u", "uj", "ul", "uz", "ug", "ud", "uv", "p", "c", "y", "e"], "preposition": ["p"]}
    else:
        model = provider.get("model")
        require(isinstance(model, str) and re.fullmatch(r"[a-z]{2}_[a-z0-9_]+", model), "Use an installed named spaCy model, not an arbitrary path")
        module = importlib.import_module("spacy")
        pipeline = module.load(model)
        require(pipeline.meta.get("version") == provider.get("model_version"), "POS model version differs from declared resource")
        for token in pipeline(masked):
            if HAN.fullmatch(token.text) or WORD.fullmatch(token.text):
                require(bool(token.pos_), "The installed model did not supply POS annotations")
                tokens.append({"start": token.idx, "end": token.idx + len(token.text), "quote": token.text, "tag": token.pos_})
        mapping = {"function": ["ADP", "AUX", "CCONJ", "DET", "PART", "PRON", "SCONJ"], "preposition": ["ADP"]}
    covered_han = {i for token in tokens for i in range(token["start"], token["end"]) if HAN.fullmatch(masked[i])}
    expected_han = {i for match in HAN.finditer(masked) for i in range(match.start(), match.end())}
    require(covered_han == expected_han, "Tokenizer omitted original Chinese characters")
    english_complete = {m.span() for m in WORD.finditer(masked)} == {(t["start"], t["end"]) for t in tokens if WORD.fullmatch(t["quote"])}
    return tokens, mapping, version, english_complete


def licensed_file(spec, base):
    require(isinstance(spec, dict) and all(isinstance(spec.get(k), str) and spec[k].strip() for k in
            ("path", "sha256", "version", "source", "license", "notice")), "Declare resource bytes, version, source and license notice")
    path = (base / spec["path"]).resolve()
    notice = (base / spec["notice"]).resolve()
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == spec["sha256"], "Resource digest changed: " + str(path))
    require(bool(notice.read_bytes().strip()), "Resource license notice is empty")
    return raw, [path, notice]


def english_pos(masked, spec, base):
    require(isinstance(spec, dict) and spec.get("provider") == "nltk_perceptron", "Unsupported English POS provider")
    require(importlib.metadata.version("nltk") == spec.get("package_version"), "NLTK version differs from the frozen resource")
    raw, paths = licensed_file(spec, base)
    tagger = importlib.import_module("nltk.tag.perceptron").PerceptronTagger(load=False)
    with zipfile.ZipFile(io.BytesIO(raw)) as data:
        tagger.decode_json_params(json.loads(data.read("averaged_perceptron_tagger_eng/" + name))
                                  for name in tagger.param_files())
    tokens = []
    # Restart context at Han runs, sentence/clause punctuation and newlines.
    for group in re.finditer(r"[^\r\n.!?;。！？；" + HAN.pattern[1:-2] + r"]+", masked):
        words = list(WORD.finditer(masked, group.start(), group.end()))
        tags = tagger.tag([m[0].replace("’", "'") for m in words])
        tokens.extend({"start": m.start(), "end": m.end(), "quote": m[0], "tag": "en/" + tag}
                      for m, (_, tag) in zip(words, tags))
    require({(t["start"], t["end"]) for t in tokens} == {m.span() for m in WORD.finditer(masked)},
            "English tagger did not preserve every canonical English word span")
    categories = {"function": ["en/" + tag for tag in ("CC", "DT", "EX", "IN", "MD", "PDT", "POS", "PRP", "PRP$", "RP", "TO", "WDT", "WP", "WP$", "WRB")],
                  "preposition": ["en/IN", "en/TO"]}
    return tokens, categories, paths


def syllables(text, prose, spec, base):
    require(isinstance(spec, dict) and spec.get("provider") == "cmudict", "Unsupported syllable provider")
    raw, paths = licensed_file(spec, base)
    words = list(WORD.finditer(prose))
    keys = {m[0].casefold().replace("’", "'") for m in words}
    readings = {key: set() for key in keys}
    for line in gzip.decompress(raw).decode("utf-8").splitlines():
        name, _, phones = line.partition(" ")
        key = re.sub(r"\(\d+\)$", "", name).casefold()
        if key in readings:
            count = sum(p[-1:] in {"0", "1", "2"} for p in phones.split("#", 1)[0].split())
            if count:
                readings[key].add(count)
    unresolved = [key for key, counts in sorted(readings.items()) if len(counts) != 1]
    if unresolved:
        return None, paths, unresolved
    records = [{"start": m.start(), "end": m.end(), "quote": text[m.start():m.end()],
                "count": next(iter(readings[m[0].casefold().replace("’", "'")]))} for m in words]
    return {"formula": "flesch_reading_ease", "basis": spec["version"] + " US English; count stress-marked phones; no guessed pronunciations",
            "syllables": records}, paths, []


def prepare(text, masked, config, base, supplied=None, formula_text=None):
    require(isinstance(config, dict) and set(config) <= {"wordlists", "tokenizer", "frequencies", "references", "english_pos", "syllables"}, "Unknown resource configuration")
    inputs, records, bound = {}, [], []
    lists = {}
    for name, spec in config.get("wordlists", {}).items():
        require(name in {"zh_char", "en_word", "zh_words"}, "Unknown wordlist resource")
        try:
            require(isinstance(spec, dict), "Wordlist resource must be a configuration object")
            if "builtin" in spec:
                require(name == "zh_char", "Bundled numbered character lists apply only to zh_char")
                lists[name], paths = reference_module().hanzi(spec)
                bound.extend(paths)
                records.append({"resource": name, "status": "ready", "version": lists[name]["version"],
                                "entry_count": lists[name]["entry_count"], "audience": spec["audience"],
                                "source": lists[name]["source"], "machine_source": lists[name]["machine_source"]})
                continue
            prepared, path = wordlist(spec, base)
            paths = [path]
            if "notice" in spec:
                notice = (base / spec["notice"]).resolve()
                require(bool(notice.read_bytes().strip()), "Resource license notice is empty")
                paths.append(notice)
            lists[name] = prepared
            bound.extend(paths)
            records.append({"resource": name, "status": "ready", "version": spec["version"], "sha256": spec["sha256"], "audience": spec["audience"]})
        except (OSError, ValueError) as error:
            records.append({"resource": name, "status": "unavailable", "reason": str(error), "action": "提供可读且版本、权限和摘要一致的资源；不以空词表代替"})
    if any(k in lists for k in ("zh_char", "en_word")):
        inputs["wordlists"] = {k: lists[k] for k in ("zh_char", "en_word") if k in lists}
    frequencies = config.get("frequencies", {})
    require(isinstance(frequencies, dict) and set(frequencies) <= {"zh_words"}, "Unknown frequency metric")
    require(not ("zh_words" in lists and "zh_words" in frequencies), "Choose a word list or frequency reference explicitly, not both")
    provider = config.get("tokenizer")
    tagged = None
    method = version = None
    if frequencies and (supplied or {}).get("pos_tokens"):
        existing = supplied["pos_tokens"]
        tagged = [token for token in existing["tokens"] if HAN.fullmatch(token["quote"])]
        method, version = existing["method"] + "; reuse frozen Chinese spans", existing["version"]
        expected = {i for match in HAN.finditer(masked) for i in range(match.start(), match.end())}
        require(expected == {i for token in tagged for i in range(token["start"], token["end"])}, "Cached segmentation omitted Chinese characters")
        provider = None
    if provider is not None and HAN.search(masked):
        try:
            tagged, chinese_categories, version, english_complete = annotate(masked, provider)
            method = provider["name"]
            if english_complete:
                inputs["pos_tokens"] = {"method": provider["name"], "version": version, "tokens": tagged, "categories": chinese_categories}
            if "zh_words" in lists:
                inputs["tokenization"] = {"method": provider["name"], "version": version,
                    "tokens": [{k: token[k] for k in ("start", "end", "quote")} for token in tagged if HAN.fullmatch(token["quote"])],
                    "wordlist": lists["zh_words"]}
            records.append({"resource": "tokenizer", "status": "ready", "provider": provider["name"], "version": version})
            if not english_complete and not config.get("english_pos"):
                records.append({"resource": "pos_tokens", "status": "unavailable", "reason": "中文分词已完成，当前工具未提供完整英文POS覆盖", "action": "提供本地混合语言模型或完整英文词性标注，不用eng标签冒充真实词性"})
        except (ImportError, OSError, ValueError, importlib.metadata.PackageNotFoundError) as error:
            records.append({"resource": "tokenizer", "status": "unavailable", "reason": str(error), "action": "安装获准版本及本地模型，或提供真实的完整原词标注；本程序不自动下载"})
    if "zh_words" in frequencies and HAN.search(masked):
        try:
            require(tagged is not None, "Frequency lookup needs complete supplied or locally produced Chinese segmentation")
            data, receipt, paths = frequency_module().prepare(tagged, method, version, frequencies["zh_words"], base)
            inputs["tokenization"] = data
            records.append(receipt)
            bound.extend(paths)
        except (ImportError, OSError, ValueError, importlib.metadata.PackageNotFoundError) as error:
            records.append({"resource": "zh_words", "status": "unavailable", "reason": str(error), "action": "提供已授权且版本匹配的本地词频库和完整分词；不将查不到或资源失败填成零低频词"})
    if config.get("english_pos") and WORD.search(masked) and not (supplied or {}).get("pos_tokens"):
        try:
            spec = config["english_pos"]
            require(not HAN.search(masked) or tagged is not None, "Mixed POS also needs complete Han tagging")
            en, mapping, paths = english_pos(masked, spec, base)
            han = [{**t, "tag": "zh/" + t["tag"]} for t in tagged or [] if HAN.fullmatch(t["quote"])]
            if han:
                for key, tags in chinese_categories.items():
                    mapping[key].extend("zh/" + tag for tag in tags)
            inputs["pos_tokens"] = {"method": (method + " + " if han else "") + "NLTK Penn Treebank proxy",
                                    "version": (version + " + " if han else "") + spec["version"],
                                    "tokens": sorted(han + en, key=lambda token: token["start"]), "categories": mapping}
            records.append({"resource": "pos_tokens", "status": "ready", "version": spec["version"],
                            "sha256": spec["sha256"], "source": spec["source"]})
            bound.extend(paths)
        except (ImportError, OSError, ValueError, zipfile.BadZipFile, KeyError) as error:
            records.append({"resource": "pos_tokens", "status": "unavailable", "reason": str(error),
                            "action": "安装固定版本及校验本地模型，或提供完整词性标注；不从猜测补齐"})
    if config.get("syllables") and formula_text and WORD.search(formula_text) and not HAN.search(masked) and not (supplied or {}).get("readability"):
        try:
            spec = config["syllables"]
            prepared, paths, missing = syllables(text, formula_text, spec, base)
            bound.extend(paths)
            record = {"resource": "readability", "version": spec["version"], "source": spec["source"], "sha256": spec["sha256"]}
            if prepared is None:
                record.update(status="partial", unresolved_forms=missing,
                              reason="词典缺收录，或不同读音的音节数不同",
                              action="逐词补齐并冻结整套人工读音标注，不能按已知词子集冒充完整结果")
            else:
                inputs["readability"] = prepared
                record["status"] = "ready"
            records.append(record)
        except (OSError, ValueError, EOFError) as error:
            records.append({"resource": "readability", "status": "unavailable", "reason": str(error),
                            "action": "校验本地发音词典，或提供有依据的完整音节标注"})
    return inputs, records, bound
