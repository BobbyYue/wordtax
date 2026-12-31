"""Batch text measurements with original Unicode offsets; no automatic grading."""
from collections import Counter, defaultdict
from bisect import bisect_right
from datetime import datetime
import hashlib
import importlib.util
import math
from pathlib import Path
import re
import statistics
import unicodedata


def helper(name):
    spec = importlib.util.spec_from_file_location("metric_" + name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


date_checks = helper("date_checks")
factual_checks = helper("factual_checks")
lexical_checks = helper("lexical_metrics")
page_geometry = helper("page_geometry")

WORD = re.compile(r"[A-Za-z]+(?:['’-][A-Za-z]+)*")
HAN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]")
LABELS = {"source_binding": "来源待核对", "numeric_field": "数字字段待核对", "date": "日期待核对",
          "date_order": "时间先后待核对", "delimiter": "括号待核对", "term": "术语说明待核对",
          "name": "名称写法待核对", "repeat": "完全重复", "defensive": "限定或否定表达",
          "attention": "词语提示", "long_sentence": "句子较长", "long_block": "文字块较长",
          "vocabulary": "所用字词表之外"}
STATES = {"measured": "已统计", "partial": "部分统计", "unmeasured": "未测", "not_applicable": "不适用"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def compact(text):
    return "".join(c for c in text if not c.isspace())


def span(text, start, end):
    return {"start": start, "end": end, "quote": text[start:end]}


def checked_span(text, value):
    require(isinstance(value, dict), "Metric annotation needs an original-text span")
    a, b = value.get("start"), value.get("end")
    require(type(a) is int and type(b) is int and 0 <= a < b <= len(text), "Invalid metric span")
    require(value.get("quote") == text[a:b], "Metric span belongs to different text")
    return a, b


def distribution(values):
    ordered = sorted(values)
    return {"count": len(values), "mean": statistics.mean(values) if values else None,
            "median": statistics.median(values) if values else None,
            "p90": ordered[math.ceil(len(ordered) * .9) - 1] if ordered else None,
            "max": max(values) if values else None}


def overlaps(a, b):
    return a[0] < b[1] and b[0] < a[1]


def union(spans):
    result = []
    for a, b in sorted(set(spans)):
        if result and a < result[-1][1]:
            result[-1] = (result[-1][0], max(b, result[-1][1]))
        else:
            result.append((a, b))
    return result


TABLE_RULE = re.compile(r"[ \t]*\|?[ \t]*:?-+:?[ \t]*(?:\|[ \t]*:?-+:?[ \t]*)*\|?[ \t]*")
TABLE_INLINE = re.compile(r"`+[^\x60\n]*`+|!?\[[^\]\n]*\]\([^\n)]*\)")
NUMERIC_STAR = re.compile(r"(?<=\d)[ \t]*(\*)(?=[ \t]*-?\d)")
NEXT_LETTER = re.compile(r"[ \t]*([A-Za-z])")


def table_pipes(line):
    protected = [m.span() for m in TABLE_INLINE.finditer(line)]
    return [m.start() for m in re.finditer(r"(?<!\\)\|", line)
            if not any(a <= m.start() < b for a, b in protected)]


def table_rule(line):
    return "|" in line and bool(TABLE_RULE.fullmatch(line.rstrip("\r\n")))


def term_matches(masked, name):
    require(isinstance(name, str) and name.strip(), "Declare a nonempty exact name or term")
    literal = re.escape(name)
    if name.isascii():
        if name[0].isalnum() or name[0] == "_":
            literal = r"(?<![A-Za-z0-9_])" + literal
        if name[-1].isalnum() or name[-1] == "_":
            literal += r"(?![A-Za-z0-9_])"
    return re.finditer(literal, masked)


def term_span(text, masked, term):
    found = next(term_matches(masked, term.get("term")), None)
    require(found is not None, "Registered term has no exact visible occurrence")
    if "span" in term:
        require(checked_span(text, term["span"]) == found.span(), "Registered term span must be its first visible occurrence")
    return span(text, *found.span())


def visible_mask(text, markdown=True, exclusions=()):
    chars = list(text)
    def mask(a, b):
        chars[a:b] = ["\n" if c == "\n" else " " for c in chars[a:b]]
    if markdown:
        fence = None
        offset = 0
        for line in text.splitlines(keepends=True):
            match = re.match(r"\s*(`{3,}|~{3,})", line)
            if fence:
                mask(offset, offset + len(line))
                if match and match[1][0] == fence[0] and len(match[1]) >= len(fence):
                    fence = None
            elif match:
                fence = match[1]
                mask(offset, offset + len(line))
            offset += len(line)
        current = "".join(chars)
        for match in re.finditer(r"`+[^`\n]*`+", current):
            mask(*match.span())
        for match in re.finditer(r"!?\[([^\]\n]*)\]\([^\n)]*\)", current):
            mask(match.start(), match.start(1))
            mask(match.end(1), match.end())
        for match in re.finditer(r"https?://[^\s<>]+", "".join(chars)):
            mask(*match.span())
        for match in re.finditer(r"(?m)^[ \t]*(?:#{1,6}\s+|>\s*|[-*+]\s+|\d+[.)]\s+)", text):
            mask(*match.span())
        offset = 0
        for line in text.splitlines(keepends=True):
            if table_rule(line):
                mask(offset, offset + len(line))
            offset += len(line)
        numeric_stars = {m.start(1) for m in NUMERIC_STAR.finditer(text)}
        for i, c in enumerate(chars):
            internal = 0 < i < len(text) - 1 and text[i - 1].isalnum() and text[i + 1].isalnum()
            if c in "*_" and not internal and i not in numeric_stars and (i == 0 or text[i - 1] != "\\"):
                chars[i] = " "
            if c == "|" and (i == 0 or text[i - 1] != "\\"):
                chars[i] = " "
    for item in exclusions:
        a, b = checked_span(text, item)
        require(isinstance(item.get("reason"), str) and item["reason"].strip(), "Explain metric exclusions before measuring")
        mask(a, b)
    return "".join(chars)


def units(text, masked, markdown=True):
    result, current, heading = [], None, "正文"
    def finish():
        nonlocal current
        if current:
            a, b, kind, title = current
            while a < b and masked[a].isspace():
                a += 1
            while b > a and masked[b - 1].isspace():
                b -= 1
            if a < b:
                result.append({**span(text, a, b), "kind": kind, "heading": title})
            current = None
    offset, in_table = 0, False
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        a, b = offset, offset + len(line)
        offset = b
        visible = masked[a:b]
        if not visible.strip():
            finish()
            in_table = in_table and markdown and table_rule(line)
            continue
        cuts = table_pipes(line) if markdown and "|" in line else []
        starts_table = bool(cuts and (line.lstrip().startswith("|")
                                     or i + 1 < len(lines) and table_rule(lines[i + 1])))
        in_table = bool(cuts and (in_table or starts_table))
        if markdown and re.match(r"\s*#{1,6}\s", line):
            finish()
            heading = re.sub(r"^\s*#{1,6}\s+", "", line).strip()
            current = (a, b, "heading", heading)
            finish()
        elif in_table:
            finish()
            edges = [-1, *cuts, len(line)]
            for left, right in zip(edges, edges[1:]):
                current = (a + left + 1, a + right, "cell", heading)
                finish()
        elif re.match(r"\s*(?:[-*+]\s+|\d+[.)]\s+)", line):
            finish()
            current = (a, b, "list", heading)
        else:
            if current:
                current = (current[0], b, current[2], current[3])
            else:
                current = (a, b, "paragraph", heading)
    finish()
    return result


def sentences(text, masked, blocks):
    result = []
    for block in blocks:
        if block["kind"] == "heading":
            continue
        start, end = block["start"], block["end"]
        i = start
        while i < end:
            c = masked[i]
            stop = c in "。！？!?"
            if c == ".":
                left, right = masked[i - 1:i], masked[i + 1:i + 2]
                next_word = NEXT_LETTER.match(masked, i + 1, end)
                local = masked[max(start, i - 12):i]
                title = re.search(r"\b(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|vs)$", local, re.I)
                initial = re.search(r"\b([A-HJ-Z])$", local)
                acronym = re.match(r"[A-Za-z]\.", masked[i + 1:i + 3]) and left.isalpha()
                stop = not (left.isdigit() and right.isdigit()) and not acronym and not (
                    next_word and (title or initial and next_word[1].isupper()
                                   or re.search(r"\betc$", local, re.I) and next_word[1].islower()))
            if stop:
                j = i + 1
                while j < end and masked[j] in "。！？!?.”’」』\"'":
                    j += 1
                a = start
                while a < j and masked[a].isspace():
                    a += 1
                if a < j and any(ch.isalnum() for ch in masked[a:j]):
                    result.append({**span(text, a, j), "kind": "sentence", "heading": block["heading"]})
                start, i = j, j
            else:
                i += 1
        a, b = start, end
        while a < b and masked[a].isspace():
            a += 1
        while b > a and masked[b - 1].isspace():
            b -= 1
        if a < b and any(ch.isalnum() for ch in masked[a:b]):
            result.append({**span(text, a, b), "kind": "sentence", "heading": block["heading"]})
    return result


def prose_mask(masked, sentences):
    """Keep formula operands on the same eligible sentence spans."""
    chars = ["\n" if char == "\n" else " " for char in masked]
    for item in sentences:
        a, b = item["start"], item["end"]
        if WORD.search(masked[a:b]):
            chars[a:b] = masked[a:b]
    return "".join(chars)


def measure(text, config, supplied=None, sources=(), presentation_count=0, markdown=True):
    supplied = supplied or {}
    require(isinstance(supplied, dict), "Metric inputs must be an object")
    allowed = {"basis", "exclude_spans", "wordlists", "terms", "names", "claims", "numeric_fields", "dates", "time_order", "opening", "geometry",
               "tokenization", "pos_tokens", "readability", "human", "events"}
    require(set(supplied) <= allowed, "Unknown metric-input field")
    require(isinstance(supplied.get("wordlists", {}), dict), "Wordlists must be named objects")
    for key in ("terms", "names", "claims", "numeric_fields", "dates", "time_order"):
        if key in supplied:
            require(isinstance(supplied[key], list) and all(isinstance(x, dict) for x in supplied[key]), "Metric inventories must be lists of objects: " + key)
            ids = [x.get("id", x.get("term")) for x in supplied[key] if "id" in x or "term" in x]
            require(len(ids) == len(set(ids)), "Duplicate metric inventory entry: " + key)
    masked = visible_mask(text, markdown, supplied.get("exclude_spans", []))
    blocks = units(text, masked, markdown)
    sents = sentences(text, masked, blocks)
    sentence_starts = [s["start"] for s in sents]
    block_starts = [b["start"] for b in blocks]
    rows, signals = [], []
    def row(key, label, state, values, scope):
        rows.append({"id": key, "label": label, "state": state, "values": values, "scope": scope})
    def signal(kind, a, b, reason, highlights=None, metric_ids=None):
        index = bisect_right(sentence_starts, a) - 1
        context = sents[index] if index >= 0 and a < sents[index]["end"] else None
        if context is None:
            index = bisect_right(block_starts, a) - 1
            context = blocks[index] if index >= 0 and a < blocks[index]["end"] else None
        if kind == "long_block":
            index = bisect_right(block_starts, a) - 1
            context = blocks[index] if index >= 0 and b <= blocks[index]["end"] else context
        require(0 <= a < b <= len(text), "Signal needs an actual original position")
        signals.append({"kind": kind, "match": span(text, a, b), "context": context or span(text, a, b),
                        "highlights": highlights or [span(text, a, b)], "reason": reason,
                        "line": text.count("\n", 0, a) + 1})
        if metric_ids:
            signals[-1]["metric_ids"] = metric_ids
    denominator = len(compact(masked))
    row("text", "正文文字量", "measured", {"characters": denominator, "han_characters": len(HAN.findall(masked)),
        "english_words": len(WORD.findall(masked))}, "非空白字符含标点；中文单字与英文词分别统计；排除代码、链接地址和已登记排除区域")
    char_lengths, word_lengths = [], []
    for item in sents:
        visible = masked[item["start"]:item["end"]]
        if HAN.search(visible):
            n = sum(not c.isspace() and not unicodedata.category(c).startswith("P") for c in visible)
            char_lengths.append(n)
            limit = config["sentence_char_review_start"]
            unit = "非空白、非标点字符"
        elif WORD.search(visible):
            n = len(WORD.findall(visible))
            word_lengths.append(n)
            limit = config["english_sentence_word_review_start"]
            unit = "英文词"
        else:
            continue
        if n > limit:
            signal("long_sentence", item["start"], item["end"], f"本句{n}个{unit}，超过本次筛查起点{limit}；是否难读需结合上下文")
    row("sentence_zh", "中文及混写句长", "partial" if char_lengths else "not_applicable", distribution(char_lengths), "按标点启发式分句，统计非空白、非标点字符；不是语法解析")
    row("sentence_en", "英文句长", "partial" if word_lengths else "not_applicable", distribution(word_lengths), "无中文句子按英文词统计；缩写、无句号片段需语境复核")
    for kind, label in (("paragraph", "正文段落长度"), ("list", "列表项长度"), ("cell", "表格单元格长度")):
        members = [p for p in blocks if p["kind"] == kind]
        lengths = [len(compact(masked[p["start"]:p["end"]])) for p in members]
        row(kind, label, "partial" if members else "not_applicable", distribution(lengths), "空行及显式结构分块，软换行不另算段；不是实页显示行数")
        ranked = sorted(zip(members, lengths), key=lambda pair: pair[1], reverse=True)
        for p, n in ranked[:config["longest_block_candidates"]]:
            if n > config["block_char_review_start"]:
                signal("long_block", p["start"], p["end"], f"文字块{n}个非空白字符，列入较长块复核；不自动要求拆分")
    grouped = defaultdict(list)
    for item in sents:
        key = unicodedata.normalize("NFC", re.sub(r"\s+", " ", masked[item["start"]:item["end"]]).strip())
        grouped[key].append(item)
    repeats = sum(len(items) - 1 for items in grouped.values())
    row("repetition", "完全重复句", "partial" if sents else "not_applicable", {"sentences": len(sents), "repeated": repeats,
        "ratio": repeats / len(sents) if sents else None}, "NFC及连续空白归一化；同组k次计k−1，分母包含首句；不统计近义重复")
    for members in grouped.values():
        for item in members[1:]:
            signal("repeat", item["start"], item["end"], f"同一句已在第{text.count(chr(10), 0, members[0]['start']) + 1}行出现；有用途的复现可保留")
    for key, kind, label in (("attention_phrases", "attention", "词语提示命中"), ("defensive_phrases", "defensive", "限定或否定表达候选C")):
        matches = []
        for phrase in config[key]:
            for match in re.finditer(re.escape(phrase), masked, re.I):
                matches.append((match.start(), match.end()))
        if kind == "defensive":
            for item in sents:
                for match in re.finditer(r"不是[\s\S]*?而是", masked[item["start"]:item["end"]]):
                    matches.append((item["start"] + match.start(), item["start"] + match.end()))
        selected = []
        for item in sorted(matches, key=lambda x: (-(x[1] - x[0]), x[0])):
            if not any(overlaps(item, previous) for previous in selected):
                selected.append(item)
        for a, b in sorted(selected):
            signal(kind, a, b, "字面提示命中；需区分必要说明、人物声音与多余表达")
        row(kind, label, "measured", {"occurrences": len(selected), "per_1000_characters": len(selected) * 1000 / denominator if denominator else None}, "按位置去重，重叠取最长；次数不是错误数")
    for kind, label, items in (("zh_char", "中文单字表外情况", list(HAN.finditer(masked))), ("en_word", "英文词表外情况", list(WORD.finditer(masked)))):
        wordlist = supplied.get("wordlists", {}).get(kind)
        if not items:
            row(kind, label, "not_applicable", {"outside": 0, "denominator": 0, "unique": 0, "ratio": None, "version": None}, "本次范围没有相应语言的适用字词")
            continue
        if wordlist is None:
            row(kind, label, "unmeasured", None, "未加载本次读者适用的词表；不凭模型印象报比例")
            continue
        require(isinstance(wordlist, dict) and isinstance(wordlist.get("version"), str) and wordlist["version"].strip()
                and isinstance(wordlist.get("entries"), list) and wordlist["entries"]
                and all(isinstance(x, str) and x.strip() for x in wordlist["entries"]), "Wordlists need nonempty versioned string entries")
        if kind == "zh_char":
            require(all(HAN.fullmatch(x) for x in wordlist["entries"]), "Chinese character lists contain individual Han characters, not words")
        entries = set(wordlist["entries"] if kind == "zh_char" else [s.casefold() for s in wordlist["entries"]])
        lemma_map = wordlist.get("lemma_map", {}) if kind == "en_word" else {}
        require(isinstance(lemma_map, dict) and all(isinstance(k, str) and k and isinstance(v, str) and v for k, v in lemma_map.items()), "English lemma mapping needs explicit form-to-lemma strings")
        if lemma_map:
            require(isinstance(wordlist.get("lemma_basis"), str) and wordlist["lemma_basis"].strip(), "Declare the actual lemma mapping method/version")
            folded = {key.casefold(): value.casefold() for key, value in lemma_map.items()}
            require(all(folded[k.casefold()] == v.casefold() for k, v in lemma_map.items()), "Conflicting casefolded lemma mapping")
            lemma_map = folded
        outside = [m for m in items if (m[0] if kind == "zh_char" else lemma_map.get(m[0].casefold(), m[0].casefold()).casefold()) not in entries]
        row(kind, label, "measured" if items else "not_applicable", {"outside": len(outside), "denominator": len(items),
            "unique": len({m[0] if kind == "zh_char" else m[0].casefold() for m in outside}), "ratio": len(outside) / len(items) if items else None, "version": wordlist["version"]}, "只说明超出所用词表，不等于读者不认识")
        seen = set()
        for match in outside:
            token = match[0] if kind == "zh_char" else match[0].casefold()
            if token not in seen:
                signal("vocabulary", *match.span(), "超出本次所用词表；名称和熟悉的专业词可保留")
                seen.add(token)
    if not HAN.search(masked):
        row("zh_words", "中文词语参照统计", "not_applicable", None, "没有适用中文词语")
    elif supplied.get("tokenization") is not None:
        frequency = lexical_checks.lexical(text, masked, {"tokenization": supplied["tokenization"]})[0]
        rows.append(frequency)
        seen_words = set()
        for candidate in (frequency["values"] or {}).get("candidates", []):
            if candidate["quote"] in seen_words:
                continue
            seen_words.add(candidate["quote"])
            reason = "词频库未查得，或低于收录下限" if candidate["zipf"] is None else "词频低于本轮筛查起点"
            signal("vocabulary", candidate["start"], candidate["end"], reason + "；需结合读者、专业含义及附近解释判断，不自动扣分")
    else:
        row("zh_words", "中文词语参照统计", "unmeasured", None, "未提供完整中文分词及词表或词频参照；不把单字表外率当成词语难度")
    terms = supplied.get("terms")
    if terms is None:
        row("terms", "已登记术语的首次解释", "unmeasured", None, "未登记本次必须解释的术语及其说明位置")
    else:
        denominator_terms, explained = len(terms), 0
        term_locations = []
        for term in terms:
            found = term_span(text, masked, term)
            term_locations.append(found)
            definition = term.get("explanation")
            present = False
            if definition is not None:
                a, b = checked_span(text, definition)
                index = bisect_right(block_starts, found["start"]) - 1
                present = (index >= 0 and blocks[index]["start"] <= a <= found["start"]
                           and found["end"] < b <= blocks[index]["end"]
                           and any(c.isalnum() for c in masked[found["end"]:b]))
            explained += present
            if not present:
                signal("term", found["start"], found["end"], "首次使用的同一文字块未登记后续说明；准确性与及时性另作语义复核")
        row("terms", "已登记术语的首次解释", "partial" if denominator_terms else "not_applicable", {"explained": explained, "denominator": denominator_terms,
            "ratio": explained / denominator_terms if denominator_terms else None,
            "locations": term_locations}, "只查首次出现处的同块说明位置；说明是否准确需语义复核")
    names = supplied.get("names")
    wrong_names = set()
    if names is not None:
        for name in names:
            for spelling in name.get("nonstandard", []):
                require(isinstance(spelling, str) and spelling, "Name variants must be explicit strings")
                wrong_names.update(match.span() for match in term_matches(masked, spelling))
        for a, b in sorted(wrong_names):
            signal("name", a, b, "命中已登记的非标准名称写法；核对是否同一对象")
    row("names", "名称写法提示", "measured" if names is not None else "unmeasured", {"occurrences": len(wrong_names)} if names is not None else None, "只匹配事先登记的非标准写法；同位置去重，未登记不报零")
    claims = supplied.get("claims")
    bound = matched = quoted = derived_claims = 0
    evidence_claims = []
    if claims is not None:
        for item in claims:
            a, b = checked_span(text, item["span"])
            if factual_checks.claim_kind(item) != "external_fact":
                continue
            evidence_claims.append(item)
            if "derivation" in item:
                outcome = factual_checks.derived(item["derivation"], sources)
                bound += 1
                derived_claims += 1
                if outcome["status"] != "match":
                    signal("source_binding", a, b, "派生主张与已绑定输入的复算值不一致；由专业角色判断影响", metric_ids=["sources"])
                continue
            index, quote = item.get("source_index"), item.get("source_quote")
            if index is not None:
                require(type(index) is int and index >= 0, "Invalid declared source index")
            attached = index is not None and index < len(sources) and isinstance(sources[index], str) and bool(sources[index].strip())
            bound += attached
            quoted += isinstance(quote, str) and bool(quote)
            exists = attached and isinstance(quote, str) and bool(quote) and quote in sources[index]
            matched += bool(exists)
            if not exists:
                signal("source_binding", a, b, "已登记主张未绑定可读来源或引文未匹配；不能据此直接判定内容虚假",
                       metric_ids=["quotes"] if attached else ["sources", "quotes"])
    row("sources", "已登记主张的来源绑定", "partial" if evidence_claims else "unmeasured" if claims is None else "not_applicable",
        {"bound": bound, "denominator": len(evidence_claims), "ratio": bound / len(evidence_claims) if evidence_claims else None, "derived": derived_claims, "complete": bound == len(evidence_claims)} if claims is not None else None,
        "分母是事先登记主张，不代表全篇主张已穷尽；绑定不等于来源支持结论")
    literal_claims = len(evidence_claims) - derived_claims
    row("quotes", "已登记主张的引文字面匹配", "partial" if literal_claims else "unmeasured" if claims is None else "not_applicable",
        {"matched": matched, "denominator": literal_claims, "quoted": quoted, "derived": derived_claims, "ratio": matched / literal_claims if literal_claims else None, "complete": matched == literal_claims} if claims is not None else None,
        "直接引用的缺源、缺引文、未匹配保留在分母；有完整派生计算的条目另记derived，不冒充字面引文或事实支持率")
    numbers = supplied.get("numeric_fields")
    equal = pending_numbers = source_number_count = 0
    if numbers is not None:
        for item in numbers:
            a, b = checked_span(text, item["span"])
            kind = item.get("kind", "source")
            require(kind in {"source", "calculation", "example", "internal"}, "Unknown numeric-field kind")
            if kind != "source":
                require(isinstance(item.get("classification_reason"), str) and item["classification_reason"].strip(), "Explain non-source numeric fields")
                continue
            source_number_count += 1
            expected = item.get("expected_literal")
            if "derivation" in item:
                outcome = factual_checks.derived(item["derivation"], sources)
                require(compact(text[a:b]).rstrip("%％") == compact(item["derivation"]["result"]), "Derived result must match the current candidate number")
                equal += outcome["status"] == "match"
                if outcome["status"] != "match":
                    signal("numeric_field", a, b, "数字与已绑定原始输入的复算结果不同")
                continue
            source_index, source_quote = item.get("source_index"), item.get("source_quote")
            supported = (type(source_index) is int and 0 <= source_index < len(sources)
                         and isinstance(sources[source_index], str) and isinstance(source_quote, str) and bool(source_quote.strip())
                         and source_quote in sources[source_index] and isinstance(expected, str)
                         and factual_checks.field_in_quote(expected, source_quote))
            if not supported:
                pending_numbers += 1
                signal("numeric_field", a, b, "缺少能精确定位该字段的来源，数字仍待核对", metric_ids=["numbers"])
                continue
            match = compact(text[a:b]) == compact(expected)
            equal += match
            if not match:
                signal("numeric_field", a, b, "与已登记的来源字段字面值不同；对象、单位和比较口径需再核对")
    row("numbers", "已登记数字字段的字面对齐", "partial" if source_number_count else "unmeasured" if numbers is None else "not_applicable",
        {"matched": equal, "denominator": source_number_count, "ratio": equal / source_number_count if source_number_count else None, "pending": pending_numbers, "complete": not pending_numbers} if numbers is not None else None,
        "仅比已登记原文跨度与预期字段；不是全篇数据一致率或因果核验")
    internal_numbers = factual_checks.numeric_rows(text, numbers, sources, masked)
    row(internal_numbers["id"], "数字文内计算一致性", internal_numbers["state"], internal_numbers["values"], internal_numbers["scope"])
    if internal_numbers["values"]:
        for check in internal_numbers["values"]["records"]:
            if check["status"] in {"mismatch", "undefined"}:
                location = check["span"]
                signal("numeric_field", location["start"], location["end"], "文内算式不一致或分母为零，需核对原式与写法", metric_ids=["numeric_consistency"])
    external_events = factual_checks.event_facts(supplied.get("events"), sources)
    row(external_events["id"], "事件事实证据", external_events["state"], external_events["values"], external_events["scope"])
    dates, parsed, invalid, unsupported = supplied.get("dates"), {}, 0, 0
    date_spans = {}
    if dates is not None:
        for item in dates:
            a, b = checked_span(text, item["span"])
            require(item.get("id") not in date_spans, "Duplicate registered date id")
            date_spans[item["id"]] = (a, b)
            parsed[item["id"]] = date_checks.parse(text[a:b])
            if parsed[item["id"]]["status"] == "invalid":
                invalid += 1
                signal("date", a, b, "已登记日期存在日历值错误；与格式暂不支持分开记录")
            elif parsed[item["id"]]["status"] == "unsupported":
                unsupported += 1
                signal("date", a, b, "该日期表达暂不支持解析，保留待核，不计为非法日期")
    row("dates", "已登记日期的合法性", "partial" if dates else "unmeasured" if dates is None else "not_applicable",
        {"checked": len(dates), "valid": len(dates) - invalid - unsupported, "invalid": invalid, "unsupported": unsupported, "complete": not unsupported} if dates is not None else None,
        "支持ISO、中文年月日和年份；部分日期保留精度，解析不支持与日历错误分开；不代替时态及事实检查")
    relations = supplied.get("time_order")
    conflicts = unchecked = 0
    if relations is not None:
        for item in relations:
            left, right = item["before"], item["after"]
            require(left in date_spans and right in date_spans, "Time relation references an undeclared date")
            outcome = date_checks.order(parsed[left], parsed[right])
            unchecked += outcome == "unchecked"
            if outcome == "conflict":
                conflicts += 1
                signal("date_order", *date_spans[left], "已登记的先后约束不成立；请核对事件对应关系")
    row("date_order", "已登记时间先后约束", "partial" if relations else "unmeasured" if relations is None else "not_applicable",
        {"conflicts": conflicts, "unchecked": unchecked, "denominator": len(relations)} if relations is not None else None, "未解析或时区不可比的关系单列未核，不当作符合")
    stack, delimiter_hits = [], []
    pairs = {"）": "（", ")": "(", "]": "[", "】": "【"}
    for i, c in enumerate(masked):
        if c in pairs.values():
            stack.append((c, i))
        elif c in pairs:
            if not stack:
                delimiter_hits.append(i)
            else:
                left, position = stack.pop()
                if left != pairs[c]:
                    delimiter_hits.append(i)
    delimiter_hits.extend(i for _, i in stack)
    for i in sorted(delimiter_hits):
        signal("delimiter", i, i + 1, "括号未配对或顺序错配；代码等已排除，仍需核对例外")
    row("delimiters", "括号配对提示", "measured", {"occurrences": len(delimiter_hits)}, "检查（）、()、[]、【】；错配一对记一处，未配对符号各记一处，不计作病句率")
    opening = supplied.get("opening")
    if opening is None:
        row("opening", "开头关键内容出现位置", "unmeasured", None, "未登记实际首屏或明确开头范围及必答内容跨度；不默认前N字等于首屏")
    else:
        end = opening.get("end")
        answers = opening.get("answers")
        require(type(end) is int and 0 <= end <= len(text) and isinstance(answers, list)
                and isinstance(opening.get("basis"), str) and opening["basis"].strip(), "Declare opening range, basis and answer inventory")
        covered = 0
        for item in answers:
            if item.get("span") is not None:
                a, b = checked_span(text, item["span"])
                covered += b <= end and any(c.isalnum() for c in masked[a:b])
        row("opening", "开头关键内容出现位置", "partial" if answers else "not_applicable", {"covered": covered, "denominator": len(answers),
            "ratio": covered / len(answers) if answers else None}, "只核完整登记跨度是否在开头；缺失留分母，不等于读者已理解或真人30秒效果")
    geometry_rows(text, supplied.get("geometry"), presentation_count, row, masked)
    for key, label, scope in (("grammar", "病句与时态确认统计", "需逐句语境标注；括号命中不能当作病句数量"),
                              ("human", "真人理解、耗时与续读", "本轮AI试读不产生真人行为数据"),
                              ("readability", "适用语言的可读性公式", "未配置适用公式及词典，不混用中英文公式或编造得分")):
        row(key, label, "unmeasured", None, scope)
    signals.sort(key=lambda s: (s["match"]["start"], config["priority"].index(s["kind"]), s["match"]["end"]))
    for i, item in enumerate(signals, 1):
        item["id"] = f"S{i:05d}"
    buckets = {kind: [s for s in signals if s["kind"] == kind] for kind in config["priority"]}
    priority = []
    while len(priority) < config["professional_review_limit"]:
        added = False
        for bucket in buckets.values():
            if bucket and len(priority) < config["professional_review_limit"]:
                priority.append(bucket.pop(0)["id"])
                added = True
        if not added:
            break
    for item in signals:
        if item["kind"] in config.get("required_review_kinds", []) and item["id"] not in priority:
            priority.append(item["id"])
    return {"schema_version": 1, "text_sha256": hashlib.sha256(text.encode()).hexdigest(), "metrics_version": config["version"],
            "visible_characters": denominator, "counting_text": masked, "sentence_units": sents, "block_units": blocks,
            "readability_applicable": bool(not HAN.search(masked) and any(WORD.search(masked, s["start"], s["end"]) for s in sents)),
            "rows": rows, "signals": signals, "review_signal_ids": priority,
            "method": "启发式文本统计；原文Unicode位置不变；代码与已登记排除范围不计入语言统计；命中只定位复核，不自动扣分"}


def geometry_rows(text, data, presentation_count, row, masked=None):
    labels = (("screen_chars", "每屏文字量"), ("block_lines", "最长文字块显示行数"), ("screens", "阅读总屏数"),
              ("line_chars", "实际每行文字量"), ("spacing", "行距与段距比例"))
    if data is None:
        for key, label in labels:
            row(key, label, "unmeasured", None, "没有绑定实际页面逐行测量数据；截图或文本长度本身不能换算这些数值")
        return
    require(isinstance(data, list) and data, "Supply actual geometry records")
    results = {key: [] for key, _ in labels}
    states = set()
    page_identity = None
    for page in data:
        state = page.get("state")
        require(state in {"default", "expanded"} and state not in states, "Keep default and expanded geometry separate")
        states.add(state)
        require(page.get("text_sha256") == hashlib.sha256(text.encode()).hexdigest(), "Page geometry belongs to another text")
        require(isinstance(page.get("capture_method"), str) and page["capture_method"].strip(), "Describe actual geometry capture")
        index = page.get("presentation_index")
        require(type(index) is int and 0 <= index < presentation_count, "Geometry needs a bound actual presentation file")
        viewport, total = page.get("viewport_height"), page.get("content_height")
        require(all(type(n) in {int, float} and math.isfinite(n) and n > 0 for n in (viewport, total)), "Invalid geometry dimensions")
        if "capture_audit" in page:
            width = page.get("viewport_width")
            require(type(width) in {int, float} and math.isfinite(width) and width > 0, "Bind the actual page viewport width")
            identity = (page["capture_audit"].get("document_url"), str(page["capture_audit"].get("revision_id")),
                        page["text_sha256"], width, viewport)
            require(page_identity is None or identity == page_identity, "Page states belong to different documents, revisions or viewport layouts")
            page_identity = identity
        lines = page.get("lines")
        require(isinstance(lines, list) and lines and isinstance(page.get("unmeasured_content"), list), "Declare actual lines and uncovered content")
        ids, screens, block_counts, counts, ratios, gaps = set(), Counter(), Counter(), [], [], []
        covered = set()
        for line in lines:
            require(line.get("id") is not None and line["id"] not in ids, "Duplicate physical line")
            ids.add(line["id"])
            a, b = checked_span(text, line["span"])
            require(not covered.intersection(range(a, b)), "Rendered physical lines overlap original text")
            covered.update(range(a, b))
            y, height, font, lh = (line.get(k) for k in ("y", "height", "font_size", "line_height"))
            require(all(type(n) in {int, float} and math.isfinite(n) for n in (y, height, font, lh))
                    and y >= 0 and min(height, font, lh) > 0 and y + height / 2 < total, "Invalid rendered line dimensions")
            require(isinstance(line.get("block_id"), str) and line["block_id"], "Declare actual block identifiers")
            count = len(compact((masked if masked is not None else text)[a:b]))
            screens[int((y + height / 2) // viewport)] += count
            block_counts[line["block_id"]] += 1
            counts.append(count)
            ratios.append(lh / font)
            if "paragraph_gap" in line:
                gap = line["paragraph_gap"]
                require(type(gap) in {int, float} and math.isfinite(gap) and gap >= 0, "Invalid paragraph gap")
                gaps.append(gap / lh)
        applicable = {i for i, c in enumerate(masked if masked is not None else text) if not c.isspace()}
        hidden = set()
        require(isinstance(page.get("hidden_spans", []), list), "Declare actual collapsed content spans")
        for item in page.get("hidden_spans", []):
            require(state == "default" and isinstance(item.get("reason"), str) and item["reason"].strip(), "Only default collapsed state may declare explained hidden spans")
            a, b = checked_span(text, item)
            require(not covered.intersection(range(a, b)), "Hidden content is also declared visibly rendered")
            hidden.update(range(a, b))
        hidden_characters = len(applicable & hidden)
        applicable -= hidden
        missing_text = page_geometry.text_gaps(text, masked if masked is not None else text, covered, hidden)
        capture = page_geometry.audit(page, presentation_count, not missing_text, text, masked if masked is not None else text)
        if "capture_audit" in page:
            gaps = capture.pop("paragraph_ratios")
        else:
            capture.pop("paragraph_ratios", None)
        common = {"state": state, "unmeasured_content": page["unmeasured_content"], **capture,
                  "missing_text_spans": missing_text,
                  "hidden_characters": hidden_characters,
                  "text_coverage": len(applicable & covered) / len(applicable) if applicable else None}
        screen_count = math.ceil(total / viewport)
        complete = capture["capture_complete"] and not page["unmeasured_content"]
        screen_values = ([screens[i] for i in range(screen_count)] if complete else list(screens.values()))
        results["screen_chars"].append({**common, "first": screens.get(0, 0 if complete else None),
            "median": statistics.median(screen_values), "max": max(screen_values),
            "observed_screens": len(screens), "total_screen_bins": screen_count,
            "empty_screens_included": complete})
        results["block_lines"].append({**common, "max": max(block_counts.values())})
        results["screens"].append({**common, "screens": total / viewport, "last_screen_partial": total % viewport != 0})
        results["line_chars"].append({**common, "median": statistics.median(counts), "max": max(counts)})
        results["spacing"].append({**common, "line_ratio_median": statistics.median(ratios), "paragraph_ratio_median": statistics.median(gaps) if gaps else None})
    for key, label in labels:
        for value in results[key]:
            missing_states = set(value.get("expected_states", ["default"])) - states
            if missing_states:
                value["capture_complete"] = False
                message = "缺状态：" + ",".join(sorted(missing_states))
                if message not in value["capture_gaps"]:
                    value["capture_gaps"].append(message)
        row(key, label, "partial", results[key], "复算所提供的实际逐行数据；默认与展开分开；程序不能认证采集真实性，也不测疲劳")


_MARKUP_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_BR_TAG_RE = re.compile(r"<br\s*/?>", re.I)
_URL_RE = re.compile(r"https?://[^\s)>\]\"']+", re.I)
_MD_IMG_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_MD_FOOTNOTE_LINK_RE = re.compile(r"\[\[([^\]]+)\]\]\([^)]*\)")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")


def strip_markup_noise(text):
    """Strip HTML/resource comments, <br/> markers, and URL link targets while preserving visible prose."""
    if not text:
        return ""
    s = _MARKUP_COMMENT_RE.sub("", text)
    s = _BR_TAG_RE.sub(" ", s)
    s = _MD_IMG_RE.sub(r"\1", s)
    s = _MD_FOOTNOTE_LINK_RE.sub(r"\1", s)
    s = _MD_LINK_RE.sub(r"\1", s)
    s = _URL_RE.sub("", s)
    return s


_WEAK_HEADING_ZH = re.compile(r"^(?:关于|对于|有关|浅谈|简析|探讨|一些|几点|如何看待|针对)")
_WEAK_HEADING_EN = re.compile(r"^(?:regarding|about|overview\s+of|thoughts\s+on|some\s+notes\s+on|discussion\s+of)\b", re.IGNORECASE)
_WEAK_BULLET_LEAD_ZH = re.compile(r"^(?:通过|在观察|在分析|结合|关于|对于|为了|随着|首先我们可以|总而言之|综上所述)")
_WEAK_BULLET_LEAD_EN = re.compile(r"^(?:by\s+analyzing|after\s+reviewing|in\s+order\s+to|when\s+looking\s+at|regarding|overall\s+we)\b", re.IGNORECASE)

_MD_HEADING_DETECT_RE = re.compile(r"^\s*#{1,6}\s+\S", re.M)
_MD_BOLD_DETECT_RE = re.compile(r"\*\*[^*\n]{1,120}\*\*")
_MD_TABLE_SEP_DETECT_RE = re.compile(r"^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$", re.M)

_PLAIN_SENT_END_RE = re.compile(r'(?:[。！？.!?]["”’）)\]]*(?:\[\d+\])?|\[\d+\])\s*$')
_PLAIN_BULLET_RE = re.compile(r"^\s*(?:[-*+•▪▫◦]\s+|·\s+|\d+[.)]\s+|[a-zA-Z]\)\s+)")
_PLAIN_BULLET_STRIP_RE = re.compile(r"^\s*(?:[-*+•▪▫◦]\s+|·\s+|\d+[.)]\s+|[a-zA-Z]\)\s+)")
_PLAIN_COLON_ANCHOR_ZH_RE = re.compile(r"^([^\s：:（(\[【\"“”'’]{2,16})[：:]\s*\S")
_PLAIN_COLON_ANCHOR_EN_RE = re.compile(r"^([A-Za-z][A-Za-z0-9 /\-]{1,28}):\s+\S")
_PLAIN_EXPLICIT_HEADING_RE = re.compile(
    r"^(?:"
    r"第[一二三四五六七八九十百\d]+[章节部分篇条][\s：:、.·]*\S.*"
    r"|[一二三四五六七八九十]+[、.．]\s*\S.*"
    r"|(?:Part|Section|Step|Chapter|Appendix|Question)\s+[IVX\d]+(?:\.\d+)*\s*[:.\-–]?\s*\S.*"
    r")$",
    re.I,
)
_PLAIN_NUM_SPACE_HEADING_RE = re.compile(r"^\d+(?:\.\d+)*\s+[\u4e00-\u9fffA-Za-z]")
_PLAIN_NUM_DUN_HEADING_RE = re.compile(r"^\d+、\s*\S")
_PLAIN_CALC_OR_METRIC_RE = re.compile(
    r"(?:[=×≈～%]|\d+(?:\.\d+)?\s*(?:大卡|千卡|公斤|斤|克|元|万元|亿元|美元|倍))"
)


def _strip_frontmatter_and_fences(text):
    cleaned = re.sub(r"\A---\s*\n.*?\n---\s*(?:\n|$)", "", text or "", flags=re.S)
    cleaned = re.sub(r"```.*?```", "", cleaned, flags=re.S)
    cleaned = re.sub(r"~~~.*?~~~", "", cleaned, flags=re.S)
    return cleaned


def _effective_length_units(text):
    """Equivalent Chinese-character length units: 1 CJK char = 1.0, 1 EN word = 1.6.

    Normalizes short-doc thresholds across Chinese and English (e.g., 100 EN words -> 160 units,
    220 EN words -> 352 units) so concise English Q&As are not penalized by raw character counts.
    """
    cleaned = strip_markup_noise(_strip_frontmatter_and_fences(text))
    han_n = len(HAN.findall(cleaned))
    en_w = len(WORD.findall(cleaned))
    if han_n == 0 and en_w == 0:
        return float(len(re.sub(r"\s+", "", cleaned)))
    return round(han_n + 1.6 * en_w, 1)


def _detect_format_mode(text):
    """Detect whether a document uses explicit Markdown structure or plain-text conventions."""
    cleaned = _strip_frontmatter_and_fences(text)
    if (
        _MD_HEADING_DETECT_RE.search(cleaned)
        or _MD_BOLD_DETECT_RE.search(cleaned)
        or _MD_TABLE_SEP_DETECT_RE.search(cleaned)
    ):
        return "markdown"
    return "plain_text"


def _has_unbalanced_delimiters(s):
    return (
        s.count("（") != s.count("）")
        or s.count("(") != s.count(")")
        or s.count("“") != s.count("”")
        or s.count("《") != s.count("》")
    )


def _match_plain_heading(stripped, *, prev_boundary=False, next_nonempty=False, is_doc_start=False):
    """Recognize plain-text headings (CN official numbering, space-numbered SOPs, English Part/Section,
    or standalone short title lines at paragraph boundaries) without catching wrapped prose lines."""
    if not stripped or not next_nonempty:
        return None
    if _PLAIN_BULLET_RE.match(stripped):
        return None
    if stripped[0] in '“"‘\'（(>—–-':
        return None
    if _has_unbalanced_delimiters(stripped):
        return None

    has_cjk = bool(HAN.search(stripped))
    words = stripped.split()

    # Case A1: explicit Chinese chapter/section or English Part/Section/Step/Question headings
    if _PLAIN_EXPLICIT_HEADING_RE.match(stripped):
        if not re.search(r"[。！，；,.!;]$", stripped):
            if (has_cjk and len(stripped) <= 38) or (not has_cjk and len(words) <= 14 and len(stripped) <= 80):
                return (2, stripped)

    # Case A2: space-numbered heading ("1 开机", "2 制样") or short "1、康宝莱是什么？"
    if prev_boundary and (_PLAIN_NUM_SPACE_HEADING_RE.match(stripped) or _PLAIN_NUM_DUN_HEADING_RE.match(stripped)):
        if not re.search(r"[。！，、；：:,.!;]$", stripped) and not _PLAIN_CALC_OR_METRIC_RE.search(stripped):
            if (has_cjk and 2 <= len(stripped) <= 28) or (not has_cjk and 2 <= len(words) <= 10 and len(stripped) <= 65):
                # Avoid matching colon-labeled prose items like "1. Note: long explanation..."
                if "：" not in stripped and ":" not in stripped:
                    return (2, stripped)

    # Case B: bare standalone short title line at a clear paragraph boundary
    if prev_boundary:
        if re.search(r"[。！？，、；：:,.!?;]$", stripped):
            return None
        if _PLAIN_CALC_OR_METRIC_RE.search(stripped):
            return None
        max_zh_len = 34 if is_doc_start else 26
        if has_cjk:
            if 2 <= len(stripped) <= max_zh_len and "：" not in stripped and ":" not in stripped:
                return (1 if is_doc_start else 2, stripped)
        else:
            if 1 <= len(words) <= 9 and 3 <= len(stripped) <= 60 and ":" not in stripped:
                # English bare title should start with uppercase or digit and not look like a lowercase continuation
                if stripped[0].isupper() or stripped[0].isdigit():
                    return (1 if is_doc_start else 2, stripped)
    return None


def _is_plain_colon_anchor(stripped):
    """Detect concise left-edge colon anchor on plain-text non-bullet lines (e.g., '开机：...', 'Scope: ...')."""
    if not stripped or re.match(r"^https?://", stripped, re.I):
        return False
    if HAN.search(stripped):
        m = _PLAIN_COLON_ANCHOR_ZH_RE.match(stripped)
        if m:
            lead = m.group(1).strip()
            return 2 <= len(lead) <= 14 and not re.search(r"[。！？，、；]", lead)
        return False
    m = _PLAIN_COLON_ANCHOR_EN_RE.match(stripped)
    if m:
        lead = m.group(1).strip()
        return 1 <= len(lead.split()) <= 5
    return False


def _is_hard_wrapped_en_prose(blk_lines):
    """Detect 65-85 col hard-wrapped English prose blocks (e.g., IETF/Rust RFCs) where line count
    reflects fixed column width rather than deliberate author line breaks."""
    if len(blk_lines) < 2:
        return False
    inner = [l.strip() for l in blk_lines[:-1]]
    if not all(35 <= len(s) <= 95 for s in inner):
        return False
    mid_sentence = sum(1 for s in inner if not re.search(r'[.!?]["\')\]]*$', s))
    return mid_sentence >= max(1, (len(inner) + 1) // 2)


def compute_fpattern_metrics(text, profile=None):
    """Deterministic v3.1.0+ F-pattern / Layer-Cake left-edge front-loading scanner (zero LLM cost).

    Format-agnostic across Markdown and plain text (PDF/Word/SOP/RFC/Q&A):
      1) Bullet / bolded-line / plain-text colon-anchor front-loading in left-edge visual hot zone
      2) Heading front-loading: Markdown H2-H4 or plain-text headings concise without weak burying prefixes
      3) Table col-1 anchor conciseness: left-most column avg <=14 chars -> 1.0, decaying to 0 at >=34 chars
    Uses EN/ZH equivalent length units (1 CJK = 1.0, 1 EN word = 1.6) with smooth short-doc transition:
      <=350 units -> 1.0 (exempt); 350..700 -> linear decay; >=700 flat wall -> 0.0.
    """
    prof = str(profile or "functional").strip().lower()
    cleaned = _strip_frontmatter_and_fences(text or "")
    format_mode = _detect_format_mode(text or "")
    eff_units = _effective_length_units(text or "")
    if prof == "literary":
        return {
            "exempt": True,
            "format_mode": format_mode,
            "effective_units": eff_units,
            "anchor_total": 0, "anchor_front": 0, "front_load_ratio": 1.0,
            "h_total": 0, "h_strong": 0, "heading_front_ratio": 1.0,
            "col1_avg_chars": 0.0, "col1_scan": None,
            "f_left_edge_score": 1.0,
        }

    lines = cleaned.splitlines()
    non_empty_indices = [i for i, ln in enumerate(lines) if ln.strip()]
    blank_count = len(lines) - len(non_empty_indices)
    single_newline_plain = (
        format_mode == "plain_text"
        and len(non_empty_indices) >= 6
        and (blank_count / max(1, len(lines))) < 0.02
    )

    # In single-newline plain-text PDF extracts, stitch wrapped bullet continuations onto their bullet line
    if single_newline_plain:
        stitched = []
        in_bullet = False
        for raw_ln in lines:
            st = raw_ln.strip()
            if not st:
                stitched.append(raw_ln)
                in_bullet = False
                continue
            if _PLAIN_BULLET_RE.match(st):
                stitched.append(st)
                in_bullet = True
            elif in_bullet and stitched and not _PLAIN_SENT_END_RE.search(stitched[-1]):
                joiner = "" if HAN.search(stitched[-1][-2:]) or HAN.search(st[:2]) else " "
                stitched[-1] = stitched[-1].rstrip() + joiner + st
            else:
                stitched.append(st)
                in_bullet = False
        lines = stitched

    anchor_total = 0
    anchor_front = 0
    h_total = 0
    h_strong = 0
    col1_lens = []
    in_tbl = False
    prev_boundary = True
    seen_nonempty = 0

    for idx, ln in enumerate(lines):
        s = ln.strip()
        if not s:
            in_tbl = False
            prev_boundary = True
            continue
        if s.startswith(">") or s.startswith("<!--"):
            in_tbl = False
            prev_boundary = True
            continue
        if s.startswith("|") and s.endswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                in_tbl = True
                continue
            if in_tbl and cells:
                c0 = re.sub(r"[*`_~]", "", cells[0]).strip()
                if c0:
                    col1_lens.append(len(c0))
            prev_boundary = True
            continue
        in_tbl = False
        is_doc_start = (seen_nonempty == 0)
        seen_nonempty += 1
        next_nonempty = any(lines[j].strip() for j in range(idx + 1, min(len(lines), idx + 4)))

        mh = re.match(r"^#{2,4}\s+(.+)$", s)
        if mh:
            h_total += 1
            htxt = re.sub(r"^\d+(?:\.\d+)*[.、\s]+", "", mh.group(1).strip())
            htxt = re.sub(r"[*`]", "", htxt).strip()
            has_cjk = bool(re.search(r"[\u4e00-\u9fff]", htxt))
            if has_cjk:
                ok_len = len(htxt) <= 22
                weak = bool(_WEAK_HEADING_ZH.match(htxt))
            else:
                ok_len = len(htxt.split()) <= 12
                weak = bool(_WEAK_HEADING_EN.match(htxt))
            if ok_len and not weak:
                h_strong += 1
            prev_boundary = True
            continue

        if s.startswith("#"):
            prev_boundary = True
            continue

        if format_mode == "plain_text":
            ph = _match_plain_heading(
                s, prev_boundary=prev_boundary, next_nonempty=next_nonempty, is_doc_start=is_doc_start
            )
            if ph is not None:
                lvl, hraw = ph
                if lvl >= 2:
                    h_total += 1
                    htxt = re.sub(r"^(?:\d+(?:\.\d+)*|[一二三四五六七八九十]+)[.、\s]+", "", hraw.strip())
                    htxt = re.sub(r"^(?:Part|Section|Step|Chapter|Appendix|Question)\s+[IVX\d]+(?:\.\d+)*\s*[:.\-–]?\s*", "", htxt, flags=re.I).strip()
                    has_cjk = bool(re.search(r"[\u4e00-\u9fff]", htxt))
                    if has_cjk:
                        ok_len = len(htxt) <= 22
                        weak = bool(_WEAK_HEADING_ZH.match(htxt))
                    else:
                        ok_len = len(htxt.split()) <= 12
                        weak = bool(_WEAK_HEADING_EN.match(htxt))
                    if ok_len and not weak:
                        h_strong += 1
                prev_boundary = True
                continue

        is_bullet = bool(_PLAIN_BULLET_RE.match(s))
        body = _PLAIN_BULLET_STRIP_RE.sub("", s) if is_bullet else s
        m_bold = re.search(r"\*\*([^*]+)\*\*", body)
        if m_bold:
            anchor_total += 1
            prefix = re.sub(r"[`*_~（）()【】\[\]\s]", "", body[:m_bold.start()])
            has_cjk = bool(re.search(r"[\u4e00-\u9fff]", body))
            if (len(prefix) <= 8) if has_cjk else (len(body[:m_bold.start()].split()) <= 4):
                anchor_front += 1
        elif is_bullet:
            anchor_total += 1
            m_col = re.search(r"[：:]", body)
            if m_col:
                lead_seg = body[:m_col.start()].strip()
                has_cjk = bool(re.search(r"[\u4e00-\u9fff]", lead_seg))
                if (len(lead_seg) <= 14) if has_cjk else (len(lead_seg.split()) <= 6):
                    anchor_front += 1
            elif format_mode == "plain_text":
                # In plain text (no **bold** available), concise subject-first bullets without weak burying lead-ins
                # count as front-loaded anchors; long or burying-prefix bullets still score 0.
                has_cjk = bool(re.search(r"[\u4e00-\u9fff]", body))
                if has_cjk:
                    concise = len(compact(body)) <= 85
                    weak_lead = bool(_WEAK_BULLET_LEAD_ZH.match(body))
                else:
                    concise = len(WORD.findall(body)) <= 32
                    weak_lead = bool(_WEAK_BULLET_LEAD_EN.match(body))
                if concise and not weak_lead:
                    anchor_front += 1
        elif format_mode == "plain_text" and _is_plain_colon_anchor(s):
            anchor_total += 1
            anchor_front += 1

        prev_boundary = bool(_PLAIN_SENT_END_RE.search(s)) or is_bullet

    col1_avg = (sum(col1_lens) / len(col1_lens)) if col1_lens else 0.0
    col1_scan = max(0.0, min(1.0, (34.0 - col1_avg) / 20.0)) if col1_lens else None

    # No structural blocks at all: smooth equivalent-length transition (<=350 exempt -> 1.0, 350..700 linear, >=700 -> 0.0)
    if anchor_total == 0 and h_total == 0 and not col1_lens:
        if eff_units <= 350.0:
            f_score = 1.0
            is_exempt = True
        elif eff_units < 700.0:
            f_score = (700.0 - eff_units) / 350.0
            is_exempt = False
        else:
            f_score = 0.0
            is_exempt = False
        return {
            "exempt": is_exempt,
            "format_mode": format_mode,
            "effective_units": eff_units,
            "anchor_total": 0, "anchor_front": 0, "front_load_ratio": round(f_score, 3),
            "h_total": 0, "h_strong": 0, "heading_front_ratio": round(f_score, 3),
            "col1_avg_chars": 0.0, "col1_scan": None,
            "f_left_edge_score": round(f_score, 3),
        }

    parts = []
    if anchor_total > 0:
        parts.append((0.45, anchor_front / anchor_total))
    if h_total > 0:
        parts.append((0.35, h_strong / h_total))
    if col1_scan is not None:
        parts.append((0.20, col1_scan))
    w_sum = sum(w for w, _ in parts)
    f_score = sum(w * v for w, v in parts) / w_sum if w_sum > 0 else 1.0
    return {
        "exempt": False,
        "format_mode": format_mode,
        "effective_units": eff_units,
        "anchor_total": anchor_total,
        "anchor_front": anchor_front,
        "front_load_ratio": round(anchor_front / anchor_total, 3) if anchor_total > 0 else 1.0,
        "h_total": h_total,
        "h_strong": h_strong,
        "heading_front_ratio": round(h_strong / h_total, 3) if h_total > 0 else 1.0,
        "col1_avg_chars": round(col1_avg, 1),
        "col1_scan": round(col1_scan, 3) if col1_scan is not None else None,
        "f_left_edge_score": round(f_score, 3),
    }


def markdown_scannability(text, config, *, profile=None, import_meta=None):
    """Static Markdown scannability & density analysis aligned with The Grader v2.2 spec.

    Strips HTML/resource comments and URL targets before measuring visible text, and computes:
    anti-wall ratio, bold anchor density, lead length, pre-H1 first-screen density, table cell
    density, H2 heading spacing, two-tier continuous text fatigue / visual pacing, defensive
    qualifier occurrences, heading structure, parallel sublabel uniformity, and example signals.
    """
    max_zh = config.get("max_prose_chars_zh", 125)
    max_en = config.get("max_prose_chars_en", 85)
    max_lines = config.get("max_prose_lines", 3)
    max_list_chars = config.get("max_list_item_chars", 130)
    max_lead = config.get("max_lead_chars", 180)
    max_pre_h1 = config.get("max_pre_h1_chars", 280)
    max_cell_avg = config.get("max_table_cell_avg_chars", 20)
    max_cell = config.get("max_table_cell_chars", 45)
    min_h2_spacing = config.get("min_h2_spacing_chars", 250)
    max_unbroken_zh = config.get("max_unbroken_text_chars_zh", 1200)
    max_unbroken_en = config.get("max_unbroken_text_chars_en", 4200)
    max_vis_gap_zh = config.get("max_visual_gap_chars_zh", 2500)
    max_vis_gap_en = config.get("max_visual_gap_chars_en", 8500)
    bold_min = config.get("bold_density_healthy_min", 0.05)
    bold_max = config.get("bold_density_healthy_max", 0.28)

    format_mode = _detect_format_mode(text)
    eff_units = _effective_length_units(text)
    lines = text.splitlines()
    # Skip leading YAML frontmatter (---\n...\n---)
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                lines = lines[idx + 1:]
                break

    non_empty_count = sum(1 for ln in lines if ln.strip())
    blank_count = len(lines) - non_empty_count
    single_newline_plain = (
        format_mode == "plain_text"
        and non_empty_count >= 6
        and (blank_count / max(1, len(lines))) < 0.02
    )

    list_line_re = _PLAIN_BULLET_RE
    blocks = []  # list of (block_text, section_heading_started, section_idx, heading_preceded)
    pacing_events = []  # list of (kind, section_title, payload) for continuous-text fatigue
    current = []
    current_is_list = None
    current_heading_preceded = False
    pending_heading_preceded = False
    in_fence = False
    hr_count = 0
    heading_items = []
    h1_count = 0
    h2_count = 0
    section_heading_started = False
    section_idx = 0
    first_section_title = ""
    cur_section_title = "(开篇)"
    prev_boundary = True
    seen_nonempty = 0

    def flush_current():
        nonlocal current, current_is_list, current_heading_preceded
        if current:
            blk_str = "\n".join(current)
            blocks.append((blk_str, section_heading_started, section_idx, current_heading_preceded))
            pacing_events.append(("block", cur_section_title, blk_str))
            current = []
            current_is_list = None
            current_heading_preceded = False

    def _record_heading(level, title_txt):
        nonlocal h1_count, h2_count, section_heading_started, section_idx, first_section_title, cur_section_title, pending_heading_preceded
        heading_items.append(title_txt)
        clean_title = re.sub(r"[*_`]", "", title_txt).strip()
        cur_section_title = clean_title[:32]
        if level >= 2:
            pending_heading_preceded = True
        if level == 1:
            h1_count += 1
            if h1_count >= 2 or blocks:
                section_heading_started = True
                section_idx += 1
                if section_idx == 1:
                    first_section_title = clean_title
        elif level == 2:
            h2_count += 1
            section_heading_started = True
            section_idx += 1
            if section_idx == 1:
                first_section_title = clean_title
        else:
            section_heading_started = True
            if section_idx == 0:
                section_idx = 1
                first_section_title = clean_title

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            was_in_fence = in_fence
            in_fence = not in_fence
            flush_current()
            if not was_in_fence:
                pacing_events.append(("code", cur_section_title, ""))
            prev_boundary = True
            continue
        if in_fence:
            continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            hr_count += 1
            flush_current()
            prev_boundary = True
            continue
        hm = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if hm:
            flush_current()
            _record_heading(len(hm.group(1)), hm.group(2).strip())
            prev_boundary = True
            seen_nonempty += 1
            continue
        if not stripped:
            flush_current()
            prev_boundary = True
            continue

        is_doc_start = (seen_nonempty == 0)
        seen_nonempty += 1
        next_nonempty = any(lines[j].strip() for j in range(idx + 1, min(len(lines), idx + 4)))

        if format_mode == "plain_text":
            ph = _match_plain_heading(
                stripped, prev_boundary=prev_boundary, next_nonempty=next_nonempty, is_doc_start=is_doc_start
            )
            if ph is not None:
                flush_current()
                _record_heading(ph[0], ph[1])
                prev_boundary = True
                continue

        line_is_list = bool(list_line_re.match(line))
        if single_newline_plain and current:
            if current_is_list and not line_is_list and not _PLAIN_SENT_END_RE.search(current[-1]):
                # PDF-wrapped continuation of the previous bullet line
                joiner = "" if HAN.search(current[-1][-2:]) or HAN.search(stripped[:2]) else " "
                current[-1] = current[-1].rstrip() + joiner + stripped
                prev_boundary = bool(_PLAIN_SENT_END_RE.search(current[-1]))
                continue
            if not current_is_list and not line_is_list and _PLAIN_SENT_END_RE.search(current[-1]):
                # Paragraph break after sentence-ending line in single-newline plain text
                flush_current()

        if current and current_is_list is not None and line_is_list != current_is_list:
            flush_current()
        if not current:
            current_heading_preceded = pending_heading_preceded
            pending_heading_preceded = False
        current.append(line)
        current_is_list = line_is_list
        prev_boundary = bool(_PLAIN_SENT_END_RE.search(stripped)) or line_is_list
    flush_current()

    def strip_md_inline(s):
        s = strip_markup_noise(s)
        s = re.sub(r"`[^`]*`", "", s)
        s = re.sub(r"[*_>#]", "", s)
        return compact(s)

    def readable_preview(s, limit=72):
        s = strip_markup_noise(s)
        s = re.sub(r"`([^`]*)`", r"\1", s)
        s = re.sub(r"[*_>#]", "", s)
        s = re.sub(r"\s+", " ", s).strip()
        return s[:limit] + ("…" if len(s) > limit else "")

    total_chars = 0
    prose_chars = 0
    wall_chars = 0
    bold_chars = 0
    total_prose = 0
    wall_blocks = []
    formula_blocks_exempted = 0
    formula_chars_exempted = 0
    opening_lead_texts = []
    pre_h1_whiteboards = 0
    opening_whiteboards = 0
    bullets_over_bold = []
    lead_chars = None
    pre_h1_chars = 0
    first_section_chars = 0
    parallel_groups = []
    example_chars = 0
    example_count = 0
    table_count = 0
    table_chars = 0
    table_cell_lengths = []
    dense_table_cells = []
    plain_structural_blocks = 0
    plain_anchored_blocks = 0

    sublabel_re = re.compile(r"^\s*(?:[-*+•▪▫◦]|·|\d+[.)]|[a-zA-Z]\))\s+\*\*([^*]{1,24})\*\*\s*[：:]")
    example_inline_re = re.compile(r"[（(]\s*(?:例如|比如|如|e\.g\.|for example)[^）)]{1,120}[）)]", re.I)
    example_block_re = re.compile(r"^\s*(?:[-*+]\s*)?(?:\*\*)?(?:Example|示例|举例)(?:\*\*)?\s*[：:]", re.I)
    table_sep_re = re.compile(r"^\|?[\s:\-|]+\|?$")
    # v2.4.6: standalone LaTeX/math blocks should NEVER inflate prose text-wall rate
    formula_block_re = re.compile(
        r"(?:\\begin\{(?:aligned|equation|gather|align|cases)\}|\\d?frac\{|\\sum_\{|\$\$[\s\S]+?\$\$|<latex>[\s\S]+?</latex>)",
        re.I,
    )
    # v2.4.6: detect non-decision audit/disclaimer clutter polluting executive opening
    opening_disclaimer_re = re.compile(
        r"(?:口径提醒|口径说明|口径边界|数据分区|提取于\s*20\d\d|附录(?:明细)?沿用|旧版(?:IAA\s*)?D0\s*分母|待补录时间窗|仅供参考|免责声明|不构成.{0,8}建议|for reference only|disclaimer)",
        re.I,
    )

    for blk, after_section_heading, sec_idx, heading_preceded in blocks:
        # v2.6.1: measure opening whiteboard/diagram visual footprint BEFORE stripping resource comments
        wb_hits = len(re.findall(r'"type"\s*:\s*"whiteboard"|<whiteboard\b', blk, re.I))
        if wb_hits:
            if not after_section_heading:
                pre_h1_whiteboards += wb_hits
            if (not after_section_heading) or sec_idx <= 1:
                opening_whiteboards += wb_hits
        blk_no_comments = _MARKUP_COMMENT_RE.sub("", blk)
        blk_lines = [l for l in blk_no_comments.splitlines() if l.strip()]
        if not blk_lines:
            continue
        if all(l.lstrip().startswith("|") for l in blk_lines):
            table_count += 1
            plain_structural_blocks += 1
            plain_anchored_blocks += 1
            for row_idx, row_line in enumerate(blk_lines):
                if table_sep_re.fullmatch(row_line.strip()):
                    continue
                raw_cells = [c.strip() for c in row_line.strip().strip("|").split("|")]
                for cell in raw_cells:
                    cell_clean = strip_md_inline(cell)
                    c_len = len(cell_clean)
                    if c_len == 0:
                        continue
                    total_chars += c_len
                    table_chars += c_len
                    if not after_section_heading:
                        pre_h1_chars += c_len
                    elif sec_idx == 1:
                        first_section_chars += c_len
                    if row_idx > 0:
                        table_cell_lengths.append(c_len)
                        if c_len > max_cell and len(dense_table_cells) < 10:
                            dense_table_cells.append({
                                "chars": c_len,
                                "preview": readable_preview(cell, limit=56),
                            })
            continue

        clean_blk = strip_md_inline(blk_no_comments)
        if not clean_blk:
            continue
        if lead_chars is None:
            lead_chars = len(clean_blk)

        for m in re.finditer(r"\*\*([^*]+)\*\*", blk_no_comments):
            bold_chars += len(compact(strip_markup_noise(m.group(1))))

        for m in example_inline_re.finditer(blk_no_comments):
            example_count += 1
            example_chars += len(compact(strip_markup_noise(m.group(0))))

        is_list_only = all(list_line_re.match(l) for l in blk_lines)
        if not after_section_heading:
            opening_lead_texts.append(blk_no_comments)
        if not is_list_only:
            blk_len = len(clean_blk)
            # v2.4.6: exempt standalone math/LaTeX formulas from prose text-wall calculation
            if formula_block_re.search(blk_no_comments):
                formula_blocks_exempted += 1
                formula_chars_exempted += blk_len
                total_chars += blk_len
                if not after_section_heading:
                    pre_h1_chars += blk_len
                elif sec_idx == 1:
                    first_section_chars += blk_len
                continue
            total_prose += 1
            total_chars += blk_len
            prose_chars += blk_len
            if not after_section_heading:
                pre_h1_chars += blk_len
            elif sec_idx == 1:
                first_section_chars += blk_len
            if example_block_re.match(blk_lines[0]):
                example_count += 1
                example_chars += blk_len
            en_words = len(WORD.findall(re.sub(r"`[^`]*`", "", strip_markup_noise(blk_no_comments))))
            han_count = len(HAN.findall(clean_blk))
            is_wall = False
            if han_count > 0:
                # In single-newline PDF plain text, narrow column wrapping breaks mid-sentence;
                # judge wall by actual character count (> max_zh) rather than artificial PDF line count.
                if single_newline_plain:
                    is_wall = blk_len > max_zh
                else:
                    is_wall = blk_len > max_zh or len(blk_lines) > max_lines
            elif en_words > 0:
                en_limit = max(max_en, 110) if (eff_units <= 350.0 and len(blocks) == 1) else max_en
                if _is_hard_wrapped_en_prose(blk_lines):
                    is_wall = en_words > en_limit
                else:
                    is_wall = en_words > en_limit or len(blk_lines) > max_lines
            plain_structural_blocks += 1
            if (not is_wall) and (heading_preceded or _is_plain_colon_anchor(blk_lines[0].strip())):
                plain_anchored_blocks += 1
            if is_wall:
                wall_chars += blk_len
                wall_blocks.append({
                    "kind": "prose",
                    "chars": blk_len,
                    "lines": len(blk_lines),
                    "preview": readable_preview(blk_no_comments),
                })
        else:
            plain_structural_blocks += len(blk_lines)
            plain_anchored_blocks += len(blk_lines)
            group_labels = []
            for l in blk_lines:
                item_body = list_line_re.sub("", l)
                item_clean = strip_md_inline(item_body)
                item_len = len(item_clean)
                total_chars += item_len
                if not after_section_heading:
                    pre_h1_chars += item_len
                elif sec_idx == 1:
                    first_section_chars += item_len
                if example_block_re.match(l):
                    example_count += 1
                    example_chars += item_len
                b_spans = re.findall(r"\*\*([^*]+)\*\*", item_body)
                if len(b_spans) > 2:
                    bullets_over_bold.append({
                        "bold_spans": len(b_spans),
                        "preview": readable_preview(item_body),
                    })
                lm = sublabel_re.match(l)
                if lm:
                    group_labels.append(lm.group(1).strip())
                if item_len > max_list_chars:
                    wall_chars += item_len
                    wall_blocks.append({
                        "kind": "list_item",
                        "chars": item_len,
                        "lines": 1,
                        "preview": readable_preview(item_body),
                    })
            if group_labels:
                parallel_groups.append(group_labels)

    r_wall = 0.0 if total_chars == 0 else min(1.0, wall_chars / total_chars)
    rho_bold = (bold_chars / total_chars) if total_chars > 0 else 0.0
    anchored_ratio = (plain_anchored_blocks / plain_structural_blocks) if plain_structural_blocks > 0 else 0.0
    s_anchor_struct = min(1.0, anchored_ratio / 0.45) if anchored_ratio > 0.0 else 0.0
    if total_chars == 0:
        s_anchor = 1.0
    elif format_mode == "markdown":
        if bold_min <= rho_bold <= bold_max:
            s_anchor_md = 1.0
        elif rho_bold < bold_min:
            s_anchor_bold = max(0.0, rho_bold / bold_min) if bold_min > 0 else 1.0
            # Allow clean bold-free Markdown (e.g., engineering blogs / RFCs with H2+, lists, tables)
            # to earn structural-anchor credit up to 0.85 without penalizing missing **bold**.
            s_anchor_md = max(s_anchor_bold, 0.85 * s_anchor_struct)
        else:
            s_anchor_md = max(0.0, 1.0 - (rho_bold - bold_max) / (1.0 - bold_max)) if bold_max < 1.0 else 0.0
        if rho_bold <= bold_max and eff_units < 700.0:
            w_short = 1.0 if eff_units <= 350.0 else (700.0 - eff_units) / 350.0
            s_anchor = w_short * 1.0 + (1.0 - w_short) * s_anchor_md
        else:
            s_anchor = s_anchor_md
    else:
        # Format-agnostic plain-text anchor coverage: non-wall H2+ blocks, bullets, tables, and left-edge colon labels.
        # Short docs (<=350 equiv. units) exempt -> 1.0; 350..700 linear blend; >=700 flat wall -> 0.0.
        if eff_units <= 350.0:
            s_anchor = 1.0
        elif eff_units < 700.0:
            w_short = (700.0 - eff_units) / 350.0
            s_anchor = w_short * 1.0 + (1.0 - w_short) * s_anchor_struct
        else:
            s_anchor = s_anchor_struct

    lead_chars = lead_chars or 0
    avg_prose_chars = round(prose_chars / total_prose, 1) if total_prose > 0 else 0.0
    table_char_ratio = round(table_chars / total_chars, 4) if total_chars > 0 else 0.0
    table_cell_avg = round(sum(table_cell_lengths) / len(table_cell_lengths), 1) if table_cell_lengths else 0.0
    table_cell_max = max(table_cell_lengths) if table_cell_lengths else 0
    h2_avg_spacing = round(total_chars / h2_count, 1) if h2_count > 0 else None
    h2_fragmented = bool(h2_count >= 4 and h2_avg_spacing is not None and h2_avg_spacing < min_h2_spacing)
    pre_h1_over_limit = pre_h1_chars > max_pre_h1
    # Two-tier visual pacing / continuous plain-text fatigue calculation
    pacing_xml = None
    if isinstance(import_meta, dict):
        vf = import_meta.get("visual_fingerprint") if "visual_fingerprint" in import_meta else import_meta
        if isinstance(vf, dict) and isinstance(vf.get("pacing"), dict):
            pacing_xml = vf["pacing"]

    if pacing_xml is not None:
        max_unbroken_c = int(pacing_xml.get("max_unbroken_text_chars", 0))
        max_unbroken_h = str(pacing_xml.get("max_unbroken_text_section", ""))
        max_vis_gap_c = int(pacing_xml.get("max_visual_gap_chars", 0))
        max_vis_gap_h = str(pacing_xml.get("max_visual_gap_section", ""))
    else:
        p_norm = []
        for pkind, psec, ppayload in pacing_events:
            if pkind == "code":
                p_norm.append(("code", psec, 0))
                continue
            raw_b = ppayload
            if ('<!-- resource' in raw_b and ('"type": "img"' in raw_b or '"type": "whiteboard"' in raw_b)) or _MD_IMG_RE.search(raw_b):
                p_norm.append(("visual", psec, 0))
                continue
            no_c = _MARKUP_COMMENT_RE.sub("", raw_b)
            b_lines = [l for l in no_c.splitlines() if l.strip()]
            if not b_lines:
                continue
            if all(l.lstrip().startswith(">") for l in b_lines):
                # P1-1 blind calibration (Arm 3A vs 3B) proved plain single-line blockquotes do NOT
                # relieve continuous plain-text fatigue; count them as prose text rather than visual breaks.
                clen_q = len(strip_md_inline(no_c))
                if len(b_lines) >= 2:
                    p_norm.append(("callout_multi", psec, clen_q))
                elif clen_q > 0:
                    p_norm.append(("text", psec, clen_q))
                continue
            if all(l.lstrip().startswith("|") for l in b_lines):
                t_cells = []
                data_rows = 0
                for r_i, r_ln in enumerate(b_lines):
                    if table_sep_re.fullmatch(r_ln.strip()):
                        continue
                    if r_i > 0:
                        data_rows += 1
                    for cell in r_ln.strip().strip("|").split("|"):
                        cl = len(strip_md_inline(cell))
                        if cl > 0:
                            t_cells.append(cl)
                avg_tc = (sum(t_cells) / len(t_cells)) if t_cells else 0.0
                if avg_tc <= max_cell_avg and data_rows <= 12:
                    p_norm.append(("compact_table", psec, 0))
                else:
                    p_norm.append(("dense_table", psec, sum(t_cells)))
                continue
            clen = len(strip_md_inline(no_c))
            if clen > 0:
                p_norm.append(("text", psec, clen))

        def _calc_span(relief_set):
            best_c, best_h = 0, ""
            cur_c, start_h = 0, ""
            for pk, ph, pc in p_norm:
                if pk in relief_set:
                    if cur_c > best_c:
                        best_c, best_h = cur_c, start_h
                    cur_c, start_h = 0, ""
                else:
                    if cur_c == 0:
                        start_h = ph
                    cur_c += pc
            if cur_c > best_c:
                best_c, best_h = cur_c, start_h
            return best_c, best_h

        # P1-1 calibrated visual relief set: real visuals, compact tables, and code blocks
        # (plain single-line blockquotes removed after Arm 3A/3B controlled blind test)
        max_unbroken_c, max_unbroken_h = _calc_span({"visual", "compact_table", "code"})
        max_vis_gap_c, max_vis_gap_h = _calc_span({"visual"})

    han_total = len(re.findall(r"[\u4e00-\u9fff]", text))
    en_word_total = len(re.findall(r"[A-Za-z]{2,}", text))
    is_en_doc = en_word_total > han_total
    fatigue_limit = max_unbroken_en if is_en_doc else max_unbroken_zh
    vis_gap_limit = max_vis_gap_en if is_en_doc else max_vis_gap_zh
    pacing_exempt = str(profile or "").strip().lower() in ("literary", "message")
    unit_lbl = "字符" if is_en_doc else "字"

    # Smart first-screen / opening-summary sizing:
    # 1) If untitled preamble precedes section 1 -> measure pre_h1_chars (<= 280)
    # 2) Else if section 1 is a TLDR / summary / conclusion / intro section -> measure section 1 (<= 650 zh / 1800 en)
    # 3) Else (jumps straight into body section) -> measure lead_chars (<= 180 zh / 450 en)
    opening_sec_re = re.compile(
        r"(?:tl\s*;?\s*dr|核心结论|结论|摘要|导读|导览|概览|背景|前言|引言|summary|overview|abstract|introduction|conclusion|key\s+takeaways)",
        re.I,
    )
    if pre_h1_chars > 0:
        first_screen_source = "pre_h1"
        first_screen_chars = pre_h1_chars
        first_screen_section = ""
        first_screen_limit = max_pre_h1
        first_screen_over_limit = pre_h1_over_limit
    elif first_section_title and opening_sec_re.search(first_section_title) and first_section_chars > 0:
        first_screen_source = "opening_section"
        first_screen_chars = first_section_chars
        first_screen_section = first_section_title[:20]
        first_screen_limit = config.get("max_opening_section_en", 1800) if is_en_doc else config.get("max_opening_section_zh", 650)
        first_screen_over_limit = first_section_chars > first_screen_limit
    else:
        first_screen_source = "lead"
        first_screen_chars = lead_chars
        first_screen_section = ""
        first_screen_limit = config.get("max_lead_en", 450) if is_en_doc else max_lead
        first_screen_over_limit = lead_chars > first_screen_limit

    text_fatigue_alert = bool(
        not pacing_exempt and total_chars >= fatigue_limit and max_unbroken_c > fatigue_limit
    )
    visual_gap_advisory = bool(
        not pacing_exempt and total_chars >= vis_gap_limit and max_vis_gap_c > vis_gap_limit
    )

    density_alerts = []
    density_advisories = []
    if pre_h1_over_limit:
        density_alerts.append(f"首屏太满：进入首个正文章节前已有 {pre_h1_chars} 字（建议 ≤{max_pre_h1} 字）")
    elif first_screen_source == "opening_section" and first_screen_over_limit:
        density_alerts.append(
            f"首屏太满：开篇摘要节「{first_screen_section}」已有 {first_screen_chars:,} {unit_lbl}（建议 ≤{first_screen_limit:,} {unit_lbl}）"
        )
    if table_cell_lengths and (table_cell_avg > max_cell_avg or len(dense_table_cells) >= 3):
        density_alerts.append(
            f"表格文字墙：均格 {table_cell_avg} 字、最长 {table_cell_max} 字，{len(dense_table_cells)} 格超过 {max_cell} 字（建议改为短语要点）"
        )
    if h2_fragmented:
        density_alerts.append(f"呼吸感偏碎：{h2_count} 个二级标题平均每 {h2_avg_spacing} 字即切一节（建议 ≥{min_h2_spacing} 字/节）")
    if text_fatigue_alert:
        sec_hint = f"「{max_unbroken_h}」" if max_unbroken_h else "正文区间"
        density_alerts.append(
            f"连续文字疲劳：{sec_hint}连续 {max_unbroken_c:,} {unit_lbl}纯文本/密集表无图表、紧凑表或代码块换气（建议 ≤{fatigue_limit:,} {unit_lbl}）"
        )
    if visual_gap_advisory:
        vsec_hint = f"「{max_vis_gap_h}」" if max_vis_gap_h else "长文区间"
        density_advisories.append(
            f"长文视觉换气建议：{vsec_hint}连续 {max_vis_gap_c:,} {unit_lbl}未出现图表或画板，可考虑用 1 张信息图/架构图做视觉降维（非强制）"
        )

    # Heading scannability check (v2.4.5): short landmark headings (4-12 chars) scan far better than 20+ char sentences
    sec_headings = heading_items[1:] if len(heading_items) > 1 else list(heading_items)
    heading_limit = 65 if is_en_doc else 18
    stripped_lens = []
    overlong_headings = []
    for ht in sec_headings:
        clean_h = re.sub(r"^(?:\d+(?:\.\d+)*|[A-Za-z]\.\d+|第[一二三四五六七八九十百\d]+[章节部分])[\s\.、:：\-]+", "", ht).strip()
        hlen = len(clean_h)
        stripped_lens.append(hlen)
        if hlen > heading_limit:
            overlong_headings.append({"title": ht, "chars": hlen})
    heading_avg_chars = round(sum(stripped_lens) / len(stripped_lens), 1) if stripped_lens else 0.0
    heading_max_chars = max(stripped_lens) if stripped_lens else 0
    heading_bloat_alert = bool(
        len(sec_headings) >= 4
        and (len(overlong_headings) >= 3 or (not is_en_doc and heading_avg_chars > 16.0))
    )
    if heading_bloat_alert:
        density_alerts.append(
            f"小标题过长：小节标题均长 {heading_avg_chars} 字，{len(overlong_headings)} 个超过 {heading_limit} 字（目录易截断；建议用 4–12 字短路标 + 下方首句加粗结论）"
        )

    # v2.4.6: detect defensive audit/disclaimer clutter polluting executive opening
    opening_blob = "\n".join(opening_lead_texts)
    opening_disclaimer_hits = list(dict.fromkeys(m.group(0).strip() for m in opening_disclaimer_re.finditer(opening_blob)))
    opening_disclaimer_alert = bool(opening_disclaimer_hits)
    if opening_disclaimer_alert:
        sample_hits = "、".join(opening_disclaimer_hits[:4])
        density_alerts.append(
            f"首屏防御性免责告警：开头结论区出现审计/口径免责（{sample_hits}）；除非颠覆方向判断，否则请下沉至对应图表旁或注脚，保持首屏纯净"
        )

    # v2.6.1: detect undefined forward-referenced codes/acronyms in opening summary (prevents jargon-soup summaries gaming E1)
    common_acronyms = {
        "HTML", "JSON", "HTTP", "HTTPS", "ROAS", "ARPU", "GAAP", "EBITDA", "TLDR", "YAML",
        "GRPO", "RLHF", "AIGC", "SAAS", "TT4B", "MMLU", "UUID", "UTF8", "SHAP", "ANOVA",
        "OPEN", "OPENAI", "CLAUDE", "GEMINI", "META", "GOOGLE", "APPLE", "TIKTOK", "ADJUST",
        "APPSFLYER", "PYTHON", "SKILL", "WORDTAX", "MONOPOLY",
    }
    opening_jargon_hits = []
    if opening_blob.strip():
        # 1) Unexplained internal class transitions / shorthand letters (e.g. A→D, C/D, B 类 when not defined inline)
        for m in re.finditer(r"(?<![A-Za-z0-9])([A-D]\s*[→\-–>/]+\s*[A-D]|[A-D]\s*类)", opening_blob):
            tok = re.sub(r"\s+", "", m.group(1))
            if tok not in opening_jargon_hits:
                opening_jargon_hits.append(tok)
        # 2) Uncommon all-caps 4+ letter internal acronyms without immediate parenthetical gloss (e.g. CNOB)
        for m in re.finditer(r"(?<![A-Za-z0-9])([A-Z]{4,8})(?![A-Za-z0-9])", opening_blob):
            acr = m.group(1)
            if acr in common_acronyms:
                continue
            after_ctx = opening_blob[m.end():m.end() + 18]
            if re.match(r"\s*[（(][^）)]{3,}[）)]|\s*(?:即|指|=|＝)", after_ctx):
                continue
            if acr not in opening_jargon_hits:
                opening_jargon_hits.append(acr)
    opening_undefined_jargon_alert = len(opening_jargon_hits) >= 2
    if opening_undefined_jargon_alert:
        sample_jg = "、".join(opening_jargon_hits[:5])
        density_alerts.append(
            f"首屏未定义代号告警：开篇摘要直接抛出了后文才定义的内部代号或缩写（{sample_jg}）；首屏必须自包含、先用白话讲清全文主线与分类含义，否则入口结论自动封顶 ≤ 0.50"
        )

    # v2.6.1: detect first-screen whiteboard/diagram overload (giant whiteboard inside opening preamble or stacked across first two blocks)
    first_screen_visual_overload = bool(pre_h1_whiteboards >= 1 or opening_whiteboards >= 2)
    if first_screen_visual_overload:
        density_alerts.append(
            f"首屏视觉过载告警：开篇摘要区直接嵌入 {pre_h1_whiteboards} 张画板（开篇前两节共堆叠 {opening_whiteboards} 张画板），极易堵死首屏阅读；请把复杂架构/流程画板放回正文章节（数据洞察类可改用 1 张低门槛「一图定调」总览图紧跟首屏结论，且不与正文重复贴图）"
        )

    visible_text = strip_markup_noise("".join(visible_mask(text)))
    phrases = sorted(config.get("defensive_phrases", []), key=len, reverse=True)
    raw_matches = []
    for p in phrases:
        if not p:
            continue
        start = 0
        while True:
            idx = visible_text.find(p, start)
            if idx < 0:
                break
            raw_matches.append((idx, idx + len(p), p))
            start = idx + 1
    for m in re.finditer(r"不是[^。！？\n]{1,30}?而是", visible_text):
        raw_matches.append((m.start(), m.end(), m.group(0)))
    raw_matches.sort(key=lambda item: (-(item[1] - item[0]), item[0]))
    accepted = []
    for a, b, phrase in raw_matches:
        if not any(overlaps((a, b), (x, y)) for x, y, _ in accepted):
            accepted.append((a, b, phrase))
    accepted.sort(key=lambda item: item[0])
    defensive_occurrences = [{"phrase": p, "start": a, "end": b} for a, b, p in accepted]
    defensive_hits = list(dict.fromkeys(p for _, _, p in accepted))
    defensive_chars = sum(len(compact(p)) for _, _, p in accepted)
    defensive_char_ratio = (defensive_chars / total_chars) if total_chars > 0 else 0.0

    # Parallel sublabel uniformity hint across sibling list groups
    uniform_groups = 0
    if len(parallel_groups) >= 2:
        canonical = tuple(parallel_groups[0])
        uniform_groups = sum(1 for g in parallel_groups if tuple(g) == canonical)
        uniform_ratio = uniform_groups / len(parallel_groups)
    elif len(parallel_groups) == 1:
        uniform_ratio = 1.0
    else:
        uniform_ratio = None

    fpattern = compute_fpattern_metrics(text, profile=profile)
    return {
        "format_mode": format_mode,
        "effective_units": eff_units,
        "short_doc_exempt": bool(eff_units <= 350.0),
        "total_chars": total_chars,
        "wall_chars": wall_chars,
        "total_prose_blocks": total_prose,
        "wall_blocks": wall_blocks,
        "formula_blocks_exempted": formula_blocks_exempted,
        "formula_chars_exempted": formula_chars_exempted,
        "r_wall": round(r_wall, 4),
        "rho_bold": round(rho_bold, 4),
        "s_anchor": round(s_anchor, 4),
        "f_left_edge": fpattern["f_left_edge_score"],
        "fpattern": fpattern,
        "bullets_over_bold": bullets_over_bold,
        "lead_chars": lead_chars,
        "lead_over_limit": lead_chars > max_lead,
        "density": {
            "pre_h1_chars": pre_h1_chars,
            "pre_h1_over_limit": pre_h1_over_limit,
            "first_screen_chars": first_screen_chars,
            "first_screen_source": first_screen_source,
            "first_screen_section": first_screen_section,
            "first_screen_limit": first_screen_limit,
            "first_screen_over_limit": first_screen_over_limit,
            "avg_prose_chars": avg_prose_chars,
            "table_count": table_count,
            "table_chars": table_chars,
            "table_char_ratio": table_char_ratio,
            "table_cell_count": len(table_cell_lengths),
            "table_cell_avg_chars": table_cell_avg,
            "table_cell_max_chars": table_cell_max,
            "dense_table_cells": dense_table_cells,
            "h2_avg_spacing_chars": h2_avg_spacing,
            "h2_fragmented": h2_fragmented,
            "max_unbroken_text_chars": max_unbroken_c,
            "max_unbroken_text_section": max_unbroken_h,
            "text_fatigue_limit": fatigue_limit,
            "text_fatigue_alert": text_fatigue_alert,
            "max_visual_gap_chars": max_vis_gap_c,
            "max_visual_gap_section": max_vis_gap_h,
            "visual_gap_limit": vis_gap_limit,
            "visual_gap_advisory": visual_gap_advisory,
            "pacing_exempt": pacing_exempt,
            "opening_disclaimer_hits": opening_disclaimer_hits,
            "opening_disclaimer_alert": opening_disclaimer_alert,
            "opening_undefined_jargon_hits": opening_jargon_hits,
            "opening_undefined_jargon_alert": opening_undefined_jargon_alert,
            "pre_h1_whiteboards": pre_h1_whiteboards,
            "opening_whiteboards": opening_whiteboards,
            "first_screen_visual_overload": first_screen_visual_overload,
            "alerts": density_alerts,
            "advisories": density_advisories,
        },
        "defensive_hit_count": len(defensive_occurrences),
        "defensive_hits": defensive_hits,
        "defensive_occurrences": defensive_occurrences,
        "defensive_char_ratio": round(defensive_char_ratio, 4),
        "headings": {
            "count": len(heading_items),
            "h1_count": h1_count,
            "h2_count": h2_count,
            "titles": heading_items,
            "hr_separators": hr_count,
            "avg_chars": heading_avg_chars,
            "max_chars": heading_max_chars,
            "overlong_count": len(overlong_headings),
            "overlong_headings": overlong_headings[:10],
            "heading_bloat_alert": heading_bloat_alert,
        },
        "parallel_sublabels": {
            "groups_detected": len(parallel_groups),
            "groups": parallel_groups,
            "uniformity_hint": round(uniform_ratio, 4) if uniform_ratio is not None else None,
        },
        "example_signals": {
            "count": example_count,
            "chars": example_chars,
            "char_ratio": round(example_chars / total_chars, 4) if total_chars > 0 else 0.0,
        },
    }
