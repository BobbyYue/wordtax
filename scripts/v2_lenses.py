"""Audience x Scenario dynamic lens routing and localized linguistic diagnostics (v2.1)."""
import gzip
import html as html_lib
import json
from pathlib import Path
import re

_CACHE = {}

ZH_PASSIVE_PATTERNS = [
    (re.compile(r"(?:被|已被|将被|会被)(?:决定|搁置|推迟|延期|取消|否决|调整|修改|处理|解决|确认|推进)"), "被动动作缺少明确责任人"),
    (re.compile(r"(?:已决定|经研究决定|将进行|将开展|将推进|预计将|需要进一步|有待进一步|有待确认|暂未明确)"), "无主行动/决策表述（未指明谁负责）"),
    (re.compile(r"(?:出现了|发生了)(?:[^，。！？\n]{0,12})(?:错误|故障|偏差|延迟|问题|失误)"), "事件化表述可能弱化原因与责任主体"),
]

EN_PASSIVE_PATTERNS = [
    (re.compile(r"\b(?:was|were|has been|have been|will be|is expected to be)\s+(?:decided|delayed|postponed|handled|resolved|addressed|made|reviewed)\b", re.I),
     "Unattributed passive action/decision"),
]

ZH_WRAPPER_RE = re.compile(r"(?:关于|对于|针对|围绕|基于|通过|在[^，。！？\n]{1,12}方面|所进行的|所采取的)")
ZH_DE_CHAIN_RE = re.compile(r"的[^，。！？；\n]{1,14}的[^，。！？；\n]{1,14}的")
EN_PREP_RE = re.compile(r"\b(?:of|in|for|with|by|from|regarding|concerning|through|within)\b", re.I)


def load_config(root):
    return json.loads((Path(root) / "config/lenses.json").read_text("utf-8"))


def resolve_context(profile, audience, scenario, cfg, sub_scenario=None):
    defaults = cfg["defaults_by_profile"].get(profile, {"audience": "peer", "scenario": "decision"})
    sub_map = cfg.get("sub_scenarios") or {}
    sub_spec = None
    if sub_scenario:
        if sub_scenario not in sub_map:
            raise ValueError("Unsupported sub_scenario: " + str(sub_scenario))
        sub_spec = sub_map[sub_scenario]
        expected_scen = sub_spec["scenario"]
        if scenario and scenario != expected_scen:
            raise ValueError(
                f"Sub-scenario '{sub_scenario}' belongs to scenario '{expected_scen}', not '{scenario}'"
            )
        scen = expected_scen
        aud = audience or sub_spec.get("default_audience") or defaults["audience"]
    else:
        aud = audience or defaults["audience"]
        scen = scenario or defaults["scenario"]
    if aud not in cfg["audiences"]:
        raise ValueError("Unsupported audience: " + str(aud))
    if scen not in cfg["scenarios"]:
        raise ValueError("Unsupported scenario: " + str(scen))
    return aud, scen, sub_scenario if sub_spec else None


EN_AUDIENCE_LABELS = {
    "general": "General / Cross-background Readers",
    "peer": "Industry Peers / Cross-team Colleagues",
    "expert": "Domain Experts",
    "esl_or_youth": "ESL / Graded Readers",
}

EN_SCENARIO_LABELS = {
    "decision": "Decision & Review",
    "execution": "Execution & Specification",
    "comprehension": "Deep Dive & Comprehension",
    "persuasion": "Persuasion & Proposal",
    "aesthetic": "Literary & Creative",
}

EN_LENS_META = {
    "lexical_accessibility": {
        "label": "Rare Word & Term Check (TGH-3500 / NGSL / FRE)",
        "feeds_into": "Wording · Term Clarity",
        "suppress_reason": "Suppressed for expert or literary readers to protect domain terminology and stylistic vocabulary.",
    },
    "responsibility_voice": {
        "label": "Unattributed Passive Voice Check",
        "feeds_into": "Usefulness · Actionability",
        "suppress_reason": "Suppressed in literary/aesthetic contexts where implicit subjects are stylistically valid.",
        "expert_note": "System-state passives (e.g., 'cache is evicted automatically') are protected; only flag missing human owners.",
    },
    "modifier_chain_hotspots": {
        "label": "Sentence Decoding Trap Check (Syntax Traps)",
        "feeds_into": "Wording · Sentence Clarity",
        "suppress_reason": "Suppressed in literary/aesthetic contexts to allow stylistic cadence and longer modifiers.",
    },
}


def route(profile, audience, scenario, cfg, lang="zh", sub_scenario=None, scoring_cfg=None):
    """Deterministically decide scenario, sub-scenario, content weights, and active vs suppressed lenses."""
    aud, scen, sub_id = resolve_context(profile, audience, scenario, cfg, sub_scenario=sub_scenario)
    is_en = (lang == "en")
    active, suppressed = [], []
    for lens_id, spec in cfg["lenses"].items():
        sup = spec.get("suppress_when", {})
        act = spec.get("activate_when", {})
        en_meta = EN_LENS_META.get(lens_id, {})
        lbl = en_meta.get("label", spec["label"]) if is_en else spec["label"]
        feeds = en_meta.get("feeds_into", spec["feeds_into"]) if is_en else spec["feeds_into"]
        is_suppressed = (
            aud in sup.get("audiences", [])
            or scen in sup.get("scenarios", [])
            or profile in sup.get("profiles", [])
        )
        is_activated = (
            aud in act.get("audiences", [])
            or scen in act.get("scenarios", [])
            or profile in act.get("profiles", [])
        )
        if is_suppressed:
            suppressed.append({
                "id": lens_id,
                "label": lbl,
                "feeds_into": feeds,
                "reason": en_meta.get("suppress_reason", spec["suppress_reason"]) if is_en else spec["suppress_reason"],
            })
        elif is_activated:
            entry = {
                "id": lens_id,
                "label": lbl,
                "feeds_into": feeds,
                "legacy_ids": spec.get("legacy_ids", []),
            }
            if aud == "expert" and "expert_note" in spec:
                entry["note"] = en_meta.get("expert_note", spec["expert_note"]) if is_en else spec["expert_note"]
            active.append(entry)
        else:
            suppressed.append({
                "id": lens_id,
                "label": lbl,
                "feeds_into": feeds,
                "reason": (
                    f"Not required for this context (audience={EN_AUDIENCE_LABELS.get(aud, aud)} x scenario={EN_SCENARIO_LABELS.get(scen, scen)})."
                    if is_en else
                    f"当前组合（读者={cfg['audiences'][aud]['label']} × 场景={cfg['scenarios'][scen]['label']}）无需启用该细项检查。"
                ),
            })
    sub_spec = (cfg.get("sub_scenarios") or {}).get(sub_id) if sub_id else None
    sub_label = (sub_spec.get("label_en") if is_en else sub_spec.get("label")) if sub_spec else None
    sub_cue = sub_spec.get("routing_cue") if sub_spec else None
    scen_spec = cfg["scenarios"][scen]
    target_rung = (
        (sub_spec.get("target_rung") if sub_spec else None)
        or scen_spec.get("target_rung")
        or ("N/A" if scen in ("execution", "aesthetic") else "R" if scen == "comprehension" else "D")
    )
    bl_key = "default_baseline_en" if is_en else "default_baseline_zh"
    default_baseline = (
        (sub_spec.get(bl_key) if sub_spec else None)
        or scen_spec.get(bl_key)
        or ""
    )
    scen_weights = None
    if isinstance(scoring_cfg, dict):
        scen_weights = ((scoring_cfg.get("C_content") or {}).get("scenario_weights") or {}).get(scen)
    return {
        "profile": profile,
        "audience": aud,
        "audience_label": EN_AUDIENCE_LABELS.get(aud, aud) if is_en else cfg["audiences"][aud]["label"],
        "scenario": scen,
        "scenario_label": EN_SCENARIO_LABELS.get(scen, scen) if is_en else cfg["scenarios"][scen]["label"],
        "sub_scenario": sub_id,
        "sub_scenario_label": sub_label,
        "sub_scenario_cue": sub_cue,
        "cognitive_target": {
            "target_rung": target_rung,
            "default_baseline": default_baseline,
        },
        "content_weights": scen_weights,
        "active": active,
        "suppressed": suppressed,
    }


def _strip_frontmatter_and_fences(text):
    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                lines = lines[idx + 1:]
                break
    out, in_fence = [], False
    for line in lines:
        s = line.strip()
        if s.startswith("```") or s.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence or re.match(r"^#{1,6}\s+", s) or re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", s):
            continue
        out.append(line)
    return "\n".join(out)


def _split_sentences(clean_text):
    text = re.sub(r"`[^`]*`", "", clean_text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_>#]", "", text)
    raw = re.split(r"(?<=[。！？!?；;\n])|(?<=\.)\s+", text)
    return [s.strip() for s in raw if s and len(s.strip()) >= 4]


def _load_tgh_level1(root, ref_sources_mod):
    key = ("tgh1", str(root))
    if key not in _CACHE:
        res, _ = ref_sources_mod.hanzi(
            {"builtin": "tgh-2013-level1", "audience": "通用大众", "permission_basis": "bundled TGH 2013"},
            root=Path(root),
        )
        _CACHE[key] = set(res["entries"])
    return _CACHE[key]


def _load_ngsl(root):
    key = ("ngsl", str(root))
    if key not in _CACHE:
        path = Path(root) / "assets/language/ngsl-1.2-research-and-supplement.txt"
        if path.is_file():
            words = {line.strip().casefold() for line in path.read_text("utf-8").splitlines()
                     if line.strip() and not line.startswith("#")}
            _CACHE[key] = words
        else:
            _CACHE[key] = None
    return _CACHE[key]


def _load_cmudict(root):
    key = ("cmudict", str(root))
    if key not in _CACHE:
        path = Path(root) / "assets/language/cmudict-1.1.3.dict.gz"
        if path.is_file():
            syllables = {}
            with gzip.open(path, "rt", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if not line or line.startswith(";;;"):
                        continue
                    parts = line.strip().split()
                    if len(parts) < 2:
                        continue
                    word = re.sub(r"\(\d+\)$", "", parts[0]).casefold()
                    if word not in syllables:
                        syllables[word] = sum(1 for ph in parts[1:] if any(ch.isdigit() for ch in ph))
            _CACHE[key] = syllables
        else:
            _CACHE[key] = None
    return _CACHE[key]


def _run_lexical_accessibility(clean_text, sentences, root, metrics_mod, ref_sources_mod):
    han_chars = metrics_mod.HAN.findall(clean_text)
    en_words = metrics_mod.WORD.findall(clean_text)
    result = {"feeds_into": "E4.r_term", "zh": None, "en": None, "fre": None}

    if han_chars:
        tgh1 = _load_tgh_level1(root, ref_sources_mod)
        outside = [ch for ch in han_chars if ch not in tgh1]
        uniq = list(dict.fromkeys(outside))
        result["zh"] = {
            "reference": "TGH-2013 一级常用字（3500字）",
            "total_han": len(han_chars),
            "outside_count": len(outside),
            "outside_ratio": round(len(outside) / len(han_chars), 4),
            "outside_unique": uniq[:30],
        }

    if en_words:
        ngsl = _load_ngsl(root)
        if ngsl is not None:
            outside_en = [w for w in en_words if w.casefold() not in ngsl]
            uniq_en = list(dict.fromkeys(outside_en))
            result["en"] = {
                "reference": "NGSL 1.2 通用基础词表",
                "total_words": len(en_words),
                "outside_count": len(outside_en),
                "outside_ratio": round(len(outside_en) / len(en_words), 4),
                "outside_unique": uniq_en[:30],
            }
        # Compute FRE only for English-dominant text (no Han chars)
        if not han_chars:
            cmu = _load_cmudict(root)
            en_sents = [s for s in sentences if metrics_mod.WORD.search(s)]
            if cmu and en_sents:
                matched_words = [w.casefold() for w in en_words if w.casefold() in cmu]
                if matched_words:
                    total_syl = sum(cmu[w] for w in matched_words)
                    avg_w_per_s = len(en_words) / len(en_sents)
                    avg_syl_per_w = total_syl / len(matched_words)
                    fre = 206.835 - 1.015 * avg_w_per_s - 84.6 * avg_syl_per_w
                    complex_words = list(dict.fromkeys(w for w in en_words if cmu.get(w.casefold(), 0) >= 3))
                    result["fre"] = {
                        "score": round(fre, 2),
                        "coverage": round(len(matched_words) / len(en_words), 4),
                        "avg_words_per_sentence": round(avg_w_per_s, 2),
                        "avg_syllables_per_word": round(avg_syl_per_w, 2),
                        "polysyllabic_candidates": complex_words[:20],
                    }
    return result


def _run_responsibility_voice(sentences):
    hits = []
    for sent in sentences:
        for pattern, reason in ZH_PASSIVE_PATTERNS + EN_PASSIVE_PATTERNS:
            m = pattern.search(sent)
            if m:
                hits.append({
                    "trigger": m.group(0),
                    "reason": reason,
                    "sentence": sent[:90] + ("…" if len(sent) > 90 else ""),
                })
                break
    return {
        "feeds_into": "C_decision.s_action",
        "candidate_count": len(hits),
        "candidates": hits[:15],
        "note": "仅定位疑似缺失责任主体/行动主体的句子；客观系统状态被动可合理保留。",
    }


ZH_DOUBLE_NEG_RE = re.compile(r"(并非不能不|并非不|不是不|不得不|未必不|并非没有|难以避免不|不无可能)")
ZH_SPELLED_NUM_RE = re.compile(
    r"(?:百分之[零一二三四五六七八九十百千万点]{2,}|[一二三四五六七八九十百千万亿点]{3,}(?:万元|亿元|美元|毫秒|秒|分钟|小时|百分点|分片|倍))"
)
EN_DOUBLE_NEG_RE = re.compile(
    r"\b(?:not\s+un[a-z]{3,}|cannot\s+avoid\s+\w+ing|not\s+without|hardly\s+un[a-z]{3,}|never\s+fail\s+to\s+not)\b",
    re.I,
)


def _run_modifier_chain_hotspots(sentences, metrics_mod):
    """v3.4.0 Clause-granularity syntax decoding trap detector (decoupled from E3.r_wall & C.r_dry).
    Evaluates breath-clauses (split on commas/semicolons/colons/periods) so comma-separated ore walls
    are NOT double-penalized, while catching:
      1. Stacked modifier chains / overlong breath-clauses (>32 ZH tokens or >22 EN words without break)
      2. Double / triple negatives ('并非不能不', '难以避免不', 'not uncommon')
      3. Spelled-out decision numerals ('百分之八十七', '一千一百八十万元')
      4. Heavy preposition / bureaucratic wrapper nesting
    """
    hotspots = []
    trap_clauses = 0
    for sent in sentences:
        han_total = len(metrics_mod.HAN.findall(sent))
        reasons = []
        clauses = [c.strip() for c in re.split(r"[。！？!?；;，,：:\n]+", sent) if len(c.strip()) >= 5]
        if not clauses:
            continue
        if han_total >= 10:
            max_clause_u = 0
            max_clause_de = 0
            for cl in clauses:
                u = len(metrics_mod.HAN.findall(cl)) + len(re.findall(r"[A-Za-z0-9]+", cl))
                max_clause_u = max(max_clause_u, u)
                max_clause_de = max(max_clause_de, cl.count("的"))
            dnegs = ZH_DOUBLE_NEG_RE.findall(sent)
            spnums = ZH_SPELLED_NUM_RE.findall(sent)
            wrappers = ZH_WRAPPER_RE.findall(sent)
            if max_clause_u > 32:
                reasons.append(f"单呼吸子句过长（{max_clause_u} 字无断句）")
            if max_clause_de >= 3 or ZH_DE_CHAIN_RE.search(sent):
                reasons.append(f"单子句含 {max_clause_de} 个“的”字修饰链")
            if len(wrappers) >= 2:
                reasons.append(f"嵌套 {len(wrappers)} 处介词/公文套壳（{'/'.join(wrappers[:3])}）")
            if dnegs:
                reasons.append(f"含多重否定绕弯（{'/'.join(dict.fromkeys(dnegs))}）")
            if spnums:
                reasons.append(f"决策数字写成汉字长串（{'/'.join(list(dict.fromkeys(spnums))[:2])}）")
        else:
            words = metrics_mod.WORD.findall(sent)
            if words:
                max_cl_w = max((len(metrics_mod.WORD.findall(cl)) for cl in clauses), default=0)
                preps = EN_PREP_RE.findall(sent)
                dnegs_en = EN_DOUBLE_NEG_RE.findall(sent)
                if max_cl_w > 22:
                    reasons.append(f"Long unpunctuated clause ({max_cl_w} words without break)")
                if len(preps) >= 4 and len(preps) / max(1, len(words)) >= 0.22:
                    reasons.append(f"High preposition stacking ({len(preps)} prepositions in {len(words)} words)")
                if dnegs_en:
                    reasons.append(f"Double-negative phrasing ({'/'.join(dict.fromkeys(dnegs_en))})")
        if reasons:
            trap_clauses += 1
            hotspots.append({
                "reasons": reasons,
                "sentence": sent[:100] + ("…" if len(sent) > 100 else ""),
            })
    suggested_cap = round(max(0.15, 1.0 - 0.20 * min(5, trap_clauses)), 2)
    return {
        "feeds_into": "E4.s_syntax",
        "hotspot_count": len(hotspots),
        "suggested_syntax_traps": trap_clauses,
        "suggested_s_syntax_cap": suggested_cap,
        "hotspots": hotspots[:15],
        "note": "仅按呼吸子句标出句级解码卡点（超长修饰链/多重否定/汉字长数字），整段废话注水归口内容纯度，一逗到底归口文字墙率。",
    }


QUANT_SIGNAL_RE = re.compile(
    r"(?:\d+(?:\.\d+)?\s*%|[$¥€]\s*\d+(?:\.\d+)?[KMBkmb]?|\b\d+(?:\.\d+)?\s*(?:ms|QPS|TPS|GB|MB|KB|TB|pp|bps)\b|\d+(?:\.\d+)?\s*(?:万|亿|倍|百分点|元|美元|美金|人次|秒|分钟|小时|天))"
)

PROMPT_QUANT_INTENT_RE = re.compile(
    r"(?:ROI|ROAS|ARPU|GMV|LTV|CAC|DAU|MAU|QPS|TPS|P99|KPI|EBITDA|GAAP|预算|营收|收入|毛利|利润|成本|转化率|留存|增长率|增速|涨跌幅|同比|环比|占比|实验数据|A/B|对照实验|财报|财务|报价|价格|测算|算账|统计|数据对比|指标表现|%|\$|¥|€|\b(?:budget|revenue|profit|cost|margin|roi|conversion|retention|metrics?|quantitative|statistics|calculate|calculation|pricing|financial|benchmark|experiment|ab\s+test|q[1-4])\b)",
    re.I,
)

QUALITATIVE_DECISION_SUBS = {
    "qualitative_decision", "concept_design", "creative_plan", "policy_qualitative",
}


def detect_conditional_items(clean_text, scenario, sub_scenario=None, verifiers_report=None, lang="zh", prompt=None):
    """Objectively gate conditional scorecard items from document + prompt signals so reviewers cannot fake N/A."""
    is_en = (lang == "en")
    out = {}
    checks = verifiers_report or {}
    arithmetic = checks.get("arithmetic_closure") or checks.get("arithmetic") or {}
    arith_checks = int(arithmetic.get("checked_count") or 0)
    quant_hits = len(QUANT_SIGNAL_RE.findall(clean_text or ""))

    if scenario in ("execution", "comprehension"):
        num_on = (arith_checks >= 1) or (quant_hits >= 3)
        out["r_numeric"] = {
            "active": num_on,
            "reason": (
                f"Active: detected {arith_checks} arithmetic check(s) and {quant_hits} quantitative metric signal(s)."
                if (num_on and is_en) else
                f"N/A: document contains no formulas or quantitative metrics ({quant_hits} weak hit(s)); weight auto-redistributed."
                if (not num_on and is_en) else
                f"已激活：脚本检出 {arith_checks} 处算式与 {quant_hits} 处定量指标，强制核验数字闭合。"
                if num_on else
                f"不适用：正文无定量指标或算术口径（仅 {quant_hits} 处零星数字），该项关闭并将权重按比例归并至其余适用项。"
            ),
        }
    elif scenario in ("decision", "persuasion"):
        # Anti-Goodhart dual gate: default ON so empty business shells cannot dodge r_numeric by omitting numbers.
        # Turn OFF only for explicit qualitative sub-scenarios OR when BOTH prompt and draft lack quantitative intent.
        sub_is_qual = str(sub_scenario or "").strip().lower() in QUALITATIVE_DECISION_SUBS
        prompt_str = str(prompt or "").strip()
        prompt_has_quant = bool(PROMPT_QUANT_INTENT_RE.search(prompt_str)) if prompt_str else True
        draft_has_quant = (arith_checks >= 1) or (quant_hits >= 3)
        if sub_is_qual and not draft_has_quant:
            num_on = False
            reason = (
                "N/A: qualitative design/concept sub-scenario with no quantitative tables; r_numeric weight auto-redistributed."
                if is_en else
                "不适用：定性概念/方案设计子场景且正文无定量数据表，关闭数字闭合率并将权重归并至其余有效项。"
            )
        elif prompt_str and (not prompt_has_quant) and (not draft_has_quant):
            num_on = False
            reason = (
                f"N/A: neither prompt nor draft carries quantitative/financial metric demand ({quant_hits} weak hit(s)); r_numeric weight auto-redistributed."
                if is_en else
                f"不适用：提问与正文均无定量指标或财务测算诉求（仅 {quant_hits} 处零星数字），关闭数字闭合率并重分权重。"
            )
        else:
            num_on = True
            reason = (
                "Active: decision/persuasion requires numeric rigor by default (or quantitative intent detected)."
                if is_en else
                "已激活：决策/说服场景默认强制核验数字闭合（防止空壳稿借省略数字逃避核查）。"
            )
        out["r_numeric"] = {"active": num_on, "reason": reason}
    if scenario == "comprehension":
        # Pure onboarding/concept tutorials default judgment off unless deep-dive/exploratory analysis
        neutral_subs = {"team_explainer", "methodology_tutorial"}
        jdg_on = sub_scenario not in neutral_subs
        out["s_judgment"] = {
            "active": jdg_on,
            "reason": (
                "Active: deep-dive/exploratory research evaluates thesis clarity."
                if (jdg_on and is_en) else
                "N/A: pure explainer/tutorial focuses on comprehension rather than taking sides; weight auto-redistributed."
                if (not jdg_on and is_en) else
                "已激活：深度精读/专题研报需给出清晰研判结论。"
                if jdg_on else
                "不适用：纯概念科普/教学教程不强求站队拍板，该项关闭并将权重按比例归并至研究价值与边界项。"
            ),
        }
    if scenario == "aesthetic":
        clm_on = (sub_scenario == "nonfiction_profile")
        out["r_claim"] = {
            "active": clm_on,
            "reason": (
                "Active: nonfiction profile requires verifiable factual grounding."
                if (clm_on and is_en) else
                "N/A: fiction/creative copy does not require external citations; weight auto-redistributed."
                if (not clm_on and is_en) else
                "已激活：纪实人物特写基于真实材料，需核验出处支持。"
                if clm_on else
                "不适用：虚构文学/创意文案不考核外部文献出处，该项关闭并归并权重至主题与洞见质感。"
            ),
        }
    return out


def run(text, *, profile, audience=None, scenario=None, sub_scenario=None, root=None, metrics_mod=None, ref_sources_mod=None, verifiers_report=None, lang="zh", prompt=None):
    """Route and execute only the specialist lenses & scorecard items applicable to (profile, audience, scenario, sub_scenario)."""
    root_path = Path(root) if root else Path(__file__).resolve().parents[1]
    cfg = load_config(root_path)
    scoring_path = root_path / "config/scoring.json"
    scoring_cfg = json.loads(scoring_path.read_text("utf-8")) if scoring_path.is_file() else None
    routing = route(profile, audience, scenario, cfg, lang=lang, sub_scenario=sub_scenario, scoring_cfg=scoring_cfg)
    clean_text = _strip_frontmatter_and_fences(text)
    if metrics_mod is not None and hasattr(metrics_mod, "strip_markup_noise"):
        clean_text = metrics_mod.strip_markup_noise(clean_text)
    else:
        clean_text = re.sub(r"<!--.*?-->", "", clean_text, flags=re.S)
        clean_text = re.sub(r"<br\s*/?>", " ", clean_text, flags=re.I)
        clean_text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", clean_text)
        clean_text = re.sub(r"https?://[^\s)>\]\"']+", "", clean_text, flags=re.I)
    sentences = _split_sentences(clean_text)

    # Resolve v2.4 scenario-native active/disabled scorecard items via objective script signals
    import importlib.util
    sc_spec = importlib.util.spec_from_file_location("wt_scoring_for_lens", Path(__file__).with_name("scoring.py"))
    sc_mod = importlib.util.module_from_spec(sc_spec)
    sc_spec.loader.exec_module(sc_mod)
    cond_decisions = detect_conditional_items(
        clean_text, routing["scenario"], sub_scenario=routing.get("sub_scenario"),
        verifiers_report=verifiers_report, lang=lang, prompt=prompt,
    )
    scorecard = sc_mod.get_content_weights(scenario=routing["scenario"], conditional_active=cond_decisions)

    findings = {}
    for lens in routing["active"]:
        lid = lens["id"]
        if lid == "lexical_accessibility":
            findings[lid] = _run_lexical_accessibility(clean_text, sentences, root_path, metrics_mod, ref_sources_mod)
        elif lid == "responsibility_voice":
            findings[lid] = _run_responsibility_voice(sentences)
        elif lid == "modifier_chain_hotspots":
            findings[lid] = _run_modifier_chain_hotspots(sentences, metrics_mod)

    return {
        **routing,
        "conditional_decisions": cond_decisions,
        "scorecard": scorecard,
        "content_weights": {
            **scorecard["weights"],
            "modules": {
                "C_research": scorecard["C_research_max"],
                "C_lean": scorecard["C_lean_max"],
                "C_rigor": scorecard["C_rigor_max"],
                "C_decision": scorecard["C_decision_max"],
            },
        },
        "findings": findings,
    }


def format_lenses_markdown(lens_report, lang="zh"):
    """Format routing decisions and active lens diagnostics into scannable Markdown in zh or en."""
    if not lens_report:
        return ""
    if lang == "en":
        sub_txt = f" · Sub-scenario `{lens_report['sub_scenario']}` ({lens_report['sub_scenario_label']})" if lens_report.get("sub_scenario") else ""
        lines = [
            "## Context Routing: Audience x Scenario (Step 0)",
            "",
            f"- **Context**: Profile `{lens_report['profile']}` · Audience `{lens_report['audience']}` ({lens_report['audience_label']}) · Scenario `{lens_report['scenario']}` ({lens_report['scenario_label']}){sub_txt}",
            f"- **Active Checks**: {', '.join(x['label'] for x in lens_report['active']) or 'None (core Content Score x Readability Rate metrics only)'}",
            f"- **Suppressed Checks**: {', '.join(x['label'] for x in lens_report['suppressed']) or 'None'}",
        ]
        for sup in lens_report["suppressed"]:
            lines.append(f"  - Suppressed `{sup['id']}`: {sup['reason']}")
        findings = lens_report.get("findings", {})
        if "lexical_accessibility" in findings:
            lex = findings["lexical_accessibility"]
            if lex.get("zh"):
                z = lex["zh"]
                lines.append(f"- **Chinese Rare Chars (TGH-3500 -> Term Clarity)**: `{z['outside_count']}/{z['total_han']}` (`{round(z['outside_ratio']*100,1)}%`)")
            if lex.get("en"):
                en = lex["en"]
                lines.append(f"- **English Outside NGSL 1.2 (-> Term Clarity)**: `{en['outside_count']}/{en['total_words']}` (`{round(en['outside_ratio']*100,1)}%`), candidates: {', '.join(en['outside_unique'][:15]) or 'None'}")
            if lex.get("fre"):
                fre = lex["fre"]
                lines.append(f"- **English Readability (FRE)**: `{fre['score']}` (avg {fre['avg_words_per_sentence']} words/sentence, {fre['avg_syllables_per_word']} syllables/word)")
        if "responsibility_voice" in findings:
            rv = findings["responsibility_voice"]
            lines.append(f"- **Unattributed Passive Voice (-> Actionability)**: `{rv['candidate_count']}` candidates")
            for c in rv["candidates"][:5]:
                lines.append(f"  - Matched `{c['trigger']}`: {c['sentence']}")
        if "modifier_chain_hotspots" in findings:
            mh = findings["modifier_chain_hotspots"]
            lines.append(f"- **Sentence Decoding Traps (-> Sentence Clarity)**: `{mh['hotspot_count']}` hotspots")
            for h in mh["hotspots"][:5]:
                lines.append(f"  - {'; '.join(h['reasons'])}: {h['sentence']}")
        return "\n".join(lines)

    sub_txt_zh = f" · 细分小场景 `{lens_report['sub_scenario']}`（{lens_report['sub_scenario_label']}）" if lens_report.get("sub_scenario") else ""
    lines = [
        "## 场景 × 读者专科指标路由（Step 0）",
        "",
        f"- **识别上下文**：文体 `{lens_report['profile']}` · 目标读者 `{lens_report['audience']}`（{lens_report['audience_label']}）· 大场景 `{lens_report['scenario']}`（{lens_report['scenario_label']}）{sub_txt_zh}",
        f"- **本次激活**：{', '.join(x['label'] for x in lens_report['active']) or '无（仅运行基础内容分 × 读懂率指标）'}",
        f"- **本次显式关闭**：{', '.join(x['label'] for x in lens_report['suppressed']) or '无'}",
    ]
    for sup in lens_report["suppressed"]:
        lines.append(f"  - 关闭 `{sup['id']}`：{sup['reason']}")

    findings = lens_report.get("findings", {})
    if "lexical_accessibility" in findings:
        lex = findings["lexical_accessibility"]
        if lex.get("zh"):
            z = lex["zh"]
            lines.append(
                f"- **中文生僻字检测（`zh_char` → `r_term`）**：TGH-3500 表外 `{z['outside_count']}/{z['total_han']}`（`{round(z['outside_ratio']*100,1)}%`），候选字：{''.join(z['outside_unique'][:20]) or '无'}"
            )
        if lex.get("en"):
            en = lex["en"]
            lines.append(
                f"- **英文超纲词检测（`en_word` → `r_term`）**：NGSL 表外 `{en['outside_count']}/{en['total_words']}`（`{round(en['outside_ratio']*100,1)}%`），候选词：{', '.join(en['outside_unique'][:15]) or '无'}"
            )
        if lex.get("fre"):
            fre = lex["fre"]
            lines.append(
                f"- **英文可读性（`FRE`）**：`{fre['score']}`（句均 {fre['avg_words_per_sentence']} 词，词均 {fre['avg_syllables_per_word']} 音节，多音节词：{', '.join(fre['polysyllabic_candidates'][:10]) or '无'}）"
            )
    if "responsibility_voice" in findings:
        rv = findings["responsibility_voice"]
        lines.append(f"- **缺少责任人的被动句检测（`voice` → 可执行性）**：检出 `{rv['candidate_count']}` 句待核实责任归属")
        for c in rv["candidates"][:5]:
            lines.append(f"  - 命中 `{c['trigger']}`（{c['reason']}）：{c['sentence']}")
    if "modifier_chain_hotspots" in findings:
        mh = findings["modifier_chain_hotspots"]
        lines.append(f"- **句级解码卡点检测（`syntax_traps` → 句式流畅度）**：检出 `{mh['hotspot_count']}` 句解码卡点（建议账本卡点数 `{mh.get('suggested_syntax_traps', mh['hotspot_count'])}`）")
        for h in mh["hotspots"][:5]:
            lines.append(f"  - {'；'.join(h['reasons'])}：{h['sentence']}")
    return "\n".join(lines)


def _human_feeds_into(feeds_into: str, lang: str = "zh") -> str:
    zh_map = {
        "E4.r_term": "文字 · 术语易懂",
        "E4.s_syntax": "文字 · 句式流畅度",
        "E4.s_purity": "文字 · 句式流畅度",
        "C_decision.s_action": "用处 · 可执行性",
    }
    en_map = {
        "E4.r_term": "Wording · Term Clarity",
        "E4.s_syntax": "Wording · Sentence Clarity",
        "E4.s_purity": "Wording · Sentence Clarity",
        "C_decision.s_action": "Usefulness · Actionability",
    }
    return (en_map if lang == "en" else zh_map).get(feeds_into, feeds_into)


def _localize_lens_reason(reason: str, lang: str = "zh") -> str:
    if lang == "en":
        return reason
    m = re.match(r"^High preposition stacking \((\d+) prepositions in (\d+) words\)$", reason.strip())
    if m:
        return f"介词堆叠偏重（{m.group(2)} 词含 {m.group(1)} 个介词）"
    m2 = re.match(r"^Long sentence \((\d+) words\)$", reason.strip())
    if m2:
        return f"长句负担偏重（{m2.group(1)} 词）"
    return reason


def render_lenses_html(lens_report, lang="zh"):
    """Render offline-safe HTML section for Audience x Scenario lens routing in zh or en."""
    if not lens_report:
        return ""
    e = lambda v: html_lib.escape(str(v), quote=True)
    is_en = (lang == "en")
    profile_labels = {
        "functional": "Functional Document" if is_en else "功能性内容",
        "analytical": "Analytical / Opinion" if is_en else "观点 / 分析",
        "tutorial": "Tutorial / Guide" if is_en else "教程 / 指南",
        "literary": "Narrative / Literary" if is_en else "叙事 / 文学",
    }
    prof_lbl = profile_labels.get(lens_report.get("profile", ""), lens_report.get("profile", ""))

    active_badges = "".join(
        f'<span class="wt-pill">{e(x["label"])} → {e(_human_feeds_into(x["feeds_into"], lang))}</span>'
        for x in lens_report["active"]
    )
    findings = lens_report.get("findings", {})
    detail_blocks = []

    if is_en:
        sup_items = "".join(
            f'<li><strong>Disabled · {e(x["label"])}</strong>: {e(x["reason"])}</li>'
            for x in lens_report["suppressed"]
        )
        if "lexical_accessibility" in findings:
            lex = findings["lexical_accessibility"]
            parts = []
            if lex.get("en"):
                en = lex["en"]
                parts.append(f'<p class="wt-xs"><strong>English Outside NGSL 1.2</strong>: {en["outside_count"]}/{en["total_words"]} ({round(en["outside_ratio"]*100,1)}%) · <code>{e(", ".join(en["outside_unique"][:15]) or "None")}</code></p>')
            if lex.get("fre"):
                fre = lex["fre"]
                parts.append(f'<p class="wt-xs"><strong>English FRE</strong>: {fre["score"]} (avg {fre["avg_words_per_sentence"]} words/sentence · polysyllabic: <code>{e(", ".join(fre["polysyllabic_candidates"][:10]) or "None")}</code>)</p>')
            if parts:
                detail_blocks.append(
                    '<article class="wt-lens-item"><div class="wt-flex-between"><h3>Rare Word &amp; Term Check</h3>'
                    '<span class="wt-pill">Wording · Term Clarity</span></div>' + "".join(parts) + '</article>'
                )
        if "responsibility_voice" in findings:
            rv = findings["responsibility_voice"]
            cnt = rv["candidate_count"]
            pill = '<span class="wt-pill wt-pill-ok">0 hits · Clear</span>' if cnt == 0 else f'<span class="wt-pill wt-pill-warn">{cnt} candidate(s)</span>'
            rows = "".join(f'<li><code>{e(c["trigger"])}</code>: {e(c["sentence"])}</li>' for c in rv["candidates"][:8])
            detail_blocks.append(
                f'<article class="wt-lens-item"><div class="wt-flex-between"><h3>Unattributed Passive Voice Check</h3>{pill}</div>'
                + (f'<ul class="wt-list">{rows}</ul>' if rows else '<p class="wt-xs wt-muted">No unattributed passive action sentences flagged.</p>')
                + '</article>'
            )
        if "modifier_chain_hotspots" in findings:
            mh = findings["modifier_chain_hotspots"]
            cnt = mh["hotspot_count"]
            pill = '<span class="wt-pill wt-pill-ok">0 hits · Clear</span>' if cnt == 0 else f'<span class="wt-pill wt-pill-warn">{cnt} hotspot(s)</span>'
            rows = "".join(f'<li><code>{e("; ".join(h["reasons"]))}</code> {e(h["sentence"])}</li>' for h in mh["hotspots"][:8])
            detail_blocks.append(
                f'<article class="wt-lens-item"><div class="wt-flex-between"><h3>Tangled Sentence Check</h3>{pill}</div>'
                + (f'<ul class="wt-list">{rows}</ul>' if rows else '<p class="wt-xs wt-muted">No high-nesting modifier chains flagged.</p>')
                + '</article>'
            )
        sub_pill_en = (
            f'<span class="wt-pill wt-pill-blue">Sub-scenario: {e(lens_report["sub_scenario_label"])}</span>'
            if lens_report.get("sub_scenario_label") else ""
        )
        cw = lens_report.get("content_weights") or {}
        cw_mods = cw.get("modules") or {}
        sc_meta = lens_report.get("scorecard") or {}
        dis_names_en = {
            "cov_req": "Answer Coverage", "r_claim": "Source Backing", "s_insight": "Insight Depth",
            "r_numeric": "Number Accuracy", "r_boundary": "Boundary Honesty",
            "s_judgment": "Judgment Clarity", "s_action": "Actionability",
        }
        dis_list_en = [dis_names_en.get(k, k) for k in (sc_meta.get("disabled_items") or [])]
        cond_notes_en = "".join(
            f'<li><strong>{e(dis_names_en.get(k, k))}</strong>: {e(v["reason"])}</li>'
            for k, v in (lens_report.get("conditional_decisions") or {}).items()
        )
        cw_bar_en = (
            f'<p class="wt-xs wt-muted"><strong>Active Scorecard Weights (100 pts):</strong> '
            f'Research Value <strong>{cw_mods.get("C_research", 26):g}</strong> · '
            f'Conciseness <strong>{cw_mods.get("C_lean", 16):g}</strong> · '
            f'Rigor <strong>{cw_mods.get("C_rigor", 30):g}</strong> · '
            f'Decision &amp; Action <strong>{cw_mods.get("C_decision", 28):g}</strong>'
            + (f' · <strong>Disabled (N/A):</strong> {e(", ".join(dis_list_en))}' if dis_list_en else '')
            + '</p>'
            + (f'<ul class="wt-list wt-xs">{cond_notes_en}</ul>' if cond_notes_en else '')
            if cw_mods else ""
        )
        return (
            '<section id="lenses" class="wt-stack-sm">'
            '<h2>Context Routing (Audience × Scenario)</h2>'
            '<div class="wt-flex-wrap">'
            f'<span class="wt-pill">Profile: {e(prof_lbl)}</span>'
            f'<span class="wt-pill">Audience: {e(lens_report["audience_label"])}</span>'
            f'<span class="wt-pill">Scenario: {e(lens_report["scenario_label"])}</span>'
            f'{sub_pill_en}'
            '</div>'
            f'{cw_bar_en}'
            f'<div class="wt-flex-wrap"><span class="wt-xs wt-bold wt-muted">Active Checks:</span> {active_badges or "<span class=wt-xs>Core Content Score × Readability Rate metrics only</span>"}</div>'
            + (f'<ul class="wt-list">{sup_items}</ul>' if sup_items else '')
            + (f'<div class="wt-stack-xs">{"".join(detail_blocks)}</div>' if detail_blocks else '')
            + '</section>'
        )

    sup_items = "".join(
        f'<li><strong>已跳过 · {e(x["label"])}</strong>：{e(x["reason"])}</li>'
        for x in lens_report["suppressed"]
    )
    if "lexical_accessibility" in findings:
        lex = findings["lexical_accessibility"]
        parts = []
        if lex.get("zh"):
            z = lex["zh"]
            parts.append(f'<p class="wt-xs"><strong>中文 TGH-3500 表外字</strong>：{z["outside_count"]}/{z["total_han"]}（{round(z["outside_ratio"]*100,1)}%）· <code>{e("".join(z["outside_unique"][:20]) or "无")}</code></p>')
        if lex.get("en"):
            en = lex["en"]
            parts.append(f'<p class="wt-xs"><strong>英文 NGSL 表外词</strong>：{en["outside_count"]}/{en["total_words"]}（{round(en["outside_ratio"]*100,1)}%）· <code>{e(", ".join(en["outside_unique"][:15]) or "无")}</code></p>')
        if lex.get("fre"):
            fre = lex["fre"]
            parts.append(f'<p class="wt-xs"><strong>英文 FRE</strong>：{fre["score"]}（句均 {fre["avg_words_per_sentence"]} 词 · 多音节词：<code>{e(", ".join(fre["polysyllabic_candidates"][:10]) or "无")}</code>）</p>')
        if parts:
            detail_blocks.append(
                '<article class="wt-lens-item"><div class="wt-flex-between"><h3>生僻词检测</h3>'
                '<span class="wt-pill">归口 · 文字·术语易懂</span></div>' + "".join(parts) + '</article>'
            )
    if "responsibility_voice" in findings:
        rv = findings["responsibility_voice"]
        cnt = rv["candidate_count"]
        pill = '<span class="wt-pill wt-pill-ok">命中 0 句 · 通过</span>' if cnt == 0 else f'<span class="wt-pill wt-pill-warn">命中 {cnt} 句 · 需核实</span>'
        rows = "".join(f'<li><code>{e(c["trigger"])}</code>（{e(c["reason"])}）：{e(c["sentence"])}</li>' for c in rv["candidates"][:8])
        detail_blocks.append(
            f'<article class="wt-lens-item"><div class="wt-flex-between"><h3>缺少责任人的被动句检测</h3>{pill}</div>'
            + (f'<ul class="wt-list">{rows}</ul>' if rows else '<p class="wt-xs wt-muted">未检出缺少明确执行主语的被动行动句。</p>')
            + '</article>'
        )
    if "modifier_chain_hotspots" in findings:
        mh = findings["modifier_chain_hotspots"]
        cnt = mh["hotspot_count"]
        pill = '<span class="wt-pill wt-pill-ok">命中 0 句 · 通过</span>' if cnt == 0 else f'<span class="wt-pill wt-pill-warn">命中 {cnt} 句 · 建议精简</span>'
        rows = "".join(
            f'<li><code>{e("；".join(_localize_lens_reason(r, "zh") for r in h["reasons"]))}</code> {e(h["sentence"].lstrip("-• "))}</li>'
            for h in mh["hotspots"][:8]
        )
        detail_blocks.append(
            f'<article class="wt-lens-item"><div class="wt-flex-between"><h3>句子绕弯检测</h3>{pill}</div>'
            + (f'<ul class="wt-list">{rows}</ul>' if rows else '<p class="wt-xs wt-muted">未检出过度嵌套或介词堆叠的绕弯长句。</p>')
            + '</article>'
        )

    sub_pill_zh = (
        f'<span class="wt-pill wt-pill-blue">小场景：{e(lens_report["sub_scenario_label"])}</span>'
        if lens_report.get("sub_scenario_label") else ""
    )
    cw = lens_report.get("content_weights") or {}
    cw_mods = cw.get("modules") or {}
    sc_meta = lens_report.get("scorecard") or {}
    dis_names_zh = {
        "cov_req": "必答覆盖率", "r_claim": "出处支持率", "s_insight": "启发深度",
        "r_numeric": "数字闭合率", "r_boundary": "边界诚实度",
        "s_judgment": "判断清晰度", "s_action": "可执行性",
    }
    dis_list_zh = [dis_names_zh.get(k, k) for k in (sc_meta.get("disabled_items") or [])]
    cond_notes_zh = "".join(
        f'<li><strong>条件项 · {e(dis_names_zh.get(k, k))}</strong>：{e(v["reason"])}</li>'
        for k, v in (lens_report.get("conditional_decisions") or {}).items()
    )
    cw_bar_zh = (
        f'<p class="wt-xs wt-muted"><strong>生效场景评分卡（满分 100 · 自动归一）：</strong>'
        f'研究价值 <strong>{cw_mods.get("C_research", 26):g}</strong> · '
        f'内容凝练 <strong>{cw_mods.get("C_lean", 16):g}</strong> · '
        f'严谨自洽 <strong>{cw_mods.get("C_rigor", 30):g}</strong> · '
        f'决策落地 <strong>{cw_mods.get("C_decision", 28):g}</strong>'
        + (f' · <strong>已关闭（不适用）：</strong>{e("、".join(dis_list_zh))}' if dis_list_zh else '')
        + '</p>'
        + (f'<ul class="wt-list wt-xs">{cond_notes_zh}</ul>' if cond_notes_zh else '')
        if cw_mods else ""
    )
    return (
        '<section id="lenses" class="wt-stack-sm">'
        '<h2>场景 × 读者细项检查路由</h2>'
        '<div class="wt-flex-wrap">'
        f'<span class="wt-pill">文体：{e(prof_lbl)}</span>'
        f'<span class="wt-pill">目标读者：{e(lens_report["audience_label"])}</span>'
        f'<span class="wt-pill">大场景：{e(lens_report["scenario_label"])}</span>'
        f'{sub_pill_zh}'
        '</div>'
        f'{cw_bar_zh}'
        f'<div class="wt-flex-wrap"><span class="wt-xs wt-bold wt-muted">已激活检查：</span> {active_badges or "<span class=wt-xs>仅运行基础内容分 × 读懂率指标</span>"}</div>'
        + (f'<ul class="wt-list">{sup_items}</ul>' if sup_items else '')
        + (f'<div class="wt-stack-xs">{"".join(detail_blocks)}</div>' if detail_blocks else '')
        + '</section>'
    )
