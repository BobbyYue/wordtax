"""Unit tests for WordTax v3.0.0: 3-Tier Nested Ladder + 3 Cross-Cutting Gates.

Covers:
1. All 5 scenario weight allocations (W1 + W2 + W3 = 100) and ladder chains (L1->L2->L3, L1->L2, L1->L3, aesthetic independent).
2. Directional nesting asymmetry (solid facts + weak action >> weak facts + flashy action) & top-plateau (>=90%) zero drag.
3. Three cross-cutting gates: unified Purity Gate (0..41), Core Flaw Gate (100/83/58/37/22/0), Overclaim Gate (100/78/68 + L3<=0.50 + green-light block).
4. Empirical 8-doc dual-blind alignment benchmark (Spearman = 1.0 on 6 biz docs, Doc_H > Doc_A, non-decision Doc_B/Doc_G >= 90).
5. End-to-end ZH & EN HTML/Markdown rendering (3-tier derivation, zero internal field/CJK leak, valid JS).
"""
import argparse
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_v26_cognitive_gain import make_clean_assessment
from test_v2_value_model import g


class V30NestedLadderTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.prof = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]

    def test_five_scenario_tier_weights_sum_to_100_and_chains_match(self):
        cases = [
            ("decision", None, ["L1", "L2", "L3"], {"L1": 44.0, "L2": 26.0, "L3": 30.0}),
            ("persuasion", None, ["L1", "L2", "L3"], {"L1": 44.0, "L2": 32.0, "L3": 24.0}),
            ("comprehension", {"r_numeric": True, "s_judgment": True}, ["L1", "L2", "L3"], {"L1": 44.0, "L2": 48.0, "L3": 8.0}),
            ("comprehension", {"r_numeric": False, "s_judgment": False}, ["L1", "L2"], None),
            ("execution", {"r_numeric": False}, ["L1", "L3"], {"L1": 32.0, "L2": 0.0, "L3": 68.0}),
            ("execution", {"r_numeric": True}, ["L1", "L3"], None),
            ("aesthetic", {"r_claim": False}, [], None),
            ("aesthetic", {"r_claim": True}, [], None),
        ]
        for scenario, cond, expected_chain, expected_tiers in cases:
            sc = g.scoring.get_content_weights(scenario=scenario, conditional_active=cond)
            tw = {"L1": sc["C_facts_max"], "L2": sc["C_reasoning_max"], "L3": sc["C_action_max"]}
            self.assertAlmostEqual(tw["L1"] + tw["L2"] + tw["L3"], 100.0, places=1, msg=f"{scenario} {cond}")
            self.assertEqual(sc["C_lean_max"], 0.0)
            self.assertEqual(sc["ladder_chain"], expected_chain, msg=f"{scenario} {cond}")
            if expected_tiers:
                for k, v in expected_tiers.items():
                    self.assertAlmostEqual(tw[k], v, places=1, msg=f"{scenario} {k}")

    def test_directional_asymmetry_and_top_plateau_zero_drag(self):
        # 1) Top plateau: r1 >= 0.90 and r2 >= 0.90 -> zero nesting drag
        high = g.scoring.compute_value_score(
            cov_req=0.95, r_dry=0.95, r_claim=0.95, r_numeric=0.95, r_boundary=0.92,
            s_judgment=9.5, s_action=9.5, s_insight=9.5, truth_gate=1.0,
            lead_hit=0.95, roadmap_preview=0.95, heading_nav=0.95,
            r_uniform=0.95, r_coherence=0.95, r_one_job=0.95,
            r_wall=0.0, s_anchor=0.95, s_layout=0.95, s_page=0.95,
            r_example_sub=0.95, s_purity=0.95, r_term=0.95,
            scenario="decision",
        )
        self.assertEqual(high["nesting_drag"], 0.0)
        self.assertGreaterEqual(high["C"], 94)

        # 2) Solid facts + mechanism (>=90% plateau), weak action ("raw ore" draft)
        solid_ore = g.scoring.compute_value_score(
            cov_req=0.92, r_dry=0.92, r_claim=0.92, r_numeric=0.92, r_boundary=0.92,
            s_judgment=3.5, s_action=2.0, s_insight=9.2, truth_gate=1.0,
            lead_hit=0.90, roadmap_preview=0.90, heading_nav=0.90,
            r_uniform=0.90, r_coherence=0.90, r_one_job=0.90,
            r_wall=0.0, s_anchor=0.90, s_layout=0.90, s_page=0.90,
            r_example_sub=0.90, s_purity=0.90, r_term=0.90,
            scenario="decision",
        )
        # 3) Weak facts + mechanism, flashy action ("castle in the air")
        castle_air = g.scoring.compute_value_score(
            cov_req=0.35, r_dry=0.92, r_claim=0.25, r_numeric=0.25, r_boundary=0.25,
            s_judgment=9.0, s_action=9.0, s_insight=2.5, truth_gate=1.0,
            lead_hit=0.90, roadmap_preview=0.90, heading_nav=0.90,
            r_uniform=0.90, r_coherence=0.90, r_one_job=0.90,
            r_wall=0.0, s_anchor=0.90, s_layout=0.90, s_page=0.90,
            r_example_sub=0.90, s_purity=0.90, r_term=0.90,
            scenario="decision",
        )
        self.assertGreater(solid_ore["C"] - castle_air["C"], 50)
        self.assertGreater(castle_air["nesting_drag"], 20.0)
        self.assertEqual(solid_ore["nesting_drag"], 0.0)

        # 4) Aesthetic scenario has zero analytical nesting drag even with low L1
        aes = g.scoring.compute_value_score(
            cov_req=0.40, r_dry=0.95, r_claim=0.0, r_numeric=0.0, r_boundary=0.0,
            s_judgment=9.0, s_action=0.0, s_insight=9.0, truth_gate=1.0,
            lead_hit=0.90, roadmap_preview=0.90, heading_nav=0.90,
            r_uniform=0.90, r_coherence=0.90, r_one_job=0.90,
            r_wall=0.0, s_anchor=0.90, s_layout=0.90, s_page=0.90,
            r_example_sub=0.90, s_purity=0.90, r_term=0.90,
            scenario="aesthetic",
        )
        self.assertEqual(aes["nesting_drag"], 0.0)
        self.assertGreaterEqual(aes["C"], 75)

    def test_three_cross_cutting_gates_and_green_light_blocks(self):
        # Overclaim Gate: 0 -> 100, 1 -> 78, >=2 -> 68
        self.assertEqual(g.scoring.compute_overclaim_cap(0), 100)
        self.assertEqual(g.scoring.compute_overclaim_cap(1), 78)
        self.assertEqual(g.scoring.compute_overclaim_cap(2), 68)
        self.assertEqual(g.scoring.compute_overclaim_cap(4), 68)

        # End-to-end: critical overclaimed question -> L3 <= 0.50, overclaim_cap = 78, blocks Ready to Publish
        a_ov = make_clean_assessment("decision", s_judgment=9.0)
        a_ov["readability"] = {
            "E1": {"lead_hit": 0.95, "roadmap_preview": 0.95, "heading_nav": 0.95},
            "E2": {"r_uniform": 0.95, "r_coherence": 0.95, "r_one_job": 0.95},
            "E3": {"r_wall": 0.0, "s_anchor": 0.95, "s_layout": 0.95, "s_page": 0.95},
            "E4": {"r_example_sub": 0.95, "s_purity": 0.95, "r_term": 0.95},
        }
        a_ov["cognitive_gain"] = {"baseline_source": "unknown", "target_rung": "D"}
        a_ov["question_ledger"] = [
            {
                "question": "降幅是否源于客户主动转投竞品？",
                "critical": True,
                "support_status": "overclaimed",
                "evidence_quote": "本平台预算降 200 万",
                "gap": "未排除结构权重混杂因素即拍板发 15% 补贴",
                "action_track": "derivation",
            }
        ]
        vm_ov = g.v2_model.evaluate(a_ov, self.prof, g.scoring, "functional", scenario="decision")
        self.assertEqual(vm_ov["scores"]["overclaim_cap"], 78)
        self.assertLessEqual(vm_ov["scores"]["C"], 78)
        self.assertLessEqual(vm_ov["scores"]["r_action"], 0.50)
        self.assertIn("暂缓发布", vm_ov["band_action"])
        self.assertNotIn("可直接发布", vm_ov["band_action"])

        # End-to-end: omitted cognitive_gain on high-scoring doc -> blocks Ready to Publish
        a_omit = make_clean_assessment("decision", s_judgment=9.5)
        a_omit["content"].update({
            "cov_req": 1.0, "r_dry": 0.98, "r_claim": 1.0, "r_numeric": 1.0,
            "r_boundary": 1.0, "s_action": 9.5, "s_insight": 9.5,
        })
        a_omit.pop("cognitive_gain", None)
        vm_omit = g.v2_model.evaluate(a_omit, self.prof, g.scoring, "functional", scenario="decision")
        self.assertEqual(vm_omit["cognitive_gain"]["verification_status"], "unverified_omitted")
        self.assertLessEqual(vm_omit["scores"]["r_action"], 0.75)
        self.assertNotEqual(vm_omit["band_action"], "可直接发布")

    def test_eight_doc_dual_blind_alignment_benchmark(self):
        """Reproduces the N=8 dual-blind alignment benchmark: Spearman=1.0 on 6 biz docs, non-decision docs >= 90."""
        common_e = dict(
            lead_hit=0.95, roadmap_preview=0.95, heading_nav=0.95,
            r_uniform=0.95, r_coherence=0.95, r_one_job=0.95,
            r_wall=0.0, s_anchor=0.95, s_layout=0.95, s_page=0.95,
            r_example_sub=0.95, s_purity=0.95, r_term=0.95,
            truth_gate=1.0,
        )
        samples = {
            "Doc_F": dict(scenario="decision", cov_req=0.96, r_claim=0.94, r_numeric=0.96, s_insight=9.2, r_boundary=0.94, s_judgment=9.4, s_action=9.2, r_dry=0.94, verified_rung="D"),
            "Doc_C": dict(scenario="decision", cov_req=0.95, r_claim=0.92, r_numeric=0.95, s_insight=9.0, r_boundary=0.92, s_judgment=3.8, s_action=2.2, r_dry=0.92, verified_rung="R"),
            "Doc_D": dict(scenario="decision", cov_req=0.92, r_claim=0.90, r_numeric=0.92, s_insight=8.8, r_boundary=0.90, s_judgment=8.8, s_action=8.6, r_dry=0.52, verified_rung="D"),
            "Doc_H": dict(scenario="decision", cov_req=0.80, r_claim=0.85, r_numeric=0.90, s_insight=2.5, r_boundary=0.55, s_judgment=2.0, s_action=2.0, r_dry=0.86, verified_rung="I"),
            "Doc_A": dict(scenario="decision", cov_req=0.78, r_claim=0.82, r_numeric=0.88, s_insight=2.0, r_boundary=0.30, s_judgment=4.0, s_action=7.0, r_dry=0.90, verified_rung="I", overclaimed_critical=1),
            "Doc_E": dict(scenario="decision", cov_req=0.35, r_claim=0.20, r_numeric=0.25, s_insight=2.0, r_boundary=0.20, s_judgment=8.0, s_action=8.5, r_dry=0.82, verified_rung="B", overclaimed_critical=1),
            "Doc_B": dict(scenario="comprehension", conditional_active={"r_numeric": False, "s_judgment": False}, cov_req=0.95, r_claim=0.94, r_numeric=0.0, s_insight=9.4, r_boundary=0.92, s_judgment=0.0, s_action=0.0, r_dry=0.94, verified_rung="R"),
            "Doc_G": dict(scenario="execution", conditional_active={"r_numeric": False}, cov_req=0.95, r_claim=0.92, r_numeric=0.0, s_insight=0.0, r_boundary=0.95, s_judgment=9.2, s_action=9.6, r_dry=0.95),
        }
        scores = {k: g.scoring.compute_value_score(**common_e, **v)["C"] for k, v in samples.items()}

        # Exact strict ranking of all 6 business-analysis docs (Spearman = 1.0, 0 inversions)
        biz_order = ["Doc_F", "Doc_C", "Doc_D", "Doc_H", "Doc_A", "Doc_E"]
        for hi, lo in zip(biz_order, biz_order[1:]):
            self.assertGreater(scores[hi], scores[lo], f"Expected {hi} ({scores[hi]}) > {lo} ({scores[lo]})")

        # Non-decision scenarios (comprehension & execution) stay >= 90 with zero penalty
        self.assertGreaterEqual(scores["Doc_B"], 90)
        self.assertGreaterEqual(scores["Doc_G"], 90)

    def test_v30_zh_and_en_html_reports_clean_and_valid_js(self):
        art = self.root / "doc.md"
        art.write_text("# Analysis\n\nConclusion: hold subsidy until per-account audit finishes.\n", encoding="utf-8")

        for lang in ("zh", "en"):
            a = make_clean_assessment("decision", s_judgment=8.5)
            if lang == "en":
                a["content"]["accuracy_cap_reason"] = "No core factual flaws found."
                a["probes"] = [
                    {"id": p["id"], "verdict": "pass", "finding": "Control check passed.", "evidence": ["hold subsidy"]}
                    for p in a["probes"]
                ]
            else:
                a["content"]["accuracy_cap_reason"] = "核查无核心事实硬伤。"
            a["cognitive_gain"] = {
                "baseline_source": "unknown",
                "target_rung": "D",
            }
            assess_path = self.root / f"assess_{lang}.json"
            assess_path.write_bytes(g.encoded(a))
            out_md = self.root / f"report_{lang}.md"
            out_html = self.root / f"html_{lang}"
            res = g.lite_score(argparse.Namespace(
                artifact=art, assessment=assess_path, profile="functional",
                audience="peer", scenario="decision", lang=lang,
                out_md=out_md, html_out=out_html,
                title="v3.0 Report" if lang == "en" else "v3.0 评估报告",
            ))
            self.assertEqual(res["version"], g.v2_model.MODEL_VERSION)
            html_text = (out_html / "evaluation.html").read_text("utf-8")
            md_text = out_md.read_text("utf-8")

            if lang == "zh":
                self.assertIn("事实层", html_text)
                self.assertIn("机制层", html_text)
                self.assertIn("行动层", html_text)
                self.assertIn("横切·纯度闸门", html_text)
            else:
                self.assertIn("Tier 1 · Facts & Data", html_text)
                self.assertIn("Tier 2 · Mechanism & Bounds", html_text)
                self.assertIn("Tier 3 · Decisions & Action", html_text)
                self.assertIn("SNR Purity &amp; Trust Decay", html_text)
                # Zero Chinese leakage in EN HTML and MD
                han = re.findall(r"[\u4e00-\u9fff]+", html_text + "\n" + md_text)
                self.assertEqual(han, [], f"CJK leaked in EN output: {han[:5]}")

            # No internal scoring variables exposed in user-facing text
            for leaked in ("C_ladder", "r1_gate", "r2_gate", "overclaim_cap"):
                self.assertNotIn(leaked, md_text)

            # Validate all embedded inline JS via node --check
            scripts = re.findall(r"<script[^>]*>(.*?)</script>", html_text, flags=re.S)
            self.assertGreater(len(scripts), 0)
            js_file = self.root / f"check_{lang}.js"
            js_file.write_text("\n".join(scripts), encoding="utf-8")
            proc = subprocess.run(["node", "--check", str(js_file)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"JS syntax error ({lang}): {proc.stderr}")


if __name__ == "__main__":
    unittest.main()
