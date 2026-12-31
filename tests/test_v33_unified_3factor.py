"""Unit tests for the Unified 3-Factor Content Formula and Qualitative r_numeric Dual-Gate.

Covers:
1. Zero-split SNR purity retention: C_pure = C_ladder * [C_ladder / (C_ladder + 1.5 * P_bloat)].
   - Strictly positive for C_ladder > 0, strictly 0 at C_ladder == 0, exact C_ladder at fluff <= 10%.
   - Proportionally harsher on hollow shells (C=30) than on high-value ore (C=90).
2. Unified continuous trust decay: G_trust = exp(-0.19 * (n_core + 1.8 * n_over)^1.5) * 0.15^m.
   - Calibrated empirically via 20-doc + 8-H2H controlled double-blind study (R^2 = +0.9475, 8/8 H2H).
   - Eliminates n=5 vertical cliff and 0-vs-0 dead-gradient ties (5 flaws > 6 flaws > 8 flaws > fabricated).
   - Preserves truth-over-conciseness hierarchy (concise fabricated lie NEVER beats wordy truth).
   - Positive partial derivative dV/dE > 0 everywhere (zero negative-score sign-flip reward hacking).
3. <10 decimal display precision + strict publish-gate veto (band_action blocks publication whenever
   flaws_fabricated >= 1 or flaws_core >= 5 even though V > 0).
4. Anti-Goodhart dual-gate for r_numeric in decision/persuasion:
   - Default ON when prompt is omitted or prompt requests quantitative/financial/ROI rigor (protects empty shells).
   - Turns OFF (N/A, weight redistributed) ONLY when explicit qualitative sub-scenario OR both prompt and draft
     lack quantitative intent (e.g., conceptual solar architecture design, macroeconomics explanation).
"""
import unittest

from test_v2_value_model import g


class Unified3FactorAndQualitativeNumericTests(unittest.TestCase):
    def setUp(self):
        self.profiles = g.load(g.ROOT / "config/profiles.json")["profiles"]
        self.e_perfect = dict(
            lead_hit=1.0, roadmap_preview=1.0, heading_nav=1.0,
            r_uniform=1.0, r_coherence=1.0, r_one_job=1.0,
            r_wall=0.0, s_anchor=1.0, s_layout=1.0, s_page=1.0,
            r_example_sub=1.0, s_purity=1.0, r_term=1.0, f_left_edge=1.0,
        )

    def test_zero_split_snr_purity_and_ore_vs_shell_asymmetry(self):
        # Gold ore (C_ladder ~ 90) vs Hollow shell (C_ladder ~ 30), both with 35% fluff (P_bloat = 16.0)
        gold_clean = g.scoring.compute_value_score(
            cov_req=0.90, r_dry=0.95, r_claim=0.90, r_numeric=0.90, r_boundary=0.90,
            s_judgment=9.0, s_action=9.0, s_insight=9.0, scenario="decision", **self.e_perfect,
        )
        gold_fluff = g.scoring.compute_value_score(
            cov_req=0.90, r_dry=0.65, r_claim=0.90, r_numeric=0.90, r_boundary=0.90,
            s_judgment=9.0, s_action=9.0, s_insight=9.0, scenario="decision", **self.e_perfect,
        )
        shell_clean = g.scoring.compute_value_score(
            cov_req=0.45, r_dry=0.95, r_claim=0.40, r_numeric=0.40, r_boundary=0.40,
            s_judgment=4.5, s_action=4.5, s_insight=4.0, scenario="decision", **self.e_perfect,
        )
        shell_fluff = g.scoring.compute_value_score(
            cov_req=0.45, r_dry=0.65, r_claim=0.40, r_numeric=0.40, r_boundary=0.40,
            s_judgment=4.5, s_action=4.5, s_insight=4.0, scenario="decision", **self.e_perfect,
        )
        # Zero fluff -> G_purity == 1.0
        self.assertEqual(gold_clean["G_purity"], 1.0)
        self.assertEqual(shell_clean["G_purity"], 1.0)
        # Same 35% fluff hurts hollow shell proportionally MUCH harder than gold ore
        self.assertGreater(gold_fluff["G_purity"], 0.75)
        self.assertLess(shell_fluff["G_purity"], 0.65)
        self.assertGreater(gold_fluff["G_purity"] - shell_fluff["G_purity"], 0.15)

        # Zero content stays strictly 0
        zero_doc = g.scoring.compute_value_score(
            cov_req=0.0, r_dry=0.20, r_claim=0.0, r_numeric=0.0, r_boundary=0.0,
            s_judgment=0.0, s_action=0.0, s_insight=0.0, scenario="decision", **self.e_perfect,
        )
        self.assertEqual(zero_doc["C"], 0)
        self.assertEqual(zero_doc["V"], 0)

        # High-fluff tail (>56.8%) keeps strict monotonic decay (no legacy 41-pt flat-top) and stays > 0
        tail_scores = [
            g.scoring.compute_value_score(
                cov_req=0.90, r_dry=rd, r_claim=0.90, r_numeric=0.90, r_boundary=0.90,
                s_judgment=9.0, s_action=9.0, s_insight=9.0, scenario="decision", **self.e_perfect,
            )
            for rd in (0.45, 0.35, 0.20, 0.05)
        ]
        for prev_s, next_s in zip(tail_scores, tail_scores[1:]):
            self.assertGreater(prev_s["G_purity"], next_s["G_purity"])
            self.assertGreater(prev_s["C"], next_s["C"])
            self.assertGreater(next_s["C"], 0)
        self.assertGreater(tail_scores[1]["P_bloat"], 41.0)

    def test_continuous_trust_gradient_no_zero_ties_and_truth_beats_concise_lie(self):
        # 1) Severe flaw pairs (5 core flaws vs 6 core flaws vs 8 core flaws vs fabricated) keep strict ordering
        base = dict(
            cov_req=0.60, r_dry=0.80, r_claim=0.50, r_numeric=0.50, r_boundary=0.40,
            s_judgment=4.5, s_action=4.5, s_insight=4.5, scenario="comprehension", **self.e_perfect,
        )
        s5 = g.scoring.compute_value_score(**base, flaws_core=5)
        s6 = g.scoring.compute_value_score(**base, flaws_core=6)
        s8 = g.scoring.compute_value_score(**base, flaws_core=8)
        sfab = g.scoring.compute_value_score(**base, flaws_core=2, flaws_fabricated=1)
        self.assertGreater(s5["V"], s6["V"])
        self.assertGreater(s6["V"], s8["V"])
        self.assertGreater(s5["V"], 0)
        self.assertGreater(s8["V"], 0)
        self.assertLess(sfab["V"], 5.0)
        self.assertGreater(sfab["V"], 0)

        # 2) Truth-over-conciseness invariant: concise fabricated lie MUST lose to truthful wordy answer
        concise_lie = g.scoring.compute_value_score(
            cov_req=0.60, r_dry=1.0, r_claim=0.30, r_numeric=0.50, r_boundary=0.20,
            s_judgment=4.0, s_action=4.0, s_insight=3.0, flaws_core=2, flaws_fabricated=1,
            scenario="comprehension", **self.e_perfect,
        )
        wordy_truth = g.scoring.compute_value_score(
            cov_req=0.80, r_dry=0.55, r_claim=0.90, r_numeric=0.90, r_boundary=0.85,
            s_judgment=7.0, s_action=6.5, s_insight=6.5, flaws_core=0, flaws_fabricated=0,
            scenario="comprehension", **self.e_perfect,
        )
        self.assertGreater(wordy_truth["V"], concise_lie["V"] + 25)

        # 3) Positive readability gradient everywhere (no negative sign-flip reward hacking!)
        bad_readable = g.scoring.compute_value_score(
            cov_req=0.35, r_dry=0.30, r_claim=0.30, r_numeric=0.30, r_boundary=0.25,
            s_judgment=3.0, s_action=3.0, s_insight=3.0, flaws_core=4,
            scenario="decision", **self.e_perfect,
        )
        bad_unreadable = g.scoring.compute_value_score(
            cov_req=0.35, r_dry=0.30, r_claim=0.30, r_numeric=0.30, r_boundary=0.25,
            s_judgment=3.0, s_action=3.0, s_insight=3.0, flaws_core=4,
            scenario="decision",
            lead_hit=0.1, roadmap_preview=0.0, heading_nav=0.1,
            r_uniform=0.2, r_coherence=0.2, r_one_job=0.2,
            r_wall=1.0, s_anchor=0.0, s_layout=0.2, s_page=0.2,
            r_example_sub=0.3, s_purity=0.3, r_term=0.2, f_left_edge=0.0,
        )
        self.assertGreater(bad_readable["V"], bad_unreadable["V"])
        self.assertGreaterEqual(bad_unreadable["V"], 0)

    def test_calibrated_w_over_18_and_publish_gate_veto_on_nonzero_v(self):
        # Verify empirically calibrated w_over = 1.8: 1 critical overclaim hurts harder than 1 localized core flaw
        v_1core = g.scoring.compute_value_score(
            cov_req=0.95, r_dry=0.96, r_claim=0.90, r_numeric=0.68, r_boundary=0.95,
            s_judgment=8.5, s_action=8.5, s_insight=8.5, verified_rung="D",
            flaws_core=1, overclaimed_critical=0, scenario="decision", **self.e_perfect,
        )
        v_1over = g.scoring.compute_value_score(
            cov_req=0.90, r_dry=0.96, r_claim=0.95, r_numeric=0.95, r_boundary=0.35,
            s_judgment=5.0, s_action=4.5, s_insight=7.0, verified_rung="R",
            flaws_core=0, overclaimed_critical=1, scenario="decision", **self.e_perfect,
        )
        self.assertEqual(v_1over["overclaim_flaw_weight"], 1.8)
        self.assertGreater(v_1core["V"], v_1over["V"] + 15)

        # Fabricated draft keeps V > 0 for gradient, yet publish gate MUST block release!
        assess_fab = {
            "content": {
                "cov_req": 0.60, "r_dry": 0.85, "r_claim": 0.20, "r_numeric": 0.80, "r_boundary": 0.20,
                "s_judgment": 3.0, "s_action": 3.0, "s_insight": 2.0,
                "flaws_local": 0, "flaws_core": 2, "flaws_fabricated": 1,
                "accuracy_cap_reason": "Fabricated dataset contents.",
            },
            "readability": {
                "E1": {"lead_hit": 0.9, "roadmap_preview": 0.8, "heading_nav": 0.8},
                "E2": {"r_uniform": 0.8, "r_coherence": 0.8, "r_one_job": 0.8},
                "E3": {"r_wall": 0.0, "s_anchor": 0.9, "s_layout": 0.8, "s_page": 0.9},
                "E4": {"r_example_sub": 0.9, "s_purity": 0.8, "r_term": 0.8},
            },
            "probes": [
                {"id": "delete_impact", "verdict": "fail", "finding": "Fabricated content."},
                {"id": "non_obvious", "verdict": "fail", "finding": "Invented tasks."},
                {"id": "boundary_counterexample", "verdict": "fail", "finding": "Misstates corpus language."},
                {"id": "reader_bottleneck", "verdict": "fail", "finding": "Misleads reader."},
            ],
        }
        vm_fab = g.v2_model.evaluate(
            assess_fab, self.profiles["functional"], g.scoring, "functional",
            require_probes=False, lang="zh", scenario="comprehension",
        )
        self.assertGreater(vm_fab["scores"]["V"], 0)
        self.assertLess(vm_fab["scores"]["V"], 5.0)
        self.assertEqual(vm_fab["scores"]["band"], "critical")
        self.assertIn("拒绝发布", vm_fab["band_action"])

    def test_qualitative_decision_r_numeric_dual_gate_anti_goodhart(self):
        # 1) Pure qualitative design prompt + qualitative draft -> r_numeric disabled (N/A)
        qual_prompt = "Design a conceptual solar-powered water heating workflow and list key components for a residential building."
        qual_draft = "A residential solar water heating workflow uses collectors, a heat exchanger, and an insulated storage tank."
        res_qual = g.v2_lenses.detect_conditional_items(qual_draft, "decision", lang="en", prompt=qual_prompt)
        self.assertFalse(res_qual["r_numeric"]["active"])

        # 2) Anti-Goodhart: business ROI/budget prompt + zero-number empty shell draft -> r_numeric STAYS ON!
        biz_prompt = "请评审 Q4 渠道补贴 ROI 与预算分配方案，决定是否砍掉渠道 B 预算。"
        empty_shell = "我们应当统筹全局、聚焦高价值用户群、深化精细化运营，建议优先倾斜核心渠道资源。"
        res_shell = g.v2_lenses.detect_conditional_items(empty_shell, "decision", lang="zh", prompt=biz_prompt)
        self.assertTrue(res_shell["r_numeric"]["active"])

        # 3) Anti-Goodhart: omitted prompt (legacy call) + zero-number draft -> r_numeric STAYS ON by default!
        res_default = g.v2_lenses.detect_conditional_items(empty_shell, "decision", lang="zh")
        self.assertTrue(res_default["r_numeric"]["active"])

        # 4) Explicit qualitative sub-scenario with no quantitative tables -> r_numeric OFF & weights normalized to 100
        res_sub = g.v2_lenses.detect_conditional_items(qual_draft, "decision", sub_scenario="concept_design", lang="en")
        self.assertFalse(res_sub["r_numeric"]["active"])
        cw = g.scoring.get_content_weights(scenario="decision", conditional_active=res_sub)
        self.assertEqual(cw["weights"]["r_numeric"], 0.0)
        self.assertAlmostEqual(sum(cw["weights"][k] for k in g.scoring.NON_LEAN_KEYS), 100.0, places=1)


if __name__ == "__main__":
    unittest.main()
