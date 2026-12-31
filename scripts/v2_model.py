"""WordTax (表达税) Content x Readability value model: contracts, validation, Probe-to-Cap enforcement, reporting, HTML blocks."""
import html as html_lib
import importlib.util
import math
import re
from pathlib import Path


def _load_v2_probes():
    path = Path(__file__).resolve().parent / "v2_probes.py"
    spec = importlib.util.spec_from_file_location("wordtax_v2_probes", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_scoring():
    path = Path(__file__).resolve().parent / "scoring.py"
    spec = importlib.util.spec_from_file_location("wordtax_scoring", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v2_probes = _load_v2_probes()
scoring_mod = _load_scoring()
MODEL_VERSION = scoring_mod.SCORING_CONFIG["v2_version"]

PROBES = [
    ("delete_impact", "删掉会怎样？", "识别注水块与无效重复，评估干货占比与注水扣分"),
    ("non_obvious", "是不是正确的废话？", "检验是否超越显而易见的常识，评估启发深度"),
    ("boundary_counterexample", "边界、口径、反例呢？", "核对适用范围、统计口径与反例诚实度，评估边界诚实度与数字闭合率"),
    ("reader_bottleneck", "读者读完卡在哪一步？", "定位判断缺失或行动断点，评估判断清晰度与可执行性"),
]

PROBES_EN = [
    ("delete_impact", "What breaks if we cut this?", "Identify fluff and redundant repetition to assess Substance Ratio and Fluff Penalty"),
    ("non_obvious", "Is this obvious platitude?", "Check whether the draft goes beyond generic common sense to assess Insight Depth"),
    ("boundary_counterexample", "Where are the boundaries, definitions, and counterexamples?", "Verify scope limits, metric definitions, and counterexamples for Boundary Honesty and Number Accuracy"),
    ("reader_bottleneck", "Where does the reader get stuck?", "Locate missing judgments or Action Gaps to assess Judgment Clarity and Actionability"),
]

ALLOWED_TRUTH_GATES = {0.0, 0.4, 0.7, 1.0}

RUNG_ORDER = {"B": 0, "I": 1, "R": 2, "D": 3}

RUNG_META = {
    "B": ("认知起点", "仅复述已知现象"),
    "I": ("事实层", "补齐缺失事实与数据"),
    "R": ("归因层", "拆清机制、排除替代解释"),
    "D": ("决策层", "明确取舍与反转条件"),
    "N/A": ("不适用", "非认知跃迁类任务"),
}

RUNG_META_EN = {
    "B": ("Baseline", "Restates known facts"),
    "I": ("Facts", "Adds missing facts"),
    "R": ("Reasoning", "Explains mechanism & rules out alternatives"),
    "D": ("Decision", "Specifies choice & reversal criteria"),
    "N/A": ("N/A", "Non-ladder task"),
}

SPOT_TIER_ZH = {
    "I": "事实核对",
    "R": "换条件推演",
    "D": "取舍判断",
}

SPOT_TIER_EN = {
    "I": "Fact Check",
    "R": "Condition Shift",
    "D": "Tradeoff Choice",
}

DEFAULT_BASELINES_ZH = {
    "decision": "默认读者已知当前业务背景与核心表象指标，尚不知背后的真实机制、替代解释以及改主意的边界条件。",
    "execution": "执行/规格类文档以零歧义操作步骤与异常分支为核心，不按认知新颖度考核跃迁阶梯。",
    "comprehension": "默认读者具备一般常识或基础背景，尚不掌握本文拆解的核心机制、关键边界与可迁移原理。",
    "persuasion": "默认读者持中性或保留态度，尚未看到足以改变当前资源分配或立场的硬证据与取舍依据。",
    "aesthetic": "文学与创意作品以审美体验与情绪共鸣为目标，保持独立文学评价，不套用认知决策阶梯。",
}

DEFAULT_BASELINES_EN = {
    "decision": "Assumes reader knows the routine context and headline metric, but lacks causal decomposition, alternative explanations, and decision reversal criteria.",
    "execution": "Execution specs and SOPs target zero-ambiguity procedures and exception handling rather than cognitive novelty.",
    "comprehension": "Assumes reader has general background knowledge, but does not yet grasp the core mechanism, limits, or transferable principles explained here.",
    "persuasion": "Assumes a neutral or skeptical reader who has not yet seen decisive evidence, tradeoffs, or reversal conditions to change their stance or allocation.",
    "aesthetic": "Literary and creative writing targets aesthetic resonance rather than analytical decision ladders.",
}

BAND_META = {
    "excellent": ("可直接发布", "内容扎实、读懂率高，无须大改（Lite 为静态预估，正式验收见阅读结果）"),
    "good": ("定点修改", "核心价值成立，按预计提分最高项做定点打磨即可"),
    "poor": ("结构重写或内容深化", "存在明显表达折损或核心内容不足，需结构性重构"),
    "critical": ("根本性返工", "核心结论失效、严重注水或读不通，须推倒重来"),
}

BAND_META_EN = {
    "excellent": ("Ready to Publish", "Strong content and readability; no major edits needed (static estimate in Lite mode)"),
    "good": ("Targeted Edits", "Core value holds; polish the top Score Gain items"),
    "poor": ("Restructure or Deepen", "Heavy Word Tax or thin substance; needs structural rework"),
    "critical": ("Major Rework", "Core claims fail, heavy fluff, or unreadable; rebuild from scratch"),
}

PROFILE_LABELS_EN = {
    "functional": "Functional Document",
    "message": "Work Message",
    "creative": "Creative Copy",
    "literary": "Literary Writing",
}


def probes_for_lang(lang="zh"):
    return PROBES_EN if lang == "en" else PROBES

ASSESSMENT_CONTRACT = {
    "content": {
        "cov_req": "float in [0, 1]: 写前必答任务的实质覆盖率",
        "r_dry": "float in [0, 1]: 去掉注水后的干货占比（v3.0 统一纯度闸门：注水 ≤10% 满格免罚，>10% 按 1.5 次方凸曲线从三阶阶梯总分直接扣减，最高 −41 分）",
        "r_claim": "float in [0, 1]: 外部关键事实的来源支持率",
        "r_numeric": "float in [0, 1]: 关键数字口径与算术一致性",
        "r_boundary": "float in [0, 1]: 适用边界、反例与前提交代诚实度",
        "s_judgment": "float in [0, 10]: 判断明确度（有取舍、不和稀泥）",
        "s_action": "float in [0, 10]: 可执行性（读者无需猜测下一步）",
        "s_insight": "float in [0, 10]: 非显然洞察（超越正确废话的增量认知）",
        "accuracy_flaws": "逐条列出硬伤及依据，severity 为 local/core/fabricated。无硬伤填 []。旧计数与明细冲突将拒绝评分。",
        "accuracy_cap_reason": "nonempty string: 说明核心硬伤核查结论及逐条依据（硬伤封顶(n) = round(100 × e^(-0.19 × n^1.5))：0→100、1→83、2→58、3→37、4→22、≥5或伪造→0）",
    },
    "readability": {
        "E1": {"lead_hit": "[0,1]", "roadmap_preview": "[0,1]", "heading_nav": "[0,1]"},
        "E2": {"r_uniform": "[0,1]", "r_coherence": "[0,1]", "r_one_job": "[0,1]"},
        "E3": {"r_wall": "[0,1] (文字墙字数占比，越低越好)", "s_anchor": "[0,1]", "s_layout": "[0,1]", "s_page": "[0,1]"},
        "E4": {"r_example_sub": "[0,1]", "s_purity": "[0,1]", "r_term": "[0,1]"},
        "entry_ledger": "可选/推荐（v2.4.4 分文体抗晕轮账本）: {c1_core_conclusion, c2_action_or_impact, c3_scope_or_subject, has_section_order, has_jump_path, headings_total, headings_informative}",
        "structure_ledger": "可选/推荐（v2.4.4 分文体抗晕轮账本）: {parallel_total, parallel_consistent, coherence_breaks, sections_total, sections_focused}",
        "layout_ledger": "可选/推荐（v2.4.4 分文体抗晕轮账本）: {r_wall?, s_anchor?, first_screen_clean, tables_compact, breathing_rhythm, visual_hierarchy, visuals_total, visuals_passed}",
        "wording_ledger": "推荐（v3.4 句法解耦客观账本）: {bloated_examples, syntax_traps, jargon_total, jargon_explained}（兼容旧键 filler_hits；只计超长修饰链/多重否定/汉字长数字/指代绕弯，禁止计入整段废话注水）",
        "defect_ledger": "可选/推荐（一条缺陷唯一归属校验）: [{span, dimension(E1|E2|E3|E4|C), metric?, reason}]，程序自动拦截跨表达维度及 C×E4 跨模块重复扣分",
    },
    "probes": "按表单逐项填写启用的探针，含 id、finding、verdict (pass/partial/fail) 与原文 evidence。",
    "prescriptions": "有实质问题时，按修改优先顺序列出证据支持的建议。每项含 track、title、location、problem、first_edit、before、why、after。problem 一句写明原稿具体哪里有问题及影响，first_edit 一句写明第一步具体改什么。",
}


def _need(ok, message):
    if not ok:
        raise ValueError(message)


def _num(value, low, high, label):
    _need(type(value) in {int, float} and math.isfinite(value) and low <= float(value) <= high,
          f"{label} must be a finite number in [{low}, {high}]")
    return float(value)


def template(scan=None, scenario="decision", scorecard=None):
    """Unresolved v2.4 scenario-native assessment form (Probe-First; omits/marks N/A items cleanly)."""
    e3 = {"r_wall": None, "s_anchor": None, "s_layout": None, "s_page": None}
    if scan:
        e3["r_wall"] = scan.get("r_wall")
        e3["s_anchor"] = scan.get("s_anchor")
        if scan.get("f_left_edge") is not None:
            e3["f_left_edge"] = scan.get("f_left_edge")
    routed = v2_probes.route_probes(scenario=scenario)
    active_core_ids = {p["id"] for p in routed["core"]}
    disabled_set = set((scorecard or {}).get("disabled_items") or ())
    if not scorecard:
        disabled_set = set(scoring_mod.get_content_weights(scenario=scenario)["disabled_items"])
    content_form = {}
    for k in ("cov_req", "r_dry", "r_claim", "r_numeric", "r_boundary", "s_judgment", "s_action", "s_insight"):
        if k not in disabled_set:
            content_form[k] = None
    content_form.update({
        "accuracy_flaws": [], "accuracy_cap_reason": "",
    })
    return {
        "probes": [
            {"id": pid, "question": q, "verdict": None, "finding": "", "evidence": []}
            for pid, q, _ in PROBES if pid in active_core_ids
        ],
        "scenario": scenario,
        "disabled_items": sorted(disabled_set),
        "content": content_form,
        "readability": {
            "E1": {"lead_hit": None, "roadmap_preview": None, "heading_nav": None},
            "E2": {"r_uniform": None, "r_coherence": None, "r_one_job": None},
            "E3": e3,
            "E4": {"r_example_sub": None, "s_purity": None, "r_term": None},
        },
        "prescriptions": [],
    }


def _estimate_effective_units(text):
    """Equivalent Chinese-character length units (1 CJK = 1.0, 1 EN word = 1.6) matching metrics.py."""
    cleaned = re.sub(r"\A---\s*\n.*?\n---\s*(?:\n|$)", "", text or "", flags=re.S)
    cleaned = re.sub(r"```.*?```", "", cleaned, flags=re.S)
    han_n = len(re.findall(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]", cleaned))
    en_w = len(re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*", cleaned))
    if han_n == 0 and en_w == 0:
        return float(len(re.sub(r"\s+", "", cleaned)))
    return round(han_n + 1.6 * en_w, 1)


def validate_assessment(raw, *, require_probes=True, critical_failure=False, lang="zh",
                        scenario=None, disabled_items=None, profile="functional", audience="peer",
                        effective_units=None):
    """Strictly validate a v2.4 scenario-native assessment payload (disabled/N/A items may be omitted or null)."""
    _need(isinstance(raw, dict), "v2_assessment must be an object")
    c = raw.get("content")
    r = raw.get("readability")
    _need(isinstance(c, dict), "v2_assessment.content is required")
    _need(isinstance(r, dict), "v2_assessment.readability is required")
    dis_set = set(disabled_items or ())

    def _opt_num(key, low, high):
        val = c.get(key)
        if key in dis_set and val is None:
            return None
        return _num(val, low, high, f"content.{key}")

    content = {
        "cov_req": _opt_num("cov_req", 0.0, 1.0),
        "r_dry": _opt_num("r_dry", 0.0, 1.0),
        "r_claim": _opt_num("r_claim", 0.0, 1.0),
        "r_numeric": _opt_num("r_numeric", 0.0, 1.0),
        "r_boundary": _opt_num("r_boundary", 0.0, 1.0),
        "s_judgment": _opt_num("s_judgment", 0.0, 10.0),
        "s_action": _opt_num("s_action", 0.0, 10.0),
        "s_insight": _opt_num("s_insight", 0.0, 10.0),
    }
    def _nonneg_int(val, label):
        _need(type(val) is int and val >= 0, f"{label} must be a non-negative integer")
        return val

    flaws_list = c.get("accuracy_flaws")
    has_atomic = any(c.get(k) is not None for k in ("flaws_local", "flaws_core", "flaws_fabricated"))
    if flaws_list is not None:
        _need(isinstance(flaws_list, list), "content.accuracy_flaws must be a list of flaw objects")
        cnt = {"local": 0, "core": 0, "fabricated": 0}
        for fl in flaws_list:
            _need(isinstance(fl, dict), "Each accuracy_flaws entry must be an object")
            sev = str(fl.get("severity", "")).strip().lower()
            _need(sev in cnt, "accuracy_flaws[].severity must be one of local, core, fabricated")
            cnt[sev] += 1
        for severity, expected in cnt.items():
            key = "flaws_" + severity
            if key in c:
                _need(_nonneg_int(c[key], key) == expected, f"{key} conflicts with accuracy_flaws")
        n_local, n_core, n_fab = cnt["local"], cnt["core"], cnt["fabricated"]
        has_atomic = True
    elif has_atomic:
        n_local = _nonneg_int(c.get("flaws_local", 0), "content.flaws_local")
        n_core = _nonneg_int(c.get("flaws_core", 0), "content.flaws_core")
        n_fab = _nonneg_int(c.get("flaws_fabricated", 0), "content.flaws_fabricated")
    else:
        n_local, n_core, n_fab = 0, 0, 0

    raw_gate = c.get("truth_gate")
    if raw_gate is not None:
        gate = _num(raw_gate, 0.0, 1.0, "content.truth_gate")
        if not has_atomic:
            _need(round(gate, 2) in ALLOWED_TRUTH_GATES,
                  "content.truth_gate must be one of 1.00, 0.70, 0.40, 0.00")
        gate = round(gate, 2)
    else:
        _need(has_atomic, "Provide Route 2 flaw counts (flaws_local/flaws_core/flaws_fabricated) or legacy truth_gate")
        gate = None

    acc_cap, risk_units, eff_local, eff_core, eff_fab = scoring_mod.compute_accuracy_cap(
        flaws_local=n_local, flaws_core=n_core, flaws_fabricated=n_fab, legacy_truth_gate=gate
    )
    if flaws_list is not None and raw_gate is not None:
        _need(gate == round(acc_cap / 100.0, 2) and (eff_local, eff_core, eff_fab) == (n_local, n_core, n_fab),
              "truth_gate conflicts with accuracy_flaws")
    if critical_failure:
        _need(acc_cap < 100, "Confirmed critical findings or failed constraints require Accuracy Cap < 100 (truth_gate < 1.00)")
    gate_reason = c.get("accuracy_cap_reason") or c.get("truth_gate_reason") or ""
    _need(isinstance(gate_reason, str) and gate_reason.strip(),
          "content.accuracy_cap_reason (or truth_gate_reason) must explain the accuracy check")
    content["flaws_local"] = eff_local
    content["flaws_core"] = eff_core
    content["flaws_fabricated"] = eff_fab
    content["flaw_risk_units"] = risk_units
    content["accuracy_cap"] = acc_cap
    if flaws_list is not None:
        content["accuracy_flaws"] = flaws_list
    content["truth_gate"] = round(acc_cap / 100.0, 2)
    content["truth_gate_reason"] = gate_reason.strip()
    content["accuracy_cap_reason"] = gate_reason.strip()

    expected_readability = {
        "E1": ("lead_hit", "roadmap_preview", "heading_nav"),
        "E2": ("r_uniform", "r_coherence", "r_one_job"),
        "E3": ("r_wall", "s_anchor", "s_layout", "s_page"),
        "E4": ("r_example_sub", "s_purity", "r_term"),
    }
    entry_ledger_raw = r.get("entry_ledger")
    struct_ledger_raw = r.get("structure_ledger")
    layout_ledger_raw = r.get("layout_ledger")
    wording_ledger_raw = r.get("wording_ledger")
    defect_ledger_raw = r.get("defect_ledger")
    validated_defects = scoring_mod.validate_defect_ledger(defect_ledger_raw, lang=lang)
    ledger_derived = None
    if any(x is not None for x in (entry_ledger_raw, struct_ledger_raw, layout_ledger_raw, wording_ledger_raw)):
        ledger_derived = scoring_mod.compute_readability_ledger(
            entry_ledger=entry_ledger_raw,
            structure_ledger=struct_ledger_raw,
            layout_ledger=layout_ledger_raw,
            wording_ledger=wording_ledger_raw,
            profile=profile,
            audience=audience,
            existing_e3=r.get("E3"),
            lang=lang,
            effective_units=effective_units,
        )

    readability = {}
    for dim, keys in expected_readability.items():
        if ledger_derived and ledger_derived.get(dim):
            readability[dim] = dict(ledger_derived[dim])
            if dim == "E3" and isinstance(r.get("E3"), dict) and r["E3"].get("f_left_edge") is not None:
                readability[dim]["f_left_edge"] = _num(r["E3"]["f_left_edge"], 0.0, 1.0, "readability.E3.f_left_edge")
            continue
        section = r.get(dim)
        _need(isinstance(section, dict), f"v2_assessment.readability.{dim} is required")
        normalized_dim = {}
        for k in keys:
            if dim == "E3" and k == "r_wall" and section.get("r_wall") is None and section.get("r_anti_wall") is not None:
                # Backwards compatibility for legacy assessments using r_anti_wall
                normalized_dim["r_wall"] = round(1.0 - _num(section.get("r_anti_wall"), 0.0, 1.0, "readability.E3.r_anti_wall"), 4)
            elif dim == "E4" and k == "s_purity" and section.get("s_purity") is None and section.get("s_syntax") is not None:
                # v3.4.0: first-class support for decoupled s_syntax key while keeping internal E4 dict backward-compatible
                normalized_dim["s_purity"] = _num(section.get("s_syntax"), 0.0, 1.0, "readability.E4.s_syntax")
            else:
                normalized_dim[k] = _num(section.get(k), 0.0, 1.0, f"readability.{dim}.{k}")
        if dim == "E3" and section.get("f_left_edge") is not None:
            normalized_dim["f_left_edge"] = _num(section.get("f_left_edge"), 0.0, 1.0, "readability.E3.f_left_edge")
        readability[dim] = normalized_dim
    if ledger_derived:
        readability["ledger_audit"] = {
            "profile_mode": ledger_derived["profile_mode"],
            "raw": ledger_derived["raw"],
            "notes": ledger_derived["notes"],
        }
    if validated_defects is not None:
        readability["defect_ledger"] = validated_defects

    probes_raw = raw.get("probes")
    normalized_probes = []
    probe_list = probes_for_lang(lang)
    probe_questions = {pid: q for pid, q, _ in probe_list}
    all_defs = v2_probes.all_probe_defs()
    domain_questions = {
        pid: (d["question_en"] if lang == "en" else d["question_zh"])
        for pid, d in all_defs.items()
        if d.get("tier") == "domain"
    }
    valid_questions = {**probe_questions, **domain_questions}
    if probes_raw is not None or require_probes:
        _need(isinstance(probes_raw, list), "v2_assessment.probes must be a list of active core probes (plus optional routed domain probes)")
        expected_ids = [pid for pid, _, _ in probe_list]
        seen = []
        for item in probes_raw:
            _need(isinstance(item, dict), "Each probe entry must be an object")
            pid = item.get("id")
            _need(pid in valid_questions, f"Unknown value probe id: {pid}")
            _need(pid not in seen, f"Duplicate value probe id: {pid}")
            finding = item.get("finding", "")
            _need(isinstance(finding, str) and finding.strip(), f"Probe {pid} requires a nonempty finding")
            verdict = item.get("verdict")
            if verdict is not None:
                _need(isinstance(verdict, str) and verdict.strip().lower() in v2_probes.ALLOWED_VERDICTS,
                      f"Probe {pid} verdict must be one of pass, partial, fail")
                verdict = verdict.strip().lower()
            seen.append(pid)
            entry = {
                "id": pid,
                "tier": all_defs[pid].get("tier", "core") if pid in all_defs else "core",
                "question": valid_questions[pid],
                "finding": finding.strip(),
                "evidence": item.get("evidence", []) if isinstance(item.get("evidence"), list) else [],
            }
            if verdict is not None:
                entry["verdict"] = verdict
            normalized_probes.append(entry)
        if scenario:
            routed_p = v2_probes.route_probes(scenario=scenario, lang=lang)
            required_core_ids = [p["id"] for p in routed_p["core"]]
        else:
            required_core_ids = expected_ids
        core_seen = [pid for pid in seen if pid in probe_questions]
        missing_core = [pid for pid in required_core_ids if pid not in core_seen]
        _need(not missing_core,
              "Provide all required active value probes once: " + ", ".join(required_core_ids))

    return {"content": content, "readability": readability, "probes": normalized_probes}


def diagnose_bottleneck(scores, lang="zh"):
    """Classify the primary bottleneck: thin substance vs heavy Word Tax vs dual vs strong."""
    c = scores["C"]
    e = scores["E"]
    tax = scores["tax"]
    acc_cap = scores.get("accuracy_cap")
    if acc_cap is None:
        acc_cap = round(float(scores.get("truth_gate", 1.0)) * 100.0)
    acc_loss = int(scores.get("accuracy_cap_loss", 0))
    risk_units = int(scores.get("flaw_risk_units", 0))
    c_uncapped = scores.get("C_uncapped", c)
    p_bloat = scores["P_bloat"]
    c_gap = 100 - c
    e_gap = 100 - e
    is_en = (lang == "en")

    if acc_cap < 100:
        n_core = int(scores.get("flaws_core", risk_units))
        n_fab = int(scores.get("flaws_fabricated", 0))
        flaw_tag_en = "fabricated foundation" if n_fab >= 1 else f"{n_core} core flaw(s)"
        flaw_tag_zh = "根基伪造" if n_fab >= 1 else f"{n_core} 条核心硬伤"
        if acc_loss > 0:
            summary_en = (
                f"Accuracy Cap locked Content Score at <= {acc_cap} ({flaw_tag_en}; uncapped base {c_uncapped}, -{acc_loss} pts locked). Fix core factual flaws first to unlock."
            )
            summary_zh = (
                f"触发硬伤封顶（≤{acc_cap} 分，{flaw_tag_zh}）：内容底子 {c_uncapped} 分被锁扣 {acc_loss} 分；先修复核心硬伤解锁上限，再谈表达润色。"
            )
        else:
            summary_en = (
                f"Accuracy Cap active at <= {acc_cap} ({flaw_tag_en}; uncapped base {c_uncapped}, zero double-counting). Fix core factual flaws before publishing."
            )
            summary_zh = (
                f"已触发硬伤封顶（≤{acc_cap} 分，{flaw_tag_zh}；当前内容底子 {c_uncapped} 分未叠加二次扣分）；必须先修复核心硬伤以解除发布阻断。"
            )
        return {
            "primary": "truth_gate",
            "label": "Fix Factual Flaws First (Accuracy Cap Triggered)" if is_en else "先修事实硬伤（已触发硬伤封顶）",
            "summary": summary_en if is_en else summary_zh,
        }
    if c >= 80 and e >= 85:
        return {
            "primary": "both_strong",
            "label": "Strong Substance & High Readability" if is_en else "干货扎实、表达清爽",
            "summary": (
                f"Content Score ({c}) and Readability Rate ({e}%) are both strong; Word Tax is only {tax} pts."
                if is_en else
                f"内容分 {c}、读懂率 {e}%，表达税仅 {tax} 分，整体可直接发布。"
            ),
        }
    if (c >= 75 and e < 75) or (c >= 80 and e < 85) or (c >= 65 and (e_gap - c_gap) >= 15):
        return {
            "primary": "expression",
            "label": "Good Substance, Hard to Read — Cut Word Tax First" if is_en else "干货够，但太难读：先降表达税",
            "summary": (
                f"Solid substance (Content {c}), but Readability is only {e}% (−{tax} pts Word Tax) — fix entry, structure, and text walls instead of adding more content."
                if is_en else
                f"底稿干货扎实（内容分 {c}），但读懂率仅 {e}%，白白交了 {tax} 分表达税——别盲目加内容，优先砍冗长、拆长段、理入口。"
            ),
        }
    if (c < 70 and e >= 75) or (c < 80 and e >= 85) or (c_gap - e_gap) >= 15:
        return {
            "primary": "content",
            "label": "Easy to Read, Thin Substance — Fix Content First" if is_en else "好读，但干货薄：先补内容缺口",
            "summary": (
                f"Readability is fine ({e}%), but Content Score is only {c} (Fluff -{p_bloat}) — add conclusions, evidence, and actionable steps rather than polishing layout."
                if is_en else
                f"读着顺（读懂率 {e}%），但内容分偏低（{c}，注水扣分 −{p_bloat}）——问题不在排版润色，先补结论、证据与行动步骤。"
            ),
        }
    if c >= 75:
        return {
            "primary": "both",
            "label": "Content Gaps + Reading Friction — Fix Both" if is_en else "内容缺口与阅读阻力并存：两头都要改",
            "summary": (
                f"Content Score ({c}) and Readability ({e}%) both leave clear upside (−{tax} pts Word Tax); fix factual/coverage gaps and cut reading friction in parallel."
                if is_en else
                f"内容分 {c}、读懂率 {e}%（交了 {tax} 分表达税）；需先修内容硬伤与缺口，同时压降阅读阻力。"
            ),
        }
    return {
        "primary": "both",
        "label": "Thin Substance & Hard to Read — Rebuild Content First" if is_en else "干货薄且难读：先补核心内容，再改排版",
        "summary": (
            f"Both Content ({c}) and Readability ({e}%) are low (−{tax} pts Word Tax); fill core substance gaps first, then reduce reading load."
            if is_en else
            f"内容分（{c}）与读懂率（{e}%）双低（交了 {tax} 分表达税）；先补齐核心论据与结论至 75+，再集中拆长段降负担。"
        ),
    }


def _norm_quote_text(s):
    return re.sub(r"[`*_#>]", "", re.sub(r"\s+", " ", str(s or "").strip()).lower()).strip()


def _quote_in_source(quote, source_text):
    """Return (present, verified): verified is True/False when source_text is given, else None."""
    q = str(quote or "").strip()
    core_q = _norm_quote_text(q)
    if len(core_q) < 4:
        return False, (False if source_text else None)
    if not source_text:
        return True, None
    norm_src = re.sub(r"\s+", " ", str(source_text).strip()).lower()
    core_src = _norm_quote_text(source_text)
    raw_q = re.sub(r"\s+", " ", q).lower()
    hit = bool(raw_q in norm_src or core_q in core_src)
    return True, hit


def validate_question_ledger(raw_ql, *, source_text=None, lang="zh"):
    """Validate optional v2.7.0 per-question evidence matrix (P0-2)."""
    is_en = (lang == "en")
    if not isinstance(raw_ql, list) or not raw_ql:
        return {
            "status": "unassessed",
            "items": [],
            "counts": {"supported": 0, "partial": 0, "unsupported": 0, "overclaimed": 0},
            "overclaimed_critical": [],
            "unsupported_critical": [],
            "unverified_quotes": 0,
            "source_checked": bool(source_text),
        }
    allowed_status = ("supported", "partial", "unsupported", "overclaimed")
    allowed_tracks = ("derivation", "research", "expression", "keep")
    default_track = {
        "supported": "keep",
        "partial": "derivation",
        "unsupported": "research",
        "overclaimed": "derivation",
    }
    items = []
    counts = {k: 0 for k in allowed_status}
    overclaimed_crit = []
    unsupported_crit = []
    unverified_quotes = 0
    for idx, row in enumerate(raw_ql, 1):
        _need(isinstance(row, dict), f"question_ledger[{idx - 1}] must be an object")
        qid = str(row.get("id") or f"Q{idx}").strip()
        question = str(row.get("question") or "").strip()
        _need(bool(question), f"question_ledger[{qid}] requires non-empty question")
        st = str(row.get("support_status") or "").strip().lower()
        _need(st in allowed_status, f"question_ledger[{qid}].support_status must be one of {allowed_status} (got {st})")
        track = str(row.get("action_track") or default_track[st]).strip().lower()
        _need(track in allowed_tracks, f"question_ledger[{qid}].action_track must be one of {allowed_tracks} (got {track})")
        critical = bool(row.get("critical", True))
        ev_quote = str(row.get("evidence_quote") or "").strip()
        q_present, q_verified = _quote_in_source(ev_quote, source_text)
        eff_st = st
        quote_note = ""
        if ev_quote and q_verified is False:
            unverified_quotes += 1
            quote_note = (
                "Quoted evidence not found verbatim in draft."
                if is_en else
                "所引原句未在正文命中，请核对原文出处。"
            )
            if eff_st == "supported":
                eff_st = "partial"
        counts[eff_st] += 1
        entry = {
            "id": qid,
            "question": question,
            "baseline": str(row.get("baseline") or "").strip(),
            "support_status": eff_st,
            "declared_status": st,
            "evidence_quote": ev_quote,
            "quote_verified": q_verified if q_present else None,
            "quote_note": quote_note,
            "missing_link": str(row.get("missing_link") or "").strip(),
            "next_step": str(row.get("next_step") or "").strip(),
            "action_track": track,
            "critical": critical,
        }
        items.append(entry)
        if critical and eff_st == "overclaimed":
            overclaimed_crit.append(entry)
        elif critical and eff_st == "unsupported":
            unsupported_crit.append(entry)
    return {
        "status": "assessed",
        "items": items,
        "counts": counts,
        "overclaimed_critical": [x["id"] for x in overclaimed_crit],
        "unsupported_critical": [x["id"] for x in unsupported_crit],
        "unverified_quotes": unverified_quotes,
        "source_checked": bool(source_text),
    }


def validate_cognitive_gain(raw_cg, *, scenario="decision", cognitive_target=None, source_text=None, lang="zh"):
    """Validate v2.7.0 cognitive transition record with P0-1 evidence-anchored rung gate (Strategy B)."""
    is_en = (lang == "en")
    ct = cognitive_target if isinstance(cognitive_target, dict) else {}
    default_target = ct.get("target_rung") or (
        "N/A" if scenario in ("execution", "aesthetic") else "R" if scenario == "comprehension" else "D"
    )
    bl_defaults = DEFAULT_BASELINES_EN if is_en else DEFAULT_BASELINES_ZH
    default_baseline = ct.get("default_baseline") or bl_defaults.get(scenario, bl_defaults["decision"])

    if not isinstance(raw_cg, dict) or not raw_cg:
        v_st = "not_applicable" if default_target == "N/A" else "unverified_omitted"
        return {
            "status": "unassessed",
            "verification_status": v_st,
            "baseline_assumption": default_baseline,
            "baseline_source": "inferred",
            "target_rung": default_target,
            "declared_rung": None,
            "reached_rung": None,
            "gap_steps": None,
            "next_step_gap": "",
            "external_research_gap_pts": None,
            "evidence": {},
            "evidence_audit": {
                "status": v_st,
                "source_checked": bool(source_text),
                "downgraded": False,
                "downgrade_reasons": [],
                "verified_quotes": [],
                "unverified_quotes": [],
            },
            "caps_applied": [],
        }

    target_rung = str(raw_cg.get("target_rung") or default_target).strip().upper()
    if target_rung == "NA":
        target_rung = "N/A"
    _need(target_rung in ("I", "R", "D", "N/A"), f"cognitive_gain.target_rung must be one of I, R, D, N/A (got {target_rung})")

    bl_src = str(raw_cg.get("baseline_source") or "inferred").strip().lower()
    _need(bl_src in ("provided", "inferred", "unknown"), f"cognitive_gain.baseline_source must be provided, inferred, or unknown (got {bl_src})")
    bl_text = str(raw_cg.get("baseline_assumption") or default_baseline).strip()
    next_gap = str(raw_cg.get("next_step_gap") or "").strip()

    ext_gap = raw_cg.get("external_research_gap_pts")
    if ext_gap is not None:
        ext_gap = round(_num(ext_gap, 0.0, 100.0, "cognitive_gain.external_research_gap_pts"), 1)

    reached_raw = raw_cg.get("reached_rung")
    if reached_raw is None or str(reached_raw).strip() == "":
        v_st = "not_applicable" if target_rung == "N/A" else ("unknown_baseline" if bl_src == "unknown" else "unverified_omitted")
        return {
            "status": "unassessed",
            "verification_status": v_st,
            "baseline_assumption": bl_text,
            "baseline_source": bl_src,
            "target_rung": target_rung,
            "declared_rung": None,
            "reached_rung": None,
            "gap_steps": None,
            "next_step_gap": next_gap,
            "external_research_gap_pts": ext_gap,
            "evidence": {},
            "evidence_audit": {
                "status": v_st,
                "source_checked": bool(source_text),
                "downgraded": False,
                "downgrade_reasons": [],
                "verified_quotes": [],
                "unverified_quotes": [],
            },
            "caps_applied": [],
        }

    declared_rung = str(reached_raw).strip().upper()
    if declared_rung == "NA":
        declared_rung = "N/A"
    _need(declared_rung in ("B", "I", "R", "D", "N/A"), f"cognitive_gain.reached_rung must be one of B, I, R, D, N/A (got {declared_rung})")

    # Parse P0-1 evidence bundle (accepts cognitive_gain.evidence dict or top-level aliases)
    ev_raw = raw_cg.get("evidence") if isinstance(raw_cg.get("evidence"), dict) else {}
    def _ev_str(k):
        return str(ev_raw.get(k) if ev_raw.get(k) is not None else raw_cg.get(k) or "").strip()

    ev_clean = {
        "mechanism_quote": _ev_str("mechanism_quote"),
        "alternative_ruled_out": _ev_str("alternative_ruled_out"),
        "decision_quote": _ev_str("decision_quote"),
        "alternative_option": _ev_str("alternative_option"),
        "reversal_condition": _ev_str("reversal_condition"),
    }
    ev_clean = {k: v for k, v in ev_clean.items() if v}

    verified_quotes = []
    unverified_quotes = []
    downgrade_reasons = []

    def _check_quote(field_name, label_zh, label_en):
        q = ev_clean.get(field_name, "")
        present, ver = _quote_in_source(q, source_text)
        if not present:
            return False, (f"missing {label_en}" if is_en else f"缺少{label_zh}")
        if ver is False:
            unverified_quotes.append(q)
            return False, (f"{label_en} not found verbatim in draft" if is_en else f"{label_zh}未在正文命中")
        if ver is True:
            verified_quotes.append(q)
        return True, ""

    r_missing = []
    mq_ok, mq_msg = _check_quote("mechanism_quote", "归因机制原句", "mechanism_quote")
    if not mq_ok:
        r_missing.append(mq_msg)
    if len(_norm_quote_text(ev_clean.get("alternative_ruled_out", ""))) < 3:
        r_missing.append("missing alternative_ruled_out" if is_en else "缺少排除的替代解释")
    r_ok = (len(r_missing) == 0)

    d_missing = []
    dq_ok, dq_msg = _check_quote("decision_quote", "决策取舍原句", "decision_quote")
    if not dq_ok:
        d_missing.append(dq_msg)
    if len(_norm_quote_text(ev_clean.get("alternative_option", ""))) < 2:
        d_missing.append("missing alternative_option" if is_en else "缺少备选动作说明")
    if len(_norm_quote_text(ev_clean.get("reversal_condition", ""))) < 3:
        d_missing.append("missing reversal_condition" if is_en else "缺少改判/反转条件")
    d_ok = (len(d_missing) == 0)

    effective_rung = declared_rung
    if target_rung == "N/A" or declared_rung == "N/A":
        v_st = "not_applicable"
    elif bl_src == "unknown":
        v_st = "unknown_baseline"
    elif declared_rung == "D":
        if r_ok and d_ok:
            v_st = "verified"
        elif r_ok:
            effective_rung = "R"
            v_st = "downgraded"
            miss_s = "; ".join(d_missing) if is_en else "、".join(d_missing)
            downgrade_reasons.append(
                f"Declared Decision rung downgraded to Reasoning ({miss_s})."
                if is_en else
                f"申报「决策层」自动核定为「归因层」（{miss_s}）"
            )
        else:
            effective_rung = "I"
            v_st = "downgraded"
            all_m = r_missing + d_missing
            miss_s = "; ".join(all_m) if is_en else "、".join(all_m)
            downgrade_reasons.append(
                f"Declared Decision rung downgraded to Facts ({miss_s})."
                if is_en else
                f"申报「决策层」自动核定为「事实层」（{miss_s}）"
            )
    elif declared_rung == "R":
        if r_ok:
            v_st = "verified"
        else:
            effective_rung = "I"
            v_st = "downgraded"
            miss_s = "; ".join(r_missing) if is_en else "、".join(r_missing)
            downgrade_reasons.append(
                f"Declared Reasoning rung downgraded to Facts ({miss_s})."
                if is_en else
                f"申报「归因层」自动核定为「事实层」（{miss_s}）"
            )
    else:
        v_st = "verified"

    if target_rung in RUNG_ORDER and effective_rung in RUNG_ORDER:
        gap_steps = max(0, RUNG_ORDER[target_rung] - RUNG_ORDER[effective_rung])
    else:
        gap_steps = 0
    return {
        "status": "assessed",
        "verification_status": v_st,
        "baseline_assumption": bl_text,
        "baseline_source": bl_src,
        "target_rung": target_rung,
        "declared_rung": declared_rung,
        "reached_rung": effective_rung,
        "gap_steps": gap_steps,
        "next_step_gap": next_gap,
        "external_research_gap_pts": ext_gap,
        "evidence": ev_clean,
        "evidence_audit": {
            "status": v_st,
            "source_checked": bool(source_text),
            "r_evidence_ok": r_ok,
            "d_evidence_ok": d_ok,
            "downgraded": bool(effective_rung != declared_rung),
            "downgrade_reasons": downgrade_reasons,
            "verified_quotes": verified_quotes,
            "unverified_quotes": unverified_quotes,
        },
        "caps_applied": [],
    }


def apply_cognitive_rung_caps(content_dict, cognitive_gain, *, scenario="decision", disabled_items=None, question_ledger=None, lang="zh"):
    """Apply v2.7.0 BARS rung caps + P0-1 Strategy B unverified cap + P0-2 overclaimed/unsupported critical question gate."""
    c_out = dict(content_dict)
    cg = dict(cognitive_gain or {})
    cg["caps_applied"] = list(cg.get("caps_applied") or [])
    ev_audit = dict(cg.get("evidence_audit") or {})
    ev_audit["downgrade_reasons"] = list(ev_audit.get("downgrade_reasons") or [])
    cg["evidence_audit"] = ev_audit
    dis_set = set(disabled_items or ())
    is_en = (lang == "en")
    meta_map = RUNG_META_EN if is_en else RUNG_META

    if cg.get("target_rung") == "N/A" or cg.get("verification_status") == "not_applicable":
        return c_out, cg

    # Explicit honest baseline_source == "unknown" -> exempt from subjective cap, keep unverified badge
    if cg.get("baseline_source") == "unknown" or cg.get("verification_status") == "unknown_baseline":
        cg["verification_status"] = "unknown_baseline"
        ev_audit["status"] = "unknown_baseline"
        return c_out, cg

    all_caps_cfg = (scoring_mod.SCORING_CONFIG.get("C_content") or {}).get("cognitive_rung_caps") or {}

    # P0-2: Critical question overclaimed / unsupported hard gate (cannot hold Decision rung!)
    ql = question_ledger if isinstance(question_ledger, dict) else {}
    over_ids = list(ql.get("overclaimed_critical") or [])
    unsup_ids = list(ql.get("unsupported_critical") or [])
    if cg.get("status") == "assessed" and cg.get("reached_rung") == "D" and (over_ids or unsup_ids):
        r_ok = bool(ev_audit.get("r_evidence_ok"))
        new_rung = "R" if (r_ok and not over_ids) else ("R" if r_ok else "I")
        # If any critical question is overclaimed without verified reasoning, cap to I; even with R, never D
        if over_ids and not r_ok:
            new_rung = "I"
        cg["reached_rung"] = new_rung
        cg["verification_status"] = "downgraded"
        ev_audit["status"] = "downgraded"
        ev_audit["downgraded"] = True
        if cg.get("target_rung") in RUNG_ORDER:
            cg["gap_steps"] = max(0, RUNG_ORDER[cg["target_rung"]] - RUNG_ORDER[new_rung])
        new_lbl = meta_map[new_rung][0]
        if over_ids:
            ids_s = ", ".join(over_ids)
            ev_audit["downgrade_reasons"].append(
                f"Critical question(s) overclaimed ({ids_s}); Decision rung blocked -> capped at {new_lbl}."
                if is_en else
                f"核心问题存在结论越界（{ids_s}），不得核定为「决策层」→ 核定为「{new_lbl}」"
            )
        if unsup_ids:
            ids_s = ", ".join(unsup_ids)
            ev_audit["downgrade_reasons"].append(
                f"Critical question(s) unsupported ({ids_s}); Decision rung blocked -> capped at {new_lbl}."
                if is_en else
                f"核心问题证据不足（{ids_s}），不得核定为「决策层」→ 核定为「{new_lbl}」"
            )

    # Strategy B: omitted cognitive_gain on ladder-bearing scenarios -> conservative cap + unverified badge
    if cg.get("status") != "assessed" or cg.get("reached_rung") not in RUNG_ORDER:
        unver_cfg = (all_caps_cfg.get("unverified_conservative_caps") or {}).get(scenario) or {}
        cg["verification_status"] = "unverified_omitted"
        ev_audit["status"] = "unverified_omitted"
        for field, cap_val in unver_cfg.items():
            if field in dis_set or field not in c_out or c_out[field] is None:
                continue
            cap_f = float(cap_val)
            before = float(c_out[field])
            if before > cap_f + 1e-9:
                c_out[field] = cap_f
                f_label = (
                    ("Judgment Clarity" if field == "s_judgment" else "Insight Depth")
                    if is_en else
                    ("判断清晰度" if field == "s_judgment" else "启发深度")
                )
                reason = (
                    f"Cognitive ladder omitted (unverified); conservative cap applied to {f_label} {before:.1f} -> {cap_f:.1f} (provide grounded cognitive_gain or declare baseline_source='unknown')."
                    if is_en else
                    f"未提供认知跃迁与取证记录（阶梯未核验），{f_label}保守封顶 {before:.1f} → {cap_f:.1f}（补齐取证记录或显式声明起点未知后解除）"
                )
                cg["caps_applied"].append({
                    "field": field,
                    "before": round(before, 2),
                    "cap": cap_f,
                    "after": cap_f,
                    "reached_rung": None,
                    "target_rung": cg.get("target_rung"),
                    "reason": reason,
                })
        return c_out, cg

    target = cg.get("target_rung")
    reached = cg.get("reached_rung")
    if target in RUNG_ORDER and RUNG_ORDER[reached] >= RUNG_ORDER[target]:
        return c_out, cg

    caps_cfg = all_caps_cfg.get(scenario) or {}
    r_lbl = meta_map[reached][0]
    t_lbl = meta_map.get(target, (target, ""))[0]
    downgrade_note = ""
    if ev_audit.get("downgraded") and cg.get("declared_rung") in meta_map:
        d_lbl = meta_map[cg["declared_rung"]][0]
        downgrade_note = (
            f" (downgraded from declared {d_lbl} due to missing/unverified proof)"
            if is_en else
            f"（原申报「{d_lbl}」因取证缺口或结论越界降级核定）"
        )

    for field, rung_map in caps_cfg.items():
        if field in dis_set or field not in c_out or c_out[field] is None:
            continue
        if reached not in rung_map:
            continue
        cap_val = float(rung_map[reached])
        before = float(c_out[field])
        if before > cap_val + 1e-9:
            c_out[field] = cap_val
            f_label = (
                ("Judgment Clarity" if field == "s_judgment" else "Insight Depth")
                if is_en else
                ("判断清晰度" if field == "s_judgment" else "启发深度")
            )
            reason = (
                f"Cognitive ladder verified at {r_lbl}{downgrade_note}, below target {t_lbl}; capped {f_label} {before:.1f} -> {cap_val:.1f}."
                if is_en else
                f"认知跃迁核定为「{r_lbl}」{downgrade_note}，未达目标「{t_lbl}」；{f_label}阶梯封顶 {before:.1f} → {cap_val:.1f}"
            )
            cg["caps_applied"].append({
                "field": field,
                "before": round(before, 2),
                "cap": cap_val,
                "after": cap_val,
                "reached_rung": reached,
                "target_rung": target,
                "reason": reason,
            })
    return c_out, cg


def build_spot_check_template(scenario="decision", sub_scenario=None, *, lang="zh"):
    """Generate a lightweight 2-3 question I / R-variant / D blind-reader spot-check packet (M4)."""
    is_en = (lang == "en")
    target = "N/A" if scenario in ("execution", "aesthetic") else "R" if scenario == "comprehension" else "D"
    items = [
        {
            "id": "I_fact",
            "tier": "I",
            "critical": True,
            "question": (
                "What are the core numbers, denominators, and scope limits stated in the draft?"
                if is_en else
                "正文中核心数据、分母口径与适用范围边界分别是什么？（请按正文原意作答，勿靠猜测补齐）"
            ),
            "status": None,
            "reader_answer_quote": "",
            "rationale": "",
        },
        {
            "id": "R_variant",
            "tier": "R",
            "critical": True,
            "question": (
                (
                    "Condition-shift check: if the key confounding variable is held constant (e.g., each account's total budget stays fixed, or group base stays equal), does the main conclusion reverse? Why?"
                    if sub_scenario in ("biz_data_analysis", "ab_experiment") else
                    "Condition-shift check: if the key driver or total baseline changes (replace one number/condition), how does the explanation shift?"
                )
                if is_en else
                (
                    "换条件推演题：若把文中可能造成混杂的关键变量固定不变（如每户总预算不变，或各组样本基数同步不变），核心结论是否会反转？请说明理由。"
                    if sub_scenario in ("biz_data_analysis", "ab_experiment") else
                    "换条件推演题：若把文中关键基数或前置条件改动一项（如总量同步变化），结论应如何拆解、是否仍然成立？"
                )
            ),
            "status": None,
            "reader_answer_quote": "",
            "rationale": "",
        },
    ]
    if target == "D":
        items.append({
            "id": "D_choice",
            "tier": "D",
            "critical": True,
            "question": (
                "Under limited time/resources, what action should be taken first, and what specific evidence would reverse that choice?"
                if is_en else
                "在人力/时间受限时，下一步应优先执行哪项动作？看到什么具体证据时应立刻推翻或暂停该决策？"
            ),
            "status": None,
            "reader_answer_quote": "",
            "rationale": "",
        })
    return {
        "schema": "wordtax_spot_check_v1",
        "scenario": scenario,
        "sub_scenario": sub_scenario,
        "target_rung": target,
        "instructions": (
            "Hand ONLY the draft and the `question` fields to an isolated reader agent (no author intent, no expected answers, no scores). Record verbatim `reader_answer_quote` and grade each status as met / partial / failed / unassessed."
            if is_en else
            "仅将脱敏原稿与下方 `question` 交给独立隔离读者（不透传作者意图、标准答案或分数）；逐题记录原话 `reader_answer_quote` 并按 met / partial / failed / unassessed 判定。"
        ),
        "reader_context": "",
        "items": items,
    }


def apply_spot_check(value_model, spot_check, *, lang="zh"):
    """Attach M4 3-tier blind spot-check outcome to a Lite value_model with Strict-parity veto."""
    _need(isinstance(spot_check, dict), "spot_check must be a JSON object")
    raw_items = spot_check.get("items")
    _need(isinstance(raw_items, list) and len(raw_items) >= 1, "spot_check.items must be a non-empty list")
    is_en = (lang == "en")
    allowed_statuses = {"met", "partial", "failed", "unassessed"}
    allowed_tiers = {"I", "R", "D"}
    norm_items = []
    gaps = []
    crit_total = 0
    crit_met = 0
    met_total = 0
    crit_blocked = False
    crit_pending = False

    for idx, it in enumerate(raw_items, 1):
        _need(isinstance(it, dict), f"spot_check.items[{idx}] must be an object")
        iid = str(it.get("id") or f"Q{idx}").strip()
        tier = str(it.get("tier") or "I").strip().upper()
        _need(tier in allowed_tiers, f"spot_check item {iid} tier must be I, R, or D")
        critical = bool(it.get("critical", True))
        question = str(it.get("question") or "").strip()
        _need(bool(question), f"spot_check item {iid} requires a non-empty question")
        st = str(it.get("status") or "").strip().lower()
        _need(st in allowed_statuses, f"spot_check item {iid} status must be one of met, partial, failed, unassessed")
        quote = str(it.get("reader_answer_quote") or it.get("quote") or "").strip()
        rationale = str(it.get("rationale") or "").strip()
        if st != "unassessed":
            _need(bool(quote), f"spot_check item {iid} requires verbatim reader_answer_quote")
        if critical:
            crit_total += 1
            if st == "met":
                crit_met += 1
            elif st in ("failed", "partial"):
                crit_blocked = True
            elif st == "unassessed":
                crit_pending = True
        if st == "met":
            met_total += 1
        else:
            gaps.append({
                "id": iid,
                "tier": tier,
                "critical": critical,
                "question": question,
                "status": st,
                "quote": quote,
                "rationale": rationale,
            })
        norm_items.append({
            "id": iid,
            "tier": tier,
            "critical": critical,
            "question": question,
            "status": st,
            "quote": quote,
            "rationale": rationale,
        })

    if crit_blocked:
        status = "blocked"
    elif crit_pending:
        status = "pending"
    elif gaps:
        status = "gaps"
    else:
        status = "met"

    outcome = {
        "status": status,
        "source": "lite_spot_check",
        "reader_context": str(spot_check.get("reader_context") or "").strip() or None,
        "critical_met": crit_met,
        "critical_total": crit_total,
        "met": met_total,
        "total": len(norm_items),
        "gaps": gaps,
        "items": norm_items,
    }
    value_model["reader_outcome"] = outcome
    if status == "blocked":
        label = "Hold Publication" if is_en else "暂缓发布"
        summary = (
            f"Blind spot-check blocked release (critical {crit_met}/{crit_total} passed): fix reader misunderstandings before publishing."
            if is_en else
            f"轻量盲读抽查未通过（关键题 {crit_met}/{crit_total}）：读者原答存在误解或漏判，请先修复再发布。"
        )
        value_model["band_action"] = label
        value_model["band_summary"] = summary
        value_model["formal_score"] = None
        value_model["spot_check_blocked"] = True
        value_model["diagnosis"] = {"primary": "truth_gate", "label": label, "summary": summary}
    elif status == "pending":
        label = "Spot-Check Pending" if is_en else "盲读待评"
        summary = (
            f"Blind spot-check incomplete (critical {crit_met}/{crit_total}): finish unassessed critical checks before release."
            if is_en else
            f"轻量盲读抽查尚未完成（关键题 {crit_met}/{crit_total}）：请补齐待测关键题后再做发布决定。"
        )
        value_model["band_action"] = label
        value_model["band_summary"] = summary
        value_model["formal_score"] = None
        value_model["spot_check_blocked"] = True
    else:
        value_model["formal_score"] = value_model["scores"]["V"]
        value_model["spot_check_blocked"] = False
    return value_model


def compute_ceilings(scores, prescriptions=None, custom=None, cognitive_gain=None):
    """Exact algebraic ceiling decomposition; v2.6 supports splitting locked external-research gap vs editable existing-material derivation gap."""
    c = int(scores["C"])
    v = int(scores["V"])
    res_max = float(scores.get("C_research_max", 28.0))
    c_res = float(scores.get("C_research", res_max))
    research_gap = round(max(0.0, res_max - c_res), 1)
    ext_gap_raw = None
    if isinstance(cognitive_gain, dict) and cognitive_gain.get("external_research_gap_pts") is not None:
        ext_gap_raw = cognitive_gain.get("external_research_gap_pts")
    elif isinstance(custom, dict):
        if custom.get("external_research_gap_pts") is not None:
            ext_gap_raw = custom.get("external_research_gap_pts")
        elif custom.get("locked_external_gap") is not None:
            ext_gap_raw = custom.get("locked_external_gap")

    if ext_gap_raw is not None:
        locked_external_gap = round(max(0.0, min(max(0.0, 100.0 - c), float(ext_gap_raw))), 1)
        derivation_editable_gap = round(max(0.0, research_gap - locked_external_gap), 1)
        rewrite_cap = int(round(max(0.0, min(100.0, 100.0 - locked_external_gap))))
        rewrite_cap = max(c, rewrite_cap)
        gap_mode = "split"
    else:
        locked_external_gap = research_gap
        derivation_editable_gap = 0.0
        rewrite_cap = int(scores.get("rewrite_cap", round(max(0.0, min(100.0, 100.0 - research_gap)))))
        rewrite_cap = max(c, rewrite_cap)
        gap_mode = "legacy_research"

    rxs = prescriptions or []
    has_research_tag = any(
        str(rx.get("track") or "").strip().lower() in ("research", "study", "investigation", "r")
        for rx in rxs
    )
    return {
        "c_research": round(c_res, 2),
        "research_max": res_max,
        "research_gap": research_gap,
        "locked_external_gap": locked_external_gap,
        "derivation_editable_gap": derivation_editable_gap,
        "gap_mode": gap_mode,
        "rewrite_cap": rewrite_cap,
        "rewrite_v_cap": rewrite_cap,
        "rewrite_gain": max(0, rewrite_cap - v),
        "editable_content_gap": max(0, rewrite_cap - c),
        "word_tax_gap": max(0, c - v),
        "has_explicit_research": has_research_tag,
    }


def evaluate(assessment, profile_cfg, scoring_mod, profile_name, *,
             require_probes=True, critical_failure=False, lang="zh",
             source_text=None, ablation_verdict=None, audience="peer",
             scenario=None, sub_scenario=None, sub_scenario_label=None,
             content_weights=None, conditional_active=None, cognitive_target=None,
             scan=None):
    """Validate, enforce Probe-to-Cap + Cognitive Rung Caps + v2.6.1 First-Screen Deterministic Gates, and compute value_model."""
    active_scenario = scenario or (assessment.get("scenario") if isinstance(assessment, dict) else None) or "decision"
    cw_preview = scoring_mod.get_content_weights(
        scenario=active_scenario, custom_weights=content_weights, conditional_active=conditional_active
    )
    dis_items = set(cw_preview["disabled_items"])
    eff_units = None
    if isinstance(scan, dict) and scan.get("effective_units") is not None:
        eff_units = float(scan["effective_units"])
    elif isinstance(source_text, str) and len(source_text.strip()) >= 40:
        eff_units = _estimate_effective_units(source_text)
    clean = validate_assessment(
        assessment, require_probes=require_probes, critical_failure=critical_failure,
        lang=lang, scenario=active_scenario, disabled_items=dis_items,
        profile=profile_name or "functional", audience=audience,
        effective_units=eff_units,
    )
    cognitive_gain = validate_cognitive_gain(
        assessment.get("cognitive_gain") if isinstance(assessment, dict) else None,
        scenario=active_scenario, cognitive_target=cognitive_target, source_text=source_text, lang=lang,
    )
    raw_ql = None
    if isinstance(assessment, dict):
        raw_ql = assessment.get("question_ledger")
        if raw_ql is None and isinstance(assessment.get("cognitive_gain"), dict):
            raw_ql = assessment["cognitive_gain"].get("question_ledger")
    question_ledger = validate_question_ledger(raw_ql, source_text=source_text, lang=lang)
    c_raw = clean["content"]
    r_raw = clean["readability"]
    c, r, probe_audit = v2_probes.apply_probe_caps(
        c_raw, r_raw, clean["probes"], source_text=source_text, lang=lang,
        ablation_verdict=ablation_verdict,
        scenario=active_scenario, disabled_items=dis_items,
    )
    c, cognitive_gain = apply_cognitive_rung_caps(
        c, cognitive_gain, scenario=active_scenario, disabled_items=dis_items,
        question_ledger=question_ledger, lang=lang,
    )
    # v2.6.1: deterministic first-screen anti-gaming caps driven by static scan signals
    first_screen_caps = []
    scan_density = (scan or {}).get("density") if isinstance(scan, dict) else None
    if isinstance(scan_density, dict) and profile_name != "literary":
        is_en_flag = (lang == "en")
        if scan_density.get("opening_undefined_jargon_alert"):
            old_lh = float(r["E1"]["lead_hit"])
            if old_lh > 0.50 + 1e-9:
                r["E1"]["lead_hit"] = 0.50
                hits_s = ", ".join((scan_density.get("opening_undefined_jargon_hits") or [])[:4])
                first_screen_caps.append({
                    "field": "E1.lead_hit", "before": round(old_lh, 2), "after": 0.50,
                    "reason": (
                        f"Opening summary uses undefined shorthand/acronyms ({hits_s}); capped lead_hit {old_lh:.2f} -> 0.50."
                        if is_en_flag else
                        f"首屏摘要出现未定义内部代号/缩写（{hits_s}）；开头结论自动封顶 {old_lh:.2f} → 0.50"
                    ),
                })
        if scan_density.get("first_screen_visual_overload"):
            old_lh = float(r["E1"]["lead_hit"])
            if old_lh > 0.70 + 1e-9:
                r["E1"]["lead_hit"] = 0.70
                first_screen_caps.append({
                    "field": "E1.lead_hit", "before": round(old_lh, 2), "after": 0.70,
                    "reason": (
                        f"First-screen whiteboard overload ({scan_density.get('opening_whiteboards', 0)} whiteboard(s) in opening); capped lead_hit {old_lh:.2f} -> 0.70."
                        if is_en_flag else
                        f"首屏堆叠大画板（开篇区 {scan_density.get('opening_whiteboards', 0)} 张）；开头结论自动封顶 {old_lh:.2f} → 0.70"
                    ),
                })
            old_sl = float(r["E3"]["s_layout"])
            if old_sl > 0.65 + 1e-9:
                r["E3"]["s_layout"] = 0.65
                first_screen_caps.append({
                    "field": "E3.s_layout", "before": round(old_sl, 2), "after": 0.65,
                    "reason": (
                        f"First-screen whiteboard overload; capped layout density {old_sl:.2f} -> 0.65."
                        if is_en_flag else
                        f"首屏画板过载导致版面拥堵；版面密度自动封顶 {old_sl:.2f} → 0.65"
                    ),
                })
    if first_screen_caps:
        probe_audit = dict(probe_audit or {})
        probe_audit["first_screen_caps"] = first_screen_caps
    clean["content"] = c
    clean["readability"] = r
    weights = {
        "E1": float(profile_cfg.get("E1_weight", 0.28)),
        "E2": float(profile_cfg.get("E2_weight", 0.24)),
        "E3": float(profile_cfg.get("E3_weight", 0.28)),
        "E4": float(profile_cfg.get("E4_weight", 0.20)),
    }
    exempt_wall = bool(profile_cfg.get("exempt_wall_penalty", False))
    exempt_trace = bool(profile_cfg.get("exempt_trace", False))

    n_overclaimed = len(question_ledger.get("overclaimed_critical") or [])
    f_left_val = r["E3"].get("f_left_edge")
    if f_left_val is None and isinstance(scan, dict) and scan.get("f_left_edge") is not None:
        f_left_val = scan.get("f_left_edge")
    doc_chars_val = scan.get("total_chars") if isinstance(scan, dict) and scan.get("total_chars") is not None else None
    scores = scoring_mod.compute_value_score(
        cov_req=c["cov_req"], r_dry=c["r_dry"],
        r_claim=c["r_claim"], r_numeric=c["r_numeric"], r_boundary=c["r_boundary"],
        s_judgment=c["s_judgment"], s_action=c["s_action"], s_insight=c["s_insight"],
        truth_gate=c["truth_gate"],
        flaws_local=c.get("flaws_local", 0),
        flaws_core=c.get("flaws_core", 0),
        flaws_fabricated=c.get("flaws_fabricated", 0),
        lead_hit=r["E1"]["lead_hit"], roadmap_preview=r["E1"]["roadmap_preview"], heading_nav=r["E1"]["heading_nav"],
        r_uniform=r["E2"]["r_uniform"], r_coherence=r["E2"]["r_coherence"], r_one_job=r["E2"]["r_one_job"],
        r_wall=r["E3"]["r_wall"], s_anchor=r["E3"]["s_anchor"],
        s_layout=r["E3"]["s_layout"], s_page=r["E3"]["s_page"],
        r_example_sub=r["E4"]["r_example_sub"], s_purity=r["E4"]["s_purity"],
        r_term=r["E4"]["r_term"],
        profile_weights=weights,
        exempt_wall_penalty=exempt_wall,
        exempt_trace=exempt_trace,
        scenario=active_scenario,
        content_weights=content_weights,
        conditional_active=conditional_active,
        verified_rung=cognitive_gain.get("reached_rung"),
        verification_status=cognitive_gain.get("verification_status"),
        overclaimed_critical=n_overclaimed,
        f_left_edge=f_left_val,
        profile=profile_name,
        doc_chars=doc_chars_val,
    )
    scores, probe_audit = v2_probes.apply_compound_score_caps(
        scores, clean["probes"], probe_audit, lang=lang, scenario=active_scenario,
    )
    roi = scoring_mod.rank_rewrite_roi(scores, profile_weights=weights, lang=lang)
    band_map = BAND_META_EN if lang == "en" else BAND_META
    band_action, band_summary = band_map[scores["band"]]
    if c.get("flaws_fabricated", 0) >= 1 or c.get("flaws_core", 0) >= 5:
        scores["band"] = "critical"
        band_action = (
            "Hold Publication (Fabricated / Severe Flaws)"
            if lang == "en" else
            "拒绝发布（存在伪造或严重硬伤）"
        )
        band_summary = (
            "Draft contains fabricated facts or >=5 core flaws; publication is strictly blocked even though a non-zero ranking gradient is preserved."
            if lang == "en" else
            "正文存在根基伪造或 ≥5 处核心硬伤，强制拦截发布（仅保留个位数连续梯度用于排序与训练）。"
        )
    elif n_overclaimed >= 1:
        band_action = "Hold Publication (Overclaimed)" if lang == "en" else "暂缓发布（结论越界）"
        band_summary = (
            "At least one critical question is overclaimed; resolve unsupported jumps before publishing."
            if lang == "en" else
            "关键核心问题存在结论越界，须先补齐证据或收敛结论后再发布"
        )
    elif cognitive_gain.get("verification_status") == "unverified_omitted" and scores["band"] == "excellent":
        band_action = "Pending Ladder Verification" if lang == "en" else "待补阶梯核验"
        band_summary = (
            "Cognitive transition record omitted under Strategy B; supply grounded evidence or declare unknown baseline before green-lighting."
            if lang == "en" else
            "策略 B 下漏填认知跃迁与取证记录，补齐原文取证或显式声明起点未知后方可放行"
        )
    diagnosis = diagnose_bottleneck(scores, lang=lang)
    prof_label = PROFILE_LABELS_EN.get(profile_name, profile_name) if lang == "en" else profile_cfg.get("label", profile_name)
    routed_probes_meta = v2_probes.route_probes(profile=profile_name, scenario=active_scenario, lang=lang)
    active_probe_ids = {p["id"] for p in routed_probes_meta["active"]}
    active_probes_list = [p for p in clean["probes"] if p["id"] in active_probe_ids]
    result = {
        "reader_outcome": {"status": "unmeasured", "source": None, "critical_met": None,
                           "critical_total": None, "met": None, "total": None, "gaps": []},
        "formula_name": "WordTax Formula" if lang == "en" else "WordTax 表达税公式",
        "model": "Final Score = round(Content Score x Readability Rate)" if lang == "en" else "实际得分 = round(内容分 × 读懂率)",
        "lang": lang,
        "version": MODEL_VERSION,
        "profile": profile_name, "audience": audience,
        "profile_label": prof_label,
        "scenario": scores["scenario"],
        "sub_scenario": sub_scenario or assessment.get("sub_scenario"),
        "sub_scenario_label": sub_scenario_label,
        "content_weights": scores["content_weights"],
        "item_status": scores["item_status"],
        "disabled_items": scores["disabled_items"],
        "disabled_probes": routed_probes_meta["disabled_core"],
        "conditional_decisions": conditional_active or {},
        "profile_weights": weights,
        "exemptions": {
            "exempt_wall_penalty": exempt_wall,
            "exempt_trace": exempt_trace,
        },
        "scores": scores,
        "diagnosis": diagnosis,
        "band_action": band_action,
        "band_summary": band_summary,
        "rewrite_roi": roi,
        "probes": active_probes_list,
        "probe_audit": probe_audit,
        "cognitive_gain": cognitive_gain,
        "question_ledger": question_ledger,
        "inputs": clean,
    }
    for opt_key in ("prescriptions", "metric_notes", "visual_checks", "scope_limits", "executive_summary"):
        if isinstance(assessment.get(opt_key), (list, dict)) and assessment.get(opt_key):
            result[opt_key] = assessment[opt_key]
    ceilings = compute_ceilings(
        scores,
        prescriptions=result.get("prescriptions"),
        custom=assessment.get("ceilings"),
        cognitive_gain=cognitive_gain,
    )
    result["ceilings"] = ceilings
    if ceilings.get("gap_mode") == "split":
        scores["rewrite_cap"] = ceilings["rewrite_cap"]
        scores["rewrite_gain"] = ceilings["rewrite_gain"]
    return result


def content_parts(s, lang="zh"):
    if s.get("content_model") == "nested_ladder_v3" or "C_facts_max" in s:
        labels = ("Facts", "Mechanism", "Action") if lang == "en" else ("事实层", "机制层", "行动层")
        return " · ".join(
            f"{label} {s[k]:g}/{s[k + '_max']:g}"
            for label, k in zip(labels, ("C_facts", "C_reasoning", "C_action"))
            if s.get(k + "_max", 0) > 0
        )
    labels = ("Research", "Conciseness", "Rigor", "Decision") if lang == "en" else ("研究价值", "凝练", "严谨", "决策")
    return " · ".join(f"{label} {s[k]:g}/{s[k + '_max']:g}" for label, k in
                      zip(labels, ("C_research", "C_lean", "C_rigor", "C_decision")) if s[k + "_max"] > 0)


def describe_v2(value_model):
    """Return (tier, result_description, reading_description) for report & grade metadata."""
    s = value_model["scores"]
    diag = value_model.get("diagnosis") or diagnose_bottleneck(s)
    tier = f"{value_model['band_action']} · {diag['label']}（内容分 {s['C']} × 读懂率 {s['E']}%）"
    g_pur_pct = round(float(s.get("G_purity", 1.0)) * 100.0, 1)
    g_tru_pct = round(float(s.get("G_trust", 1.0)) * 100.0, 1)
    over_part = f" + 越界 {s.get('overclaimed_critical', 0)} 条" if int(s.get("overclaimed_critical", 0)) > 0 else ""
    result_desc = (f"内容分 {s['C']}/100（{content_parts(s)} · 改稿上限 {s['rewrite_cap']} · "
                   f"信噪比纯度 ×{g_pur_pct:g}% · 可信度 ×{g_tru_pct:g}%{over_part}）")
    reading_desc = (f"读懂率 {s['E']}%（表达税 −{s['tax']} 分；"
                    f"入口 {s['E1']}% · 结构 {s['E2']}% · 版面 {s['E3']}% · 文字 {s['E4']}%）")
    return tier, result_desc, reading_desc


def compare_revision(prev_scan, new_scan, prev_scores=None, new_scores=None, *,
                     prev_style=None, new_style=None, max_budget_ratio=1.05,
                     prev_content=None, new_content=None, new_external_evidence=False,
                     new_derivation_from_existing=False, derivation_evidence="",
                     prev_cognitive_gain=None, new_cognitive_gain=None,
                     prev_text=None, new_text=None, spot_check_passed=False,
                     prev_spot_check=None, new_spot_check=None,
                     lang="zh"):
    """Compare baseline vs revised drafts on word budget, density, Score/1k, style, surface-jump, anti-double-counting, and per-question regression (v2.7.0)."""
    is_en = (lang == "en")
    prev_chars = int((prev_scan or {}).get("total_chars") or 0)
    new_chars = int((new_scan or {}).get("total_chars") or 0)
    delta_chars = new_chars - prev_chars
    char_ratio = round(new_chars / prev_chars, 4) if prev_chars > 0 else None
    over_word_budget = bool(prev_chars >= 300 and char_ratio is not None and char_ratio > max_budget_ratio)

    prev_d = (prev_scan or {}).get("density") or {}
    new_d = (new_scan or {}).get("density") or {}
    prev_tbl = int(prev_d.get("table_chars") or 0)
    new_tbl = int(new_d.get("table_chars") or 0)
    prev_avg_p = float(prev_d.get("avg_prose_chars") or 0.0)
    new_avg_p = float(new_d.get("avg_prose_chars") or 0.0)

    score_delta = None
    v_per_kchar_before = None
    v_per_kchar_after = None
    if prev_scores and new_scores:
        def _clean_delta(a, b):
            d = round(float(a) - float(b), 2)
            return int(d) if float(d).is_integer() else d
        score_delta = {
            "delta_C": _clean_delta(new_scores["C"], prev_scores["C"]),
            "delta_E": _clean_delta(new_scores["E"], prev_scores["E"]),
            "delta_V": _clean_delta(new_scores["V"], prev_scores["V"]),
            "delta_tax": _clean_delta(new_scores["tax"], prev_scores["tax"]),
        }
        if prev_chars > 0:
            v_per_kchar_before = round(prev_scores["V"] / (prev_chars / 1000.0), 2)
        if new_chars > 0:
            v_per_kchar_after = round(new_scores["V"] / (new_chars / 1000.0), 2)

    style_warnings = []
    style_regression = False
    table_craft_regression = False
    heading_bloat_regression = False
    sheet_loss_regression = False
    html5_loss_regression = False
    toc_numbering_regression = False
    if prev_style and new_style:
        prev_colors = int(((prev_style.get("text_color_spans") or {}).get("total")) or 0)
        new_colors = int(((new_style.get("text_color_spans") or {}).get("total")) or 0)
        if prev_colors >= 10 and new_colors < prev_colors * 0.30:
            style_regression = True
            style_warnings.append(
                f"Visual color anchors dropped sharply: {prev_colors} -> {new_colors} spans (risk of layout regression)."
                if is_en else
                f"语义颜色标识严重流失：原稿 {prev_colors} 处 → 修订版 {new_colors} 处（未保留原稿语义色系统，版面实页表现存在退化风险）"
            )
        prev_sp = int(prev_style.get("empty_p_spacers") or 0)
        new_sp = int(new_style.get("empty_p_spacers") or 0)
        if prev_sp >= 8 and new_sp == 0:
            style_regression = True
            style_warnings.append(
                f"Breathing-room spacers dropped to zero: {prev_sp} -> 0 (sections may appear cramped)."
                if is_en else
                f"空行留白清零：原稿 {prev_sp} 处 → 修订版 0 处（模块上下紧贴易致页面过密）"
            )
        # v2.4.5: Table Craft Preservation Gate (vertical-align middle, right-aligned numbers, heatmap gradients)
        p_tc = prev_style.get("table_craft") or {}
        n_tc = new_style.get("table_craft") or {}
        if p_tc and n_tc:
            p_mid, n_mid = float(p_tc.get("middle_ratio") or 0.0), float(n_tc.get("middle_ratio") or 0.0)
            if p_mid >= 0.50 and n_mid < p_mid * 0.40:
                style_regression = True
                table_craft_regression = True
                style_warnings.append(
                    f"Table vertical-alignment regressed: middle-aligned cells dropped {round(p_mid*100)}% -> {round(n_mid*100)}%."
                    if is_en else
                    f"表格垂直居中工艺退化：原稿 {round(p_mid*100)}% 单元格垂直居中 → 修订版骤降至 {round(n_mid*100)}%（勿推倒丢失原表样式）"
                )
            p_rc, n_rc = int(p_tc.get("right_cells") or 0), int(n_tc.get("right_cells") or 0)
            if p_rc >= 10 and n_rc < p_rc * 0.30:
                style_regression = True
                table_craft_regression = True
                style_warnings.append(
                    f"Numeric right-alignment lost: {p_rc} -> {n_rc} right-aligned table cells."
                    if is_en else
                    f"表格数字右对齐严重流失：原稿 {p_rc} 格数字右对齐 → 修订版仅剩 {n_rc} 格（数值列扫读退化）"
                )
            p_hm, n_hm = int(p_tc.get("heatmap_tables") or 0), int(n_tc.get("heatmap_tables") or 0)
            if p_hm >= 2 and n_hm == 0:
                style_regression = True
                table_craft_regression = True
                style_warnings.append(
                    f"Table heatmap gradients wiped out: {p_hm} -> 0 multi-shade tables."
                    if is_en else
                    f"表格热力底色梯度清零：原稿 {p_hm} 张热力/多色层次表 → 修订版 0 张（请保留原表热力底色）"
                )
        # v2.4.6: Embedded <sheet> preservation gate & Feishu TOC redundant auto-numbering guard
        p_ea = prev_style.get("embedded_assets") or {}
        n_ea = new_style.get("embedded_assets") or {}
        if p_ea and n_ea:
            p_sh, n_sh = int(p_ea.get("sheet_count") or 0), int(n_ea.get("sheet_count") or 0)
            if p_sh >= 1 and n_sh < p_sh * 0.50:
                style_regression = True
                sheet_loss_regression = True
                style_warnings.append(
                    f"Embedded spreadsheets dropped sharply: {p_sh} -> {n_sh} <sheet> blocks (inspect native sheet before deleting)."
                    if is_en else
                    f"内嵌电子表格流失：原稿 {p_sh} 张 <sheet> → 修订版仅剩 {n_sh} 张（Markdown 注释不可见实页表格，未实看禁止删除原内嵌表）"
                )
            p_h5, n_h5 = int(p_ea.get("html5_count") or 0), int(n_ea.get("html5_count") or 0)
            if p_h5 >= 1 and n_h5 < p_h5:
                style_regression = True
                html5_loss_regression = True
                style_warnings.append(
                    f"Interactive HTML5 blocks lost: {p_h5} -> {n_h5} <html5-block> widgets."
                    if is_en else
                    f"交互式 HTML5 卡片流失：原稿 {p_h5} 个 <html5-block> → 修订版仅剩 {n_h5} 个（请保留原交互组件）"
                )
            p_an = int(p_ea.get("auto_numbered_headings") or 0)
            n_an = int(n_ea.get("auto_numbered_headings") or 0)
            n_dan = int(n_ea.get("deep_auto_numbered_headings") or 0)
            if p_an == 0 and (n_dan >= 2 or n_an >= 6):
                toc_numbering_regression = True
                style_warnings.append(
                    f"Redundant TOC auto-numbering added: 0 -> {n_an} headings ({n_dan} at H3-H6), cluttering the narrow Feishu outline sidebar."
                    if is_en else
                    f"飞书目录序号臃肿：原稿无标题序号，修订版新增 {n_an} 处自动编号（含深层 3–4 级 {n_dan} 处），窄目录栏易拥挤截断"
                )

    # v2.4.5: Heading Bloat Regression check
    p_hd = (prev_scan or {}).get("headings") or {}
    n_hd = (new_scan or {}).get("headings") or {}
    p_havg = float(p_hd.get("avg_chars") or 0.0)
    n_havg = float(n_hd.get("avg_chars") or 0.0)
    n_over = int(n_hd.get("overlong_count") or 0)
    if p_havg > 0 and p_havg <= 12.0 and n_havg >= max(16.0, p_havg * 1.6) and n_over >= 3:
        heading_bloat_regression = True
        style_warnings.append(
            f"Headings bloated on rewrite: avg length rose {p_havg:.1f} -> {n_havg:.1f} chars ({n_over} overlong); keep short landmark headings + bold lead sentence."
            if is_en else
            f"小标题冗长退化：均长从 {p_havg:.1f} 字膨胀至 {n_havg:.1f} 字（{n_over} 个超 18 字）；请恢复 4–12 字短路标 + 下方首句加粗结论"
        )

    # Anti-double-counting guardrail for pure rewrites (v2.6: compliant pass-through for genuine existing-data derivation)
    rung_before = (prev_cognitive_gain or {}).get("reached_rung") if isinstance(prev_cognitive_gain, dict) else None
    rung_after = (new_cognitive_gain or {}).get("reached_rung") if isinstance(new_cognitive_gain, dict) else None
    rung_advanced = bool(
        rung_before in RUNG_ORDER and rung_after in RUNG_ORDER
        and RUNG_ORDER[rung_after] > RUNG_ORDER[rung_before]
    )
    deriv_note = str(derivation_evidence or "").strip()
    derivation_valid = bool(new_derivation_from_existing and (rung_advanced or len(deriv_note) >= 6))

    content_halo_checked = bool(prev_content and new_content)
    content_halo_warnings = []
    if new_derivation_from_existing and not derivation_valid and not new_external_evidence:
        content_halo_warnings.append(
            "Derivation exemption rejected: new_derivation_from_existing requires a verified cognitive rung jump (e.g. I -> R) or non-empty derivation_evidence."
            if is_en else
            "原数据新推导放行被拒：声明 new_derivation_from_existing 时，须伴随真实认知阶梯跃迁（如 I → R）或给出具体推导依据（derivation_evidence）"
        )
    if content_halo_checked and not new_external_evidence:
        def _f(d, k):
            v = d.get(k)
            return float(v) if v is not None else None

        p_ins, n_ins = _f(prev_content, "s_insight"), _f(new_content, "s_insight")
        allow_ins = bool(derivation_valid and rung_advanced)
        if p_ins is not None and n_ins is not None and n_ins - p_ins > 1e-6 and not allow_ins:
            content_halo_warnings.append(
                f"Content double-counting alert: Insight Depth (s_insight) rose {p_ins:.1f} -> {n_ins:.1f} without new external evidence or verified rung jump; lock s_insight unchanged during pure readability rewrites."
                if is_en else
                f"内容防重复计奖告警：启发深度上调（{p_ins:.1f} → {n_ins:.1f}）；纯减税改写未新增外部事实或真实认知阶跃时应锁定不变，避免把「写清楚」重复算进内容分"
            )
        p_cov, n_cov = _f(prev_content, "cov_req"), _f(new_content, "cov_req")
        if p_cov is not None and n_cov is not None and (n_cov - p_cov) > 0.04 + 1e-6 and not derivation_valid:
            content_halo_warnings.append(
                f"Content double-counting alert: Answer Coverage (cov_req) rose +{n_cov - p_cov:.2f} ({p_cov:.2f} -> {n_cov:.2f}); confirm missing requirements were added rather than double-counting Entry/Structure polish."
                if is_en else
                f"内容防重复计奖告警：必答覆盖率上调 +{n_cov - p_cov:.2f}（{p_cov:.2f} → {n_cov:.2f}）；请核对是否补齐了实质缺失项，而非把首屏导读/目录（已计入读懂率）重复计分"
            )
        p_clm, n_clm = _f(prev_content, "r_claim"), _f(new_content, "r_claim")
        if p_clm is not None and n_clm is not None and (n_clm - p_clm) > 0.05 + 1e-6:
            content_halo_warnings.append(
                f"Content double-counting alert: Source Backing (r_claim) rose +{n_clm - p_clm:.2f} ({p_clm:.2f} -> {n_clm:.2f}) without new external evidence; link relabeling alone should not heavily inflate Evidence."
                if is_en else
                f"内容防重复计奖告警：出处支持率上调 +{n_clm - p_clm:.2f}（{p_clm:.2f} → {n_clm:.2f}）；未新增外部实测数据时，仅美化链接文案或标注旧资料不宜大幅抬高出处分"
            )
        for key, zh_lbl, en_lbl in (
            ("s_judgment", "判断清晰度 s_judgment", "Judgment Clarity (s_judgment)"),
            ("s_action", "可执行性 s_action", "Actionability (s_action)"),
        ):
            pv, nv = _f(prev_content, key), _f(new_content, key)
            if key == "s_judgment" and derivation_valid:
                continue
            if key == "s_action" and derivation_valid and rung_advanced and rung_after == "D":
                continue
            if pv is not None and nv is not None and (nv - pv) > 0.8 + 1e-6:
                content_halo_warnings.append(
                    f"Content double-counting alert: {en_lbl} rose +{nv - pv:.1f} ({pv:.1f} -> {nv:.1f}); pure rewrites may adjust <= +0.8 only for resolved spec conflicts, not Entry/Structure polish."
                    if is_en else
                    f"内容防重复计奖告警：{zh_lbl} 上调 +{nv - pv:.1f}（{pv:.1f} → {nv:.1f}）；纯改写仅允许因「消解口径冲突/补齐归属」小幅上调（≤ +0.8），避免把首屏提炼重复计入用处分"
                )
    content_halo_risk = bool(content_halo_warnings)

    opening_disclaimer_alert = bool(((new_scan or {}).get("density") or {}).get("opening_disclaimer_alert"))
    if opening_disclaimer_alert:
        style_warnings.append(
            "Opening disclaimer clutter detected in first screen: move scope/method caveats out of the executive lead."
            if is_en else
            "首屏检出防御性免责套话：请把口径/范围声明移回方法说明或注脚，首屏只留核心结论与行动方向"
        )
    opening_jargon_alert = bool(((new_scan or {}).get("density") or {}).get("opening_undefined_jargon_alert"))
    if opening_jargon_alert:
        jg_s = "、".join((((new_scan or {}).get("density") or {}).get("opening_undefined_jargon_hits") or [])[:4])
        style_warnings.append(
            f"Opening summary uses undefined shorthand/acronyms ({jg_s}): explain categories in plain language before summarizing."
            if is_en else
            f"首屏摘要出现未定义代号/缩写（{jg_s}）：读者尚未读到后文定义，易致首屏看不懂，入口结论已触发自动封顶"
        )
    first_screen_visual_overload = bool(((new_scan or {}).get("density") or {}).get("first_screen_visual_overload"))
    if first_screen_visual_overload:
        style_warnings.append(
            "First-screen whiteboard overload detected: move dense framework diagrams into body sections and keep Screen 1 scannable."
            if is_en else
            "首屏画板视觉过载：开篇区直接嵌入大画板或连续堆叠双画板，请把复杂画板移入正文、首屏改用简明文字或极简短表"
        )

    # v2.6.1: Low-body-churn large score jump audit (prevent self-revision halo / surface-only score inflation)
    body_retention_ratio = None
    surface_jump_unverified = False
    if isinstance(prev_text, str) and isinstance(new_text, str) and prev_text.strip() and new_text.strip():
        def _sig_lines(txt_s):
            return [ln.strip() for ln in txt_s.splitlines() if len(ln.strip()) >= 12 and not ln.strip().startswith("<!--")]
        p_lines = _sig_lines(prev_text)
        n_lines_set = set(_sig_lines(new_text))
        if p_lines:
            kept = sum(1 for ln in p_lines if ln in n_lines_set)
            body_retention_ratio = round(kept / len(p_lines), 4)
    delta_v_val = (score_delta or {}).get("delta_V") if isinstance(score_delta, dict) else None
    if (
        body_retention_ratio is not None
        and body_retention_ratio >= 0.85
        and delta_v_val is not None
        and delta_v_val >= 20
        and not spot_check_passed
    ):
        surface_jump_unverified = True
        pct_kept = round(body_retention_ratio * 100, 1)
        style_warnings.append(
            f"Unverified surface jump alert: {pct_kept}% of body lines stayed unchanged while Final Score jumped +{delta_v_val} without a blind spot-check; run an isolated opening spot-check before trusting the gain."
            if is_en else
            f"局部改动大幅跃升告警：正文保留率高达 {pct_kept}%（改动不足 15%），但实际得分跃升 +{delta_v_val} 分且未附隔离盲读抽查；须警惕自改自评乐观漂移或首屏套路刷分，建议对首屏补跑轻量盲读核验"
        )

    # v2.7.0 P1: Per-question non-regression gate across blind spot-check runs
    per_question_regressions = []
    per_question_regression_alert = False
    _rank_map = {"met": 3, "partial": 2, "failed": 1}
    _st_zh = {"met": "通过", "partial": "部分通过", "failed": "未通过", "unassessed": "待抽查"}
    def _spot_items(obj):
        if not isinstance(obj, dict):
            return []
        if isinstance(obj.get("items"), list):
            return obj["items"]
        ro_inner = obj.get("reader_outcome")
        if isinstance(ro_inner, dict) and isinstance(ro_inner.get("items"), list):
            return ro_inner["items"]
        return []
    prev_sp_items = _spot_items(prev_spot_check)
    new_sp_items = _spot_items(new_spot_check)
    if prev_sp_items and new_sp_items:
        new_by_id = {str(it.get("id") or "").strip(): it for it in new_sp_items if it.get("id")}
        new_by_tier = {}
        for it in new_sp_items:
            t_k = str(it.get("tier") or "").strip().upper()
            if t_k and t_k not in new_by_tier:
                new_by_tier[t_k] = it
        for p_it in prev_sp_items:
            pid = str(p_it.get("id") or "").strip()
            ptier = str(p_it.get("tier") or "").strip().upper()
            n_it = new_by_id.get(pid) or (new_by_tier.get(ptier) if len(prev_sp_items) == len(new_sp_items) else None)
            if not n_it:
                continue
            p_st = str(p_it.get("status") or "").strip().lower()
            n_st = str(n_it.get("status") or "").strip().lower()
            p_rk = _rank_map.get(p_st)
            n_rk = _rank_map.get(n_st)
            if p_rk is not None and n_rk is not None and n_rk < p_rk:
                per_question_regressions.append({
                    "id": pid or ptier,
                    "tier": ptier,
                    "question": str(n_it.get("question") or p_it.get("question") or ""),
                    "prev_status": p_st,
                    "new_status": n_st,
                    "critical": bool(n_it.get("critical", p_it.get("critical", False))),
                    "new_quote": str(n_it.get("quote") or n_it.get("reader_answer_quote") or ""),
                })
        if per_question_regressions:
            per_question_regression_alert = True
            desc_parts = [
                (f"{x['id']} ({x['prev_status']} -> {x['new_status']})" if is_en else f"「{x['id']}」({_st_zh.get(x['prev_status'], x['prev_status'])} → {_st_zh.get(x['new_status'], x['new_status'])})")
                for x in per_question_regressions
            ]
            style_warnings.append(
                f"Per-question regression alert ({len(per_question_regressions)} item(s)): {'; '.join(desc_parts)} dropped even if aggregate pass count/score held."
                if is_en else
                f"单题理解退化告警（{len(per_question_regressions)} 题）：{'、'.join(desc_parts)} 出现退步（即使总分或满分题数持平，仍存在局部失血，请核查被删减的推理线索）"
            )

    alerts = list(style_warnings) + list(content_halo_warnings)
    if over_word_budget:
        alerts.append(
            f"Over rewrite word budget: {prev_chars} -> {new_chars} chars ({round(char_ratio*100, 1)}%, above {round(max_budget_ratio*100)}% cap; trim older fluff when adding new blocks)."
            if is_en else
            f"超出改稿字数预算：{prev_chars} → {new_chars} 字（{round(char_ratio*100, 1)}%，超过 {round(max_budget_ratio*100)}% 预算上限，请执行“加一减一”减脂）"
        )
    return {
        "prev_chars": prev_chars,
        "new_chars": new_chars,
        "delta_chars": delta_chars,
        "char_ratio": char_ratio,
        "max_budget_ratio": max_budget_ratio,
        "over_word_budget": over_word_budget,
        "delta_table_chars": new_tbl - prev_tbl,
        "delta_avg_prose_chars": round(new_avg_p - prev_avg_p, 1),
        "score_delta": score_delta,
        "v_per_kchar_before": v_per_kchar_before,
        "v_per_kchar_after": v_per_kchar_after,
        "style_regression": style_regression,
        "table_craft_regression": table_craft_regression,
        "heading_bloat_regression": heading_bloat_regression,
        "sheet_loss_regression": sheet_loss_regression,
        "html5_loss_regression": html5_loss_regression,
        "toc_numbering_regression": toc_numbering_regression,
        "opening_disclaimer_alert": opening_disclaimer_alert,
        "opening_undefined_jargon_alert": opening_jargon_alert,
        "first_screen_visual_overload": first_screen_visual_overload,
        "body_retention_ratio": body_retention_ratio,
        "surface_jump_unverified": surface_jump_unverified,
        "per_question_regressions": per_question_regressions,
        "per_question_regression_alert": per_question_regression_alert,
        "content_halo_checked": content_halo_checked,
        "content_halo_risk": content_halo_risk,
        "new_external_evidence": bool(new_external_evidence),
        "new_derivation_from_existing": bool(new_derivation_from_existing),
        "derivation_exemption": derivation_valid,
        "rung_before": rung_before,
        "rung_after": rung_after,
        "rung_advanced": rung_advanced,
        "content_halo_warnings": content_halo_warnings,
        "alerts": alerts,
    }


def recommend_rewrite_mode(scores, visual_fingerprint=None, *, lang="zh"):
    """Recommend surgical edit vs hybrid partial refactor vs full rewrite (v2.4.5)."""
    is_en = (lang == "en")
    c = int((scores or {}).get("C") or 0)
    e2 = float((scores or {}).get("E2") or 0.0)
    e2_ratio = e2 / 24.0 if e2 <= 24.0 else e2 / 100.0
    tc = (visual_fingerprint or {}).get("table_craft") or {}
    has_rich_craft = bool(
        int(tc.get("heatmap_tables") or 0) >= 1
        or float(tc.get("middle_ratio") or 0.0) >= 0.50
        or int(tc.get("right_cells") or 0) >= 10
        or int(((visual_fingerprint or {}).get("pacing") or {}).get("visual_count") or 0) >= 3
    )
    if c >= 70 and e2_ratio >= 0.70:
        return {
            "mode": "surgical_patch",
            "label": "Surgical In-Place Edit" if is_en else "基于原骨架做精准手术（严禁推倒重来）",
            "reason": (
                "Core content (>=70) and macro structure (>=70%) already hold; preserve high-craft tables, short landmark headings, and prerequisite method blocks, patching only entry lead, specific conflicts, and defective visuals."
                if is_en else
                "内容底子（≥70）与宏观结构（≥70%）均已成立；应保留原稿精排表格、短路标标题与前置方法逻辑，只对首屏结论、口径断层、失效图表与局部脏点精准动刀。"
            ),
            "has_rich_craft_to_preserve": has_rich_craft,
        }
    if c >= 55 or has_rich_craft:
        return {
            "mode": "hybrid_section_refactor",
            "label": "Preserve Good Sections + Refactor Broken Halves" if is_en else "保好重构差（分段手术）",
            "reason": (
                "Document mixes strong reusable craft/sections with weak or stitched sections; transplant intact tables/charts verbatim and rewrite only the broken narrative sections."
                if is_en else
                "文档存在明显质量分层或含精排表格/图表资产；应原样移植高质量段落与表格 XML，只重构逻辑断裂或拼盘严重的局部章节。"
            ),
            "has_rich_craft_to_preserve": has_rich_craft,
        }
    return {
        "mode": "full_rewrite",
        "label": "Full Structural Rewrite" if is_en else "推倒重写",
        "reason": (
            "Both substance (<55) and macro structure (<70%) fail without reusable visual craft; build a fresh outline from scratch."
            if is_en else
            "内容底子（<55）与宏观结构（<70%）双双失守且无精排图表资产可复用，适合重搭骨架重写。"
        ),
        "has_rich_craft_to_preserve": has_rich_craft,
    }


def _localized_density_alerts(density, lang="zh"):
    if lang != "en":
        return list((density or {}).get("alerts") or [])
    d = density or {}
    out = []
    if d.get("pre_h1_over_limit"):
        out.append(f"Heavy first screen: {d.get('pre_h1_chars', 0)} chars before the first main section (recommended <= 280).")
    elif d.get("first_screen_source") == "opening_section" and d.get("first_screen_over_limit"):
        sec = d.get("first_screen_section") or "Opening summary"
        lim = d.get("first_screen_limit", 650)
        out.append(f'Heavy first screen: opening section "{sec}" runs {d.get("first_screen_chars", 0):,} chars (recommended <= {lim:,}).')
    dense_cells = d.get("dense_table_cells") or []
    if d.get("table_cell_count") and (d.get("table_cell_avg_chars", 0) > 20 or len(dense_cells) >= 3):
        out.append(
            f"Table text walls: avg {d.get('table_cell_avg_chars', 0)} chars/cell, max {d.get('table_cell_max_chars', 0)}, {len(dense_cells)} cells > 45 chars (convert to crisp phrases)."
        )
    if d.get("h2_fragmented"):
        out.append(f"Fragmented pacing: avg {d.get('h2_avg_spacing_chars')} chars per H2 section (recommended >= 250).")
    if d.get("text_fatigue_alert"):
        sec = d.get("max_unbroken_text_section") or "body"
        out.append(
            f"Continuous text fatigue: \"{sec}\" runs {d.get('max_unbroken_text_chars', 0):,} chars of prose/dense table with no diagram, compact table, or code block break (recommended <= {d.get('text_fatigue_limit', 1200):,})."
        )
    return out


def _localized_density_advisories(density, lang="zh"):
    if lang != "en":
        return list((density or {}).get("advisories") or [])
    d = density or {}
    out = []
    if d.get("visual_gap_advisory"):
        sec = d.get("max_visual_gap_section") or "long section"
        out.append(
            f"Visual pacing advisory: \"{sec}\" runs {d.get('max_visual_gap_chars', 0):,} chars without a diagram or chart — consider adding 1 high-signal visual to relieve monotony (optional)."
        )
    return out


def _opening_text(value, limit=144):
    if isinstance(value, (list, tuple)):
        value = next((part for part in value if isinstance(part, str) and part.strip()), "")
    text = " ".join(value.split()) if isinstance(value, str) else ""
    return text if len(text) <= limit else text[:limit].rstrip() + "…"


def opening_prescriptions(value_model):
    """Lift the highest-priority actionable prescriptions into the report opening."""
    items = []
    for index, rx in enumerate(value_model.get("prescriptions") or [], 1):
        problem = _opening_text(rx.get("problem") or rx.get("why") or rx.get("before"))
        edit = _opening_text(rx.get("first_edit") or rx.get("after"))
        if problem and edit:
            gain = rx.get("delta_v")
            items.append(dict(
                location=_opening_text(rx.get("location"), 60), problem=problem, edit=edit,
                track=str(rx.get("track") or "").strip().lower(), target=f"rx-card-{index}",
                gain=gain if type(gain) in {int, float} and math.isfinite(gain) else -1,
            ))
    if not items:
        return []
    primary = (value_model.get("diagnosis") or {}).get("primary")
    if primary != "truth_gate":
        items.sort(key=lambda item: item["gain"], reverse=True)
    content = [item for item in items if item["track"] in {"content", "substance", "c"}]
    expression = [item for item in items if item["track"] in {"expression", "wordtax", "word_tax", "readability", "e"}]
    if primary == "both" and content and expression:
        return [content[0], expression[0]]
    if primary == "expression" and expression:
        return expression[:1]
    if primary in {"truth_gate", "content"} and content:
        return content[:1]
    return items[:1]


def opening_findings(ordered_findings):
    """Use confirmed findings and their original evidence in Strict reports."""
    items = []
    for finding in ordered_findings[:2]:
        evidence = next(iter(finding.get("evidence") or []), {})
        quote = _opening_text(evidence.get("quote"), 45)
        location = f"「{quote}」" if quote else _opening_text(evidence.get("scope") or evidence.get("file"), 60)
        items.append(dict(location=location, problem=_opening_text(finding["root_cause"]),
                          edit=_opening_text(finding["recommendation"]), target=f"finding-{finding['id']}"))
    return items


def opening_markdown(items, lang="zh"):
    if not items:
        return []
    esc = lambda value: html_lib.escape(value, quote=False)
    title, problem, fix = ("What to fix first", "Problem", "First edit") if lang == "en" else ("先改哪里", "问题", "第一步改法")
    out = ["", f"## {title}", ""]
    for item in items:
        loc = esc(item["location"])
        if loc:
            loc = f" ({loc})" if lang == "en" else f"（{loc}）"
        out.extend([f"- **{problem}**{loc} {esc(item['problem'])}", f"  - **{fix}** {esc(item['edit'])}"])
    return out + [""]


OPENING_CSS = """
.wt-opening{padding:12px 16px;border:1px solid #c5dfd4;border-radius:10px;background:#f4faf7;color:#17211e;overflow-wrap:anywhere}
.wt-opening h2,.wt-opening p{margin:0}.wt-opening h2{font-size:16px}
.wt-opening-item{display:grid;gap:3px;margin-top:8px;padding-top:8px;border-top:1px solid #d5e7df}
.wt-opening-loc{font-size:12px;color:#3c5d51}.wt-opening a{color:#176246;text-underline-offset:2px;justify-self:start;font-size:13px}
"""


def opening_html(items, lang="zh"):
    if not items:
        return ""
    e = html_lib.escape
    title, problem, fix, more = (
        ("What to fix first", "Problem", "First edit", "See evidence and details") if lang == "en" else
        ("先改哪里", "问题", "第一步改法", "查看依据和详细改法")
    )
    rows = []
    for item in items:
        loc = f'<p class="wt-opening-loc">{e(item["location"])}</p>' if item["location"] else ""
        rows.append(
            f'<div class="wt-opening-item">{loc}<p><strong>{problem}</strong> {e(item["problem"])}</p>'
            f'<p><strong>{fix}</strong> {e(item["edit"])}</p>'
            f'<a href="#{e(item["target"])}" class="wt-sum-jump" data-rx-jump="{e(item["target"])}">{more}</a></div>'
        )
    return f'<div class="wt-opening"><h2>{title}</h2>{"".join(rows)}</div>'


def format_lite_markdown(title, scan, value_model, lens_report=None, lenses_mod=None, revision_diff=None, content_verifiers=None, verifiers_mod=None, lang="zh"):
    """Render a scannable Markdown report for Lite mode in zh or en."""
    s = value_model["scores"]
    w = value_model["profile_weights"]
    roi = value_model["rewrite_roi"]
    diag = value_model.get("diagnosis") or diagnose_bottleneck(s, lang=lang)
    opening = opening_markdown(opening_prescriptions(value_model), lang)
    cg = value_model.get("cognitive_gain") or {}
    ro = value_model.get("reader_outcome") or {}
    is_spot = (ro.get("source") == "lite_spot_check")
    if lang == "en":
        meta_reader = (
            f"Blind spot-check: critical {ro['critical_met']}/{ro['critical_total']} ({ro['status']})"
            if is_spot else "Lite static estimate (reader outcomes unmeasured)"
        )
        lines = [
            f"# {title}",
            "",
            f"**Final Score: `{s['V']}/100` ({value_model['band_action']})** · `Content Score {s['C']}` × `Readability Rate {s['E']}%` · **Word Tax `-{s['tax']} pts`**",
            *opening,
            f"**Primary Bottleneck: {diag['label']}**" + ("" if opening else f" — {diag['summary']}"),
            f"Profile: `{value_model['profile']}` ({value_model['profile_label']}) | {meta_reader} | {value_model['band_summary']}.",
        ]
        if is_spot:
            lines.extend(["", f"### Blind Spot-Check ({ro['status'].upper()} · Critical {ro['critical_met']}/{ro['critical_total']}, All {ro['met']}/{ro['total']})", ""])
            for it in ro.get("items") or []:
                tag = "[CRITICAL]" if it.get("critical") else "[Check]"
                t_name = SPOT_TIER_EN.get(it["tier"], it["tier"])
                q_quote = f' · Reader answer: "{it["quote"]}"' if it.get("quote") else ""
                q_rat = f" — {it['rationale']}" if it.get("rationale") else ""
                lines.append(f"- **{tag} [{t_name}] {it['status'].upper()}** · {it['question']}{q_quote}{q_rat}")
        if cg.get("target_rung") not in (None, "N/A"):
            v_st = cg.get("verification_status", "")
            r_cur = cg.get("reached_rung")
            r_tgt = cg.get("target_rung") or "?"
            cur_lbl = RUNG_META_EN.get(r_cur, (r_cur, ""))[0] if r_cur else "Unverified"
            tgt_lbl = RUNG_META_EN.get(r_tgt, (r_tgt, ""))[0]
            lines.append(
                f"**Cognitive Ladder** ({v_st}): Verified `{cur_lbl}` / Target `{tgt_lbl}` · Baseline ({cg.get('baseline_source', 'inferred')}): {cg.get('baseline_assumption', '')}"
            )
            for dg in (cg.get("evidence_audit") or {}).get("downgrade_reasons") or []:
                lines.append(f"- **Rung Downgraded**: {dg}")
            if cg.get("next_step_gap"):
                lines.append(f"- **Next Cognitive Step**: {cg['next_step_gap']}")
            for cap_it in cg.get("caps_applied") or []:
                lines.append(f"- **Rung Cap Applied**: {cap_it['reason']}")
        ql = value_model.get("question_ledger") or {}
        if ql.get("status") == "assessed" and ql.get("items"):
            lines.extend(["", "### Core Questions × Evidence Support", "", "| Question | Support Status & Gap | Next Step |", "|---|---|---|"])
            for qit in ql["items"]:
                gap_s = f" — Gap: {qit['missing_link']}" if qit.get("missing_link") else ""
                lines.append(f"| {qit['question']} | `{qit['support_status']}`{gap_s} | [{qit['action_track']}] {qit.get('next_step', '')} |")
        es = value_model.get("executive_summary") or {}
        if opening and es.get("keep"):
            k_str = "；".join(es["keep"]) if isinstance(es["keep"], list) else es["keep"]
            lines.extend(["", f"**Worth Keeping** {k_str}"])
        elif not opening and (es.get("headline") or es.get("core_issues") or es.get("top_actions") or es.get("keep")):
            lines.extend(["", "## Executive Summary: What's Wrong & What to Fix First", ""])
            if es.get("headline"):
                lines.append(f"**One-Line Verdict:** {es['headline']}")
            if es.get("core_issues"):
                lines.append("**Specific Problems:**")
                for it in es["core_issues"]:
                    if isinstance(it, dict):
                        tg = f"[{it['tag']}] " if it.get("tag") else ""
                        dt = f" — {it['detail']}" if it.get("detail") else ""
                        lines.append(f"- **{tg}{it.get('title', '')}**{dt}")
                    else:
                        lines.append(f"- {it}")
            if es.get("top_actions"):
                lines.append("**Top Fixes to Do First:**")
                for i, act in enumerate(es["top_actions"], 1):
                    if isinstance(act, dict):
                        g = f" (+{act['delta_v']})" if act.get("delta_v") is not None else ""
                        steps = act.get("steps")
                        how = f" — {'; '.join(steps)}" if isinstance(steps, list) and steps else (f" — {act['how']}" if act.get("how") else "")
                        lines.append(f"{i}. **{act.get('title', '')}**{g}{how}")
                    else:
                        lines.append(f"{i}. {act}")
            if es.get("keep"):
                k_str = "; ".join(es["keep"]) if isinstance(es["keep"], list) else es["keep"]
                lines.append(f"- **Worth Keeping**: {k_str}")
        if lens_report and lenses_mod is not None:
            lines.extend(["", "---", "", lenses_mod.format_lenses_markdown(lens_report, lang="en")])
        if content_verifiers and verifiers_mod is not None:
            lines.extend(["", "---", "", verifiers_mod.format_verifiers_markdown(content_verifiers, lang="en")])
        cw = s.get("content_weights") or {"cov_req": 16, "r_claim": 8, "s_insight": 14, "C_lean": 0, "r_numeric": 20, "r_boundary": 12, "s_judgment": 18, "s_action": 12}
        f_m = format(s.get("C_facts_max", 0), "g")
        r_m = format(s.get("C_reasoning_max", 0), "g")
        a_m = format(s.get("C_action_max", 0), "g")
        r1_gp = round(float(s.get("r_facts_gate", 1.0)) * 100)
        r2_gp = round(float(s.get("r_reasoning_gate", 1.0)) * 100)
        drag_en = f" (incl. -{s['nesting_drag']} lower-tier nesting drag)" if float(s.get("nesting_drag", 0)) > 0.05 else ""
        over_en = f", Overclaim Cap <={s.get('overclaim_cap', 100)}" if int(s.get("overclaim_cap", 100)) < 100 else ""
        fl_en_str = f" / Left-Edge {s['E_f_left_edge']:g}%" if s.get("E_f_left_edge") is not None else ""
        lines.extend([
            "", "---", "",
            f"## 1. Content Score Breakdown (Max 100 · Nested Ladder v3 · Scenario: {s.get('scenario', 'decision')})", "",
            "| Tier / Gate | Score | Max / Rule |",
            "|---|---:|---|",
            f"| **Tier 1 · Facts & Data (Base)** | **{s.get('C_facts', 0)}** | **{f_m}** (Coverage {cw['cov_req']:g} + Claims {cw['r_claim']:g} + Numbers {cw['r_numeric']:g}; Base multiplier `{r1_gp}%`, Rewrite Cap = `{s['rewrite_cap']}`) |",
            f"| Tier 2 · Mechanism & Bounds (× Base) | {s.get('C_reasoning', 0)} | {r_m} (Insight {cw['s_insight']:g} + Bounds {cw['r_boundary']:g}; × Base `{r1_gp}%`, Next multiplier `{r2_gp}%`) |",
            f"| Tier 3 · Decisions & Action (× Lower Tiers) | {s.get('C_action', 0)} | {a_m} (Judgment {cw['s_judgment']:g} + Actionability {cw['s_action']:g}; × Lower tiers `{round(r1_gp * r2_gp / 100)}%`) |",
            f"| SNR Purity Retention | ×{round(float(s.get('G_purity', 1.0))*100, 1):g}% | `Ladder ÷ (Ladder + 1.5 × Fluff Noise)` (noise `{s['P_bloat']}`, uncapped above 10% fluff) |",
            f"| Trust Decay (Flaw & Overclaim) | ×{round(float(s.get('G_trust', 1.0))*100, 1):g}% | Core flaws {s.get('flaws_core', 0)} + Overclaims {s.get('overclaimed_critical', 0)}×1.8 + Fabricated {s.get('flaws_fabricated', 0)}: {value_model['inputs']['content']['truth_gate_reason']} |",
            f"| **Total Content Score** | **{s['C']}** | `Ladder {s.get('C_ladder', 0)}{drag_en} × Purity {round(float(s.get('G_purity', 1.0))*100, 1):g}% × Trust {round(float(s.get('G_trust', 1.0))*100, 1):g}%` |",
            "", "---", "",
            "## 2. Readability Rate Breakdown (Max 100%)", "",
            "| Dimension | Score | Profile Cap | Exemption |",
            "|---|---:|---:|---|",
            f"| Entry (Lead Clarity / Structure Preview / Heading Navigation) | {s['E1']}% | {round(w['E1']*100)}% | None |",
            f"| Structure (Format Consistency / Logical Flow / Section Focus) | {s['E2']}% | {round(w['E2']*100)}% | None |",
            f"| Layout (Text Wall Rate / Visual Anchors / Layout Density / Visuals & Page) | {s['E3']}% | {round(w['E3']*100)}% | {'Exempt from Text Wall penalty' if value_model['exemptions']['exempt_wall_penalty'] else 'None'} |",
            f"| Wording (Example Discipline / Sentence Clarity / Term Clarity) | {s['E4']}% | {round(w['E4']*100)}% | None |",
            f"| **Total Readability Rate** | **{s['E']}%** | **100%** | Word Tax = Content Score - Final Score = `{s['tax']} pts` |",
            "",
            f"- **Causal Dynamic Elasticity Channels (v3.2.0)**: Top Bar `{s.get('E_top', 0):g}%` (weight `{round(float(s.get('E_alpha', 0.22))*100)}%`) + Skim & Stay `{s.get('E_skim_stay', 0):g}%^{s.get('E_gamma_stay', 1.0):g}` → `{s.get('E_skim_stay_eff', s.get('E_skim_stay', 0)):g}%` (Wayfinding `{s.get('E_nav', 0):g}%` / Visual `{s.get('E_vis', 0):g}%`{fl_en_str}) × In-Section Decoding `{s.get('E_decode', 0):g}%` → Base `{s.get('E_raw', s['E']):g}%^{s.get('E_gamma_cd', 1.0):g}` ≈ `{s['E']}%`.",
        ])
        if value_model.get("probes"):
            lines.extend(["", "---", "", "## 3. Applicable Probes", ""])
            for p in value_model["probes"]:
                lines.append(f"- **{p['question']}** (`{p['id']}`): {p['finding']}")
        if value_model.get("prescriptions"):
            rxs = value_model["prescriptions"]
            def _trk(rx):
                raw = str(rx.get("track") or "").strip().lower()
                if raw in ("research", "study", "investigation", "r"):
                    return "research"
                if raw in ("content", "substance", "c"):
                    return "content"
                if raw in ("expression", "wordtax", "word_tax", "readability", "e"):
                    return "expression"
                return ""
            has_tracks = any(_trk(rx) for rx in rxs)
            lines.extend(["", "---", "", "## 3b. Before -> After Rewrite Prescriptions", ""])
            if has_tracks:
                c_list = [rx for rx in rxs if _trk(rx) == "content"]
                e_list = [rx for rx in rxs if _trk(rx) == "expression" or not _trk(rx)]
                r_list = [rx for rx in rxs if _trk(rx) == "research"]
                groups = [("expression", e_list), ("content", c_list), ("research", r_list)] if diag.get("primary") == "expression" else [("content", c_list), ("expression", e_list), ("research", r_list)]
                for gtype, items in groups:
                    if not items:
                        continue
                    if gtype == "content":
                        lines.extend(["### Content Fixes (Raise Content Score)", ""])
                        for idx, rx in enumerate(items, 1):
                            gain = f" (+{rx['delta_v']} est.)" if rx.get("delta_v") is not None else ""
                            loc = f" · {rx['location']}" if rx.get("location") else ""
                            lines.extend([
                                f"#### C{idx}. {rx.get('title', '')}{loc}{gain}",
                                f"- **Content Gap (Before)**: {rx.get('before', '')}",
                                f"- **Why It Hurts Content Score**: {rx.get('why', '')}",
                                f"- **Recommended Content Fix (After)**: {rx.get('after', '')}",
                                "",
                            ])
                    elif gtype == "research":
                        lines.extend(["### Additional Research Needed (Raise Document Ceiling)", ""])
                        for idx, rx in enumerate(items, 1):
                            gain = f" (+{rx['delta_v']} est.)" if rx.get("delta_v") is not None else ""
                            loc = f" · {rx['location']}" if rx.get("location") else ""
                            lines.extend([
                                f"#### R{idx}. {rx.get('title', '')}{loc}{gain}",
                                f"- **Research Gap (Missing Evidence)**: {rx.get('before', '')}",
                                f"- **Why Editing Alone Cannot Fix This**: {rx.get('why', '')}",
                                f"- **Recommended Research & Deliverable**: {rx.get('after', '')}",
                                "",
                            ])
                    else:
                        lines.extend(["### Word Tax Fixes (Raise Readability Rate)", ""])
                        for idx, rx in enumerate(items, 1):
                            gain = f" (+{rx['delta_v']} est.)" if rx.get("delta_v") is not None else ""
                            loc = f" · {rx['location']}" if rx.get("location") else ""
                            lines.extend([
                                f"#### E{idx}. {rx.get('title', '')}{loc}{gain}",
                                f"- **Before**: {rx.get('before', '')}",
                                f"- **Why It Pays Word Tax**: {rx.get('why', '')}",
                                f"- **After**: {rx.get('after', '')}",
                                "",
                            ])
            else:
                for idx, rx in enumerate(rxs, 1):
                    gain = f" (+{rx['delta_v']} est.)" if rx.get("delta_v") is not None else ""
                    loc = f" · {rx['location']}" if rx.get("location") else ""
                    lines.extend([
                        f"### P{idx}. {rx.get('title', '')}{loc}{gain}",
                        f"- **Before**: {rx.get('before', '')}",
                        f"- **Why Word Tax**: {rx.get('why', '')}",
                        f"- **After**: {rx.get('after', '')}",
                        "",
                    ])
        lines.extend(["", "---", "", "## 4. Rewrite Priority by Score Gain", ""])
        if roi:
            lines.extend(["| Priority | Rewrite Lever | Current | Target | Est. Score Gain |", "|---|---|---:|---:|---:|"])
            for idx, item in enumerate(roi, 1):
                lines.append(f"| P{idx} | {item['lever']} | {item['current']} | {item['target']} | +{item['delta_v']} |")
        else:
            lines.append("All dimensions are at cap; no rewrite needed.")
        if scan:
            d = scan.get("density") or {}
            lines.extend([
                "", "---", "", "## 5. Static Reading Load & Layout Scan", "",
                f"- **Text Wall Rate (`r_wall`)**: `{round(scan['r_wall']*100, 1)}%` ({len(scan['wall_blocks'])} blocks, {scan['wall_chars']}/{scan['total_chars']} chars; lower is better)",
                f"- **Visual Anchors (bold density)**: `{round(scan['rho_bold']*100, 1)}%` (anchor score `{scan['s_anchor']}`, bullets with >2 bold spans: {len(scan['bullets_over_bold'])})",
                f"- **Lead / First Screen**: lead `{scan['lead_chars']} chars` · first screen `{d.get('first_screen_chars', d.get('pre_h1_chars', 0))} chars` ({'over cap' if d.get('first_screen_over_limit', d.get('pre_h1_over_limit')) else 'within budget'})",
                f"- **Prose & Table Density**: avg prose `{d.get('avg_prose_chars', 0)} chars` · `{d.get('table_count', 0)}` tables ({round(d.get('table_char_ratio', 0)*100, 1)}% of text, avg `{d.get('table_cell_avg_chars', 0)}` / max `{d.get('table_cell_max_chars', 0)}` chars per cell)",
                f"- **Hedging Clutter candidates**: `{scan['defensive_hit_count']}` hits ({round(scan['defensive_char_ratio']*100, 1)}% of text)",
            ])
            for alert in _localized_density_alerts(d, lang="en"):
                lines.append(f"  - WARNING: {alert}")
        if revision_diff:
            lines.extend([
                "", "---", "", "## 6. Revision Comparison & Word Budget Check", "",
                f"- **Visible Length**: `{revision_diff['prev_chars']} -> {revision_diff['new_chars']} chars` (`{revision_diff['delta_chars']:+d}`, `{round((revision_diff['char_ratio'] or 1)*100, 1)}%`, {'over budget' if revision_diff['over_word_budget'] else 'within budget'})",
                f"- **Density Shift**: table chars `{revision_diff['delta_table_chars']:+d}` · avg prose `{revision_diff['delta_avg_prose_chars']:+.1f} chars`",
            ])
            if revision_diff.get("score_delta"):
                sd = revision_diff["score_delta"]
                lines.append(
                    f"- **Scores & Value Density**: `Content Score {sd['delta_C']:+g}` · `Readability Rate {sd['delta_E']:+g}%` · `Final Score {sd['delta_V']:+g}` · `Word Tax {sd['delta_tax']:+g}` · `Score per 1k {revision_diff['v_per_kchar_before']} -> {revision_diff['v_per_kchar_after']}`"
                )
            if revision_diff.get("content_halo_checked"):
                if revision_diff.get("new_external_evidence"):
                    lines.append("- **Content Anti-Double-Counting**: `New external evidence declared` (Content Score increases permitted)")
                elif revision_diff.get("content_halo_risk"):
                    lines.append("- **Content Anti-Double-Counting**: `ALERT` (possible Readability-to-Content double-counting detected; see warnings below)")
                else:
                    lines.append("- **Content Anti-Double-Counting**: `PASS` (pure rewrite locked `s_insight` and bounded non-conflict Content deltas)")
            for alert in revision_diff.get("alerts") or []:
                lines.append(f"  - WARNING: {alert}")
        return "\n".join(lines) + "\n"

    meta_reader_zh = (
        f"轻量盲读抽查：关键题 {ro['critical_met']}/{ro['critical_total']}（{ro['status']}）"
        if is_spot else "Lite 静态预估（未盲读）"
    )
    lines = [
        f"# {title}",
        "",
        f"**实际得分：`{s['V']}/100`（{value_model['band_action']}）** · `内容分 {s['C']}` × `读懂率 {s['E']}%` · **表达税 `−{s['tax']} 分`**",
        *opening,
        f"**核心归因：{diag['label']}**" + ("" if opening else f" — {diag['summary']}"),
        f"文体档位：`{value_model['profile']}`（{value_model['profile_label']}）｜{meta_reader_zh}｜{value_model['band_summary']}。",
    ]
    if is_spot:
        lines.extend(["", f"### 轻量三阶盲读抽查（关键题 {ro['critical_met']}/{ro['critical_total']} · 全部 {ro['met']}/{ro['total']}）", ""])
        for it in ro.get("items") or []:
            tag = "【关键题】" if it.get("critical") else "【抽查题】"
            t_name = SPOT_TIER_ZH.get(it["tier"], it["tier"])
            q_quote = f" · 读者原答「{it['quote']}」" if it.get("quote") else ""
            q_rat = f"：{it['rationale']}" if it.get("rationale") else ""
            lines.append(f"- **{tag}[{t_name}] `{it['status']}`** · {it['question']}{q_quote}{q_rat}")
    if cg.get("target_rung") not in (None, "N/A"):
        v_st = cg.get("verification_status", "")
        v_st_zh = {"verified": "已核验", "downgraded": "降级核定", "unverified_omitted": "漏填未核验", "unknown_baseline": "起点未知·未核验"}.get(v_st, v_st)
        r_cur = cg.get("reached_rung")
        r_tgt = cg.get("target_rung") or "?"
        cur_lbl = RUNG_META.get(r_cur, (r_cur, ""))[0] if r_cur else "未核验"
        tgt_lbl = RUNG_META.get(r_tgt, (r_tgt, ""))[0]
        bl_src_zh = {"provided": "用户给定", "inferred": "默认推定", "unknown": "基线未知"}.get(cg.get("baseline_source", "inferred"), "默认推定")
        lines.append(
            f"**认知跃迁阶梯（{v_st_zh}）**：核定到达「{cur_lbl}」/ 目标「{tgt_lbl}」｜读者起点（{bl_src_zh}）：{cg.get('baseline_assumption', '')}"
        )
        for dg in (cg.get("evidence_audit") or {}).get("downgrade_reasons") or []:
            lines.append(f"- **阶梯降级核定**：{dg}")
        if cg.get("next_step_gap"):
            lines.append(f"- **跨入下一阶动作**：{cg['next_step_gap']}")
        for cap_it in cg.get("caps_applied") or []:
            lines.append(f"- **阶梯封顶生效**：{cap_it['reason']}")
    ql = value_model.get("question_ledger") or {}
    if ql.get("status") == "assessed" and ql.get("items"):
        st_zh_m = {"supported": "已支撑", "partial": "部分支撑", "unsupported": "证据不足", "overclaimed": "结论越界"}
        tr_zh_m = {"derivation": "重做推导", "research": "补外部数据", "expression": "改善表达", "keep": "保留"}
        lines.extend(["", "### 核心问题 × 证据支撑表", "", "| 读者要回答的核心问题 | 现稿支持到哪里 | 下一步 |", "|---|---|---|"])
        for qit in ql["items"]:
            gap_s = f"（缺口：{qit['missing_link']}）" if qit.get("missing_link") else ""
            lines.append(f"| {qit['question']} | {st_zh_m.get(qit['support_status'], qit['support_status'])}{gap_s} | 【{tr_zh_m.get(qit['action_track'], qit['action_track'])}】{qit.get('next_step', '')} |")
    es = value_model.get("executive_summary") or {}
    if opening and es.get("keep"):
        k_str = "；".join(es["keep"]) if isinstance(es["keep"], list) else es["keep"]
        lines.extend(["", f"**值得保留** {k_str}"])
    elif not opening and (es.get("headline") or es.get("core_issues") or es.get("top_actions") or es.get("keep")):
        lines.extend(["", "## 一句话总览：具体问题与最先怎么改", ""])
        if es.get("headline"):
            lines.append(f"**核心判定**：{es['headline']}")
        if es.get("core_issues"):
            lines.append("**这篇文档具体有什么问题：**")
            for it in es["core_issues"]:
                if isinstance(it, dict):
                    tg = f"【{it['tag']}】" if it.get("tag") else ""
                    dt = f"：{it['detail']}" if it.get("detail") else ""
                    lines.append(f"- **{tg}{it.get('title', '')}**{dt}")
                else:
                    lines.append(f"- {it}")
        if es.get("top_actions"):
            lines.append("**最先怎么改（按优先级）：**")
            for i, act in enumerate(es["top_actions"], 1):
                if isinstance(act, dict):
                    g = f"（预计提分 +{act['delta_v']}）" if act.get("delta_v") is not None else ""
                    steps = act.get("steps")
                    how = f"：{'；'.join(steps)}" if isinstance(steps, list) and steps else (f"：{act['how']}" if act.get("how") else "")
                    lines.append(f"{i}. **{act.get('title', '')}**{g}{how}")
                else:
                    lines.append(f"{i}. {act}")
        if es.get("keep"):
            k_str = "；".join(es["keep"]) if isinstance(es["keep"], list) else es["keep"]
            lines.append(f"- **值得保留**：{k_str}")
    if lens_report and lenses_mod is not None:
        lines.extend(["", "---", "", lenses_mod.format_lenses_markdown(lens_report)])
    if content_verifiers and verifiers_mod is not None:
        lines.extend(["", "---", "", verifiers_mod.format_verifiers_markdown(content_verifiers, lang="zh")])
    cw = s.get("content_weights") or {"cov_req": 16, "r_claim": 8, "s_insight": 14, "C_lean": 0, "r_numeric": 20, "r_boundary": 12, "s_judgment": 18, "s_action": 12}
    f_m = format(s.get("C_facts_max", 0), "g")
    r_m = format(s.get("C_reasoning_max", 0), "g")
    a_m = format(s.get("C_action_max", 0), "g")
    r1_gp = round(float(s.get("r_facts_gate", 1.0)) * 100)
    r2_gp = round(float(s.get("r_reasoning_gate", 1.0)) * 100)
    drag_zh = f"（含下层传导折损 −{s['nesting_drag']}）" if float(s.get("nesting_drag", 0)) > 0.05 else ""
    over_zh = f"，越界封顶 ≤{s.get('overclaim_cap', 100)}" if int(s.get("overclaim_cap", 100)) < 100 else ""
    fl_zh_str = f" / 左缘前置 {s['E_f_left_edge']:g}%" if s.get("E_f_left_edge") is not None else ""
    lines.extend([
        "",
        "---",
        "",
        f"## 1. 内容分拆解（满分 100 · 三阶嵌套阶梯 · 场景权重：{s.get('scenario', 'decision')}）",
        "",
        "| 阶梯 / 闸门 | 得分 | 满分 / 规则 |",
        "|---|---:|---|",
        f"| **第 1 阶 · 事实层（底座）** | **{s.get('C_facts', 0)}** | **{f_m}**（必答覆盖 {cw['cov_req']:g} + 出处支持 {cw['r_claim']:g} + 数字闭合 {cw['r_numeric']:g}；底座放行 `{r1_gp}%`，改稿上限 = `{s['rewrite_cap']}`） |",
        f"| 第 2 阶 · 机制层（× 底座） | {s.get('C_reasoning', 0)} | {r_m}（机制深度 {cw['s_insight']:g} + 推理边界 {cw['r_boundary']:g}；乘底座 `{r1_gp}%`，传导系数 `{r2_gp}%`） |",
        f"| 第 3 阶 · 行动层（× 下层） | {s.get('C_action', 0)} | {a_m}（判断取舍 {cw['s_judgment']:g} + 可执行性 {cw['s_action']:g}；乘下层传导 `{round(r1_gp * r2_gp / 100)}%`） |",
        f"| 信噪比纯度留存（注水稀释） | ×{round(float(s.get('G_purity', 1.0))*100, 1):g}% | 三阶底座 ÷（三阶底座 + 1.5 × 注水噪声），注水 ≤10% 免罚，无封顶噪声 `{s['P_bloat']}` |",
        f"| 可信度衰减（硬伤与越界） | ×{round(float(s.get('G_trust', 1.0))*100, 1):g}% | 核心硬伤 {s.get('flaws_core', 0)} 条 + 越界 {s.get('overclaimed_critical', 0)} 条(×1.8) + 根基伪造 {s.get('flaws_fabricated', 0)} 条：{value_model['inputs']['content']['truth_gate_reason']} |",
        f"| **内容分合计** | **{s['C']}** | 三阶底座 `{s.get('C_ladder', 0)}`{drag_zh} × 纯度 `{round(float(s.get('G_purity', 1.0))*100, 1):g}%` × 可信度 `{round(float(s.get('G_trust', 1.0))*100, 1):g}%` |",
        "",
        "---",
        "",
        "## 2. 读懂率四维拆解（满分 100%）",
        "",
        "| 维度 | 实得 | 档位上限 | 豁免说明 |",
        "|---|---:|---:|---|",
        f"| 入口（开头结论 / 结构导览 / 目录跳读） | {s['E1']}% | {round(w['E1']*100)}% | 无 |",
        f"| 结构（格式统一 / 逻辑连贯 / 一节一事） | {s['E2']}% | {round(w['E2']*100)}% | 无 |",
        f"| 版面（文字墙率 / 视觉锚点 / 版面密度 / 图表实页） | {s['E3']}% | {round(w['E3']*100)}% | {'已豁免文字墙惩罚' if value_model['exemptions']['exempt_wall_penalty'] else '无'} |",
        f"| 文字（例子从属 / 句式流畅度 / 术语易懂） | {s['E4']}% | {round(w['E4']*100)}% | 无 |",
        f"| **读懂率合计** | **{s['E']}%** | **100%** | 表达税 = 内容分 − 实际得分 = `{s['tax']} 分` |",
        "",
        f"- **因果动态弹性通道（v3.2.0 · 篇幅留存弹性 × 场景非对称弹性）**：顶部首屏 `{s.get('E_top', 0):g}%`（占比 `{round(float(s.get('E_alpha', 0.22))*100)}%`）+ 跳读留存 `{s.get('E_skim_stay', 0):g}%^{s.get('E_gamma_stay', 1.0):g}` → `{s.get('E_skim_stay_eff', s.get('E_skim_stay', 0)):g}%`（寻路 `{s.get('E_nav', 0):g}%` / 视觉 `{s.get('E_vis', 0):g}%`{fl_zh_str}）× 节内解码 `{s.get('E_decode', 0):g}%` → 基础 `{s.get('E_raw', s['E']):g}%^{s.get('E_gamma_cd', 1.0):g}` ≈ `{s['E']}%`。",
    ])

    if value_model.get("probes"):
        lines.extend(["", "---", "", "## 3. 适用探针结论", ""])
        for p in value_model["probes"]:
            lines.append(f"- **{p['question']}**（`{p['id']}`）：{p['finding']}")

    if value_model.get("prescriptions"):
        rxs = value_model["prescriptions"]
        def _trk_zh(rx):
            raw = str(rx.get("track") or "").strip().lower()
            if raw in ("research", "study", "investigation", "r"):
                return "research"
            if raw in ("content", "substance", "c"):
                return "content"
            if raw in ("expression", "wordtax", "word_tax", "readability", "e"):
                return "expression"
            return ""
        has_tracks = any(_trk_zh(rx) for rx in rxs)
        lines.extend(["", "---", "", "## 3b. 核心改稿处方（改稿可赚 vs 需补充研究）", ""])
        if has_tracks:
            c_list = [rx for rx in rxs if _trk_zh(rx) == "content"]
            e_list = [rx for rx in rxs if _trk_zh(rx) == "expression" or not _trk_zh(rx)]
            r_list = [rx for rx in rxs if _trk_zh(rx) == "research"]
            groups = [("expression", e_list), ("content", c_list), ("research", r_list)] if diag.get("primary") == "expression" else [("content", c_list), ("expression", e_list), ("research", r_list)]
            for gtype, items in groups:
                if not items:
                    continue
                if gtype == "content":
                    lines.extend(["### 一、内容本身修改建议（提内容分）", ""])
                    for idx, rx in enumerate(items, 1):
                        gain = f"（预计提分 +{rx['delta_v']}）" if rx.get("delta_v") is not None else ""
                        loc = f" · {rx['location']}" if rx.get("location") else ""
                        lines.extend([
                            f"#### C{idx}. {rx.get('title', '')}{loc}{gain}",
                            f"- **原内容缺口**：{rx.get('before', '')}",
                            f"- **为什么拉低内容分**：{rx.get('why', '')}",
                            f"- **内容补强与修正方案**：{rx.get('after', '')}",
                            "",
                        ])
                elif gtype == "research":
                    lines.extend(["### 三、需要补充的研究内容（抬高文档上限 · 需补新数据/调研）", ""])
                    for idx, rx in enumerate(items, 1):
                        gain = f"（预计提分 +{rx['delta_v']}）" if rx.get("delta_v") is not None else ""
                        loc = f" · {rx['location']}" if rx.get("location") else ""
                        lines.extend([
                            f"#### R{idx}. {rx.get('title', '')}{loc}{gain}",
                            f"- **当前研究盲区**：{rx.get('before', '')}",
                            f"- **为什么光靠改稿解决不了**：{rx.get('why', '')}",
                            f"- **建议补充的研究内容与产出**：{rx.get('after', '')}",
                            "",
                        ])
                else:
                    lines.extend(["### 二、降表达税修改建议（提读懂率）", ""])
                    for idx, rx in enumerate(items, 1):
                        gain = f"（预计提分 +{rx['delta_v']}）" if rx.get("delta_v") is not None else ""
                        loc = f" · {rx['location']}" if rx.get("location") else ""
                        lines.extend([
                            f"#### E{idx}. {rx.get('title', '')}{loc}{gain}",
                            f"- **原文病灶**：{rx.get('before', '')}",
                            f"- **为什么交表达税**：{rx.get('why', '')}",
                            f"- **改后示范**：{rx.get('after', '')}",
                            "",
                        ])
        else:
            for idx, rx in enumerate(rxs, 1):
                gain = f"（预计提分 +{rx['delta_v']}）" if rx.get("delta_v") is not None else ""
                loc = f" · {rx['location']}" if rx.get("location") else ""
                lines.extend([
                    f"### P{idx}. {rx.get('title', '')}{loc}{gain}",
                    f"- **原文病灶**：{rx.get('before', '')}",
                    f"- **为什么交表达税**：{rx.get('why', '')}",
                    f"- **改后示范**：{rx.get('after', '')}",
                    "",
                ])
    lines.extend(["", "---", "", "## 4. 改稿提分优先级（按预计提分降序）", ""])
    if roi:
        lines.extend(["| 优先级 | 改稿方向 | 当前 | 目标 | 预计提分 |", "|---|---|---:|---:|---:|"])
        for idx, item in enumerate(roi, 1):
            lines.append(f"| P{idx} | {item['lever']} | {item['current']} | {item['target']} | +{item['delta_v']} |")
    else:
        lines.append("当前各项已达上限，无需改稿。")

    if scan:
        d = scan.get("density") or {}
        lines.extend([
            "", "---", "", "## 5. 静态阅读负担与版面体检", "",
            f"- **文字墙率 `r_wall`**：`{round(scan['r_wall']*100, 1)}%`（文字墙 {len(scan['wall_blocks'])} 处，占 {scan['wall_chars']}/{scan['total_chars']} 字，越低越好）",
            f"- **视觉锚点加粗密度**：`{round(scan['rho_bold']*100, 1)}%`（锚点得分 `{scan['s_anchor']}`，单条超 2 处加粗 {len(scan['bullets_over_bold'])} 条）",
            f"- **首段 / 首屏导语**：首段 `{scan['lead_chars']} 字` · 首屏/开篇 `{d.get('first_screen_chars', d.get('pre_h1_chars', 0))} 字`（{'超出首屏预算' if d.get('first_screen_over_limit', d.get('pre_h1_over_limit')) else '在预算内'}）",
            f"- **表格与段落密度**：正文均长 `{d.get('avg_prose_chars', 0)} 字` · 表格 `{d.get('table_count', 0)}` 张（占 `{round(d.get('table_char_ratio', 0)*100, 1)}%`，均格 `{d.get('table_cell_avg_chars', 0)}` 字 / 最长 `{d.get('table_cell_max_chars', 0)}` 字）",
            f"- **防御套话候选**：命中 `{scan['defensive_hit_count']}` 处（占 `{round(scan['defensive_char_ratio']*100, 1)}%`，词项：{', '.join(scan['defensive_hits']) or '无'}）",
        ])
        for alert in d.get("alerts") or []:
            lines.append(f"  - ⚠️ {alert}")

    if revision_diff:
        lines.extend([
            "", "---", "", "## 6. 修订前后对比与字数预算核查", "",
            f"- **总字数变化**：`{revision_diff['prev_chars']} → {revision_diff['new_chars']} 字`（`{revision_diff['delta_chars']:+d}`，比例 `{round((revision_diff['char_ratio'] or 1)*100, 1)}%`，{'超出预算' if revision_diff['over_word_budget'] else '符合预算'}）",
            f"- **密度变化**：表格字数 `{revision_diff['delta_table_chars']:+d}` · 正文均长 `{revision_diff['delta_avg_prose_chars']:+.1f} 字`",
        ])
        if revision_diff.get("score_delta"):
            sd = revision_diff["score_delta"]
            lines.append(
                f"- **分值与千字得分**：`内容分 {sd['delta_C']:+g}` · `读懂率 {sd['delta_E']:+g}%` · `实际得分 {sd['delta_V']:+g}` · `表达税 {sd['delta_tax']:+g}` · `千字得分 {revision_diff['v_per_kchar_before']} → {revision_diff['v_per_kchar_after']}`"
            )
        if revision_diff.get("content_halo_checked"):
            if revision_diff.get("new_external_evidence"):
                lines.append("- **内容防重复计奖护栏**：`已声明新增外部证据`（允许内容分随新增事实/数据同步上调）")
            elif revision_diff.get("content_halo_risk"):
                lines.append("- **内容防重复计奖护栏**：`触发告警`（检出疑似把读懂率改进重复计入内容分，详见下方告警）")
            else:
                lines.append("- **内容防重复计奖护栏**：`通过`（纯改写已锁定启发深度，内容分增幅严格对应去注水与冲突修复）")
        for alert in revision_diff.get("alerts") or []:
            lines.append(f"  - ⚠️ {alert}")
    return "\n".join(lines) + "\n"


def render_v2_blocks_html(value_model, scan=None, lang="zh"):
    """Generate offline-safe HTML sections for WordTax cards, bottleneck banner, probes, and ROI table in zh or en."""
    e = lambda v: html_lib.escape(str(v), quote=True)
    s = value_model["scores"]
    w = value_model["profile_weights"]
    ex = value_model["exemptions"]
    diag = value_model.get("diagnosis") or diagnose_bottleneck(s, lang=lang)
    diag_cls = "v2-diag-ok" if diag["primary"] == "both_strong" else "v2-diag-warn"
    is_en = (lang == "en")

    diagnosis_banner = (
        f'<div class="v2-diag {diag_cls}">'
        f'<span class="v2-k">{"Primary Bottleneck Diagnosis (Substance vs. Word Tax)" if is_en else "核心归因诊断（干货少 vs 表达差）"}</span>'
        f'<strong>{e(diag["label"])}</strong>'
        f'<p>{e(diag["summary"])}</p>'
        '</div>'
    )

    if is_en:
        cards = diagnosis_banner + (
            '<div class="v2-grid">'
            f'<div class="v2-card"><span class="v2-k">Content Score (Max 100)</span><strong class="v2-v">{s["C"]}</strong><small>{content_parts(s, "en")} · Purity ×{round(float(s.get("G_purity", 1.0))*100, 1):g}% · Trust ×{round(float(s.get("G_trust", 1.0))*100, 1):g}%</small></div>'
            f'<div class="v2-card"><span class="v2-k">Readability Rate (Max 100%)</span><strong class="v2-v">{s["E"]}%</strong><small>Entry {s["E1"]}% · Structure {s["E2"]}% · Layout {s["E3"]}% · Wording {s["E4"]}%</small></div>'
            f'<div class="v2-card v2-card-primary"><span class="v2-k">Final Score = Content x Readability</span><strong class="v2-v">{s["V"]}/100</strong><small>{e(value_model["band_action"])} · Profile: {e(value_model["profile_label"])}</small></div>'
            f'<div class="v2-card v2-card-tax"><span class="v2-k">Word Tax (Content - Final)</span><strong class="v2-v">-{s["tax"]}</strong><small>Substance points lost to Reading Load</small></div>'
            '</div>'
        )
        dim_specs = (
            ("E1", "Entry (Lead Clarity / Structure Preview / Heading Navigation)", ""),
            ("E2", "Structure (Format Consistency / Logical Flow / Section Focus)", ""),
            ("E3", "Layout (Text Wall Rate / Visual Anchors / Layout Density / Visuals & Page)", "Exempt from Text Wall penalty" if ex["exempt_wall_penalty"] else ""),
            ("E4", "Wording (Example Discipline / Sentence Clarity / Term Clarity)", ""),
        )
    else:
        cards = diagnosis_banner + (
            '<div class="v2-grid">'
            f'<div class="v2-card"><span class="v2-k">内容分（满分 100）</span><strong class="v2-v">{s["C"]}</strong><small>{content_parts(s)} · 纯度 ×{round(float(s.get("G_purity", 1.0))*100, 1):g}% · 可信度 ×{round(float(s.get("G_trust", 1.0))*100, 1):g}%</small></div>'
            f'<div class="v2-card"><span class="v2-k">读懂率（满分 100%）</span><strong class="v2-v">{s["E"]}%</strong><small>入口 {s["E1"]}% · 结构 {s["E2"]}% · 版面 {s["E3"]}% · 文字 {s["E4"]}%</small></div>'
            f'<div class="v2-card v2-card-primary"><span class="v2-k">实际得分 = 内容分 × 读懂率</span><strong class="v2-v">{s["V"]}/100</strong><small>{e(value_model["band_action"])} · 文体：{e(value_model["profile_label"])}</small></div>'
            f'<div class="v2-card v2-card-tax"><span class="v2-k">表达税（内容分 − 实际得分）</span><strong class="v2-v">−{s["tax"]}</strong><small>白白交掉的表达摩擦分</small></div>'
            '</div>'
        )
        dim_specs = (
            ("E1", "入口（开头结论 / 结构导览 / 目录跳读）", ""),
            ("E2", "结构（格式统一 / 逻辑连贯 / 一节一事）", ""),
            ("E3", "版面（文字墙率 / 视觉锚点 / 版面密度 / 图表实页）", "已豁免文字墙惩罚" if ex["exempt_wall_penalty"] else ""),
            ("E4", "文字（例子从属 / 句式流畅度 / 术语易懂）", ""),
        )

    dim_rows = []
    for key, label, note in dim_specs:
        cap = round(w[key] * 100.0, 2)
        pct = min(100.0, (s[key] / cap * 100.0) if cap > 0 else 0.0)
        badge = f' <small class="v2-badge">{e(note)}</small>' if note else ""
        dim_rows.append(
            f'<tr><th scope="row">{e(label)}{badge}</th>'
            f'<td>{s[key]}% / {cap:g}%</td>'
            f'<td><div class="v2-bar"><span style="width:{pct:.1f}%"></span></div></td></tr>'
        )
    e_table = (
        f'<div class="table-wrap"><table><thead><tr><th>{"Readability Dimension" if is_en else "表达维度"}</th><th>{"Score / Cap" if is_en else "实得 / 权重上限"}</th><th>{"Attainment" if is_en else "达成度"}</th></tr></thead>'
        f'<tbody>{"".join(dim_rows)}</tbody></table></div>'
    )

    probes_html = ""
    if value_model.get("probes"):
        items = "".join(
            f'<article><h3>{e(p["question"])} <small><code>{e(p["id"])}</code></small></h3><p>{e(p["finding"])}</p></article>'
            for p in value_model["probes"]
        )
        probes_html = f'<section id="probes"><h2>{"Applicable Probes" if is_en else "适用探针"}</h2>{items}</section>'

    roi_rows = "".join(
        f'<tr><td>P{i}</td><td>{e(item["lever"])}</td><td>{e(item["current"])}</td><td>{e(item["target"])}</td><td><strong>+{item["delta_v"]}</strong></td></tr>'
        for i, item in enumerate(value_model["rewrite_roi"], 1)
    )
    roi_html = (
        f'<section id="roi"><h2>{"Rewrite Priority by Score Gain" if is_en else "改稿提分优先级（按预计提分排序）"}</h2>'
        + (f'<div class="table-wrap"><table><thead><tr><th>{"Rank" if is_en else "顺位"}</th><th>{"Rewrite Lever" if is_en else "改稿方向"}</th><th>{"Current" if is_en else "当前"}</th><th>{"Target" if is_en else "目标"}</th><th>{"Est. Score Gain" if is_en else "预计提分"}</th></tr></thead><tbody>{roi_rows}</tbody></table></div>'
           if roi_rows else f'<p>{"All dimensions are at cap; no rewrite needed." if is_en else "当前各项已达上限，无需改稿。"}</p>')
        + '</section>'
    )

    scan_html = ""
    if scan:
        d = scan.get("density") or {}
        if is_en:
            kind_lbl = {"list_item": "List item", "prose": "Prose block"}
            walls = "".join(f'<li><code>{kind_lbl.get(w_item["kind"], w_item["kind"])} · {w_item["chars"]} chars</code> {e(w_item["preview"])}</li>' for w_item in scan["wall_blocks"])
            alerts = "".join(f'<li>WARNING: {e(a)}</li>' for a in _localized_density_alerts(d, lang="en"))
            scan_html = (
                '<section id="scannability"><h2>Static Reading Load &amp; Layout Scan</h2>'
                f'<p>Text Wall Rate <strong>{round(scan["r_wall"]*100,1)}%</strong> · Visual Anchors <strong>{round(scan["rho_bold"]*100,1)}%</strong> (score={scan["s_anchor"]}) · '
                f'Lead <strong>{scan["lead_chars"]} chars</strong> · First Screen <strong>{d.get("pre_h1_chars", 0)} chars</strong> · '
                f'Tables <strong>{d.get("table_count", 0)}</strong> (avg {d.get("table_cell_avg_chars", 0)} chars/cell) · '
                f'Hedging Clutter candidates <strong>{scan["defensive_hit_count"]}</strong> ({round(scan["defensive_char_ratio"]*100,1)}%)</p>'
                + (f'<ul>{alerts}</ul>' if alerts else '')
                + (f'<ul>{walls}</ul>' if walls else '<p class="note">No prose or list-item text walls detected.</p>')
                + '</section>'
            )
        else:
            kind_lbl = {"list_item": "超长列表项", "prose": "超长段落"}
            walls = "".join(f'<li><code>{kind_lbl.get(w_item["kind"], w_item["kind"])} · {w_item["chars"]}字</code> {e(w_item["preview"])}</li>' for w_item in scan["wall_blocks"])
            alerts = "".join(f'<li>⚠️ {e(a)}</li>' for a in (d.get("alerts") or []))
            scan_html = (
                '<section id="scannability"><h2>静态阅读负担与版面体检</h2>'
                f'<p>文字墙率 <strong>{round(scan["r_wall"]*100,1)}%</strong> · 加粗密度 <strong>{round(scan["rho_bold"]*100,1)}%</strong>（锚点得分={scan["s_anchor"]}）· '
                f'首段 <strong>{scan["lead_chars"]} 字</strong> · 首屏导语 <strong>{d.get("pre_h1_chars", 0)} 字</strong> · '
                f'表格 <strong>{d.get("table_count", 0)} 张</strong>（均格 {d.get("table_cell_avg_chars", 0)} 字）· '
                f'防御套话候选 <strong>{scan["defensive_hit_count"]} 处</strong>（{round(scan["defensive_char_ratio"]*100,1)}%）</p>'
                + (f'<ul>{alerts}</ul>' if alerts else '')
                + (f'<ul>{walls}</ul>' if walls else '<p class="note">未检出超长连续文字墙或超长列表项。</p>')
                + '</section>'
            )

    return {"cards": cards, "e_table": e_table, "probes": probes_html, "roi": roi_html, "scan": scan_html}


V2_EXTRA_CSS = """
.v2-diag{margin:16px 0;padding:14px 16px;border-radius:8px;border:1px solid var(--tg-rule);display:grid;gap:4px}
.v2-diag-warn{background:#fef7e6;border-color:#e6c98a}
.v2-diag-ok{background:#eaf5ef;border-color:var(--tg-accent)}
.v2-diag strong{font-size:18px}
.v2-diag p{margin:2px 0 0}
.v2-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin:18px 0}
.v2-card{background:var(--tg-soft);border:1px solid var(--tg-rule);border-radius:8px;padding:14px 16px;display:grid;gap:4px}
.v2-card-primary{border-color:var(--tg-accent);background:#eaf5ef}
.v2-card-tax{border-color:#e2c2c6;background:#fdf4f5}
.v2-k{font-size:13px;color:var(--tg-muted)}
.v2-v{font-size:26px;line-height:1.2}
.v2-bar{height:10px;background:var(--tg-soft);border:1px solid var(--tg-rule);border-radius:999px;overflow:hidden;min-width:120px}
.v2-bar span{display:block;height:100%;background:var(--tg-accent)}
.v2-badge{display:inline-block;margin-left:6px;padding:1px 6px;border-radius:4px;background:var(--tg-soft);border:1px solid var(--tg-rule);font-weight:400}
.wt-stack-sm>*+*{margin-top:10px}.wt-stack-xs>*+*{margin-top:6px}
.wt-flex-between{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px}
.wt-flex-wrap{display:flex;flex-wrap:wrap;align-items:center;gap:6px}
.wt-pill{display:inline-flex;align-items:center;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600;border:1px solid var(--tg-rule);background:#fff;color:var(--tg-muted);white-space:nowrap}
.wt-pill-ok{border-color:#8cd0ad;background:#ecf8f1;color:#157347}
.wt-pill-blue{border-color:#a9c7ee;background:#eef4fc;color:#1e5aa8}
.wt-pill-warn{border-color:#e7c985;background:#fef7e8;color:#9a5b13}
.wt-pill-err{border-color:#efb4b1;background:#fef2f2;color:#bd2c27}
.wt-lens-item{padding:11px 13px;border-radius:8px;border:1px solid var(--tg-rule);background:var(--tg-soft);display:flex;flex-direction:column;gap:6px}
.wt-list{margin:4px 0 0;padding-left:18px;font-size:14px;color:var(--tg-ink)}.wt-list li+li{margin-top:4px}
.wt-xs{font-size:13px}.wt-bold{font-weight:700}.wt-muted{color:var(--tg-muted)}
"""


def render_standalone_lite_html(title, scan, value_model, output_dir, base_css, lens_report=None, lenses_mod=None, revision_diff=None, lang="zh"):
    """Render the WordTax Standard Three-Layer HTML report (inline CSS/SVG/JS, dual-environment identical) in zh or en."""
    import importlib.util
    out = Path(output_dir)
    if out.exists():
        raise ValueError("Use a new HTML output directory; preserve previous reports")
    out.mkdir(parents=True)
    spec = importlib.util.spec_from_file_location("wt_report_template", Path(__file__).with_name("report_template.py"))
    tpl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tpl)
    d_alerts = _localized_density_alerts((scan or {}).get("density"), lang=lang)
    d_advisories = _localized_density_advisories((scan or {}).get("density"), lang=lang)
    doc = tpl.render_standard_html(
        title, scan, value_model,
        lens_report=lens_report, lenses_mod=lenses_mod,
        revision_diff=revision_diff, lang=lang, density_alerts=d_alerts,
        density_advisories=d_advisories,
        opening_html=opening_html(opening_prescriptions(value_model), lang), opening_css=OPENING_CSS,
    )
    path = out / "evaluation.html"
    path.write_text(doc, encoding="utf-8")
    return {"html": str(path)}
