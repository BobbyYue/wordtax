"""Unit tests for WordTax v3.2.0: Causal-Factorized Asymmetric Dynamic Cobb-Douglas Elasticity.

Covers:
1. Layer 1 (Length- & Scenario-Aware Structural Abandonment gamma_stay(s, L)):
   - Short Ore (L=450c / 250c msg) strictly beats Long Ore (L=2200c / 950c msg) with identical C & wall defects.
   - Execution SOPs carry +0.20 stay harshness vs analytical docs at the same length.
   - Literary profile & doc_chars=None gracefully keep gamma_stay=1.0.
2. Layer 2 (Top-Level Scenario-Asymmetric Cobb-Douglas gamma_cd(s)):
   - Analytical (decision/comprehension/persuasion, gamma_cd=0.85): Ore(90, 60%) > Shell(60, 90%).
   - Execution (gamma_cd=1.00): Ore(90, 60%) == Shell(60, 90%).
   - Message (gamma_cd=1.05): Shell(60, 90%) > Ore(90, 60%).
3. Jargon Hard-Floor Protection (P_decode exponent stays 1.0 regardless of length):
   - Short pretty jargon doc (L=304, r_term=0.15, r_coherence=0.40) stays blocked (<=38).
4. Algebraic invariants:
   - E_raw==1.0 => E==100, V==C, tax==0 across all scenarios/lengths.
   - V <= C and tax == C - V >= 0 always.
   - ore_shell_profile tags high_potential_ore vs capped_shell vs balanced.
5. End-to-end Lite CLI (ZH & EN): populates E_doc_chars/gamma_stay/gamma_cd, zero CJK leak in EN, valid JS.
"""
import argparse
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_v26_cognitive_gain import make_clean_assessment
from test_v2_value_model import g


class V32AsymmetricElasticityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_short_ore_beats_long_ore_and_execution_harsher_than_decision(self):
        ore_inputs = dict(
            cov_req=0.95, r_dry=0.95, r_claim=0.95, r_numeric=0.95, r_boundary=0.92,
            s_judgment=9.0, s_action=9.0, s_insight=9.0, truth_gate=1.0,
            lead_hit=0.25, roadmap_preview=0.0, heading_nav=0.20,
            r_uniform=0.60, r_coherence=0.95, r_one_job=0.70,
            r_wall=1.0, s_anchor=0.0, s_layout=0.25, s_page=1.0,
            r_example_sub=1.0, s_purity=0.90, r_term=0.95, f_left_edge=0.0,
        )
        short_dec = g.scoring.compute_value_score(**ore_inputs, scenario="decision", profile="functional", doc_chars=480)
        long_dec = g.scoring.compute_value_score(**ore_inputs, scenario="decision", profile="functional", doc_chars=2250)
        short_exec = g.scoring.compute_value_score(**ore_inputs, scenario="execution", profile="functional", doc_chars=480)
        short_msg = g.scoring.compute_value_score(**ore_inputs, scenario="decision", profile="message", doc_chars=250)
        long_msg = g.scoring.compute_value_score(**ore_inputs, scenario="decision", profile="message", doc_chars=950)

        self.assertEqual(short_dec["readability_model"], "causal_dynamic_cd_v32")
        self.assertLess(short_dec["E_gamma_stay"], long_dec["E_gamma_stay"])
        self.assertGreater(short_dec["V"], long_dec["V"] + 8)
        # Execution penalizes unformatted wall harder than analytical decision at identical length
        self.assertGreater(short_exec["E_gamma_stay"], short_dec["E_gamma_stay"])
        self.assertGreater(short_dec["V"], short_exec["V"])
        # Short single-screen message beats sprawling 950-char message wall
        self.assertGreater(short_msg["V"], long_msg["V"] + 12)
        self.assertLess(short_msg["E_alpha"], long_msg["E_alpha"])

    def test_scenario_asymmetric_cobb_douglas_ore_vs_shell(self):
        # Verify exact gamma_cd exponents & Ore(90, E_raw=60%) vs Shell(60, E_raw=90%) ordering
        cfg_v32 = g.scoring.SCORING_CONFIG["E_readability"]["asymmetric_elasticity_v32"]
        g_dec = cfg_v32["gamma_cd_by_scenario"]["decision"]
        g_comp = cfg_v32["gamma_cd_by_scenario"]["comprehension"]
        g_pers = cfg_v32["gamma_cd_by_scenario"]["persuasion"]
        g_exec = cfg_v32["gamma_cd_by_scenario"]["execution"]
        g_msg = cfg_v32["gamma_cd_by_profile"]["message"]

        self.assertEqual(g_dec, 0.85)
        self.assertEqual(g_comp, 0.85)
        self.assertEqual(g_pers, 0.85)
        self.assertEqual(g_exec, 1.00)
        self.assertEqual(g_msg, 1.05)

        for g_ana in (g_dec, g_comp, g_pers):
            self.assertGreater(round(90 * (0.60 ** g_ana)), round(60 * (0.90 ** g_ana)))
        self.assertEqual(round(90 * (0.60 ** g_exec)), round(60 * (0.90 ** g_exec)))
        self.assertLess(round(90 * (0.60 ** g_msg)), round(60 * (0.90 ** g_msg)))

    def test_jargon_hard_floor_survives_short_doc_elasticity(self):
        # Short pretty jargon doc (L=304) must NOT be inflated by short-doc gamma_stay!
        pretty_jargon_short = g.scoring.compute_value_score(
            cov_req=0.95, r_dry=0.95, r_claim=0.95, r_numeric=0.95, r_boundary=0.90,
            s_judgment=9.0, s_action=9.0, s_insight=9.0, truth_gate=1.0,
            lead_hit=0.50, roadmap_preview=0.60, heading_nav=0.90,
            r_uniform=0.95, r_coherence=0.40, r_one_job=0.85,
            r_wall=0.0, s_anchor=1.0, s_layout=0.95, s_page=1.0,
            r_example_sub=0.95, s_purity=0.85, r_term=0.15,
            f_left_edge=1.0, scenario="decision", profile="functional", doc_chars=304,
        )
        self.assertLessEqual(pretty_jargon_short["E"], 38)
        self.assertLessEqual(pretty_jargon_short["E_decode"], 35.0)

    def test_algebraic_invariants_and_ore_shell_profile_tagging(self):
        # Perfect readability => E==100, V==C, tax==0 across all scenarios & lengths
        for scen, prof, length in [
            ("decision", "functional", 450),
            ("decision", "functional", 15000),
            ("execution", "functional", 1200),
            ("decision", "message", 240),
            ("aesthetic", "literary", 3000),
        ]:
            perf = g.scoring.compute_value_score(
                cov_req=0.90, r_dry=0.95, r_claim=0.90, r_numeric=0.90, r_boundary=0.90,
                s_judgment=8.5, s_action=8.5, s_insight=8.5, truth_gate=1.0,
                lead_hit=1.0, roadmap_preview=1.0, heading_nav=1.0,
                r_uniform=1.0, r_coherence=1.0, r_one_job=1.0,
                r_wall=0.0, s_anchor=1.0, s_layout=1.0, s_page=1.0,
                r_example_sub=1.0, s_purity=1.0, r_term=1.0, f_left_edge=1.0,
                scenario=scen, profile=prof, doc_chars=length,
            )
            self.assertEqual(perf["E"], 100)
            self.assertEqual(perf["V"], perf["C"])
            self.assertEqual(perf["tax"], 0)
            if prof == "literary":
                self.assertEqual(perf["E_gamma_stay"], 1.0)
                self.assertEqual(perf["E_gamma_cd"], 1.0)

        # Ore vs Shell tagging
        ore = g.scoring.compute_value_score(
            cov_req=0.95, r_dry=0.95, r_claim=0.95, r_numeric=0.95, r_boundary=0.92,
            s_judgment=9.0, s_action=9.0, s_insight=9.0, truth_gate=1.0,
            lead_hit=0.20, roadmap_preview=0.0, heading_nav=0.20,
            r_uniform=0.50, r_coherence=0.90, r_one_job=0.60,
            r_wall=1.0, s_anchor=0.0, s_layout=0.25, s_page=1.0,
            r_example_sub=1.0, s_purity=0.90, r_term=0.95, f_left_edge=0.0,
            scenario="decision", profile="functional", doc_chars=2000,
        )
        shell = g.scoring.compute_value_score(
            cov_req=0.35, r_dry=0.60, r_claim=0.20, r_numeric=0.20, r_boundary=0.20,
            s_judgment=3.0, s_action=3.0, s_insight=2.0, truth_gate=1.0,
            lead_hit=1.0, roadmap_preview=1.0, heading_nav=1.0,
            r_uniform=1.0, r_coherence=1.0, r_one_job=1.0,
            r_wall=0.0, s_anchor=1.0, s_layout=1.0, s_page=1.0,
            r_example_sub=1.0, s_purity=1.0, r_term=1.0, f_left_edge=1.0,
            scenario="decision", profile="functional", doc_chars=600,
        )
        self.assertEqual(ore["ore_shell_profile"], "high_potential_ore")
        self.assertEqual(shell["ore_shell_profile"], "capped_shell")
        self.assertLessEqual(ore["V"], ore["C"])
        self.assertEqual(ore["tax"], ore["C"] - ore["V"])

    def test_v32_lite_cli_zh_and_en_end_to_end_and_js_valid(self):
        art = self.root / "doc.md"
        art.write_text(
            "# Q4 Cloud Migration Decision\n\n"
            "**Conclusion**: Pause multi-region rollout and cut idle GPU nodes first to save $180k/month.\n\n"
            "## Cost Breakdown\n\n"
            "- **Idle GPU pools account for 64% of overrun**: 38 of 60 A100 nodes ran under 12% utilization.\n"
            "- **Reversal condition**: Resume multi-region once EU latency exceeds 220ms P99.\n",
            encoding="utf-8",
        )
        for lang in ("zh", "en"):
            a = make_clean_assessment("decision", s_judgment=8.5)
            a["cognitive_gain"] = {"baseline_source": "unknown", "target_rung": "D"}
            if lang == "en":
                a["content"]["accuracy_cap_reason"] = "No core factual flaws found."
                a["probes"] = [
                    {"id": p["id"], "verdict": "pass", "finding": "Check passed.", "evidence": ["Pause multi-region rollout"]}
                    for p in a["probes"]
                ]
            a_path = self.root / f"a_{lang}.json"
            a_path.write_text(g.encoded(a).decode("utf-8"), encoding="utf-8")
            html_dir = self.root / f"report_{lang}_html"
            md_out = self.root / f"report_{lang}.md"
            payload = g.lite_score(argparse.Namespace(
                artifact=art, assessment=a_path, profile="functional",
                audience="peer", scenario="decision", sub_scenario=None,
                ablation_verdict=None, spot_check=None,
                lang=lang, title="Q4 Cloud Migration Decision",
                html_out=html_dir, out_md=md_out,
                baseline_artifact=None, baseline_score=None,
                baseline_import=None, current_import=None,
            ))
            sc = payload["value_model"]["scores"]
            self.assertEqual(payload["value_model"]["version"], "3.4.0")
            self.assertEqual(sc["readability_model"], "causal_dynamic_cd_v32")
            self.assertEqual(sc["E_gamma_cd"], 0.85)
            self.assertIsNotNone(sc["E_doc_chars"])
            self.assertGreater(sc["E_doc_chars"], 100)
            html_txt = (html_dir / "evaluation.html").read_text("utf-8")
            md_txt = md_out.read_text("utf-8")
            self.assertIn("v3.2.0", md_txt)
            if lang == "en":
                self.assertIsNone(re.search(r"[\u4e00-\u9fff]", html_txt))
                self.assertIsNone(re.search(r"[\u4e00-\u9fff]", md_txt))
            scripts = re.findall(r"<script[^>]*>(.*?)</script>", html_txt, flags=re.S)
            for idx, js in enumerate(scripts):
                js_file = self.root / f"check_{lang}_{idx}.js"
                js_file.write_text(js, encoding="utf-8")
                res = subprocess.run(["node", "--check", str(js_file)], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, msg=res.stderr)


if __name__ == "__main__":
    unittest.main()
