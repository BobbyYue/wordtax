import json
import math
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import metrics
import report_template
import scoring
import v2_lenses
import v2_model


class TestV34SyntaxDecoupling(unittest.TestCase):
    def setUp(self):
        self.profiles = json.loads((ROOT / "config/profiles.json").read_text(encoding="utf-8"))["profiles"]

    def test_2x2_orthogonal_boundary_bloated_crisp_beats_clean_convoluted(self):
        """v3.4.0 Plan A+ core invariant: skippable macro fluff with crisp sentences (Bloated+Crisp)
        must outscore zero-fluff payload buried in hostile double-negative nested syntax (Clean+Convoluted).
        """
        bloated_crisp = scoring.compute_value_score(
            cov_req=1.0, r_dry=0.54, r_claim=0.95, r_numeric=1.0, r_boundary=0.95,
            s_judgment=9.2, s_action=9.2, s_insight=8.8,
            lead_hit=1.0, roadmap_preview=0.85, heading_nav=1.0,
            r_uniform=1.0, r_coherence=0.95, r_one_job=1.0,
            r_wall=0.0, s_anchor=1.0, s_layout=0.95, s_page=1.0,
            r_example_sub=1.0, s_syntax=0.90, r_term=0.95,
            r_trace=1.0, exempt_trace=True, f_left_edge=0.95,
            scenario="decision", profile="functional", doc_chars=1080,
        )
        clean_convoluted = scoring.compute_value_score(
            cov_req=1.0, r_dry=0.93, r_claim=0.95, r_numeric=1.0, r_boundary=0.95,
            s_judgment=9.2, s_action=9.2, s_insight=8.8,
            lead_hit=1.0, roadmap_preview=0.85, heading_nav=1.0,
            r_uniform=1.0, r_coherence=0.95, r_one_job=1.0,
            r_wall=0.0, s_anchor=1.0, s_layout=0.95, s_page=1.0,
            r_example_sub=1.0, s_syntax=0.20, r_term=0.95,
            r_trace=1.0, exempt_trace=True, f_left_edge=0.95,
            scenario="decision", profile="functional", doc_chars=1080,
        )
        # Syntax bottleneck cap (0.20 + 0.25 = 0.45) must cap E_decode at <= 45%
        self.assertLessEqual(clean_convoluted["E_decode"], 45.0)
        self.assertGreaterEqual(bloated_crisp["E_decode"], 90.0)
        self.assertGreater(bloated_crisp["V"], clean_convoluted["V"] + 12.0)

    def test_breath_clause_prescanner_spares_comma_ore_and_catches_hostile_syntax(self):
        """Breath-clause splitting prevents double-penalizing comma-run ore walls (E3.r_wall)
        while accurately flagging nested modifiers, double negatives, and spelled-out decision numbers.
        """
        comma_ore = (
            "关于美西仓的评估我把近十二个月履约台账全拉了一遍，洛杉矶现有三方仓单均操作费已经涨到3.82美元，"
            "且旺季十到十二月爆仓导致48小时上网率从94.6%跌到71.2%，光平台延迟赔付就罚了41.8万美元，"
            "转自建仓每年固定成本240.1万美元，回收期2.2年。"
        )
        convoluted = (
            "就本周四以前针对支付缓存集群所进行的从十六分片向二十四分片规模调整的容量升级处理而言，"
            "在既有峰值内存占用比例已经攀升至百分之八十七的运行前提下，业务侧并非不能不将过期周期重构。"
        )
        res_ore = v2_lenses._run_modifier_chain_hotspots([comma_ore], metrics)
        res_conv = v2_lenses._run_modifier_chain_hotspots([convoluted], metrics)
        self.assertEqual(res_ore["hotspot_count"], 0)
        self.assertEqual(res_conv["feeds_into"], "E4.s_syntax")
        self.assertGreaterEqual(res_conv["hotspot_count"], 1)
        joined_reasons = " | ".join(res_conv["hotspots"][0]["reasons"])
        self.assertIn("多重否定", joined_reasons)
        self.assertIn("汉字长串", joined_reasons)

    def test_wording_ledger_syntax_traps_and_s_syntax_alias_compat(self):
        """Verify new syntax_traps / granular sub-counts / E4.s_syntax and legacy filler_hits / E4.s_purity."""
        led_new = scoring.compute_readability_ledger(
            wording_ledger={"bloated_examples": 0, "syntax_traps": 4, "jargon_total": 2, "jargon_explained": 2},
            profile="functional", audience="peer", lang="zh",
        )
        self.assertAlmostEqual(led_new["E4"]["s_purity"], 0.20)
        self.assertTrue(led_new["raw"]["wording_ledger"]["decoupled_syntax"])
        self.assertIn("客观句法账本", led_new["notes"]["s_purity"])

        led_granular = scoring.compute_readability_ledger(
            wording_ledger={
                "bloated_examples": 0, "nested_clauses": 1, "double_negatives": 2,
                "unscannable_numerals": 1, "jargon_total": 0, "jargon_explained": 0,
            },
            profile="functional", audience="peer", lang="en",
        )
        self.assertAlmostEqual(led_granular["E4"]["s_purity"], 0.20)
        self.assertIn("Objective syntax ledger", led_granular["notes"]["s_purity"])

        # Direct E4.s_syntax alias in validate_assessment
        tpl = v2_model.template(scenario="decision")
        for p in tpl["probes"]:
            p["verdict"] = "pass"
            p["finding"] = "ok"
            p["evidence"] = ["核验引句"]
        for k in tpl["content"]:
            if k == "accuracy_flaws":
                tpl["content"][k] = []
            elif k == "accuracy_cap_reason":
                tpl["content"][k] = "零硬伤"
            elif k.startswith("s_"):
                tpl["content"][k] = 9.0
            else:
                tpl["content"][k] = 0.95
        tpl["readability"]["E1"] = {"lead_hit": 1.0, "roadmap_preview": 0.9, "heading_nav": 1.0}
        tpl["readability"]["E2"] = {"r_uniform": 1.0, "r_coherence": 0.95, "r_one_job": 1.0}
        tpl["readability"]["E3"] = {"r_wall": 0.0, "s_anchor": 1.0, "s_layout": 0.95, "s_page": 1.0}
        tpl["readability"]["E4"] = {"r_example_sub": 1.0, "s_syntax": 0.25, "r_term": 1.0}
        ev = v2_model.evaluate(
            tpl, self.profiles["functional"], scoring, "functional",
            require_probes=False, lang="zh", source_text="核验引句。测试正文。", scenario="decision",
        )
        self.assertLessEqual(ev["scores"]["E_decode"], 50.0)

    def test_cross_module_c_vs_e4_defect_dedup_guardrail(self):
        """Reject blaming the exact same fluff span on both Content (C) and Wording (E4)."""
        with self.assertRaisesRegex(ValueError, "跨模块重复计费"):
            scoring.validate_defect_ledger([
                {"span": "随着公司业务的高速发展我们必须高度重视打赢这场攻坚战", "dimension": "C", "metric": "r_dry", "reason": "空洞套话注水"},
                {"span": "随着公司业务的高速发展我们必须高度重视打赢这场攻坚战", "dimension": "E4", "metric": "s_syntax", "reason": "套话冗余"},
            ], lang="zh")

    def test_report_localization_sentence_clarity_zh_and_en(self):
        """Ensure zh report shows '句式流畅度' and en report shows 'Sentence Clarity' with zero CJK leaks."""
        base_probes = [
            {"id": p["id"], "finding": "Verified clean.", "verdict": "pass", "evidence": ["verified quote"]}
            for p in v2_model.template(scenario="decision")["probes"]
        ]
        raw = {
            "content": {
                "cov_req": 0.95, "r_dry": 0.92, "r_claim": 0.95, "r_numeric": 1.0, "r_boundary": 0.90,
                "s_judgment": 9.0, "s_action": 9.0, "s_insight": 8.5,
                "accuracy_flaws": [], "accuracy_cap_reason": "Verified clean.",
            },
            "readability": {
                "E1": {"lead_hit": 0.95, "roadmap_preview": 0.90, "heading_nav": 0.95},
                "E2": {"r_uniform": 0.95, "r_coherence": 0.95, "r_one_job": 0.95},
                "E3": {"r_wall": 0.0, "s_anchor": 0.95, "s_layout": 0.95, "s_page": 1.0},
                "E4": {"r_example_sub": 0.95, "s_syntax": 0.90, "r_term": 0.95},
            },
            "probes": base_probes,
        }
        vm_zh = v2_model.evaluate(raw, self.profiles["functional"], scoring, "functional", require_probes=False, lang="zh", source_text="verified quote", scenario="decision")
        html_zh = report_template.render_standard_html("测试报告", {}, vm_zh, lang="zh")
        self.assertIn("句式流畅度", html_zh)
        self.assertNotIn("文字纯度", html_zh)

        vm_en = v2_model.evaluate(raw, self.profiles["functional"], scoring, "functional", require_probes=False, lang="en", source_text="verified quote", scenario="decision")
        html_en = report_template.render_standard_html("Test Report", {}, vm_en, lang="en")
        self.assertIn("Sentence Clarity", html_en)
        self.assertNotIn("Wording Purity", html_en)

    def test_collinearity_ci_gate_all_vif_below_5_and_kappa_below_10(self):
        """CI regression gate: across diverse document profiles, top-level 4-factor log matrix
        [ln C_ladder, ln G_purity, ln G_trust, ln E_eff] must keep all VIF < 5.0 and kappa < 10.0.
        Uses pure Python stdlib linear algebra so CI requires zero third-party packages.
        """
        grid = []
        for cov, ins in ((0.45, 4.0), (0.72, 6.8), (0.95, 9.0)):
            for r_dry in (0.42, 0.70, 0.95):
                for flaws in (0, 2):
                    for s_syn, wall in ((0.30, 0.0), (0.92, 0.45)):
                        sc = scoring.compute_value_score(
                            cov_req=cov, r_dry=r_dry, r_claim=cov, r_numeric=cov, r_boundary=cov,
                            s_judgment=ins, s_action=ins, s_insight=ins,
                            lead_hit=1.0 - 0.7 * wall, roadmap_preview=0.85, heading_nav=0.90,
                            r_uniform=0.90, r_coherence=0.90, r_one_job=0.90,
                            r_wall=wall, s_anchor=0.90, s_layout=0.85, s_page=1.0,
                            r_example_sub=0.90, s_syntax=s_syn, r_term=0.90,
                            flaws_core=flaws, f_left_edge=0.90,
                            scenario="decision", profile="functional", doc_chars=950,
                        )
                        g_tru = math.exp(-0.19 * (sc["n_trust_eff"] ** 1.5))
                        grid.append([
                            math.log(sc["C_ladder"]),
                            math.log(sc["G_purity"]),
                            math.log(g_tru),
                            math.log(sc["E"] / 100.0),
                        ])

        p = 4
        n = len(grid)
        means = [sum(row[j] for row in grid) / n for j in range(p)]
        stds = [math.sqrt(sum((row[j] - means[j]) ** 2 for row in grid)) for j in range(p)]
        R4 = [
            [
                1.0 if i == j else sum((row[i] - means[i]) * (row[j] - means[j]) for row in grid) / (stds[i] * stds[j])
                for j in range(p)
            ]
            for i in range(p)
        ]

        # Gauss-Jordan matrix inverse for VIF = diag(R4^-1)
        aug = [R4[i][:] + [1.0 if i == j else 0.0 for j in range(p)] for i in range(p)]
        for col in range(p):
            piv = max(range(col, p), key=lambda r: abs(aug[r][col]))
            aug[col], aug[piv] = aug[piv], aug[col]
            div = aug[col][col]
            aug[col] = [v / div for v in aug[col]]
            for r in range(p):
                if r != col:
                    factor = aug[r][col]
                    aug[r] = [aug[r][c] - factor * aug[col][c] for c in range(2 * p)]
        vifs = [aug[i][p + i] for i in range(p)]

        # Jacobi symmetric eigenvalue solver for condition number kappa = sqrt(lambda_max / lambda_min)
        A = [row[:] for row in R4]
        for _ in range(40):
            i_max, j_max = max(((i, j) for i in range(p) for j in range(i + 1, p)), key=lambda ij: abs(A[ij[0]][ij[1]]))
            if abs(A[i_max][j_max]) < 1e-12:
                break
            theta = 0.5 * math.atan2(2.0 * A[i_max][j_max], A[j_max][j_max] - A[i_max][i_max])
            c, s = math.cos(theta), math.sin(theta)
            for k in range(p):
                if k not in (i_max, j_max):
                    aki, akj = A[k][i_max], A[k][j_max]
                    A[k][i_max] = A[i_max][k] = c * aki - s * akj
                    A[k][j_max] = A[j_max][k] = s * aki + c * akj
            aii, ajj, aij = A[i_max][i_max], A[j_max][j_max], A[i_max][j_max]
            A[i_max][i_max] = c * c * aii - 2.0 * s * c * aij + s * s * ajj
            A[j_max][j_max] = s * s * aii + 2.0 * s * c * aij + c * c * ajj
            A[i_max][j_max] = A[j_max][i_max] = 0.0
        eigs = sorted(A[i][i] for i in range(p))
        kappa = math.sqrt(eigs[-1] / eigs[0])

        for v in vifs:
            self.assertLess(float(v), 5.0)
        self.assertLess(kappa, 10.0)

    def test_cross_agent_skill_progressive_disclosure_and_jit_contract(self):
        """Ensure SKILL.md stays compact, host-agnostic, relative-linked, and lite-scan emits JIT single-scenario contract."""
        import argparse, re, tempfile
        import grader as g

        skill_md = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        desc_m = re.search(r'^description:\s*"(.*)"', skill_md, flags=re.M)
        self.assertIsNotNone(desc_m)
        self.assertLessEqual(len(desc_m.group(1)), 220)
        self.assertLessEqual(len(skill_md), 4500)
        self.assertNotIn("/Users/", skill_md)
        self.assertNotIn("ArtifactMetadata", skill_md)
        for rel in re.findall(r"\]\((references/[^)]+)\)", skill_md):
            self.assertTrue((ROOT / rel).is_file(), f"Broken relative reference link in SKILL.md: {rel}")
        self.assertIn("references/authoring-checklist.md", skill_md)

        with tempfile.TemporaryDirectory() as td:
            doc = pathlib.Path(td) / "sample.md"
            doc.write_text("# 结论\n\n建议本周切换24分片，压降延迟至35ms。\n\n## 步骤\n\n- 周三22:00灰度验证错误率<0.01%。\n", encoding="utf-8")
            out_exec = g.lite_scan(argparse.Namespace(
                artifact=doc, profile="functional", audience="peer", scenario="execution", sub_scenario="ops_sop_runbook", lang="zh", import_json=None,
            ))
            jc_exec = out_exec["jit_contract"]
            self.assertNotIn("s_insight", jc_exec["active_content_rubric"])
            self.assertNotIn("strategy_b_cognitive_gain", jc_exec)
            self.assertIn("syntax_traps", jc_exec["recommended_objective_ledgers"]["wording_ledger"])

            out_dec = g.lite_scan(argparse.Namespace(
                artifact=doc, profile="functional", audience="peer", scenario="decision", sub_scenario="tech_rfc_selection", lang="en", import_json=None,
            ))
            jc_dec = out_dec["jit_contract"]
            self.assertIn("s_insight", jc_dec["active_content_rubric"])
            self.assertIn("strategy_b_cognitive_gain", jc_dec)


if __name__ == "__main__":
    unittest.main()
