"""Deterministic score selection and v2.4.1 Scenario-Native Scorecard x Nonlinear Readability scoring."""
import math
import json
from pathlib import Path
import re


# WordTax v2.4.0 Scenario-Native Scorecards (Active-Only Items + Auto-Normalization to 84 + 16 = 100)
# Disabled items have 0 weight, never alert in ledger, never enter ROI, and sync-disable corresponding probes.
NON_LEAN_KEYS = ("cov_req", "r_claim", "s_insight", "r_numeric", "r_boundary", "s_judgment", "s_action")

SCORING_CONFIG = json.loads((Path(__file__).resolve().parents[1] / "config/scoring.json").read_text(encoding="utf-8"))
SCENARIO_SCORECARDS = {
    name: {
        **{key: tuple(card[key]) for key in ("required", "conditional", "disabled")},
        "ladder_chain": tuple(card.get("ladder_chain") or ()),
        "conditional_defaults": card["conditional_defaults"],
        "weights": {key: float(card[key]) for key in (*NON_LEAN_KEYS, "C_lean")},
    }
    for name, card in SCORING_CONFIG["C_content"]["scenario_weights"].items()
}

# Backwards-compatible alias exposing raw base weight profiles
CONTENT_WEIGHT_PROFILES = {k: dict(v["weights"]) for k, v in SCENARIO_SCORECARDS.items()}

DEFAULT_SCENARIO = "decision"


def _normalize_budget(raw_map, budget=84.0):
    """Proportionally scale positive entries in raw_map so their rounded sum equals budget exactly."""
    active = {k: float(v) for k, v in raw_map.items() if float(v) > 0.0}
    total = sum(active.values())
    if not active or total <= 0.0:
        return {k: 0.0 for k in raw_map}
    if abs(total - budget) < 1e-6:
        return {k: round(float(v), 1) for k, v in raw_map.items()}
    scaled = {k: (v / total) * budget for k, v in active.items()}
    rounded = {k: round(v, 1) for k, v in scaled.items()}
    diff = round(budget - sum(rounded.values()), 1)
    if abs(diff) >= 0.05:
        # Adjust the key with the largest positive weight so total closes to exact budget
        anchor = max(active.keys(), key=lambda k: active[k])
        rounded[anchor] = round(rounded[anchor] + diff, 1)
    return {k: rounded.get(k, 0.0) for k in raw_map}


def get_content_weights(scenario=None, custom_weights=None, conditional_active=None):
    """Return scenario-native active/N/A item status + auto-normalized 100-pt weight dict."""
    scen = str(scenario or DEFAULT_SCENARIO).strip().lower()
    if scen not in SCENARIO_SCORECARDS:
        scen = DEFAULT_SCENARIO
    card = SCENARIO_SCORECARDS[scen]

    if custom_weights:
        # Custom override path (used by tests / counterfactual comparisons)
        base = {k: float(custom_weights.get(k, card["weights"][k])) for k in card["weights"]}
        item_status = {"r_dry": "active"}
        for k in NON_LEAN_KEYS:
            item_status[k] = "active" if base.get(k, 0.0) > 0.0 else "not_applicable"
        active_items = ["r_dry"] + [k for k in NON_LEAN_KEYS if item_status[k] == "active"]
        disabled_items = [k for k in NON_LEAN_KEYS if item_status[k] == "not_applicable"]
    else:
        cond_flags = dict(card["conditional_defaults"])
        if isinstance(conditional_active, dict):
            for k in card["conditional"]:
                if k in conditional_active and conditional_active[k] is not None:
                    val = conditional_active[k]
                    cond_flags[k] = bool(val["active"]) if isinstance(val, dict) else bool(val)

        item_status = {"r_dry": "active"}
        raw_non_lean = {}
        for k in NON_LEAN_KEYS:
            if k in card["disabled"]:
                item_status[k] = "not_applicable"
                raw_non_lean[k] = 0.0
            elif k in card["conditional"]:
                is_on = bool(cond_flags.get(k, False))
                item_status[k] = "active" if is_on else "not_applicable"
                raw_non_lean[k] = card["weights"][k] if is_on else 0.0
            else:
                item_status[k] = "active"
                raw_non_lean[k] = card["weights"][k]

        lean_w = float(card["weights"]["C_lean"])
        norm_non_lean = _normalize_budget(raw_non_lean, budget=100.0 - lean_w)
        base = {"C_lean": lean_w, **norm_non_lean}
        active_items = ["r_dry"] + [k for k in NON_LEAN_KEYS if item_status[k] == "active"]
        disabled_items = [k for k in NON_LEAN_KEYS if item_status[k] == "not_applicable"]

    # v3.0 3-Tier Nested Ladder weights (W1 Facts + W2 Reasoning + W3 Action = 100)
    if scen == "execution":
        w_facts = round(base["cov_req"] + base["r_claim"] + base["r_numeric"], 1)
        w_reason = 0.0
        w_action = round(base["r_boundary"] + base["s_judgment"] + base["s_action"], 1)
    else:
        w_facts = round(base["cov_req"] + base["r_claim"] + base["r_numeric"], 1)
        w_reason = round(base["s_insight"] + base["r_boundary"], 1)
        w_action = round(base["s_judgment"] + base["s_action"], 1)

    c_res_max = round(base["cov_req"] + base["r_claim"] + base["s_insight"], 1)
    c_lean_max = round(base["C_lean"], 1)
    c_rig_max = round(base["r_numeric"] + base["r_boundary"], 1)
    c_dec_max = round(base["s_judgment"] + base["s_action"], 1)
    tier_max_map = {"L1": w_facts, "L2": w_reason, "L3": w_action}
    active_chain = [t for t in (card.get("ladder_chain") or ()) if tier_max_map.get(t, 0.0) > 0.0]
    return {
        "scenario": scen,
        "ladder_chain": active_chain,
        "weights": base,
        "item_status": item_status,
        "active_items": active_items,
        "disabled_items": disabled_items,
        "conditional_items": list(card["conditional"]),
        "C_facts_max": w_facts,
        "C_reasoning_max": w_reason,
        "C_action_max": w_action,
        "C_research_max": c_res_max,
        "C_lean_max": c_lean_max,
        "C_rigor_max": c_rig_max,
        "C_decision_max": c_dec_max,
    }


def clamp(value, low, high):
    return max(low, min(high, value))


def compute_accuracy_cap(flaws_local=0, flaws_core=0, flaws_fabricated=0, legacy_truth_gate=None):
    """Compute v2.4.1 Core-Flaw-Only 5-Step Accelerating Accuracy Cap (0..100).

    Local flaws (flaws_local) are accepted for backward compatibility/audit only and do NOT
    trigger Accuracy Cap — they are scored solely inside their corresponding content/expression
    sub-items to prevent double-counting and cross-model cap cliffs.

    Core flaws (n = flaws_core) drive a 5-step accelerating proportional-decay curve (Option B):
      - fabricated >= 1 or n >= 5 -> 0 (100% fuse)
      - n = 0 -> 100
      - 1 <= n <= 4 -> round(100 * exp(-0.19 * n^1.5))
        n=1 -> 83 (-17%, blocks >=85 excellent bar)
        n=2 -> 58 (-30% of remaining, drops below 60 passing bar)
        n=3 -> 37 (-36% of remaining)
        n=4 -> 22 (-41% of remaining)
        n>=5 or fabricated >= 1 -> 0 (-100% fuse)
    Backward-compatible with legacy discrete truth_gate in {1.0, 0.7, 0.4, 0.0} when flaws_core == 0.
    Returns (accuracy_cap: int, core_risk_units: int, flaws_local: int, flaws_core: int, flaws_fabricated: int).
    """
    n_local = max(0, int(flaws_local or 0))
    n_core = max(0, int(flaws_core or 0))
    n_fab = max(0, int(flaws_fabricated or 0))

    if n_fab >= 1:
        return 0, 99, n_local, n_core, n_fab

    if n_core == 0 and legacy_truth_gate is not None:
        lg = float(legacy_truth_gate)
        if lg < 0.999:
            if lg <= 0.01:
                return 0, 99, n_local, 0, 1
            if lg <= 0.45:
                n_core = 2
            elif lg <= 0.75:
                n_core = 1
            else:
                return int(round(clamp(lg * 100.0, 0.0, 100.0))), 1, n_local, 1, 0

    if n_core <= 0:
        return 100, 0, n_local, 0, 0
    if n_core >= 5:
        return 0, n_core, n_local, n_core, 0
    cap = int(round(100.0 * math.exp(-0.19 * (n_core ** 1.5))))
    return cap, n_core, n_local, n_core, 0


def validate_defect_ledger(defect_ledger, lang="zh"):
    """Enforce '1 Defect = 1 Primary Expression Dimension' anti-double-counting guardrail (v2.4.4).

    Accepts a list of {span, dimension, metric?, reason} objects. Rejects blaming the exact
    same text span (or >=80% overlapping span of >=10 normalized chars) across two different
    expression dimensions (E1/E2/E3/E4).
    """
    if defect_ledger is None:
        return None
    if not isinstance(defect_ledger, list):
        raise ValueError("readability.defect_ledger must be a list of defect objects")

    valid_dims = {"E1", "E2", "E3", "E4", "C"}
    dim_labels = {
        "E1": "入口 (Entry)", "E2": "结构 (Structure)",
        "E3": "版面 (Layout)", "E4": "文字 (Wording)", "C": "内容 (Content)",
    }
    norm_re = re.compile(r"[\s`*_~\"'“”‘’()（）\[\]【】,，.。:：;；!！?？\-—]+")
    cleaned = []
    seen_expr = []  # list of (norm_span, dim, raw_span)

    for idx, item in enumerate(defect_ledger):
        if not isinstance(item, dict):
            raise ValueError(f"readability.defect_ledger[{idx}] must be an object")
        span = str(item.get("span") or "").strip()
        dim = str(item.get("dimension") or "").strip().upper()
        reason = str(item.get("reason") or "").strip()
        metric = str(item.get("metric") or "").strip()
        if not span:
            raise ValueError(f"readability.defect_ledger[{idx}].span must be a nonempty string")
        if dim not in valid_dims:
            raise ValueError(f"readability.defect_ledger[{idx}].dimension must be one of {sorted(valid_dims)}")
        if not reason:
            raise ValueError(f"readability.defect_ledger[{idx}].reason must be a nonempty string")

        norm_s = norm_re.sub("", span).lower()
        if dim in {"E1", "E2", "E3", "E4", "C"} and norm_s:
            for prev_norm, prev_dim, prev_raw in seen_expr:
                if prev_dim == dim:
                    continue
                # Guard 1: E1/E2/E3/E4 mutual exclusivity; Guard 2 (v3.4): C vs E4 bloat/syntax decoupling
                expr_pair = (prev_dim in {"E1", "E2", "E3", "E4"} and dim in {"E1", "E2", "E3", "E4"})
                c_e4_pair = ({prev_dim, dim} == {"C", "E4"})
                if not (expr_pair or c_e4_pair):
                    continue
                is_dup = (norm_s == prev_norm)
                if not is_dup and min(len(norm_s), len(prev_norm)) >= 10:
                    shorter, longer = (norm_s, prev_norm) if len(norm_s) <= len(prev_norm) else (prev_norm, norm_s)
                    if shorter in longer and (len(shorter) / max(1, len(longer))) >= 0.80:
                        is_dup = True
                if is_dup:
                    if c_e4_pair:
                        if lang == "en":
                            raise ValueError(
                                f"Duplicate Content-vs-Wording attribution: span '{span[:40]}' is blamed on both Content (C) and Wording (E4). Assign macro filler paragraphs solely to Content Substance Ratio, and sentence-level syntax traps solely to Sentence Clarity."
                            )
                        raise ValueError(
                            f"同一处原文不得同时记入 内容(C) 与 表达·文字(E4)：「{span[:40]}」跨模块重复计费；整段废话注水唯一归口内容纯度，句级绕弯唯一归口句式流畅度。"
                        )
                    if lang == "en":
                        raise ValueError(
                            f"Duplicate cross-dimension defect attribution: span '{span[:40]}' is blamed on both {dim_labels[prev_dim]} and {dim_labels[dim]}. Assign each defect to one primary dimension only."
                        )
                    raise ValueError(
                        f"同一处原文缺陷不得跨表达维度重复归责：「{span[:40]}」同时被记入 {dim_labels[prev_dim]} 与 {dim_labels[dim]}，请只保留 1 个主归属维度。"
                    )
            seen_expr.append((norm_s, dim, span))

        cleaned.append({"span": span, "dimension": dim, "metric": metric, "reason": reason})

    return cleaned


def compute_readability_ledger(entry_ledger=None, structure_ledger=None,
                               layout_ledger=None, wording_ledger=None,
                               profile="functional", audience="peer",
                               existing_e3=None, lang="zh",
                               effective_units=None):
    """Deterministically compute all 4 Readability dimensions (E1..E4) from objective
    profile-aware binary checklists and numerator/denominator ledgers (v2.4.4+).

    Profile-aware adaptation:
      - functional: Full 4-dim objective ledger (verified -64% all-4-dim halo loss, -22% MAE);
                    short functional answers (<=350 equiv. units, smooth 350..700 ramp) gracefully
                    exempt formal multi-section roadmap & multi-heading penalties.
      - message:    Exempts multi-level heading count penalty & formal section-order roadmap.
      - creative:   Exempts formal section-order roadmap & protects vivid imagery/metaphors.
      - literary:   Exempts wall-text penalty, bold anchors, and inverted-pyramid / jargon ledgers
                    (returns empty override for exempted dimensions so semantic review governs).
    """
    is_en = (lang == "en")
    prof = str(profile or "functional").strip().lower()
    aud = str(audience or "peer").strip().lower()
    eff_u = float(effective_units) if effective_units is not None else None
    short_w = 0.0
    if eff_u is not None and prof == "functional":
        if eff_u <= 350.0:
            short_w = 1.0
        elif eff_u < 700.0:
            short_w = (700.0 - eff_u) / 350.0
    is_short_func = (short_w >= 1.0)
    out = {"E1": {}, "E2": {}, "E3": {}, "E4": {}, "notes": {}, "raw": {}, "profile_mode": prof}

    def _bin(d, k, prefix, default=None):
        v = d.get(k)
        if v is None and default is not None:
            return default
        if type(v) is bool:
            return 1 if v else 0
        if type(v) is int and v in (0, 1):
            return v
        raise ValueError(f"{prefix}.{k} must be 0 or 1")

    def _int_ge(d, k, lo, prefix, default=None):
        v = d.get(k)
        if v is None and default is not None:
            return default
        if type(v) is not int or v < lo:
            raise ValueError(f"{prefix}.{k} must be an integer >= {lo}")
        return v

    mk = lambda v: "✓" if v else "✗"

    # E1: Entry objective ledger (exempt for literary)
    if entry_ledger is not None:
        if not isinstance(entry_ledger, dict):
            raise ValueError("readability.entry_ledger must be an object")
        if prof == "literary":
            out["notes"]["entry_exempt"] = (
                "Literary profile: inverted-pyramid checklist exempted; semantic opening review applies."
                if is_en else "文学文体豁免倒金字塔与目录清单，沿用语义评审。"
            )
        else:
            c1 = _bin(entry_ledger, "c1_core_conclusion", "readability.entry_ledger")
            c2 = _bin(entry_ledger, "c2_action_or_impact", "readability.entry_ledger")
            c3 = _bin(entry_ledger, "c3_scope_or_subject", "readability.entry_ledger")
            odc = _bin(entry_ledger, "opening_disclaimer_clutter", "readability.entry_ledger", default=0)
            ouj = _bin(entry_ledger, "opening_undefined_jargon", "readability.entry_ledger", default=0)
            ovo = _bin(entry_ledger, "opening_visual_overload", "readability.entry_ledger", default=0)
            lead_hit = round(max(0.0, 0.45 * c1 + 0.30 * c2 + 0.25 * c3 - 0.15 * odc), 4)
            if ouj:
                lead_hit = min(lead_hit, 0.50)
            if ovo:
                lead_hit = min(lead_hit, 0.70)

            roadmap_short_exempted = False
            if prof in ("message", "creative"):
                ho = _bin(entry_ledger, "has_section_order", "readability.entry_ledger", default=1)
                hj = _bin(entry_ledger, "has_jump_path", "readability.entry_ledger", default=1)
                roadmap_preview = 1.0 if (entry_ledger.get("has_section_order") is None and entry_ledger.get("has_jump_path") is None) else round(0.55 * ho + 0.45 * hj, 4)
            elif short_w > 0.0:
                ho = _bin(entry_ledger, "has_section_order", "readability.entry_ledger", default=1)
                hj = _bin(entry_ledger, "has_jump_path", "readability.entry_ledger", default=1)
                raw_rm = 1.0 if (entry_ledger.get("has_section_order") is None and entry_ledger.get("has_jump_path") is None) else round(0.55 * ho + 0.45 * hj, 4)
                blended_rm = round(short_w * 1.0 + (1.0 - short_w) * raw_rm, 4)
                roadmap_short_exempted = (blended_rm > raw_rm + 1e-9) or (entry_ledger.get("has_section_order") is None and entry_ledger.get("has_jump_path") is None)
                roadmap_preview = blended_rm
            else:
                ho = _bin(entry_ledger, "has_section_order", "readability.entry_ledger")
                hj = _bin(entry_ledger, "has_jump_path", "readability.entry_ledger")
                roadmap_preview = round(0.55 * ho + 0.45 * hj, 4)

            h_lo = 0 if (prof == "message" or short_w > 0.0) else 1
            h_def = 1 if (prof == "message" or short_w > 0.0) else None
            ht = _int_ge(entry_ledger, "headings_total", h_lo, "readability.entry_ledger", default=h_def)
            hi = _int_ge(entry_ledger, "headings_informative", 0, "readability.entry_ledger", default=h_def)
            oh = _int_ge(entry_ledger, "overlong_headings", 0, "readability.entry_ledger", default=0)
            if hi > ht:
                raise ValueError("readability.entry_ledger.headings_informative cannot exceed headings_total")
            heading_short_exempted = False
            if prof == "message":
                heading_nav = 1.0 if (ht <= 1 and (ht == 0 or hi >= 1)) else round(hi / ht, 4)
            else:
                raw_hnav = 0.20 if ht <= 1 else round(hi / ht, 4)
                if ht <= 1 and short_w > 0.0:
                    heading_nav = round(short_w * 1.0 + (1.0 - short_w) * raw_hnav, 4)
                    heading_short_exempted = True
                else:
                    heading_nav = raw_hnav
                # v2.4.5: prevent sentence-stuffed headings (>18 chars) from gaming heading_nav
                if ht >= 4 and oh >= 3:
                    heading_nav = round(max(0.0, heading_nav - min(0.25, 0.05 * oh)), 4)

            out["E1"] = {
                "lead_hit": lead_hit,
                "roadmap_preview": roadmap_preview,
                "heading_nav": heading_nav,
            }
            out["raw"]["entry_ledger"] = {
                "c1_core_conclusion": c1, "c2_action_or_impact": c2, "c3_scope_or_subject": c3,
                "opening_disclaimer_clutter": odc,
                "has_section_order": ho, "has_jump_path": hj,
                "headings_total": ht, "headings_informative": hi, "overlong_headings": oh,
            }
            if is_en:
                odc_note = " · Opening disclaimer clutter (-0.15)" if odc else ""
                out["notes"]["lead_hit"] = f"Objective ledger: Conclusion {mk(c1)} · Impact/Action {mk(c2)} · Subject/Scope {mk(c3)}{odc_note} → {lead_hit:.2f}"
                out["notes"]["roadmap_preview"] = (
                    f"Message/Creative profile: formal roadmap exempted → {roadmap_preview:.2f}"
                    if prof in ("message", "creative") and entry_ledger.get("has_section_order") is None else
                    f"Short functional text ({int(round(eff_u))} equiv. units): formal roadmap {'exempted' if is_short_func else 'smoothed'} → {roadmap_preview:.2f}"
                    if roadmap_short_exempted else
                    f"Objective ledger: Section order {mk(ho)} · Valid jump path {mk(hj)} → {roadmap_preview:.2f}"
                )
                out["notes"]["heading_nav"] = (
                    f"Message profile: multi-heading penalty exempted ({hi}/{ht}) → {heading_nav:.2f}"
                    if prof == "message" else
                    f"Short functional text ({int(round(eff_u))} equiv. units): multi-heading penalty {'exempted' if is_short_func else 'smoothed'} ({hi}/{ht}) → {heading_nav:.2f}"
                    if heading_short_exempted else
                    f"Objective ledger: {hi}/{ht} informative headings → {heading_nav:.2f}"
                )
            else:
                odc_note = " · 首屏免责噪音(−0.15)" if odc else ""
                out["notes"]["lead_hit"] = f"客观账本：核心结论{mk(c1)} · 影响/行动{mk(c2)} · 主体范围{mk(c3)}{odc_note} → {lead_hit:.2f}"
                out["notes"]["roadmap_preview"] = (
                    f"{'工作消息' if prof == 'message' else '创意文案'}豁免长文板块导览 → {roadmap_preview:.2f}"
                    if prof in ("message", "creative") and entry_ledger.get("has_section_order") is None else
                    f"短篇功能稿（{int(round(eff_u))} 等效字）{'豁免' if is_short_func else '平滑过渡'}长文板块导览 → {roadmap_preview:.2f}"
                    if roadmap_short_exempted else
                    f"客观账本：板块顺序预告{mk(ho)} · 有效跳读指引{mk(hj)} → {roadmap_preview:.2f}"
                )
                out["notes"]["heading_nav"] = (
                    f"工作消息豁免多级目录惩罚（{hi}/{ht}）→ {heading_nav:.2f}"
                    if prof == "message" else
                    f"短篇功能稿（{int(round(eff_u))} 等效字）{'豁免' if is_short_func else '平滑过渡'}多级目录惩罚（{hi}/{ht}）→ {heading_nav:.2f}"
                    if heading_short_exempted else
                    f"客观账本：{hi}/{ht} 个标题自带信息量 → {heading_nav:.2f}"
                )

    # E2: Structure objective ledger (exempt for literary)
    if structure_ledger is not None:
        if not isinstance(structure_ledger, dict):
            raise ValueError("readability.structure_ledger must be an object")
        if prof == "literary":
            out["notes"]["structure_exempt"] = (
                "Literary profile: parallel-tag checklist exempted; semantic narrative flow applies."
                if is_en else "文学文体豁免职场并列标签清单，沿用叙事结构语义评审。"
            )
        else:
            pt = _int_ge(structure_ledger, "parallel_total", 0, "readability.structure_ledger")
            pc = _int_ge(structure_ledger, "parallel_consistent", 0, "readability.structure_ledger")
            if pc > pt:
                raise ValueError("readability.structure_ledger.parallel_consistent cannot exceed parallel_total")
            cb = _int_ge(structure_ledger, "coherence_breaks", 0, "readability.structure_ledger")
            st = _int_ge(structure_ledger, "sections_total", 0, "readability.structure_ledger")
            sf = _int_ge(structure_ledger, "sections_focused", 0, "readability.structure_ledger")
            if sf > st:
                raise ValueError("readability.structure_ledger.sections_focused cannot exceed sections_total")

            r_uniform = 1.0 if pt == 0 else round(pc / pt, 4)
            r_coherence = round(max(0.0, 1.0 - 0.30 * cb), 4)
            r_one_job = 1.0 if st == 0 else round(sf / st, 4)
            out["E2"] = {
                "r_uniform": r_uniform,
                "r_coherence": r_coherence,
                "r_one_job": r_one_job,
            }
            out["raw"]["structure_ledger"] = {
                "parallel_total": pt, "parallel_consistent": pc,
                "coherence_breaks": cb,
                "sections_total": st, "sections_focused": sf,
            }
            if is_en:
                out["notes"]["r_uniform"] = f"Objective ledger: {pc}/{pt} consistent parallel groups → {r_uniform:.2f}" if pt > 0 else "Objective ledger: no parallel group required → 1.00"
                out["notes"]["r_coherence"] = f"Objective ledger: {cb} hard structural break(s) → {r_coherence:.2f}"
                out["notes"]["r_one_job"] = f"Objective ledger: {sf}/{st} single-focus sections → {r_one_job:.2f}" if st > 0 else "Objective ledger: no subsection split required → 1.00"
            else:
                out["notes"]["r_uniform"] = f"客观账本：{pc}/{pt} 组并列项骨架一致 → {r_uniform:.2f}" if pt > 0 else "客观账本：无须并列分组 → 1.00"
                out["notes"]["r_coherence"] = f"客观账本：{cb} 处显性跨节补丁/因果硬断层 → {r_coherence:.2f}"
                out["notes"]["r_one_job"] = f"客观账本：{sf}/{st} 个章节聚焦单一主题 → {r_one_job:.2f}" if st > 0 else "客观账本：短文无多节拆分 → 1.00"

    # E3: Layout objective ledger (literary exempts wall & bold anchor)
    if layout_ledger is not None:
        if not isinstance(layout_ledger, dict):
            raise ValueError("readability.layout_ledger must be an object")
        ex_e3 = existing_e3 if isinstance(existing_e3, dict) else {}
        if prof == "literary":
            r_wall = 0.0
            s_anchor = float(layout_ledger.get("s_anchor", ex_e3.get("s_anchor", 1.0)))
        else:
            raw_rw = layout_ledger.get("r_wall", ex_e3.get("r_wall"))
            raw_sa = layout_ledger.get("s_anchor", ex_e3.get("s_anchor"))
            if raw_rw is None or raw_sa is None:
                raise ValueError("readability.layout_ledger requires r_wall and s_anchor (in layout_ledger or readability.E3)")
            r_wall = round(clamp(float(raw_rw), 0.0, 1.0), 4)
            s_anchor = round(clamp(float(raw_sa), 0.0, 1.0), 4)

        fsc = _bin(layout_ledger, "first_screen_clean", "readability.layout_ledger")
        tcmp = _bin(layout_ledger, "tables_compact", "readability.layout_ledger", default=(1 if prof in ("message", "literary") else None))
        brth = _bin(layout_ledger, "breathing_rhythm", "readability.layout_ledger")
        vhier = _bin(layout_ledger, "visual_hierarchy", "readability.layout_ledger", default=(1 if prof == "literary" else None))
        vt = _int_ge(layout_ledger, "visuals_total", 0, "readability.layout_ledger", default=0)
        vp = _int_ge(layout_ledger, "visuals_passed", 0, "readability.layout_ledger", default=0)
        if vp > vt:
            raise ValueError("readability.layout_ledger.visuals_passed cannot exceed visuals_total")

        s_layout = round(0.25 * (fsc + tcmp + brth + vhier), 4)
        s_page = 1.0 if vt == 0 else round(vp / vt, 4)
        out["E3"] = {
            "r_wall": r_wall,
            "s_anchor": s_anchor,
            "s_layout": s_layout,
            "s_page": s_page,
        }
        out["raw"]["layout_ledger"] = {
            "r_wall": r_wall, "s_anchor": s_anchor,
            "first_screen_clean": fsc, "tables_compact": tcmp,
            "breathing_rhythm": brth, "visual_hierarchy": vhier,
            "visuals_total": vt, "visuals_passed": vp,
        }
        if is_en:
            out["notes"]["s_layout"] = f"Objective ledger: First-screen {mk(fsc)} · Compact tables {mk(tcmp)} · Breathing {mk(brth)} · Hierarchy {mk(vhier)} → {s_layout:.2f}"
            out["notes"]["s_page"] = f"Objective ledger: {vp}/{vt} visuals passed 4-point check → {s_page:.2f}" if vt > 0 else "Objective ledger: pure text (0 visuals) → 1.00"
        else:
            out["notes"]["s_layout"] = f"客观账本：首屏清爽{mk(fsc)} · 表格紧凑{mk(tcmp)} · 换气充分{mk(brth)} · 层次清晰{mk(vhier)} → {s_layout:.2f}"
            out["notes"]["s_page"] = f"客观账本：{vp}/{vt} 张图表通过 4 项快检 → {s_page:.2f}" if vt > 0 else "客观账本：纯文本文档（0 图不扣分）→ 1.00"

    # E4: Wording objective ledger (literary exempts business-wording ledger; creative protects metaphors)
    if wording_ledger is not None:
        if not isinstance(wording_ledger, dict):
            raise ValueError("readability.wording_ledger must be an object")
        if prof == "literary":
            out["notes"]["wording_exempt"] = (
                "Literary profile: business jargon/example checklist exempted; semantic voice review applies."
                if is_en else "文学文体豁免职场套话/术语清单，沿用文学语言质感语义评审。"
            )
        else:
            be = _int_ge(wording_ledger, "bloated_examples", 0, "readability.wording_ledger", default=(0 if prof == "creative" else None))
            # v3.4.0: support decoupled syntax_traps (or granular sub-counts), falling back to legacy filler_hits
            sub_trap_keys = ("nested_clauses", "double_negatives", "unscannable_numerals", "ambiguous_refs")
            has_sub_traps = any(k in wording_ledger for k in sub_trap_keys)
            if "syntax_traps" in wording_ledger:
                fh = _int_ge(wording_ledger, "syntax_traps", 0, "readability.wording_ledger")
                used_syntax_key = True
            elif has_sub_traps:
                fh = sum(_int_ge(wording_ledger, k, 0, "readability.wording_ledger", default=0) for k in sub_trap_keys)
                used_syntax_key = True
            else:
                fh = _int_ge(wording_ledger, "filler_hits", 0, "readability.wording_ledger")
                used_syntax_key = False
            jt = _int_ge(wording_ledger, "jargon_total", 0, "readability.wording_ledger", default=0)
            je = _int_ge(wording_ledger, "jargon_explained", 0, "readability.wording_ledger", default=0)
            if je > jt:
                raise ValueError("readability.wording_ledger.jargon_explained cannot exceed jargon_total")

            r_ex = 1.0 if prof == "creative" else round(max(0.0, 1.0 - 0.35 * be), 4)
            s_pur = round(max(0.0, 1.0 - 0.20 * fh), 4)
            r_term = 1.0 if (jt == 0 or aud == "expert") else round(je / jt, 4)
            out["E4"] = {
                "r_example_sub": r_ex,
                "s_purity": s_pur,
                "r_term": r_term,
            }
            out["raw"]["wording_ledger"] = {
                "bloated_examples": be,
                "syntax_traps": fh,
                "filler_hits": fh,
                "jargon_total": jt, "jargon_explained": je,
                "decoupled_syntax": used_syntax_key,
            }
            if is_en:
                out["notes"]["r_example_sub"] = (
                    "Creative profile: imagery/metaphors protected → 1.00"
                    if prof == "creative" else
                    f"Objective ledger: {be} bloated/digressive example(s) → {r_ex:.2f}"
                )
                out["notes"]["s_purity"] = (
                    f"Objective syntax ledger: {fh} sentence-level decoding trap(s) (nested clauses / double negatives / spelled-out numbers; macro fluff excluded) → {s_pur:.2f}"
                    if used_syntax_key else
                    f"Objective ledger: {fh} bureaucratic filler/hedging hit(s) → {s_pur:.2f}"
                )
                out["notes"]["r_term"] = (
                    "Expert audience: jargon explanation exempted → 1.00"
                    if aud == "expert" else
                    (f"Objective ledger: {je}/{jt} specialized terms explained → {r_term:.2f}" if jt > 0 else "Objective ledger: 0 unexplained jargon → 1.00")
                )
            else:
                out["notes"]["r_example_sub"] = (
                    "创意文案保护修辞与意象类比 → 1.00"
                    if prof == "creative" else
                    f"客观账本：{be} 处喧宾夺主/跑题冗长举例 → {r_ex:.2f}"
                )
                out["notes"]["s_purity"] = (
                    f"客观句法账本：{fh} 处句级解码卡点（多层嵌套/多重否定/汉字长数字/指代绕弯；整段注水归干货占比）→ {s_pur:.2f}"
                    if used_syntax_key else
                    f"客观账本：{fh} 处官僚防御套话/绕弯病句 → {s_pur:.2f}"
                )
                out["notes"]["r_term"] = (
                    "专家受众豁免行内术语解释 → 1.00"
                    if aud == "expert" else
                    (f"客观账本：{je}/{jt} 个专词/内部缩写已就地解释 → {r_term:.2f}" if jt > 0 else "客观账本：无高门槛未解释专词 → 1.00")
                )

    return out


def compute_entry_structure_ledger(entry_ledger=None, structure_ledger=None, lang="zh"):
    """Backward-compatible wrapper around compute_readability_ledger for E1/E2."""
    return compute_readability_ledger(
        entry_ledger=entry_ledger, structure_ledger=structure_ledger, lang=lang
    )


def compute_effective_readability(e1_ratio, e2_ratio, e3_ratio, e4_ratio, profile_weights=None,
                                  bottleneck_band=0.25, plateau_threshold=0.90, power=1.5,
                                  scenario=None, profile=None, sub_metrics=None, doc_chars=None):
    """Compute WordTax v3.2.0 Causal-Factorized Asymmetric Dynamic Cobb-Douglas Readability (0-100):
    Layer 1 (Length- & Scenario-Aware Structural Abandonment inside E_raw):
      gamma_stay(s, L) = clip(0.25 + (0.20 if execution else 0) + 0.25 * ln(max(1, L / L_ref)), 0.25, 1.15)
      E_raw = alpha_eff * E_top_eff + (1 - alpha_eff) * (P_skim_stay ^ gamma_stay) * P_decode
      (P_decode keeps exponent 1.0 so jargon gibberish stays blocked regardless of document length;
       when doc_chars is None or profile == 'literary', gamma_stay defaults cleanly to 1.0.)
    Layer 2 (Scenario-Asymmetric Cobb-Douglas Elasticity at Top Level):
      E = round(100 * (E_raw ^ gamma_cd(s)))
      where gamma_cd = 0.85 (decision/comprehension/persuasion: Ore > Shell),
                       1.00 (execution/literary/aesthetic),
                       1.05 (message: instant scan readability wins).
    Verified jointly on N=20 cross-scenario dual-blind (r=0.971, rho=0.973, R^2=+0.829, 0/15 key inv),
    N=10 Appendix H F-pattern benchmark (r=0.970, R^2=+0.858, P5_Pretty_Jargon=35), and 19 real Feishu docs.
    """
    w = profile_weights or {"E1": 0.28, "E2": 0.24, "E3": 0.28, "E4": 0.20}
    ratios = {
        "E1": clamp(e1_ratio, 0.0, 1.0),
        "E2": clamp(e2_ratio, 0.0, 1.0),
        "E3": clamp(e3_ratio, 0.0, 1.0),
        "E4": clamp(e4_ratio, 0.0, 1.0),
    }
    e1 = w["E1"] * 100.0 * ratios["E1"]
    e2 = w["E2"] * 100.0 * ratios["E2"]
    e3 = w["E3"] * 100.0 * ratios["E3"]
    e4 = w["E4"] * 100.0 * ratios["E4"]
    e_raw_lin = clamp(e1 + e2 + e3 + e4, 0.0, 100.0)

    active_dims = [(k, ratios[k]) for k in ("E1", "E2", "E3", "E4") if w.get(k, 0.0) > 0.0]
    min_dim_key, min_dim_ratio = min(active_dims, key=lambda kv: kv[1]) if active_dims else ("E1", 1.0)

    e_cfg_root = SCORING_CONFIG.get("E_readability") or {}
    cfg_e = e_cfg_root.get("causal_fpattern_v31") or {}
    cfg_v32 = e_cfg_root.get("asymmetric_elasticity_v32") or {}
    route_plateau = float(cfg_e.get("route_plateau", 0.78))
    skim_floor = float(cfg_e.get("skim_floor", 0.30))
    dec_band = float(cfg_e.get("decode_bottleneck_band", 0.15))
    syn_band = float(cfg_e.get("syntax_bottleneck_band", 0.25))
    top_dec_w = float(cfg_e.get("top_decode_weight", 0.80))
    scen_alphas = cfg_e.get("scenario_alpha") or {
        "decision": 0.22, "persuasion": 0.22, "execution": 0.15, "comprehension": 0.10, "aesthetic": 0.0
    }
    prof_overrides = cfg_e.get("profile_alpha_override") or {"message": 0.40, "literary": 0.0}

    scen_key = str(scenario or "decision").strip().lower()
    prof_key = str(profile or "functional").strip().lower()
    if prof_key in prof_overrides:
        alpha_base = float(prof_overrides[prof_key])
    else:
        alpha_base = float(scen_alphas.get(scen_key, 0.22))

    # v3.2.0 Layer 1: length- & scenario-aware gamma_stay + short-message alpha ramp
    doc_len = None
    if doc_chars is not None:
        try:
            doc_len = max(1.0, float(doc_chars))
        except (TypeError, ValueError):
            doc_len = None

    if prof_key == "literary" or doc_len is None:
        gamma_stay = 1.0
        alpha_eff = alpha_base
    else:
        is_msg = (prof_key == "message")
        l_ref = float(cfg_v32.get("L_ref_message", 220.0) if is_msg else cfg_v32.get("L_ref_doc", 450.0))
        g_base = float(cfg_v32.get("gamma_stay_base", 0.25))
        g_exec = float(cfg_v32.get("gamma_stay_exec_add", 0.20)) if scen_key == "execution" else 0.0
        k_len = float(cfg_v32.get("gamma_stay_k_len", 0.25))
        g_min = float(cfg_v32.get("gamma_stay_min", 0.25))
        g_max = float(cfg_v32.get("gamma_stay_max", 1.15))
        gamma_stay = clamp(g_base + g_exec + k_len * math.log(max(1.0, doc_len / l_ref)), g_min, g_max)
        if is_msg:
            ramp_start = float(cfg_v32.get("message_alpha_ramp_start", 150.0))
            ramp_span = float(cfg_v32.get("message_alpha_ramp_span", 450.0))
            min_ratio = float(cfg_v32.get("message_alpha_min_ratio", 0.15))
            alpha_eff = alpha_base * clamp((doc_len - ramp_start) / max(1.0, ramp_span), min_ratio, 1.0)
        else:
            alpha_eff = alpha_base

    # v3.2.0 Layer 2: top-level scenario-asymmetric Cobb-Douglas exponent gamma_cd
    gcd_prof_map = cfg_v32.get("gamma_cd_by_profile") or {"message": 1.05, "literary": 1.00}
    gcd_scen_map = cfg_v32.get("gamma_cd_by_scenario") or {
        "decision": 0.85, "comprehension": 0.85, "persuasion": 0.85, "execution": 1.00, "aesthetic": 1.00
    }
    if prof_key in gcd_prof_map:
        gamma_cd = float(gcd_prof_map[prof_key])
    else:
        gamma_cd = float(gcd_scen_map.get(scen_key, 0.85))

    f_left = None
    if isinstance(sub_metrics, dict):
        lead_hit = clamp(float(sub_metrics.get("lead_hit", ratios["E1"])), 0.0, 1.0)
        roadmap = clamp(float(sub_metrics.get("roadmap_preview", ratios["E1"])), 0.0, 1.0)
        heading_nav = clamp(float(sub_metrics.get("heading_nav", ratios["E1"])), 0.0, 1.0)
        r_uniform = clamp(float(sub_metrics.get("r_uniform", ratios["E2"])), 0.0, 1.0)
        r_coherence = clamp(float(sub_metrics.get("r_coherence", ratios["E2"])), 0.0, 1.0)
        r_one_job = clamp(float(sub_metrics.get("r_one_job", ratios["E2"])), 0.0, 1.0)
        eff_wall = clamp(float(sub_metrics.get("effective_wall", 1.0 - ratios["E3"])), 0.0, 1.0)
        s_anchor = clamp(float(sub_metrics.get("s_anchor", ratios["E3"])), 0.0, 1.0)
        s_layout = clamp(float(sub_metrics.get("s_layout", ratios["E3"])), 0.0, 1.0)
        s_page = clamp(float(sub_metrics.get("s_page", 1.0)), 0.0, 1.0)
        r_example = clamp(float(sub_metrics.get("r_example_sub", ratios["E4"])), 0.0, 1.0)
        s_purity = clamp(float(sub_metrics.get("s_syntax", sub_metrics.get("s_purity", ratios["E4"]))), 0.0, 1.0)
        r_term = clamp(float(sub_metrics.get("r_term", ratios["E4"])), 0.0, 1.0)
        raw_fl = sub_metrics.get("f_left_edge")
        f_left = None if raw_fl is None else clamp(float(raw_fl), 0.0, 1.0)

        e_top = 0.75 * lead_hit + 0.25 * s_layout
        if prof_key == "literary":
            r_nav = ratios["E1"]
            r_vis = ratios["E3"]
        elif prof_key == "message":
            r_nav = (0.55 * lead_hit + 0.45 * f_left) if f_left is not None else ratios["E1"]
            eff_anc = (s_anchor * (0.30 + 0.70 * f_left)) if f_left is not None else s_anchor
            r_vis = 0.38 * (1.0 - eff_wall) + 0.24 * s_layout + 0.24 * eff_anc + 0.14 * s_page
        else:
            if f_left is not None:
                r_nav = 0.40 * heading_nav + 0.20 * roadmap + 0.40 * f_left
                eff_anc = s_anchor * (0.30 + 0.70 * f_left)
            else:
                r_nav = 0.55 * heading_nav + 0.25 * roadmap + 0.20 * lead_hit
                eff_anc = s_anchor
            r_vis = 0.38 * (1.0 - eff_wall) + 0.24 * s_layout + 0.24 * eff_anc + 0.14 * s_page

        p_dec_lin = (
            0.28 * r_coherence + 0.32 * r_term + 0.20 * s_purity
            + 0.10 * r_uniform + 0.05 * r_one_job + 0.05 * r_example
        )
        p_decode = clamp(min(p_dec_lin, min(r_term, r_coherence) + dec_band, s_purity + syn_band), 0.0, 1.0)
    else:
        e_top = ratios["E1"]
        r_nav = ratios["E1"]
        r_vis = ratios["E3"]
        p_dec_lin = 0.55 * ratios["E2"] + 0.45 * ratios["E4"]
        p_decode = clamp(min(p_dec_lin, min(ratios["E2"], ratios["E4"]) + dec_band), 0.0, 1.0)

    if prof_key == "literary":
        p_route = clamp(0.45 * r_nav + 0.55 * r_vis, 0.0, 1.0)
        p_skim_stay = 0.40 + 0.60 * min(1.0, p_route / route_plateau)
    else:
        g_nav = min(1.0, r_nav / route_plateau) if route_plateau > 0 else 1.0
        g_vis = min(1.0, r_vis / route_plateau) if route_plateau > 0 else 1.0
        p_route = min(g_nav, g_vis)
        p_skim_stay = skim_floor + (1.0 - skim_floor) * p_route

    p_skim_stay_eff = (p_skim_stay ** gamma_stay) if p_skim_stay > 0.0 else 0.0
    top_eff = e_top * ((1.0 - top_dec_w) + top_dec_w * p_decode)
    body_eff = p_skim_stay_eff * p_decode
    e_raw_prob = clamp(alpha_eff * top_eff + (1.0 - alpha_eff) * body_eff, 0.0, 1.0)
    e_cd_prob = (e_raw_prob ** gamma_cd) if e_raw_prob > 0.0 else 0.0
    e_eff_pct = clamp(100.0 * e_cd_prob, 0.0, 100.0)

    # Diagnostic losses for backward-compatible display
    bottleneck_cap = min(100.0, p_route * 100.0) if p_route < 1.0 else 100.0
    route_loss = max(0.0, (1.0 - p_route) * 100.0)

    return {
        "readability_model": "causal_dynamic_cd_v32",
        "E1": e1, "E2": e2, "E3": e3, "E4": e4,
        "E_linear": round(e_raw_lin, 2),
        "E_alpha": round(alpha_eff, 3),
        "E_alpha_base": round(alpha_base, 2),
        "E_top": round(e_top * 100.0, 1),
        "E_nav": round(r_nav * 100.0, 1),
        "E_vis": round(r_vis * 100.0, 1),
        "E_route_gate": round(p_route * 100.0, 1),
        "E_skim_stay": round(p_skim_stay * 100.0, 1),
        "E_skim_stay_eff": round(p_skim_stay_eff * 100.0, 1),
        "E_decode": round(p_decode * 100.0, 1),
        "E_raw": round(e_raw_prob * 100.0, 1),
        "E_gamma_stay": round(gamma_stay, 2),
        "E_gamma_cd": round(gamma_cd, 2),
        "E_doc_chars": int(round(doc_len)) if doc_len is not None else None,
        "E_f_left_edge": round(f_left * 100.0, 1) if f_left is not None else None,
        "E_min_dim": min_dim_key,
        "E_min_ratio": round(min_dim_ratio, 4),
        "E_bottleneck_cap": round(bottleneck_cap, 2),
        "E_bottleneck_loss": round(route_loss, 2),
        "E_abandon_loss": round(max(0.0, (1.0 - p_skim_stay_eff) * 100.0), 2),
        "E_effective_exact": round(e_eff_pct, 2),
        "E": round(e_eff_pct),
    }


def compute_overclaim_cap(overclaimed_critical=0):
    """Compute v3.0 Cross-Cutting Overclaim Gate (0 -> 100, 1 -> 78, >=2 -> 68)."""
    n = max(0, int(overclaimed_critical or 0))
    if n >= 2:
        return 68
    if n == 1:
        return 78
    return 100


def _format_score(val):
    """Preserve integer display for >=10 scores while keeping continuous 1-2 decimal gradient below 10."""
    v = clamp(float(val), 0.0, 100.0)
    if v >= 10.0:
        return int(round(v))
    if v >= 0.1:
        return round(v, 1)
    if v > 0.0:
        return round(v, 2)
    return 0


def compute_value_score(cov_req, r_dry, r_claim=None, r_numeric=None, r_boundary=None,
                        s_judgment=None, s_action=None, s_insight=None, truth_gate=1.0,
                        lead_hit=0.0, roadmap_preview=0.0, heading_nav=0.0,
                        r_uniform=0.0, r_coherence=0.0, r_one_job=0.0,
                        r_wall=None, s_anchor=0.0, s_layout=0.0, s_page=0.0,
                        r_example_sub=0.0, s_purity=0.0, r_term=0.0, r_trace=0.0,
                        profile_weights=None, exempt_wall_penalty=False, exempt_trace=False,
                        r_anti_wall=None, s_syntax=None,
                        flaws_local=0, flaws_core=0, flaws_fabricated=0,
                        scenario=None, content_weights=None, conditional_active=None,
                        verified_rung=None, verification_status=None, overclaimed_critical=0,
                        f_left_edge=None, profile=None, doc_chars=None):
    """Compute WordTax v3.2.0 V = round(C_content * E_effective) with 3-Tier Nested Ladder + Two-Layer Asymmetric Dynamic Cobb-Douglas Readability."""
    cw_info = get_content_weights(
        scenario=scenario, custom_weights=content_weights, conditional_active=conditional_active
    )
    scen = cw_info["scenario"]
    cw = cw_info["weights"]
    w_facts = cw_info["C_facts_max"]
    w_reason = cw_info["C_reasoning_max"]
    w_action = cw_info["C_action_max"]
    c_res_max = cw_info["C_research_max"]
    c_lean_max = cw_info["C_lean_max"]
    c_rig_max = cw_info["C_rigor_max"]
    c_dec_max = cw_info["C_decision_max"]

    v_cov = clamp(0.0 if cov_req is None else cov_req, 0.0, 1.0)
    v_dry = clamp(0.0 if r_dry is None else r_dry, 0.0, 1.0)
    v_clm = clamp(0.0 if r_claim is None else r_claim, 0.0, 1.0)
    v_num = clamp(0.0 if r_numeric is None else r_numeric, 0.0, 1.0)
    v_bnd = clamp(0.0 if r_boundary is None else r_boundary, 0.0, 1.0)
    v_jdg = clamp(0.0 if s_judgment is None else s_judgment, 0.0, 10.0)
    v_act = clamp(0.0 if s_action is None else s_action, 0.0, 10.0)
    v_ins = clamp(0.0 if s_insight is None else s_insight, 0.0, 10.0)

    # 1. Raw tier scores & rates (L1 Facts / L2 Reasoning / L3 Action)
    c_facts_raw = cw["cov_req"] * v_cov + cw["r_claim"] * v_clm + cw["r_numeric"] * v_num
    if scen == "execution":
        c_reason_raw = 0.0
        c_action_raw = cw["r_boundary"] * v_bnd + (cw["s_judgment"] / 10.0) * v_jdg + (cw["s_action"] / 10.0) * v_act
    else:
        c_reason_raw = (cw["s_insight"] / 10.0) * v_ins + cw["r_boundary"] * v_bnd
        c_action_raw = (cw["s_judgment"] / 10.0) * v_jdg + (cw["s_action"] / 10.0) * v_act

    r1 = (c_facts_raw / w_facts) if w_facts > 0.0 else 1.0
    r2 = (c_reason_raw / w_reason) if w_reason > 0.0 else 1.0
    r3 = (c_action_raw / w_action) if w_action > 0.0 else 1.0

    # 2. Discrete rung & overclaim tier caps (applied to L2/L3 for analytical scenarios)
    lg_cfg = (SCORING_CONFIG.get("C_content") or {}).get("ladder_gates") or {}
    top_plateau = float(lg_cfg.get("top_plateau", 0.90))
    n_over = max(0, int(overclaimed_critical or 0))
    v_stat = str(verification_status or "").strip().lower()
    v_rung = str(verified_rung or "").strip().upper()
    if scen not in ("aesthetic", "execution"):
        if v_stat != "unknown_baseline":
            rung_caps = (lg_cfg.get("rung_tier_caps") or {}).get(v_rung) or {}
            if "L2" in rung_caps and w_reason > 0.0:
                r2 = min(r2, float(rung_caps["L2"]))
            if "L3" in rung_caps and w_action > 0.0:
                r3 = min(r3, float(rung_caps["L3"]))
            if v_stat == "unverified_omitted":
                omit_caps = (lg_cfg.get("unverified_omitted_tier_caps") or {}).get(scen) or {}
                if "L2" in omit_caps and w_reason > 0.0:
                    r2 = min(r2, float(omit_caps["L2"]))
                if "L3" in omit_caps and w_action > 0.0:
                    r3 = min(r3, float(omit_caps["L3"]))
        if n_over >= 1 and w_action > 0.0:
            r3 = min(r3, float(lg_cfg.get("overclaim_l3_cap", 0.50)))

    # 3. Nested Ladder Formula: W1*r1 + W2*(r1_gate*r2) + W3*(r1_gate*r2_gate*r3)
    r1_gate = min(1.0, r1 / top_plateau) if (w_facts > 0.0 and top_plateau > 0.0) else 1.0
    r2_gate = min(1.0, r2 / top_plateau) if (w_reason > 0.0 and top_plateau > 0.0) else 1.0

    if scen == "aesthetic":
        c_facts = w_facts * r1
        c_reason = w_reason * r2
        c_action = w_action * r3
        r1_gate, r2_gate = 1.0, 1.0
    elif scen == "execution":
        c_facts = w_facts * r1
        c_reason = 0.0
        c_action = w_action * (r1_gate * r3)
        r2_gate = 1.0
    else:
        c_facts = w_facts * r1
        c_reason = w_reason * (r1_gate * r2)
        c_action = w_action * (r1_gate * r2_gate * r3)

    c_ladder = c_facts + c_reason + c_action
    c_flat_sum = (w_facts * r1) + (w_reason * r2) + (w_action * r3)
    nesting_drag = max(0.0, c_flat_sum - c_ladder)

    # 4. Unified 3-Factor Content Formula (zero split points, strictly continuous gradient):
    #    C = C_ladder * G_purity(SNR) * G_trust(core_flaws + 1.8 * overclaims + 0.15^m fabrications)
    c_cfg = SCORING_CONFIG.get("C_content") or {}
    snr_w = float(c_cfg.get("snr_bloat_weight", 1.5))
    over_w = float(c_cfg.get("overclaim_flaw_weight", 1.8))
    fab_mult = float(c_cfg.get("fabricated_multiplier", 0.15))

    fluff = 1.0 - v_dry
    if fluff <= 0.10:
        p_bloat = 0.0
    else:
        # Uncapped convex noise intensity (no legacy 41-pt subtraction cap needed under SNR:
        # G_purity = C_ladder / (C_ladder + snr_w * P_bloat) stays strictly in (0, 1] for all fluff).
        p_bloat = 16.0 * (((fluff - 0.10) / 0.25) ** 1.5)

    if c_ladder <= 0.0:
        g_purity = 0.0
        c_pure = 0.0
    else:
        g_purity = c_ladder / (c_ladder + snr_w * p_bloat)
        c_pure = c_ladder * g_purity

    acc_cap, risk_units, n_local, n_core, n_fab = compute_accuracy_cap(
        flaws_local=flaws_local,
        flaws_core=flaws_core,
        flaws_fabricated=flaws_fabricated,
        legacy_truth_gate=truth_gate,
    )
    over_cap = compute_overclaim_cap(n_over)

    # Support legacy truth_gate callers that omit atomic flaw counts
    if n_core == 0 and n_fab == 0 and truth_gate is not None and float(truth_gate) < 1.0:
        flaw_eff = max(0.0, float(risk_units))
        fab_eff = 1 if float(truth_gate) <= 0.0 else 0
    else:
        flaw_eff = float(n_core)
        fab_eff = int(n_fab)

    n_trust_eff = flaw_eff + over_w * float(n_over)
    g_flaw_only = math.exp(-0.19 * (flaw_eff ** 1.5)) * (fab_mult ** fab_eff)
    g_trust = math.exp(-0.19 * (n_trust_eff ** 1.5)) * (fab_mult ** fab_eff)

    c_uncapped = round(clamp(c_pure, 0.0, 100.0))
    c_after_flaw_exact = clamp(c_pure * g_flaw_only, 0.0, 100.0)
    c_exact = clamp(c_pure * g_trust, 0.0, 100.0)
    c_score = _format_score(c_exact)
    acc_cap_loss = round(max(0.0, c_pure - c_after_flaw_exact), 2)
    over_cap_loss = round(max(0.0, c_after_flaw_exact - c_exact), 2)
    compat_gate = round(acc_cap / 100.0, 2)

    # Backward-compatible summary views (keeping ceilings / probe audit smooth)
    c_research = cw["cov_req"] * v_cov + cw["r_claim"] * v_clm + (cw["s_insight"] / 10.0) * v_ins
    c_lean = 0.0
    c_rigor = cw["r_numeric"] * v_num + cw["r_boundary"] * v_bnd
    c_decision = (cw["s_judgment"] / 10.0) * v_jdg + (cw["s_action"] / 10.0) * v_act
    research_gap = max(0.0, c_res_max - c_research)
    rewrite_cap = round(clamp(100.0 - research_gap, 0.0, 100.0))
    c_signal = cw["cov_req"] * v_cov
    c_grounding = cw["r_claim"] * v_clm + c_rigor

    if r_wall is None and r_anti_wall is not None:
        r_wall = 1.0 - clamp(r_anti_wall, 0.0, 1.0)
    effective_wall = 0.0 if exempt_wall_penalty else clamp(0.0 if r_wall is None else r_wall, 0.0, 1.0)

    eff_anc_e3 = clamp(s_anchor, 0.0, 1.0) * (0.30 + 0.70 * clamp(float(f_left_edge), 0.0, 1.0)) if f_left_edge is not None else clamp(s_anchor, 0.0, 1.0)
    if s_syntax is not None:
        s_purity = s_syntax
    e1_ratio = 0.40 * clamp(lead_hit, 0.0, 1.0) + 0.32 * clamp(roadmap_preview, 0.0, 1.0) + 0.28 * clamp(heading_nav, 0.0, 1.0)
    e2_ratio = 0.40 * clamp(r_uniform, 0.0, 1.0) + 0.40 * clamp(r_coherence, 0.0, 1.0) + 0.20 * clamp(r_one_job, 0.0, 1.0)
    e3_ratio = 0.36 * (1.0 - effective_wall) + 0.24 * eff_anc_e3 + 0.24 * clamp(s_layout, 0.0, 1.0) + 0.16 * clamp(s_page, 0.0, 1.0)
    e4_ratio = 0.30 * clamp(r_example_sub, 0.0, 1.0) + 0.40 * clamp(s_purity, 0.0, 1.0) + 0.30 * clamp(r_term, 0.0, 1.0)

    sub_m = {
        "lead_hit": lead_hit, "roadmap_preview": roadmap_preview, "heading_nav": heading_nav,
        "r_uniform": r_uniform, "r_coherence": r_coherence, "r_one_job": r_one_job,
        "effective_wall": effective_wall, "s_anchor": s_anchor, "s_layout": s_layout, "s_page": s_page,
        "r_example_sub": r_example_sub, "s_purity": s_purity, "s_syntax": s_purity, "r_term": r_term,
        "f_left_edge": f_left_edge,
    }
    e_info = compute_effective_readability(
        e1_ratio, e2_ratio, e3_ratio, e4_ratio,
        profile_weights=profile_weights, scenario=scen,
        profile=("literary" if exempt_wall_penalty and not profile else profile),
        sub_metrics=sub_m, doc_chars=doc_chars,
    )
    e1, e2, e3, e4 = e_info["E1"], e_info["E2"], e_info["E3"], e_info["E4"]
    e_score = e_info["E"]
    e_exact = e_info["E_effective_exact"] / 100.0
    v_exact = clamp(c_exact * e_exact, 0.0, 100.0)
    v_score = _format_score(v_exact)
    tax_raw = max(0.0, float(c_score) - float(v_score))
    tax = int(round(tax_raw)) if (isinstance(c_score, int) and isinstance(v_score, int)) else round(tax_raw, 2)
    surgical_target = max(v_score, _format_score(c_exact * 0.92))
    surgical_gain = max(0, round(float(surgical_target) - float(v_score), 1))
    if c_score >= 70 and e_score < 75 and surgical_gain >= 15:
        ore_shell_profile = "high_potential_ore"
    elif c_score < 60 and e_score >= 80:
        ore_shell_profile = "capped_shell"
    else:
        ore_shell_profile = "balanced"

    if v_score >= 85:
        band = "excellent"
    elif v_score >= 70:
        band = "good"
    elif v_score >= 50:
        band = "poor"
    else:
        band = "critical"

    return {
        "content_model": "nested_ladder_v3",
        "scenario": scen,
        "ladder_chain": cw_info["ladder_chain"],
        "content_weights": cw,
        "item_status": cw_info["item_status"],
        "active_items": cw_info["active_items"],
        "disabled_items": cw_info["disabled_items"],
        "C_facts_max": w_facts,
        "C_reasoning_max": w_reason,
        "C_action_max": w_action,
        "C_facts": round(c_facts, 2),
        "C_reasoning": round(c_reason, 2),
        "C_action": round(c_action, 2),
        "r_facts": round(r1, 4),
        "r_reasoning": round(r2, 4),
        "r_action": round(r3, 4),
        "r_facts_gate": round(r1_gate, 4),
        "r_reasoning_gate": round(r2_gate, 4),
        "C_ladder": round(c_ladder, 2),
        "nesting_drag": round(nesting_drag, 2),
        "C_research_max": c_res_max,
        "C_lean_max": c_lean_max,
        "C_rigor_max": c_rig_max,
        "C_decision_max": c_dec_max,
        "C_research": round(c_research, 2),
        "C_lean": round(c_lean, 2),
        "C_rigor": round(c_rigor, 2),
        "C_decision": round(c_decision, 2),
        "C_signal": round(c_signal, 2),
        "C_grounding": round(c_grounding, 2),
        "research_gap": round(research_gap, 2),
        "rewrite_cap": rewrite_cap,
        "P_bloat": round(p_bloat, 2),
        "G_purity": round(g_purity, 4),
        "G_trust": round(g_trust, 4),
        "n_trust_eff": round(n_trust_eff, 2),
        "overclaim_flaw_weight": over_w,
        "snr_bloat_weight": snr_w,
        "C_uncapped": c_uncapped,
        "C_exact": round(c_exact, 2),
        "V_exact": round(v_exact, 2),
        "accuracy_cap": acc_cap,
        "accuracy_cap_loss": acc_cap_loss,
        "overclaim_cap": over_cap,
        "overclaim_cap_loss": over_cap_loss,
        "overclaimed_critical": n_over,
        "flaw_risk_units": risk_units,
        "flaws_local": n_local,
        "flaws_core": n_core,
        "flaws_fabricated": n_fab,
        "truth_gate": compat_gate,
        "C": c_score,
        "readability_model": e_info["readability_model"],
        "E1": round(e1, 2),
        "E2": round(e2, 2),
        "E3": round(e3, 2),
        "E4": round(e4, 2),
        "E_linear": e_info["E_linear"],
        "E_alpha": e_info["E_alpha"],
        "E_alpha_base": e_info["E_alpha_base"],
        "E_top": e_info["E_top"],
        "E_nav": e_info["E_nav"],
        "E_vis": e_info["E_vis"],
        "E_route_gate": e_info["E_route_gate"],
        "E_skim_stay": e_info["E_skim_stay"],
        "E_skim_stay_eff": e_info["E_skim_stay_eff"],
        "E_decode": e_info["E_decode"],
        "E_raw": e_info["E_raw"],
        "E_gamma_stay": e_info["E_gamma_stay"],
        "E_gamma_cd": e_info["E_gamma_cd"],
        "E_doc_chars": e_info["E_doc_chars"],
        "E_f_left_edge": e_info["E_f_left_edge"],
        "E_min_dim": e_info["E_min_dim"],
        "E_min_ratio": e_info["E_min_ratio"],
        "E_bottleneck_cap": e_info["E_bottleneck_cap"],
        "E_bottleneck_loss": e_info["E_bottleneck_loss"],
        "E_abandon_loss": e_info["E_abandon_loss"],
        "E": e_score,
        "V": v_score,
        "tax": tax,
        "surgical_target": surgical_target,
        "surgical_gain": surgical_gain,
        "ore_shell_profile": ore_shell_profile,
        "band": band,
        "_readability_sub_metrics": sub_m,
        "_profile": ("literary" if exempt_wall_penalty and not profile else (profile or "functional")),
    }


def rank_rewrite_roi(result, profile_weights=None, lang="zh"):
    """Rank rewrite opportunities by marginal score gain (ROI) in zh or en."""
    w = profile_weights or {"E1": 0.28, "E2": 0.24, "E3": 0.28, "E4": 0.20}
    c = result["C"]
    e = result["E"] / 100.0
    acc_cap = result.get("accuracy_cap")
    if acc_cap is None:
        acc_cap = round(float(result.get("truth_gate", 1.0)) * 100.0)
    c_uncapped = result.get("C_uncapped", c)
    is_en = (lang == "en")

    candidates = []

    over_cap = int(result.get("overclaim_cap", 100))
    eff_cap = min(float(acc_cap), float(over_cap))

    if acc_cap < 100:
        g_trust_cur = float(result.get("G_trust", 1.0))
        c_if_fixed = float(c_uncapped) * (1.0 if over_cap == 100 else math.exp(-0.19 * ((float(result.get("overclaim_flaw_weight", 1.8)) * int(result.get("overclaimed_critical", 0))) ** 1.5)))
        candidates.append({
            "lever": f"Fix factual flaws (unlock Trust Decay {round(g_trust_cur * 100)}% -> 100%)" if is_en else f"修复事实硬伤（解除硬伤封顶 {acc_cap} → 100）",
            "current": acc_cap,
            "target": 100,
            "delta_v": max(0, round(c_if_fixed * e - float(result["V"]))),
        })

    if over_cap < 100:
        n_c_cur = int(result.get("flaws_core", 0))
        n_f_cur = int(result.get("flaws_fabricated", 0))
        c_if_over_fixed = float(c_uncapped) * math.exp(-0.19 * (n_c_cur ** 1.5)) * (0.15 ** n_f_cur)
        candidates.append({
            "lever": f"Fix overclaimed conclusions (remove {int(result.get('overclaimed_critical', 1))} overclaim penalty)" if is_en else f"修正结论越界（解除越界折损 {over_cap} → 100）",
            "current": over_cap,
            "target": 100,
            "delta_v": max(0, round(c_if_over_fixed * e - float(result["V"]))),
        })

    if result["P_bloat"] > 0:
        g_trust_cur = float(result.get("G_trust", 1.0))
        c_if_lean = float(result.get("C_ladder", c_uncapped)) * g_trust_cur
        candidates.append({
            "lever": "Cut fluff (Purity Retention -> 100%)" if is_en else "删去注水消除纯度扣分（注水扣分 → 0）",
            "current": result["P_bloat"],
            "target": 0.0,
            "delta_v": max(0, round(c_if_lean * e - float(result["V"]))),
        })

    expr_labels = (
        [("E1", "Strengthen Entry (lead & heading navigation)"),
         ("E2", "Improve Structure (consistency & flow)"),
         ("E3", "Fix Layout (break text walls & add breathing room)"),
         ("E4", "Clean up Wording (sentence clarity & term clarity)")]
        if is_en else
        [("E1", "补齐入口（开头结论与目录跳读）"),
         ("E2", "统一结构与连贯性"),
         ("E3", "拆文字墙与优化版面"),
         ("E4", "提升句式流畅度与术语易懂")]
    )
    cur_ratios = {
        dim: clamp(result[dim] / (w[dim] * 100.0), 0.0, 1.0) if w.get(dim, 0.0) > 0.0 else 1.0
        for dim in ("E1", "E2", "E3", "E4")
    }
    sub_orig = result.get("_readability_sub_metrics")
    scen_e = result.get("scenario", "decision")
    prof_e = result.get("_profile", "functional")
    for dim, label in expr_labels:
        max_pts = w[dim] * 100.0
        gap = max(0.0, max_pts - result[dim])
        if gap > 0:
            sim_r = dict(cur_ratios)
            sim_r[dim] = 1.0
            sim_sub = None
            if isinstance(sub_orig, dict):
                sim_sub = dict(sub_orig)
                if dim == "E1":
                    sim_sub["lead_hit"] = 1.0
                    sim_sub["roadmap_preview"] = 1.0
                    sim_sub["heading_nav"] = 1.0
                    if sim_sub.get("f_left_edge") is not None:
                        sim_sub["f_left_edge"] = 1.0
                elif dim == "E2":
                    sim_sub["r_uniform"] = 1.0
                    sim_sub["r_coherence"] = 1.0
                    sim_sub["r_one_job"] = 1.0
                elif dim == "E3":
                    sim_sub["effective_wall"] = 0.0
                    sim_sub["s_anchor"] = 1.0
                    sim_sub["s_layout"] = 1.0
                    sim_sub["s_page"] = 1.0
                    if sim_sub.get("f_left_edge") is not None:
                        sim_sub["f_left_edge"] = 1.0
                elif dim == "E4":
                    sim_sub["r_example_sub"] = 1.0
                    sim_sub["s_purity"] = 1.0
                    sim_sub["s_syntax"] = 1.0
                    sim_sub["r_term"] = 1.0
            e_sim_exact = compute_effective_readability(
                sim_r["E1"], sim_r["E2"], sim_r["E3"], sim_r["E4"],
                profile_weights=w, scenario=scen_e, profile=prof_e, sub_metrics=sim_sub,
                doc_chars=result.get("E_doc_chars"),
            )["E_effective_exact"]
            candidates.append({
                "lever": label,
                "current": result[dim],
                "target": round(max_pts, 2),
                "delta_v": max(0, round(c * (e_sim_exact / 100.0)) - result["V"]),
            })

    # v3.0 Nested-Ladder true marginal ROI: fixing L1 unlocks r1_gate on L2 & L3; fixing L2 unlocks r2_gate on L3
    w_f = float(result.get("C_facts_max", 0.0))
    w_r = float(result.get("C_reasoning_max", 0.0))
    w_a = float(result.get("C_action_max", 0.0))
    r1 = float(result.get("r_facts", 1.0))
    r2 = float(result.get("r_reasoning", 1.0))
    r3 = float(result.get("r_action", 1.0))
    r1_g = float(result.get("r_facts_gate", 1.0))
    r2_g = float(result.get("r_reasoning_gate", 1.0))
    scen_now = result.get("scenario", "decision")
    pb_now = float(result.get("P_bloat", 0.0))

    tier_specs = []
    if w_f > 0.0 and result.get("C_facts", w_f) < w_f:
        c_sim_f = w_f + (w_r * r2) + (w_a * (r2_g * r3 if scen_now not in ("aesthetic", "execution") else r3))
        c_if_f = min(eff_cap, round(clamp(c_sim_f - pb_now, 0.0, 100.0)))
        tier_specs.append((
            result.get("C_facts", 0.0), w_f,
            "Strengthen Tier 1: Facts & Data (lifts base & unlocks upper tiers)" if is_en else "夯实第 1 阶·事实层（补齐事实与数字，同时撬动上层得分）",
            max(0, round(c_if_f * e) - result["V"]),
        ))
    if w_r > 0.0 and result.get("C_reasoning", w_r) < w_r:
        c_sim_r = (w_f * r1) + (w_r * (1.0 if scen_now == "aesthetic" else r1_g)) + (w_a * (r3 if scen_now == "aesthetic" else r1_g * r3))
        c_if_r = min(eff_cap, round(clamp(c_sim_r - pb_now, 0.0, 100.0)))
        tier_specs.append((
            result.get("C_reasoning", 0.0), w_r,
            "Deepen Tier 2: Mechanism & Bounds (unlocks Action tier)" if is_en else "补强第 2 阶·机制层（拆清因果与边界，同时解放行动层）",
            max(0, round(c_if_r * e) - result["V"]),
        ))
    if w_a > 0.0 and result.get("C_action", w_a) < w_a:
        c_sim_a = (w_f * r1) + (w_r * (r2 if scen_now == "aesthetic" else r1_g * r2)) + (w_a * (1.0 if scen_now == "aesthetic" else (r1_g if scen_now == "execution" else r1_g * r2_g)))
        c_if_a = min(eff_cap, round(clamp(c_sim_a - pb_now, 0.0, 100.0)))
        tier_specs.append((
            result.get("C_action", 0.0), w_a,
            "Sharpen Tier 3: Decisions & Actionability" if is_en else "完善第 3 阶·行动层（明确取舍、改判条件与可执行步骤）",
            max(0, round(c_if_a * e) - result["V"]),
        ))
    for cur_v, tgt_v, label, dv in tier_specs:
        candidates.append({
            "lever": label,
            "current": round(cur_v, 2),
            "target": round(tgt_v, 2),
            "delta_v": dv,
        })

    candidates.sort(key=lambda item: item["delta_v"], reverse=True)
    return candidates


def select_score(rules, *, critical_states, other_states, path_states, severities,
                 failed_constraint, validity, quality, disclosure, unknown=False,
                 zero=False, full_mark=False):
    if unknown:
        return {"branch": "pending", "completion": None, "quality": None,
                "reading": None, "disclosure": None, "matrix_score": None,
                "limits": [], "score": None}
    any_met = "met" in critical_states
    all_met = all(state == "met" for state in critical_states)
    critical_problem = "critical" in severities or failed_constraint
    blocked = "blocked" in path_states
    if validity == "invalid" or not any_met:
        completion = "none"
    elif validity == "partly_invalid" or critical_problem or blocked or not all_met:
        completion = "some"
    else:
        completion = "all"
    if zero:
        if completion != "none" or full_mark:
            raise ValueError("Zero requires no usable critical result")
        return {"branch": "zero", "completion": "none", "quality": None,
                "reading": None, "disclosure": None, "matrix_score": None,
                "limits": [], "score": 0}
    reading = ("material_barrier" if "material_barrier" in path_states else
               "minor_friction" if "minor_friction" in path_states else "clear")
    if completion == "all":
        if quality not in rules["complete"]:
            raise ValueError("Assess completion quality for completed critical tasks")
        if quality == "full" and any(state != "met" for state in other_states):
            raise ValueError("Incomplete noncritical tasks cannot be called fully fulfilled")
        if disclosure != "not_applicable":
            raise ValueError("Failure disclosure applies only when critical tasks remain incomplete")
        base = rules["complete"][quality][reading]
        branch = "complete"
    else:
        if quality != "not_applicable":
            raise ValueError("Do not use completion quality to compensate for failed critical tasks")
        if disclosure not in rules["incomplete"][completion]:
            raise ValueError("Assess whether the unresolved result misleads its reader")
        base = rules["incomplete"][completion][disclosure]
        branch = "incomplete"
    limits = [{"cause": severity, "ceiling": rules["severity_limits"][severity]}
              for severity in sorted(set(severities), key=lambda s: rules["severity_limits"][s])]
    if failed_constraint:
        limits.append({"cause": "failed_constraint", "ceiling": 55})
    score = min([base] + [item["ceiling"] for item in limits])
    if full_mark:
        if (completion != "all" or quality != "full" or reading != "clear" or
                severities or failed_constraint or any(state != "met" for state in other_states)):
            raise ValueError("Full marks require complete supported results without confirmed issues")
        score = 100
    return {"branch": branch, "completion": completion,
            "quality": quality if completion == "all" else None,
            "reading": reading if completion == "all" else None,
            "disclosure": disclosure if completion == "all" else None,
            "matrix_score": base, "limits": limits, "score": score}


def describe(decision):
    if decision["score"] is None:
        return "整体分待评", "尚有必要内容未完成评阅", None
    completion = decision["completion"]
    result = {"none": "主要结果不成立", "some": "解决了一部分，关键问题仍未解决",
              "all": "关键目标已经完成"}[completion]
    reading = {"clear": "能够顺畅理解和使用", "minor_friction": "整体顺畅，有局部需要调整",
               "material_barrier": "需要明显回看和拼接"}.get(decision["reading"])
    score = decision["score"]
    if score == 0:
        label = "没有与本次任务相关的可用结果"
    elif score < 40:
        label = "主要结果不成立"
    elif score < 60:
        label = "解决了一部分，关键问题仍未解决"
    elif score < 75:
        label = ("能完成任务，但需要明显回看和拼接" if decision["reading"] == "material_barrier"
                 else "能完成任务，仍有重要问题需要处理")
    elif score < 90:
        label = "整体顺畅，局部需要调整"
    else:
        label = "充分达到本次写作目标"
    if completion == "all" and decision["quality"] == "full":
        result = "目标所需的内容和效果充分建立"
    return label, result, reading
