"""Unit tests for WordTax v2.7.0 Content Value Upgrades:
- P0-1 (Strategy B): High-rung evidence-anchored gate (automatic downgrade on missing/unverified quotes & reversal criteria) + conservative cap on omitted cognitive_gain vs explicit unknown_baseline disclosure.
- P0-2: Per-question evidence matrix (`question_ledger`) blocking Decision rung on `overclaimed`/`unsupported` critical questions + 3-track action routing & HTML/MD rendering.
- P1: Per-question non-regression gate across revision blind spot-checks even when aggregate pass count/score holds.
- P2: Confounder-boundary condition-shift spot-check template for biz_data_analysis / ab_experiment.
"""
import argparse
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_v26_cognitive_gain import make_clean_assessment
from test_v2_value_model import V2Fixture, g


WEAK_BUDGET_TEXT = (
    "本平台预算从 600 万元降到 400 万元，下降了 200 万元。"
    "客户预算对业务很重要，要关注预算变化并加强沟通。"
)

STRONG_BUDGET_TEXT = (
    "同批客户在所有平台的总预算两期均为 1,000 万元，本平台份额从 60% 降至 40%。"
    "群体份额下降既可能由客户主动调低占比造成，也可能由高占比客户缩减总预算导致权重下降造成。"
    "先按户拆出总预算和平台占比，暂不立即发补贴；若逐户拆分确认重点客户主动降占比且补贴 ROI 为正，再启动定向补贴。"
)


class V27ContentValueTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_p01_missing_200w_closes_omitted_and_unsupported_decision_loopholes(self):
        """Reproduces the exact 4-row controlled test from WordTax-Value-20261214.html."""
        prof = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]

        def _base_weak():
            a = make_clean_assessment("decision", s_judgment=9.0)
            a["probes"] = [
                {"id": p["id"], "verdict": "pass", "finding": "ok", "evidence": ["下降了 200 万元"]}
                for p in a["probes"]
            ]
            return a

        # 1) Omitted cognitive_gain -> Strategy B conservative cap (s_judgment <= 7.5, unverified_omitted)
        a_omit = _base_weak()
        a_omit.pop("cognitive_gain", None)
        vm_omit = g.v2_model.evaluate(a_omit, prof, g.scoring, "functional", scenario="decision", source_text=WEAK_BUDGET_TEXT)
        self.assertEqual(vm_omit["cognitive_gain"]["verification_status"], "unverified_omitted")
        self.assertEqual(vm_omit["inputs"]["content"]["s_judgment"], 7.5)
        self.assertEqual(len(vm_omit["cognitive_gain"]["caps_applied"]), 1)

        # 2) Explicit baseline_source='unknown' -> exempt cap, but explicitly marked unknown_baseline
        a_unk = _base_weak()
        a_unk["cognitive_gain"] = {"baseline_source": "unknown", "target_rung": "D"}
        vm_unk = g.v2_model.evaluate(a_unk, prof, g.scoring, "functional", scenario="decision", source_text=WEAK_BUDGET_TEXT)
        self.assertEqual(vm_unk["cognitive_gain"]["verification_status"], "unknown_baseline")
        self.assertEqual(vm_unk["inputs"]["content"]["s_judgment"], 9.0)
        self.assertEqual(vm_unk["cognitive_gain"]["caps_applied"], [])

        # 3) Verbal self-declaration reached_rung='D' without grounded proof -> auto-downgraded to 'I' (s_judgment <= 5.5)
        a_fake_d = _base_weak()
        a_fake_d["cognitive_gain"] = {
            "baseline_source": "provided",
            "baseline_assumption": "负责人已知本平台预算降 200 万，怀疑客户转投。",
            "target_rung": "D",
            "reached_rung": "D",
        }
        vm_fake_d = g.v2_model.evaluate(a_fake_d, prof, g.scoring, "functional", scenario="decision", source_text=WEAK_BUDGET_TEXT)
        self.assertEqual(vm_fake_d["cognitive_gain"]["declared_rung"], "D")
        self.assertEqual(vm_fake_d["cognitive_gain"]["reached_rung"], "I")
        self.assertEqual(vm_fake_d["cognitive_gain"]["verification_status"], "downgraded")
        self.assertTrue(vm_fake_d["cognitive_gain"]["evidence_audit"]["downgraded"])
        self.assertEqual(vm_fake_d["inputs"]["content"]["s_judgment"], 5.5)

        # 4) Fabricated quote not in draft -> auto-downgraded & unverified_quotes logged
        a_fab = _base_weak()
        a_fab["cognitive_gain"] = {
            "baseline_source": "provided",
            "target_rung": "D",
            "reached_rung": "D",
            "evidence": {
                "mechanism_quote": "原文里根本不存在的伪造因果句",
                "alternative_ruled_out": "排除整体缩减",
                "decision_quote": "原文里不存在的取舍句",
                "alternative_option": "放弃补贴",
                "reversal_condition": "若逐户确认转投再发补贴",
            },
        }
        vm_fab = g.v2_model.evaluate(a_fab, prof, g.scoring, "functional", scenario="decision", source_text=WEAK_BUDGET_TEXT)
        self.assertEqual(vm_fab["cognitive_gain"]["reached_rung"], "I")
        self.assertEqual(len(vm_fab["cognitive_gain"]["evidence_audit"]["unverified_quotes"]), 2)
        self.assertEqual(vm_fab["inputs"]["content"]["s_judgment"], 5.5)

        # 5) Genuinely grounded Decision draft -> verified D, s_judgment=9.0 passes uncapped
        a_real = make_clean_assessment("decision", s_judgment=9.0)
        a_real["probes"] = [
            {"id": p["id"], "verdict": "pass", "finding": "ok", "evidence": ["总预算两期均为 1,000 万元"]}
            for p in a_real["probes"]
        ]
        a_real["cognitive_gain"] = {
            "baseline_source": "provided",
            "baseline_assumption": "负责人已知本平台预算降 200 万，怀疑客户转投并考虑补贴。",
            "target_rung": "D",
            "reached_rung": "D",
            "evidence": {
                "mechanism_quote": "群体份额下降既可能由客户主动调低占比造成，也可能由高占比客户缩减总预算导致权重下降造成。",
                "alternative_ruled_out": "排除客户群整体少花钱（两期总额均为 1,000 万元），同时区分主动降占比与权重混杂。",
                "decision_quote": "先按户拆出总预算和平台占比，暂不立即发补贴",
                "alternative_option": "暂缓立即发补贴",
                "reversal_condition": "若逐户拆分确认重点客户主动降占比且补贴 ROI 为正，再启动定向补贴。",
            },
        }
        vm_real = g.v2_model.evaluate(a_real, prof, g.scoring, "functional", scenario="decision", source_text=STRONG_BUDGET_TEXT)
        self.assertEqual(vm_real["cognitive_gain"]["verification_status"], "verified")
        self.assertEqual(vm_real["cognitive_gain"]["reached_rung"], "D")
        self.assertEqual(vm_real["inputs"]["content"]["s_judgment"], 9.0)
        self.assertEqual(vm_real["cognitive_gain"]["caps_applied"], [])
        self.assertGreater(vm_real["scores"]["V"], vm_fake_d["scores"]["V"])
        self.assertGreater(vm_real["scores"]["V"], vm_omit["scores"]["V"])

    def test_p02_question_ledger_overclaimed_blocks_decision_and_renders_zh_en(self):
        for lang in ("zh", "en"):
            sub = self.root / lang
            sub.mkdir(parents=True, exist_ok=True)
            f = V2Fixture(sub)
            art = self.root / f"draft_{lang}.md"
            txt = (
                "Total budget across platforms stayed at $10M while our share dropped from 60% to 40%. "
                "Aggregate share drop can come from weight shift rather than account switching. "
                "Recommend immediate subsidies for churning clients."
                if lang == "en" else
                "两期总预算均为 1,000 万元，本平台份额从 60% 降到 40%。"
                "群体份额下降可能来自客户权重变化而非客户主动转投。"
                "建议立即给流失客户发放补贴。"
            )
            art.write_text(txt, encoding="utf-8")
            ev_q = "Total budget across platforms stayed at $10M" if lang == "en" else "两期总预算均为 1,000 万元"
            mech_q = "Aggregate share drop can come from weight shift" if lang == "en" else "群体份额下降可能来自客户权重变化"
            dec_q = "Recommend immediate subsidies" if lang == "en" else "建议立即给流失客户发放补贴"
            a = make_clean_assessment("decision", s_judgment=9.0)
            if lang == "en":
                a["content"]["accuracy_cap_reason"] = "Synthetic clean control; zero core flaws."
            a["probes"] = [{"id": p["id"], "verdict": "pass", "finding": "ok", "evidence": [ev_q]} for p in a["probes"]]
            a["cognitive_gain"] = {
                "baseline_source": "provided",
                "baseline_assumption": "Lead knows share fell to 40%." if lang == "en" else "负责人已知份额降到 40%。",
                "target_rung": "D",
                "reached_rung": "D",
                "evidence": {
                    "mechanism_quote": mech_q,
                    "alternative_ruled_out": "Rules out market shrinkage." if lang == "en" else "排除整体市场缩量。",
                    "decision_quote": dec_q,
                    "alternative_option": "Delay subsidy." if lang == "en" else "暂缓发补贴。",
                    "reversal_condition": "If ROI negative." if lang == "en" else "若 ROI 为负则取消。",
                },
            }
            a["question_ledger"] = [
                {
                    "id": "Q1",
                    "question": "Did total customer spend shrink?" if lang == "en" else "这批客户缩量了吗？",
                    "support_status": "supported",
                    "evidence_quote": ev_q,
                    "action_track": "keep",
                    "next_step": "Keep same-denominator total table." if lang == "en" else "保留同口径总额对照表。",
                },
                {
                    "id": "Q2",
                    "question": "Which accounts lowered platform share?" if lang == "en" else "谁调低了平台占比？",
                    "support_status": "unsupported",
                    "missing_link": "Aggregate mix allows two opposite causes." if lang == "en" else "汇总值容许两种相反解释。",
                    "action_track": "research",
                    "next_step": "Pull per-account two-period split." if lang == "en" else "补逐户两期明细，分开看总额与占比。",
                },
                {
                    "id": "Q3",
                    "question": "Is a subsidy worth paying?" if lang == "en" else "补贴值得给吗？",
                    "support_status": "overclaimed",
                    "evidence_quote": dec_q,
                    "missing_link": "No incremental ROI or elasticity proof." if lang == "en" else "缺少补贴增量收益与成本门槛证据。",
                    "action_track": "derivation",
                    "next_step": "Replace immediate subsidy with per-account check." if lang == "en" else "把立即补贴改为先拆逐户占比并测 ROI。",
                },
            ]
            html_dir = self.root / f"ql_html_{lang}"
            md_path = self.root / f"ql_{lang}.md"
            res = g.lite_score(argparse.Namespace(
                artifact=art,
                assessment=f.save(f"ql_{lang}.json", a),
                profile="functional", audience="peer", scenario="decision", sub_scenario="biz_data_analysis",
                lang=lang, out_md=md_path, html_out=html_dir,
                title="Budget Analysis" if lang == "en" else "预算异动分析",
            ))
            vm = res["value_model"]
            # Even though D evidence was supplied, overclaimed Q3 + unsupported Q2 MUST block Decision rung -> R (s_judgment <= 7.5)
            self.assertEqual(vm["cognitive_gain"]["declared_rung"], "D")
            self.assertEqual(vm["cognitive_gain"]["reached_rung"], "R")
            self.assertEqual(vm["cognitive_gain"]["verification_status"], "downgraded")
            self.assertEqual(vm["inputs"]["content"]["s_judgment"], 7.5)
            self.assertEqual(vm["question_ledger"]["overclaimed_critical"], ["Q3"])
            self.assertEqual(vm["question_ledger"]["unsupported_critical"], ["Q2"])

            html_txt = (html_dir / "evaluation.html").read_text("utf-8")
            md_txt = md_path.read_text("utf-8")
            self.assertIn('id="question-ledger"', html_txt)
            self.assertIn('id="cognitive-ladder"', html_txt)
            if lang == "en":
                cjk = re.findall(r"[\u4e00-\u9fff]", html_txt)
                self.assertEqual(cjk, [], f"CJK leaked into EN HTML: {cjk[:10]}")
                cjk_md = re.findall(r"[\u4e00-\u9fff]", md_txt)
                self.assertEqual(cjk_md, [], f"CJK leaked into EN MD: {cjk_md[:10]}")
                self.assertIn("Overclaimed", html_txt)
            else:
                self.assertIn("结论越界", html_txt)
                self.assertIn("核心问题 × 证据支撑表", html_txt)
            # Check embedded JS syntax
            scripts = "\n".join(re.findall(r"<script>(.*?)</script>", html_txt, flags=re.S))
            js_file = self.root / f"ql_{lang}.js"
            js_file.write_text(scripts, encoding="utf-8")
            rc = subprocess.run(["node", "--check", str(js_file)], capture_output=True, text=True)
            self.assertEqual(rc.returncode, 0, rc.stderr)

    def test_p1_per_question_regression_catches_hidden_drop_under_same_pass_count(self):
        scan_stub = {"total_chars": 1000, "density": {"table_chars": 100, "avg_prose_chars": 40}}
        # Aggregate full-pass count stays 2/3 in both runs, yet Q3 dropped partial -> failed!
        prev_spot = {
            "items": [
                {"id": "I_fact", "tier": "I", "critical": True, "status": "met"},
                {"id": "R_variant", "tier": "R", "critical": True, "status": "met"},
                {"id": "D_choice", "tier": "D", "critical": False, "status": "partial"},
            ]
        }
        new_spot = {
            "items": [
                {"id": "I_fact", "tier": "I", "critical": True, "status": "met"},
                {"id": "R_variant", "tier": "R", "critical": True, "status": "met"},
                {"id": "D_choice", "tier": "D", "critical": False, "status": "failed", "quote": "找不到组织协同线索"},
            ]
        }
        diff = g.v2_model.compare_revision(
            scan_stub, scan_stub,
            prev_spot_check=prev_spot, new_spot_check=new_spot,
            lang="zh",
        )
        self.assertTrue(diff["per_question_regression_alert"])
        self.assertEqual(len(diff["per_question_regressions"]), 1)
        self.assertEqual(diff["per_question_regressions"][0]["id"], "D_choice")
        self.assertEqual(diff["per_question_regressions"][0]["prev_status"], "partial")
        self.assertEqual(diff["per_question_regressions"][0]["new_status"], "failed")
        self.assertTrue(any("单题理解退化告警" in a for a in diff["alerts"]))

    def test_p2_biz_data_analysis_template_checks_confounder_boundary(self):
        tpl_zh = g.v2_model.build_spot_check_template(scenario="decision", sub_scenario="biz_data_analysis", lang="zh")
        r_q = next(it["question"] for it in tpl_zh["items"] if it["id"] == "R_variant")
        self.assertIn("换条件推演题", r_q)
        self.assertIn("混杂", r_q)
        tpl_en = g.v2_model.build_spot_check_template(scenario="decision", sub_scenario="biz_data_analysis", lang="en")
        r_q_en = next(it["question"] for it in tpl_en["items"] if it["id"] == "R_variant")
        self.assertIn("confounding", r_q_en)


if __name__ == "__main__":
    unittest.main()
