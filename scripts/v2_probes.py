"""WordTax v2.3 Falsifiable Adversarial Probe Engine:
1. Scenario-routed Probe Library (4 core + 3 domain probes)
2. Grounded Evidence Verification & Probe-to-Cap Hard Ceilings
3. Counterfactual Deletion Ablation Planner & Fluff Ratio Estimator
4. Distilled Binary Rubric + Deterministic RLVR Verifier Export
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
from pathlib import Path

ALLOWED_VERDICTS = {"pass", "partial", "fail"}

_HEDGE_PATTERNS = [
    r"值得注意的是", r"需要指出的是", r"综上所述", r"总体而言", r"整体来看",
    r"从某种意义上", r"在一定程度上", r"具体情况需结合", r"仅供参考",
    r"换言之", r"换句话说", r"由此可见", r"不难发现", r"众所周知",
    r"一方面.{0,24}另一方面", r"并非.{0,18}而是",
    r"\bin conclusion\b", r"\bit is worth noting\b", r"\boverall\b",
    r"\bgenerally speaking\b", r"\bin other words\b", r"\bas mentioned above\b",
    r"\bdepending on the specific\b", r"\bfor reference only\b",
]
_HEDGE_RE = re.compile("|".join(_HEDGE_PATTERNS), re.IGNORECASE)


def load_config(root: Path | None = None) -> dict:
    base = Path(root) if root else Path(__file__).resolve().parents[1]
    return json.loads((base / "config/probes.json").read_text(encoding="utf-8"))


def all_probe_defs(cfg: dict | None = None, root: Path | None = None) -> dict[str, dict]:
    data = cfg or load_config(root)
    out = {}
    for item in data.get("core_probes", []):
        out[item["id"]] = item
    for item in data.get("domain_probes", []):
        out[item["id"]] = item
    return out


def _localize_probe(item: dict, lang: str = "zh") -> dict:
    is_en = (lang == "en")
    return {
        "id": item["id"],
        "tier": item.get("tier", "core"),
        "tag": item["tag_en"] if is_en else item["tag_zh"],
        "question": item["question_en"] if is_en else item["question_zh"],
        "purpose": item["purpose_en"] if is_en else item["purpose_zh"],
        "falsification_test": item["falsification_test_en"] if is_en else item["falsification_test_zh"],
        "require_evidence_for_pass": bool(item.get("require_evidence_for_pass", False)),
    }


def route_probes(profile: str = "functional", scenario: str | None = None,
                 *, root: Path | None = None, cfg: dict | None = None, lang: str = "zh") -> dict:
    """Return active scenario-synchronized core probes + dynamically activated domain probes."""
    data = cfg or load_config(root)
    is_en = (lang == "en")
    eff_scenario = scenario or {
        "functional": "decision",
        "message": "decision",
        "creative": "persuasion",
        "literary": "aesthetic",
    }.get(profile, "decision")

    core = []
    disabled_core = []
    for p in data.get("core_probes", []):
        active_scens = p.get("active_scenarios")
        loc = _localize_probe(p, lang)
        if active_scens and eff_scenario not in active_scens:
            disabled_core.append({
                "id": loc["id"],
                "question": loc["question"],
                "reason": p.get("disabled_reason_en" if is_en else "disabled_reason_zh", ""),
            })
        else:
            core.append(loc)
    active_domain = []
    inactive_domain = []
    for p in data.get("domain_probes", []):
        cond = p.get("activate_when") or {}
        p_ok = (not cond.get("profiles")) or (profile in cond["profiles"])
        s_ok = (not cond.get("scenarios")) or (eff_scenario in cond["scenarios"])
        loc = _localize_probe(p, lang)
        if p_ok and s_ok:
            active_domain.append(loc)
        else:
            inactive_domain.append(loc["id"])
    return {
        "version": data.get("version", "2.4.0"),
        "profile": profile,
        "scenario": eff_scenario,
        "core": core,
        "disabled_core": disabled_core,
        "domain": active_domain,
        "active": core + active_domain,
        "inactive_domain_ids": inactive_domain,
    }


def _norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip()).lower()


def _extract_quote_str(ev) -> str:
    if isinstance(ev, str):
        return ev.strip()
    if isinstance(ev, dict):
        return str(ev.get("quote") or ev.get("text") or "").strip()
    return ""


def verify_probe_evidence(probes: list[dict], source_text: str | None = None) -> dict:
    """Verify whether quoted evidence strings in probes actually exist in source_text."""
    norm_src = _norm_ws(source_text) if source_text else ""
    core_src = re.sub(r"[`*_#>]", "", norm_src)
    per_probe = {}
    total_quotes = 0
    verified_quotes = 0
    unverified_quotes = 0

    for p in probes or []:
        pid = p.get("id", "")
        evs = p.get("evidence") or []
        v_list = []
        u_list = []
        for ev in evs:
            q = _extract_quote_str(ev)
            if not q:
                continue
            total_quotes += 1
            nq = _norm_ws(q)
            core = re.sub(r"[`*_#>]", "", nq)
            if norm_src and core.strip() and (nq in norm_src or core in core_src):
                v_list.append(q)
                verified_quotes += 1
            else:
                u_list.append(q)
                unverified_quotes += 1
        per_probe[pid] = {
            "supplied": len(v_list) + len(u_list),
            "verified": len(v_list),
            "unverified": len(u_list),
            "unverified_quotes": u_list,
        }
    return {
        "source_checked": bool(norm_src),
        "total_quotes": total_quotes,
        "verified_quotes": verified_quotes,
        "unverified_quotes": unverified_quotes,
        "per_probe": per_probe,
    }


def _get_field(content: dict, readability: dict, target: str):
    parts = target.split(".")
    if parts[0] == "content" and len(parts) == 2:
        return content.get(parts[1])
    if parts[0] == "readability" and len(parts) == 3:
        return (readability.get(parts[1]) or {}).get(parts[2])
    return None


def _set_field(content: dict, readability: dict, target: str, val: float):
    parts = target.split(".")
    if parts[0] == "content" and len(parts) == 2:
        content[parts[1]] = val
    elif parts[0] == "readability" and len(parts) == 3:
        readability[parts[1]][parts[2]] = val


def apply_probe_caps(content: dict, readability: dict, probes: list[dict],
                     *, source_text: str | None = None, root: Path | None = None,
                     cfg: dict | None = None, lang: str = "zh",
                     ablation_verdict: dict | None = None,
                     scenario: str | None = None,
                     disabled_items: set | list | None = None) -> tuple[dict, dict, dict]:
    """Enforce deterministic Probe-to-Cap hard ceilings synchronized with v2.4 scenario scorecards."""
    is_en = (lang == "en")
    c_out = copy.deepcopy(content)
    r_out = copy.deepcopy(readability)
    defs = all_probe_defs(cfg, root)
    disabled_set = set(disabled_items or ())
    grounding = verify_probe_evidence(probes, source_text=source_text)

    caps_applied = []
    skipped_probes = []
    verdict_counts = {"pass": 0, "partial": 0, "fail": 0, "unstructured": 0}
    domain_probes_used = []

    for p in probes or []:
        pid = p.get("id", "")
        pdef = defs.get(pid)
        if not pdef:
            continue
        # Skip core probes disabled for this scenario (v2.4 scorecard synchronization)
        active_scens = pdef.get("active_scenarios")
        if scenario and active_scens and scenario not in active_scens:
            skipped_probes.append({
                "probe_id": pid,
                "reason": pdef.get("disabled_reason_en" if is_en else "disabled_reason_zh", ""),
            })
            continue
        if pdef.get("tier") == "domain":
            domain_probes_used.append(pid)
        verdict = p.get("verdict")
        if verdict is None:
            verdict_counts["unstructured"] += 1
            continue
        v = str(verdict).strip().lower()
        if v not in ALLOWED_VERDICTS:
            continue
        verdict_counts[v] += 1

        rules = []
        if v in ("fail", "partial"):
            rules.extend((pdef.get("caps") or {}).get(v, []))
        elif v == "pass" and pdef.get("require_evidence_for_pass"):
            ev_stat = grounding["per_probe"].get(pid) or {}
            if int(ev_stat.get("verified", 0)) < 1:
                rules.extend(pdef.get("ungrounded_pass_cap") or [])

        for rule in rules:
            target = rule["target"]
            if target.startswith("content.") and target.split(".", 1)[1] in disabled_set:
                continue
            cap_val = float(rule["max"])
            raw_val = _get_field(c_out, r_out, target)
            if raw_val is not None and float(raw_val) > cap_val + 1e-9:
                _set_field(c_out, r_out, target, cap_val)
                caps_applied.append({
                    "probe_id": pid,
                    "verdict": v,
                    "target": target,
                    "raw_value": round(float(raw_val), 4),
                    "capped_value": round(cap_val, 4),
                    "reason": rule["reason_en"] if is_en else rule["reason_zh"],
                })

    ablation_summary = None
    if isinstance(ablation_verdict, dict) and ablation_verdict.get("empirical_r_dry_cap") is not None:
        emp_cap = float(ablation_verdict["empirical_r_dry_cap"])
        fluff_r = float(ablation_verdict.get("confirmed_fluff_ratio") or 0.0)
        blocks_n = len(ablation_verdict.get("confirmed_fluff_blocks") or [])
        raw_dry = _get_field(c_out, r_out, "content.r_dry")
        clamped = False
        if raw_dry is not None and float(raw_dry) > emp_cap + 1e-9:
            _set_field(c_out, r_out, "content.r_dry", emp_cap)
            clamped = True
            caps_applied.append({
                "probe_id": "counterfactual_ablation",
                "verdict": "fail" if fluff_r > 0.15 else "partial",
                "target": "content.r_dry",
                "raw_value": round(float(raw_dry), 4),
                "capped_value": round(emp_cap, 4),
                "reason": (
                    f"Counterfactual deletion confirmed {blocks_n} fluff block(s) ({round(fluff_r*100,1)}% of visible text) with zero coverage drop; Substance Ratio hard-capped at <= {round(emp_cap*100,1)}%"
                    if is_en else
                    f"反事实盲测抽删实锤 {blocks_n} 块注水（占可见正文 {round(fluff_r*100,1)}%，删后必答题零受损），干货占比上限锁死 ≤ {round(emp_cap*100,1)}%"
                ),
            })
        ablation_summary = {
            "mode": ablation_verdict.get("evaluation_mode", "ablation"),
            "confirmed_fluff_blocks": ablation_verdict.get("confirmed_fluff_blocks") or [],
            "confirmed_fluff_chars": int(ablation_verdict.get("confirmed_fluff_chars") or 0),
            "confirmed_fluff_ratio": round(fluff_r, 4),
            "empirical_r_dry_cap": round(emp_cap, 4),
            "clamped_r_dry": clamped,
            "manifest_sha256": ablation_verdict.get("manifest_sha256"),
        }

    audit = {
        "version": "2.4.0",
        "enforced": any(verdict_counts[k] > 0 for k in ("pass", "partial", "fail")) or (ablation_summary is not None),
        "verdict_counts": verdict_counts,
        "domain_probes_used": domain_probes_used,
        "skipped_probes": skipped_probes,
        "caps_applied": caps_applied,
        "compound_caps_applied": [],
        "truth_gate_advisory": None,
        "ablation": ablation_summary,
        "evidence_grounding": grounding,
    }
    return c_out, r_out, audit


def apply_compound_score_caps(scores: dict, probes: list[dict], probe_audit: dict,
                              *, root: Path | None = None, cfg: dict | None = None,
                              lang: str = "zh", scenario: str | None = None) -> tuple[dict, dict]:
    """Phase 2: Enforce dimension-level & score-level Compound Probe-to-Cap ceilings."""
    is_en = (lang == "en")
    data = cfg or load_config(root)
    defs = all_probe_defs(data, root)
    s_out = copy.deepcopy(scores)
    aud_out = copy.deepcopy(probe_audit)
    eff_scen = scenario or s_out.get("scenario")

    verdict_by_id = {}
    core_fails = 0
    for p in probes or []:
        pid = p.get("id", "")
        pdef = defs.get(pid) or {}
        active_scens = pdef.get("active_scenarios")
        if eff_scen and active_scens and eff_scen not in active_scens:
            continue
        v = p.get("verdict")
        if v is None:
            continue
        v = str(v).strip().lower()
        verdict_by_id[pid] = v
        if v == "fail" and pdef.get("tier") == "core":
            core_fails += 1

    if not verdict_by_id:
        return s_out, aud_out

    triggered = []
    need_tg_advisory = False
    for rule in data.get("compound_caps", []):
        when = rule.get("when") or {}
        matched = True
        if "all_fail" in when:
            if not all(verdict_by_id.get(pid) == "fail" for pid in when["all_fail"]):
                matched = False
        if "min_core_fails" in when:
            if core_fails < int(when["min_core_fails"]):
                matched = False
        if not matched:
            continue

        if rule.get("advise_truth_gate_below_1") and int(s_out.get("accuracy_cap", round(float(s_out.get("truth_gate", 1.0)) * 100))) >= 100:
            need_tg_advisory = True

        caps = rule.get("caps") or {}
        reason = rule["reason_en"] if is_en else rule["reason_zh"]
        # 1. Dimension cap: C_rigor_max or scenario-adaptive C_rigor_ratio_max
        rig_cap_v = None
        if "C_rigor_ratio_max" in caps:
            rig_max = float(s_out.get("C_rigor_max", 28.0))
            rig_cap_v = round(rig_max * float(caps["C_rigor_ratio_max"]), 2)
        elif "C_rigor_max" in caps:
            rig_cap_v = float(caps["C_rigor_max"])
        if rig_cap_v is not None and float(s_out.get("C_rigor", 0.0)) > rig_cap_v + 1e-9:
            raw_v = float(s_out["C_rigor"])
            diff = raw_v - rig_cap_v
            s_out["C_rigor"] = round(rig_cap_v, 2)
            c_unc = max(0.0, float(s_out.get("C_uncapped", s_out["C"])) - diff)
            s_out["C_uncapped"] = int(round(c_unc))
            g_trust_now = float(s_out.get("G_trust", 1.0))
            c_exact_now = max(0.0, min(100.0, c_unc * g_trust_now))
            s_out["C_exact"] = round(c_exact_now, 2)
            s_out["C"] = int(round(c_exact_now)) if c_exact_now >= 10.0 else (round(c_exact_now, 1) if c_exact_now >= 0.1 else (round(c_exact_now, 2) if c_exact_now > 0 else 0))
            s_out["accuracy_cap_loss"] = round(max(0.0, c_unc - c_exact_now), 2)
            triggered.append({"rule_id": rule["id"], "target": "scores.C_rigor", "raw_value": round(raw_v, 2), "capped_value": round(rig_cap_v, 2), "reason": reason})
        # 2. Research ceiling cap: C_research_max or scenario-adaptive C_research_ratio_max
        res_cap_v = None
        res_max = float(s_out.get("C_research_max", 28.0))
        if "C_research_ratio_max" in caps:
            res_cap_v = round(res_max * float(caps["C_research_ratio_max"]), 2)
        elif "C_research_max" in caps:
            res_cap_v = float(caps["C_research_max"])
        if res_cap_v is not None and float(s_out.get("C_research", 0.0)) > res_cap_v + 1e-9:
            raw_v = float(s_out["C_research"])
            s_out["C_research"] = round(res_cap_v, 2)
            s_out["research_gap"] = round(max(0.0, res_max - res_cap_v), 2)
            s_out["rewrite_cap"] = int(round(max(0.0, min(100.0, 100.0 - s_out["research_gap"]))))
            triggered.append({"rule_id": rule["id"], "target": "scores.C_research", "raw_value": round(raw_v, 2), "capped_value": round(res_cap_v, 2), "reason": reason})
        # 3. Content total cap: C_max
        if "C_max" in caps and float(s_out.get("C", 0)) > float(caps["C_max"]):
            raw_v = float(s_out["C"])
            cap_v = int(caps["C_max"])
            s_out["C"] = cap_v
            s_out["C_exact"] = min(float(s_out.get("C_exact", cap_v)), float(cap_v))
            triggered.append({"rule_id": rule["id"], "target": "scores.C", "raw_value": raw_v, "capped_value": cap_v, "reason": reason})
        # 4. Final score cap: V_max (preserving <10 continuous decimal precision)
        c_base_v = float(s_out.get("C_exact", s_out["C"]))
        recomputed_exact = max(0.0, min(100.0, c_base_v * (float(s_out["E"]) / 100.0)))
        if "V_max" in caps and recomputed_exact > float(caps["V_max"]):
            raw_v = round(recomputed_exact, 2)
            cap_v = int(caps["V_max"])
            recomputed_exact = float(cap_v)
            triggered.append({"rule_id": rule["id"], "target": "scores.V", "raw_value": raw_v, "capped_value": cap_v, "reason": reason})
        s_out["V_exact"] = round(recomputed_exact, 2)
        s_out["V"] = int(round(recomputed_exact)) if recomputed_exact >= 10.0 else (round(recomputed_exact, 1) if recomputed_exact >= 0.1 else (round(recomputed_exact, 2) if recomputed_exact > 0 else 0))

    if triggered:
        if float(s_out["V"]) > float(s_out["C"]):
            s_out["V"] = s_out["C"]
        tax_now = max(0.0, float(s_out["C"]) - float(s_out["V"]))
        s_out["tax"] = int(round(tax_now)) if (isinstance(s_out["C"], int) and isinstance(s_out["V"], int)) else round(tax_now, 2)
        v_now = float(s_out["V"])
        s_out["band"] = "excellent" if v_now >= 85 else ("good" if v_now >= 70 else ("poor" if v_now >= 50 else "critical"))

    aud_out["core_fail_count"] = core_fails
    aud_out["compound_caps_applied"] = triggered
    if need_tg_advisory:
        aud_out["truth_gate_advisory"] = (
            "Multiple core or dual rigor probes failed while Accuracy Cap is still 100 (0 flaws); double-check whether factual or scope contradictions require logging local/core flaws."
            if is_en else
            "多项核心或双严谨探针未通过，但当前硬伤封顶仍为 100（0 条硬伤）；请复核是否存在实质事实或口径矛盾，需计入局部或核心硬伤。"
        )
    return s_out, aud_out


def _tokenize_overlap(s: str) -> set[str]:
    cjk = re.findall(r"[\u4e00-\u9fff]{2}", s)
    words = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}", s)]
    return set(cjk + words)


_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((?:https?://|#|/)[^)]+\)")
_BARE_URL_RE = re.compile(r"https?://[^\s)>]+")


def _strip_markup_for_ablation(s: str) -> str:
    """Strip Feishu resource comments & raw URLs so ablation measures true visible prose."""
    out = _HTML_COMMENT_RE.sub("", s)
    out = _MD_LINK_RE.sub(r"\1", out)
    out = _BARE_URL_RE.sub("", out)
    return out


def _is_latin_majority(s: str) -> bool:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", s))
    latin = len(re.findall(r"[A-Za-z]", s))
    return latin > cjk * 2


def build_ablation_plan(text: str, *, max_candidates: int = 6, lang: str = "zh") -> dict:
    """Counterfactual Deletion Ablation Planner for the `delete_impact` probe.

    Segments prose blocks, ranks top suspected fluff/repetition candidates, and emits
    counterfactual ablated drafts + blind-reader verification checklist.
    """
    is_en = (lang == "en")
    lines = text.splitlines()
    blocks = []
    cur_sec = "Opening" if is_en else "开篇"
    buf = []
    in_code = False
    start_line = 1

    def flush(end_line: int):
        nonlocal buf
        joined = "\n".join(buf).strip()
        buf = []
        if not joined:
            return
        # Skip markdown tables, pure HTML/resource comments, and single-line inline code templates
        non_empty = [ln.strip() for ln in joined.splitlines() if ln.strip()]
        if all(ln.startswith("|") for ln in non_empty):
            return
        if all(ln.startswith("<!--") and ln.endswith("-->") for ln in non_empty):
            return
        if len(non_empty) == 1 and non_empty[0].startswith("`") and non_empty[0].endswith("`"):
            return
        visible = _strip_markup_for_ablation(joined).strip()
        # Skip link-only navigation strips (e.g., "→ 深入阅读：[第2章](url) ｜ [Q&A](url)")
        link_labels = _MD_LINK_RE.findall(joined)
        if link_labels and len(link_labels) >= 2:
            non_link = _MD_LINK_RE.sub("", _HTML_COMMENT_RE.sub("", joined))
            non_link_clean = re.sub(r"[\s→↘↗｜|·•\-:：/]+", "", non_link)
            if len(non_link_clean) < 18:
                return
        chars = len(re.sub(r"\s+", "", visible))
        if chars < 45:
            return
        blocks.append({
            "block_id": f"B{len(blocks) + 1}",
            "section": cur_sec,
            "start_line": start_line,
            "end_line": end_line,
            "chars": chars,
            "text": visible,
            "tokens": _tokenize_overlap(visible),
        })

    for idx, ln in enumerate(lines, 1):
        s = ln.strip()
        if s.startswith("```"):
            if not in_code:
                flush(idx - 1)
                in_code = True
            else:
                in_code = False
            continue
        if in_code:
            continue
        if re.match(r"^#{1,6}\s+", s):
            flush(idx - 1)
            cur_sec = re.sub(r"^#{1,6}\s+", "", s).strip()[:48]
            continue
        if not s:
            flush(idx - 1)
            continue
        if not buf:
            start_line = idx
        buf.append(ln)
    flush(len(lines))

    visible_doc = _strip_markup_for_ablation(text)
    total_chars = max(1, len(re.sub(r"\s+", "", visible_doc)))
    scored = []
    for i, blk in enumerate(blocks):
        hedges = _HEDGE_RE.findall(blk["text"])
        has_digits = bool(re.search(r"\d+(?:\.\d+)?%?", blk["text"]))
        latin_blk = _is_latin_majority(blk["text"])
        no_digit_min = 380 if latin_blk else 110
        dense_min = 520 if latin_blk else 180
        # Max Jaccard overlap with any earlier block
        max_ov = 0.0
        ov_ref = None
        if blk["tokens"]:
            for j in range(i):
                other = blocks[j]
                if not other["tokens"]:
                    continue
                inter = len(blk["tokens"] & other["tokens"])
                union = len(blk["tokens"] | other["tokens"])
                jac = inter / union if union else 0.0
                if jac > max_ov:
                    max_ov = jac
                    ov_ref = other["block_id"]

        suspicion = 0.0
        reasons = []
        if hedges:
            suspicion += min(3.5, 1.4 * len(hedges))
            reasons.append(
                f"Contains {len(hedges)} hedge/filler phrase(s): {', '.join(hedges[:3])}"
                if is_en else
                f"含 {len(hedges)} 处防御/铺垫套话（{'、'.join(hedges[:3])}）"
            )
        if max_ov >= 0.22:
            suspicion += min(3.5, max_ov * 6.0)
            reasons.append(
                f"High lexical overlap ({round(max_ov * 100)}%) with earlier block {ov_ref}"
                if is_en else
                f"与前文 {ov_ref} 语义重合度较高（{round(max_ov * 100)}%），疑似重复复述"
            )
        if not has_digits and blk["chars"] >= no_digit_min:
            suspicion += 1.2
            reasons.append(
                f"Long prose block ({blk['chars']} chars) with zero quantitative anchors"
                if is_en else
                f"连续 {blk['chars']} 字纯文字且无任何数字/量化锚点"
            )
        if blk["chars"] >= dense_min:
            suspicion += 0.8
            reasons.append(
                f"Dense block ({blk['chars']} chars) risking reader fatigue"
                if is_en else
                f"单段偏长（{blk['chars']} 字），存在文字墙风险"
            )

        if suspicion > 0:
            preview = re.sub(r"\s+", " ", blk["text"])
            preview = preview if len(preview) <= 110 else preview[:107] + "..."
            scored.append({
                "block_id": blk["block_id"],
                "section": blk["section"],
                "lines": [blk["start_line"], blk["end_line"]],
                "chars": blk["chars"],
                "char_share": round(blk["chars"] / total_chars, 4),
                "suspicion_score": round(suspicion, 2),
                "reasons": reasons,
                "preview": preview,
            })

    scored.sort(key=lambda x: (-x["suspicion_score"], -x["chars"]))
    candidates = scored[:max(1, int(max_candidates))]
    suspect_chars = sum(c["chars"] for c in candidates)
    return {
        "mode": "ablation-plan",
        "version": "2.3.0",
        "lang": lang,
        "total_chars": total_chars,
        "prose_blocks_scanned": len(blocks),
        "candidates": candidates,
        "candidate_total_chars": suspect_chars,
        "max_removable_ratio": round(suspect_chars / total_chars, 4),
        "protocol": (
            "Counterfactual Deletion Protocol: delete each candidate block from the draft and have a blind reader answer the frozen required questions. "
            "If coverage and accuracy drop by 0%, confirm the block as fluff and sum its char_share into r_fluff."
            if is_en else
            "反事实抽删验证协议：将候选块逐一从正文抽删后交由盲测读者回答核心必答题；若答题完整度与准确度零下降，则实锤该块为注水块，并将其 char_share 计入 r_fluff。"
        ),
    }


def score_ablation_results(total_chars: int, results: list[dict]) -> dict:
    """Convert blind-reader ablation outcomes into an empirical confirmed_fluff_ratio."""
    denom = max(1, int(total_chars))
    confirmed_chars = 0
    retained_chars = 0
    confirmed_ids = []
    for item in results or []:
        ch = int(item.get("chars") or 0)
        if item.get("zero_coverage_drop") is True:
            confirmed_chars += ch
            confirmed_ids.append(item.get("block_id"))
        else:
            retained_chars += ch
    ratio = round(min(1.0, confirmed_chars / denom), 4)
    return {
        "confirmed_fluff_blocks": confirmed_ids,
        "confirmed_fluff_chars": confirmed_chars,
        "retained_substance_chars": retained_chars,
        "confirmed_fluff_ratio": ratio,
        "suggested_r_dry_cap": round(max(0.0, 1.0 - ratio), 4),
    }


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def delete_blocks_from_text(text: str, line_ranges: list[list[int]]) -> str:
    """Physically delete 1-based inclusive line ranges cleanly without leaving telltale gaps."""
    lines = text.splitlines()
    remove_idx = set()
    for rng in line_ranges or []:
        if len(rng) == 2:
            s, e = int(rng[0]), int(rng[1])
            for ln_no in range(max(1, s), min(len(lines), e) + 1):
                remove_idx.add(ln_no)
    kept = [ln for idx, ln in enumerate(lines, 1) if idx not in remove_idx]
    # Collapse >=3 consecutive blank lines to 2 so ablated draft reads naturally
    collapsed = []
    blank_run = 0
    for ln in kept:
        if not ln.strip():
            blank_run += 1
            if blank_run <= 2:
                collapsed.append(ln)
        else:
            blank_run = 0
            collapsed.append(ln)
    return "\n".join(collapsed).strip() + "\n"


def _default_blind_questions(lang: str = "zh") -> list[dict]:
    if lang == "en":
        return [
            {"id": "Q1", "question": "What is the single core conclusion or recommendation of this document?"},
            {"id": "Q2", "question": "What concrete numbers, facts, or evidence support that conclusion?"},
            {"id": "Q3", "question": "What boundaries, risks, or limitations does the document explicitly state?"},
            {"id": "Q4", "question": "What concrete next action, owner, or acceptance threshold can a reader execute?"},
        ]
    return [
        {"id": "Q1", "question": "这篇文档的核心结论或核心主张是什么？"},
        {"id": "Q2", "question": "支撑该结论的关键数字、事实或实证依据有哪些？"},
        {"id": "Q3", "question": "文档明确交代了哪些适用边界、局限或风险？"},
        {"id": "Q4", "question": "读者读完后可以立即执行的具体动作、责任方或验收标准是什么？"},
    ]


def prepare_ablation_run(text: str, out_dir: Path, *, questions: list[dict] | None = None,
                         max_candidates: int = 6, lang: str = "zh") -> dict:
    """Materialize real ablated Markdown drafts & leak-free blind-reader packets on disk."""
    out_path = Path(out_dir)
    var_dir = out_path / "variants"
    var_dir.mkdir(parents=True, exist_ok=True)

    plan = build_ablation_plan(text, max_candidates=max_candidates, lang=lang)
    candidates = plan["candidates"]
    q_list = questions if isinstance(questions, list) and questions else _default_blind_questions(lang)

    orig_path = out_path / "original.md"
    orig_path.write_text(text, encoding="utf-8")

    all_ranges = [c["lines"] for c in candidates]
    ablated_all_text = delete_blocks_from_text(text, all_ranges)
    ablated_all_path = out_path / "ablated_all.md"
    ablated_all_path.write_text(ablated_all_text, encoding="utf-8")

    variant_records = []
    for c in candidates:
        v_text = delete_blocks_from_text(text, [c["lines"]])
        v_path = var_dir / f"without_{c['block_id']}.md"
        v_path.write_text(v_text, encoding="utf-8")
        variant_records.append({
            "block_id": c["block_id"],
            "section": c["section"],
            "lines": c["lines"],
            "chars": c["chars"],
            "char_share": c["char_share"],
            "suspicion_score": c["suspicion_score"],
            "reasons": c["reasons"],
            "variant_file": str(v_path),
            "variant_sha256": _sha256_text(v_text),
        })

    # Leak-free blind reader packets (ZERO mention of ablation, scores, or removed blocks; neutral doc_a/doc_b filenames)
    blind_note = (
        "Read only the attached document and answer each question strictly from what is stated in the text. If a question is not answered by the text, write 'Not stated'."
        if lang == "en" else
        "仅依据所附文档作答，不要脑补文档未写出的信息；若文档未交代，请如实写「文档未说明」。"
    )
    blind_doc_a = out_path / "doc_a.md"
    blind_doc_b = out_path / "doc_b.md"
    blind_doc_a.write_text(text, encoding="utf-8")
    blind_doc_b.write_text(ablated_all_text, encoding="utf-8")
    pkt_orig = {"role": "blind_reader", "instruction": blind_note, "document_file": str(blind_doc_a), "questions": q_list}
    pkt_abl = {"role": "blind_reader", "instruction": blind_note, "document_file": str(blind_doc_b), "questions": q_list}
    (out_path / "blind_packet_original.json").write_text(json.dumps(pkt_orig, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_path / "blind_packet_ablated.json").write_text(json.dumps(pkt_abl, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    orig_chars = plan["total_chars"]
    abl_chars = len(re.sub(r"\s+", "", _strip_markup_for_ablation(ablated_all_text)))
    removed_chars = max(0, orig_chars - abl_chars)

    manifest = {
        "mode": "ablation-prepare",
        "version": "2.3.1",
        "lang": lang,
        "out_dir": str(out_path),
        "total_chars": orig_chars,
        "ablated_all_chars": abl_chars,
        "ablated_all_removed_chars": removed_chars,
        "ablated_all_removed_ratio": round(min(1.0, removed_chars / max(1, orig_chars)), 4),
        "original_file": str(orig_path),
        "original_sha256": _sha256_text(text),
        "ablated_all_file": str(ablated_all_path),
        "ablated_all_sha256": _sha256_text(ablated_all_text),
        "blind_packet_original": str(out_path / "blind_packet_original.json"),
        "blind_packet_ablated": str(out_path / "blind_packet_ablated.json"),
        "questions": q_list,
        "candidates": variant_records,
    }
    manifest_raw = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    (out_path / "ablation_manifest.json").write_text(manifest_raw, encoding="utf-8")
    manifest["manifest_file"] = str(out_path / "ablation_manifest.json")
    manifest["manifest_sha256"] = _sha256_text(manifest_raw)
    return manifest


def evaluate_ablation_run(manifest: dict, results_payload: dict, *, lang: str = "zh") -> dict:
    """Turn blind-reader outcomes into a sealed empirical r_dry hard cap verdict.

    Supports two evaluation modes:
      1. `batch_compare`: paired question scores on original.md vs ablated_all.md
         (`question_scores: [{question_id, orig_score, ablated_score, note}]`, scores in [0, 1]).
         Zero coverage drop (avg_drop <= 0.02 and max_drop <= 0.05) empirically confirms
         every deleted candidate block as fluff.
      2. `per_block`: per-block judgments (`block_results: [{block_id, zero_coverage_drop, rationale}]`),
         using authoritative block `chars` from `manifest` to prevent tampering.
    """
    total_chars = max(1, int(manifest.get("total_chars") or 1))
    cand_map = {c["block_id"]: c for c in (manifest.get("candidates") or [])}
    m_sha = manifest.get("manifest_sha256") or _sha256_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True))

    if isinstance(results_payload.get("question_scores"), list) and results_payload["question_scores"]:
        q_scores = results_payload["question_scores"]
        drops = []
        per_q = []
        scaffolding_triggered = False
        for item in q_scores:
            os_v = float(item.get("orig_score", 0.0))
            as_v = float(item.get("ablated_score", 0.0))
            drop = round(max(0.0, os_v - as_v), 4)
            comp_drop = bool(item.get("comprehension_drop") or item.get("scaffolding_hit"))
            if comp_drop:
                scaffolding_triggered = True
            drops.append(drop)
            per_q.append({
                "question_id": item.get("question_id"),
                "orig_score": round(os_v, 4),
                "ablated_score": round(as_v, 4),
                "coverage_drop": drop,
                "comprehension_drop": comp_drop,
                "note": str(item.get("note") or "").strip(),
            })
        avg_drop = round(sum(drops) / max(1, len(drops)), 4)
        max_drop = round(max(drops) if drops else 0.0, 4)
        # v2.4.6: protect cognitive scaffolding (if removing examples/derivations hurts reader comprehension, refuse fluff verdict)
        zero_drop = (avg_drop <= 0.02 and max_drop <= 0.05 and not scaffolding_triggered)
        confirmed_blocks = list(cand_map.keys()) if zero_drop else []
        confirmed_chars = int(manifest.get("ablated_all_removed_chars") or sum(c["chars"] for c in cand_map.values())) if zero_drop else 0
        ratio = round(min(1.0, confirmed_chars / total_chars), 4)
        emp_cap = round(max(0.0, 1.0 - ratio), 4)
        return {
            "mode": "ablation-score",
            "evaluation_mode": "batch_compare",
            "version": "2.4.6",
            "lang": lang,
            "manifest_sha256": m_sha,
            "total_chars": total_chars,
            "avg_coverage_drop": avg_drop,
            "max_coverage_drop": max_drop,
            "zero_coverage_drop": zero_drop,
            "scaffolding_protected": scaffolding_triggered,
            "question_audit": per_q,
            "confirmed_fluff_blocks": confirmed_blocks,
            "confirmed_fluff_chars": confirmed_chars,
            "confirmed_fluff_ratio": ratio,
            "empirical_r_dry_cap": emp_cap,
        }

    if isinstance(results_payload.get("block_results"), list) and (results_payload["block_results"] or not cand_map):
        confirmed_blocks = []
        confirmed_chars = 0
        retained_blocks = []
        protected_scaffolding_blocks = []
        for item in results_payload["block_results"]:
            bid = item.get("block_id")
            if bid not in cand_map:
                continue
            ch = int(cand_map[bid]["chars"])
            # v2.4.6: never classify cognitive scaffolding (step-by-step formula, worked example, complementary table) as fluff
            is_scaffolding = bool(item.get("is_cognitive_scaffolding") or item.get("comprehension_drop"))
            if is_scaffolding:
                protected_scaffolding_blocks.append(bid)
                retained_blocks.append(bid)
            elif item.get("zero_coverage_drop") is True:
                confirmed_blocks.append(bid)
                confirmed_chars += ch
            else:
                retained_blocks.append(bid)
        ratio = round(min(1.0, confirmed_chars / total_chars), 4)
        emp_cap = round(max(0.0, 1.0 - ratio), 4)
        return {
            "mode": "ablation-score",
            "evaluation_mode": "per_block" if cand_map else "zero_candidates",
            "version": "2.4.6",
            "lang": lang,
            "manifest_sha256": m_sha,
            "total_chars": total_chars,
            "confirmed_fluff_blocks": confirmed_blocks,
            "retained_substance_blocks": retained_blocks,
            "protected_scaffolding_blocks": protected_scaffolding_blocks,
            "confirmed_fluff_chars": confirmed_chars,
            "confirmed_fluff_ratio": ratio,
            "empirical_r_dry_cap": emp_cap,
        }

    raise ValueError("ablation results must supply non-empty `question_scores` or `block_results`")


def export_rubric_verifier(profile: str = "functional", scenario: str | None = None,
                           *, root: Path | None = None, lang: str = "zh") -> dict:
    """Export distilled Stage-A RLVR code guardrails + Stage-B 4-6 binary Pass/Fail probes."""
    base = Path(root) if root else Path(__file__).resolve().parents[1]
    is_en = (lang == "en")
    metrics_cfg = json.loads((base / "config/metrics.json").read_text(encoding="utf-8"))
    profiles_cfg = json.loads((base / "config/profiles.json").read_text(encoding="utf-8"))["profiles"]
    p_cfg = profiles_cfg.get(profile, profiles_cfg["functional"])
    routed = route_probes(profile=profile, scenario=scenario, root=base, lang=lang)

    binary_rubrics = []
    for p in routed["active"]:
        binary_rubrics.append({
            "id": p["id"],
            "tier": p["tier"],
            "question": p["question"],
            "falsification_test": p["falsification_test"],
            "output_schema": {"verdict": "pass | partial | fail", "evidence_quotes": ["verbatim quote from candidate"]},
            "require_evidence_for_pass": p["require_evidence_for_pass"],
        })

    return {
        "mode": "rubric-export",
        "version": "3.3.0",
        "lang": lang,
        "profile": profile,
        "scenario": routed["scenario"],
        "reward_formula": "V = C_ladder * [C_ladder / (C_ladder + 1.5 * P_bloat)] * [exp(-0.19 * (n_core + 1.8 * n_over)^1.5) * 0.15^m] * (E_eff / 100)",
        "stage_a_rlvr_code_guardrails": {
            "enforcement_mode": "penalty_cap_only",
            "anti_goodhart_note": (
                "Code rules act strictly as soft penalty caps (never positive farming ladders) to prevent threshold gaming."
                if is_en else
                "代码规则仅作为惩罚上限/软护栏（不设正向刷分阶梯），防止策略模型踩阈值边缘刷分（Goodhart 风险）。"
            ),
            "signals": {
                "exempt_wall_penalty": bool(p_cfg.get("exempt_wall_penalty", False)),
                "bold_anchor_band": [0.05, 0.28],
                "first_screen_pre_h1_max_chars": 280,
                "table_cell_avg_max_chars": 28,
                "continuous_text_fatigue_max_chars": 1200,
                "visual_gap_advisory_chars": 2500,
                "rewrite_length_budget_max_ratio": float(metrics_cfg.get("rewrite_budget_max_ratio", 1.05)),
                "fluff_free_allowance": 0.10,
            },
        },
        "stage_b_binary_probes": binary_rubrics,
        "probe_count": len(binary_rubrics),
        "anti_hacking_guardrails": {
            "research_ceiling_lock": "rewrite_cap = 60 + C_research (C_research max 40)",
            "accuracy_cap_curve": "cap(n) = round(100 * exp(-0.19 * n^1.5)) for core flaws n in 0..4 (100/83/58/37/22); n>=5 or fabricated>=1 -> 0; local flaws excluded from cap",
            "pure_rewrite_anti_double_counting": True,
            "grpo_normalization_recommended": True,
        },
    }
