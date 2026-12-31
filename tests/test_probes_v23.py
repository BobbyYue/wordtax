"""Unit tests for WordTax v2.3 Falsifiable Adversarial Probes:
1. Scenario-routed Probe Library (4 core + 3 domain probes)
2. Probe-to-Cap Hard Ceilings & Grounded Evidence Verification
3. Counterfactual Deletion Ablation Planner & Fluff Estimator
4. Distilled Binary Rubric + RLVR Export CLI & HTML Audit Rendering
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import scoring
import v2_model
import v2_probes
import report_template as rt


def _base_assessment(probes):
    return {
        "content": {
            "cov_req": 0.90,
            "r_dry": 0.92,
            "r_claim": 0.90,
            "r_numeric": 0.95,
            "r_boundary": 0.90,
            "s_judgment": 9.0,
            "s_action": 9.0,
            "s_insight": 9.0,
            "truth_gate": 1.0,
            "truth_gate_reason": "无硬伤",
        },
        "readability": {
            "E1": {"lead_hit": 0.95, "roadmap_preview": 0.90, "heading_nav": 0.90},
            "E2": {"r_uniform": 0.90, "r_coherence": 0.90, "r_one_job": 0.90},
            "E3": {"r_wall": 0.0, "s_anchor": 0.90, "s_layout": 0.90, "s_page": 0.90},
            "E4": {"r_example_sub": 0.90, "s_purity": 0.90, "r_term": 0.90, "r_trace": 0.90},
        },
        "probes": probes,
    }


def _profile_cfg(name="functional"):
    return json.loads((ROOT / "config/profiles.json").read_text(encoding="utf-8"))["profiles"][name]


class TestV23AdversarialProbes(unittest.TestCase):
    def test_scenario_probe_routing(self):
        dec = v2_probes.route_probes("functional", "decision", root=ROOT, lang="zh")
        self.assertEqual(len(dec["core"]), 4)  # v3.0 enables non_obvious for decision L2 mechanism tier
        self.assertEqual(dec["disabled_core"], [])
        domain_ids = {p["id"] for p in dec["domain"]}
        self.assertEqual(domain_ids, {"denominator_baseline", "tradeoff_failure_mode"})

        exe = v2_probes.route_probes("functional", "execution", root=ROOT, lang="zh")
        self.assertEqual(len(exe["core"]), 3)  # non_obvious stays disabled for execution
        self.assertEqual([p["id"] for p in exe["disabled_core"]], ["non_obvious"])

        pers = v2_probes.route_probes("creative", "persuasion", root=ROOT, lang="zh")
        self.assertEqual(len(pers["core"]), 4)
        self.assertEqual([p["id"] for p in pers["domain"]], ["subject_swap_test"])

        lit = v2_probes.route_probes("literary", "aesthetic", root=ROOT, lang="zh")
        self.assertEqual(len(lit["core"]), 2)  # delete_impact + non_obvious only
        self.assertEqual(lit["domain"], [])

    def test_legacy_unstructured_probes_remain_uncapped(self):
        probes = [
            {"id": "delete_impact", "finding": "少量重复"},
            {"id": "non_obvious", "finding": "有新洞察"},
            {"id": "boundary_counterexample", "finding": "边界清楚"},
            {"id": "reader_bottleneck", "finding": "无明显卡点"},
        ]
        vm = v2_model.evaluate(_base_assessment(probes), _profile_cfg(), scoring, "functional", require_probes=True)
        self.assertFalse(vm["probe_audit"]["enforced"])
        self.assertEqual(vm["probe_audit"]["caps_applied"], [])
        self.assertEqual(vm["inputs"]["content"]["s_insight"], 9.0)

    def test_probe_to_cap_enforces_hard_ceilings_on_fail_and_ungrounded_pass(self):
        source = "# 方案\n\n本方案经压测 P99 延迟从 420ms 降至 110ms（降幅 73.8%，基数 50 万 QPS）。"
        probes = [
            {"id": "delete_impact", "verdict": "fail", "finding": "前两段均为铺垫注水"},
            {"id": "non_obvious", "verdict": "pass", "finding": "有量化洞察", "evidence": ["一段根本不存在的虚构引文"]},
            {"id": "boundary_counterexample", "verdict": "fail", "finding": "未交代失败降级边界"},
            {"id": "reader_bottleneck", "verdict": "fail", "finding": "首屏无结论"},
            {"id": "denominator_baseline", "verdict": "fail", "finding": "环比数据未给基数"},
        ]
        # 1) Decision scenario enforces all 4 core probes (including non_obvious in v3.0) + domain probe
        vm = v2_model.evaluate(
            _base_assessment(probes), _profile_cfg(), scoring, "functional",
            require_probes=True, source_text=source, scenario="decision",
        )
        c = vm["inputs"]["content"]
        r = vm["inputs"]["readability"]
        self.assertLessEqual(c["r_dry"], 0.72)
        self.assertLessEqual(c["s_insight"], 6.5)  # v3.0 decision enables s_insight -> ungrounded pass capped <= 6.5
        self.assertLessEqual(c["r_boundary"], 0.55)
        self.assertLessEqual(c["r_numeric"], 0.65)  # tightened by denominator_baseline fail
        self.assertLessEqual(c["s_action"], 6.5)
        self.assertLessEqual(r["E1"]["lead_hit"], 0.70)
        self.assertEqual(vm["scores"]["C_lean"], 0.0)      # v3.0 unified Purity Gate replaces additive C_lean
        self.assertAlmostEqual(vm["scores"]["P_bloat"], 9.78, places=1)  # 28% fluff -> unified -9.78 pts, zero double-counting
        self.assertTrue(vm["probe_audit"]["enforced"])
        self.assertGreaterEqual(len(vm["probe_audit"]["caps_applied"]), 6)
        self.assertEqual(vm["probe_audit"]["evidence_grounding"]["unverified_quotes"], 1)

        # 1b) Execution scenario skips disabled s_insight cleanly
        vm_exec = v2_model.evaluate(
            _base_assessment(probes), _profile_cfg(), scoring, "functional",
            require_probes=True, source_text=source, scenario="execution",
        )
        self.assertEqual(vm_exec["inputs"]["content"]["s_insight"], 9.0)  # skipped cleanly because s_insight is N/A in execution

        # 2) Comprehension scenario enforces ungrounded pass cap on s_insight and skips disabled s_action cap
        vm_comp = v2_model.evaluate(
            _base_assessment(probes), _profile_cfg(), scoring, "functional",
            require_probes=True, source_text=source, scenario="comprehension",
        )
        self.assertLessEqual(vm_comp["inputs"]["content"]["s_insight"], 6.5)
        self.assertEqual(vm_comp["inputs"]["content"]["s_action"], 9.0)  # s_action is N/A in comprehension
        self.assertLessEqual(vm_comp["inputs"]["readability"]["E1"]["lead_hit"], 0.70)

    def test_grounded_pass_evidence_does_not_clamp_insight(self):
        source = "# 结论\n\n经压测 P99 延迟从 420ms 降至 110ms，核心瓶颈在序列化而非网络。"
        probes = [
            {"id": "delete_impact", "verdict": "pass", "finding": "精炼"},
            {"id": "non_obvious", "verdict": "pass", "finding": "指出反直觉瓶颈", "evidence": ["核心瓶颈在序列化而非网络"]},
            {"id": "boundary_counterexample", "verdict": "pass", "finding": "口径清楚"},
            {"id": "reader_bottleneck", "verdict": "pass", "finding": "直达行动"},
        ]
        vm = v2_model.evaluate(
            _base_assessment(probes), _profile_cfg(), scoring, "functional",
            require_probes=True, source_text=source,
        )
        self.assertEqual(vm["inputs"]["content"]["s_insight"], 9.0)
        self.assertEqual(vm["probe_audit"]["caps_applied"], [])
        self.assertEqual(vm["probe_audit"]["evidence_grounding"]["verified_quotes"], 1)

    def test_counterfactual_ablation_planner_and_scorer(self):
        doc = (
            "# 项目复盘\n\n"
            "值得注意的是，从某种意义上讲，总体而言这个项目在一定程度上具有重要战略价值，需要指出的是具体情况需结合业务背景综合来看，仅供参考。\n\n"
            "## 核心结果\n\n"
            "本季度上线新路由后，P95 延迟从 310ms 降至 95ms（基数 120 万次请求），错误率保持 0.02%。\n\n"
            "综上所述，由此可见，从某种意义上讲，这个项目在一定程度上确实具有非常深远的战略价值，换言之具体情况需结合实际场景综合评估，仅供参考。\n"
        )
        plan = v2_probes.build_ablation_plan(doc, max_candidates=4, lang="zh")
        self.assertGreaterEqual(len(plan["candidates"]), 2)
        self.assertGreater(plan["max_removable_ratio"], 0.2)

        scored = v2_probes.score_ablation_results(
            plan["total_chars"],
            [
                {"block_id": plan["candidates"][0]["block_id"], "chars": plan["candidates"][0]["chars"], "zero_coverage_drop": True},
                {"block_id": "B_keep", "chars": 60, "zero_coverage_drop": False},
            ],
        )
        self.assertGreater(scored["confirmed_fluff_ratio"], 0.1)
        self.assertLess(scored["suggested_r_dry_cap"], 0.95)

    def test_cli_ablation_plan_and_rubric_export_and_html_cap_banner(self):
        with tempfile.TemporaryDirectory() as tmp:
            art = Path(tmp) / "sample.md"
            art.write_text(
                "# 方案\n\n值得注意的是，综上所述本方案在一定程度上具有显著价值，具体情况需结合实际场景综合评估，仅供参考。\n\n## 指标\n\n收入增长 20%。\n",
                encoding="utf-8",
            )
            p1 = subprocess.run(
                [sys.executable, str(SCRIPTS / "grader.py"), "ablation-plan", "--artifact", str(art)],
                capture_output=True, text=True, check=True,
            )
            out1 = json.loads(p1.stdout)
            self.assertEqual(out1["mode"], "ablation-plan")
            self.assertGreaterEqual(len(out1["candidates"]), 1)

            p2 = subprocess.run(
                [sys.executable, str(SCRIPTS / "grader.py"), "rubric-export", "--profile", "functional", "--scenario", "decision"],
                capture_output=True, text=True, check=True,
            )
            out2 = json.loads(p2.stdout)
            self.assertEqual(out2["mode"], "rubric-export")
            self.assertEqual(out2["stage_a_rlvr_code_guardrails"]["enforcement_mode"], "penalty_cap_only")
            self.assertEqual(out2["probe_count"], 6)  # 4 active decision core (incl. non_obvious in v3.0) + 2 decision domain probes

            # Verify HTML report renders Probe-to-Cap banner & verdict pill (persuasion has subject_swap_test)
            probes = [
                {"id": "delete_impact", "verdict": "fail", "finding": "有明显套话注水"},
                {"id": "non_obvious", "verdict": "fail", "finding": "缺少非显而易见判断"},
                {"id": "boundary_counterexample", "verdict": "pass", "finding": "ok"},
                {"id": "reader_bottleneck", "verdict": "pass", "finding": "ok"},
                {"id": "subject_swap_test", "verdict": "fail", "finding": "换竞品名仍成立"},
            ]
            vm = v2_model.evaluate(
                _base_assessment(probes), _profile_cfg(), scoring, "functional",
                require_probes=True, scenario="persuasion",
            )
            html_str = rt.render_standard_html("v2.4 探针测试", {"total_chars": 200, "density": {}, "wall_blocks": []}, vm, lang="zh")
            self.assertIn("探针硬封顶已触发", html_str)
            self.assertIn("垂类 · 换主语测试", html_str)
            self.assertIn("未通过", html_str)

    def test_phase2_compound_caps_block_split_brain_soft_judge(self):
        # Probe-First template ordering
        self.assertEqual(list(v2_model.template().keys())[0], "probes")

        # 1. Empty fluff combo (delete_impact + non_obvious both fail) in comprehension despite generous 0.90/9.0 sub-scores
        fluff_probes = [
            {"id": "delete_impact", "verdict": "fail", "finding": "严重注水"},
            {"id": "non_obvious", "verdict": "fail", "finding": "全是正确废话"},
            {"id": "boundary_counterexample", "verdict": "pass", "finding": "ok"},
            {"id": "reader_bottleneck", "verdict": "pass", "finding": "ok"},
        ]
        vm_fluff = v2_model.evaluate(
            _base_assessment(fluff_probes), _profile_cfg(), scoring, "functional",
            require_probes=True, scenario="comprehension",
        )
        self.assertLessEqual(vm_fluff["scores"]["C"], 45)
        self.assertLessEqual(vm_fluff["scores"]["C_research"], round(vm_fluff["scores"]["C_research_max"] * 0.55, 2) + 0.01)
        rule_ids = {c["rule_id"] for c in vm_fluff["probe_audit"]["compound_caps_applied"]}
        self.assertIn("empty_fluff_combo", rule_ids)

        # 2. >= 3 core fails + dual rigor fail -> C <= 55, V <= 50, C_rigor <= 55% of scenario max (15.4 for decision), truth_gate advisory
        triple_probes = [
            {"id": "delete_impact", "verdict": "fail", "finding": "严重重复"},
            {"id": "non_obvious", "verdict": "pass", "finding": "有数据", "evidence": ["真实数据"]},
            {"id": "boundary_counterexample", "verdict": "fail", "finding": "日期与表文冲突"},
            {"id": "reader_bottleneck", "verdict": "fail", "finding": "首屏无入口"},
            {"id": "denominator_baseline", "verdict": "fail", "finding": "缺分母基数"},
        ]
        vm_tri = v2_model.evaluate(
            _base_assessment(triple_probes), _profile_cfg(), scoring, "functional",
            require_probes=True, source_text="正文包含真实数据",
        )
        self.assertLessEqual(vm_tri["scores"]["C"], 55)
        self.assertLessEqual(vm_tri["scores"]["V"], 50)
        self.assertLessEqual(vm_tri["scores"]["C_rigor"], round(vm_tri["scores"]["C_rigor_max"] * 0.55, 2) + 0.01)
        self.assertIsNotNone(vm_tri["probe_audit"]["truth_gate_advisory"])

    def test_counterfactual_ablation_end_to_end_cli_and_r_dry_cap(self):
        doc = (
            "# 季度架构复盘\n\n"
            "值得注意的是，从某种意义上讲，总体而言这个架构演进在一定程度上具有重要战略价值，需要指出的是具体情况需结合业务背景综合来看，仅供参考。\n\n"
            "## 核心指标与落地\n\n"
            "2026 年 Q3 上线分层缓存路由后，核心接口 P99 延迟从 420ms 降至 115ms（降幅 72.6%，样本量 8000 万次请求），单机 CPU 下降 31%。\n\n"
            "局限与风险：当上游 Redis 集群主从切换超过 15 秒时，本地兜底缓存会出现最长 60 秒的弱一致性窗口；下周三前由基础架构组完成自动熔断开关验证。\n\n"
            "综上所述，由此可见，从某种意义上讲，本次架构升级在一定程度上确实具有非常深远的长期意义，换言之具体情况需结合实际场景综合评估，仅供参考。\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            art = tmp_p / "review.md"
            art.write_text(doc, encoding="utf-8")
            abl_dir = tmp_p / "run_pack"

            # 1. ablation-prepare CLI
            p_prep = subprocess.run(
                [sys.executable, str(SCRIPTS / "grader.py"), "ablation-prepare",
                 "--artifact", str(art), "--out-dir", str(abl_dir), "--max-candidates", "4"],
                capture_output=True, text=True, check=True,
            )
            manifest = json.loads(p_prep.stdout)
            self.assertEqual(manifest["mode"], "ablation-prepare")
            self.assertGreaterEqual(len(manifest["candidates"]), 2)
            self.assertGreater(manifest["ablated_all_removed_ratio"], 0.25)
            self.assertTrue((abl_dir / "original.md").is_file())
            self.assertTrue((abl_dir / "ablated_all.md").is_file())
            self.assertTrue((abl_dir / "blind_packet_original.json").is_file())
            self.assertTrue((abl_dir / "blind_packet_ablated.json").is_file())
            # Ensure blind packets leak ZERO ablation wording
            pkt_abl_text = (abl_dir / "blind_packet_ablated.json").read_text(encoding="utf-8")
            self.assertNotIn("ablation", pkt_abl_text.lower())
            self.assertNotIn("注水", pkt_abl_text)
            # Ensure ablated_all.md physically removed the boilerplate lines
            abl_all_text = (abl_dir / "ablated_all.md").read_text(encoding="utf-8")
            self.assertIn("420ms", abl_all_text)
            self.assertLess(len(abl_all_text), len(doc))

            # 2a. ablation-score CLI (batch_compare zero-drop mode)
            res_batch = tmp_p / "results_batch.json"
            res_batch.write_text(json.dumps({
                "question_scores": [
                    {"question_id": "Q1", "orig_score": 1.0, "ablated_score": 1.0, "note": "核心结论完全一致"},
                    {"question_id": "Q2", "orig_score": 1.0, "ablated_score": 1.0, "note": "420ms->115ms 等数据无损"},
                    {"question_id": "Q3", "orig_score": 1.0, "ablated_score": 1.0, "note": "60s 弱一致窗口无损"},
                    {"question_id": "Q4", "orig_score": 1.0, "ablated_score": 1.0, "note": "熔断验收动作无损"},
                ]
            }, ensure_ascii=False), encoding="utf-8")
            verdict_path = tmp_p / "ablation_verdict.json"
            p_score = subprocess.run(
                [sys.executable, str(SCRIPTS / "grader.py"), "ablation-score",
                 "--manifest", str(abl_dir / "ablation_manifest.json"),
                 "--results", str(res_batch), "--out", str(verdict_path)],
                capture_output=True, text=True, check=True,
            )
            verdict = json.loads(p_score.stdout)
            self.assertEqual(verdict["mode"], "ablation-score")
            self.assertEqual(verdict["evaluation_mode"], "batch_compare")
            self.assertTrue(verdict["zero_coverage_drop"])
            self.assertGreater(verdict["confirmed_fluff_ratio"], 0.25)
            self.assertAlmostEqual(verdict["empirical_r_dry_cap"], round(1.0 - verdict["confirmed_fluff_ratio"], 4), places=4)

            # 2b. ablation-score CLI (per_block mode with authoritative chars from manifest)
            first_id = manifest["candidates"][0]["block_id"]
            res_pb = tmp_p / "results_pb.json"
            res_pb.write_text(json.dumps({
                "block_results": [
                    {"block_id": first_id, "zero_coverage_drop": True, "rationale": "纯套话"},
                ]
            }, ensure_ascii=False), encoding="utf-8")
            p_pb = subprocess.run(
                [sys.executable, str(SCRIPTS / "grader.py"), "ablation-score",
                 "--manifest", str(abl_dir / "ablation_manifest.json"),
                 "--results", str(res_pb)],
                capture_output=True, text=True, check=True,
            )
            verdict_pb = json.loads(p_pb.stdout)
            self.assertEqual(verdict_pb["evaluation_mode"], "per_block")
            self.assertEqual(verdict_pb["confirmed_fluff_blocks"], [first_id])
            self.assertEqual(verdict_pb["confirmed_fluff_chars"], manifest["candidates"][0]["chars"])

            # 3. lite-score CLI with --ablation-verdict clamping a generous soft judge (r_dry=0.92, delete_impact=pass)
            soft_probes = [
                {"id": "delete_impact", "verdict": "pass", "finding": "评审手软误判为精炼"},
                {"id": "non_obvious", "verdict": "pass", "finding": "有压测数据", "evidence": ["P99 延迟从 420ms 降至 115ms"]},
                {"id": "boundary_counterexample", "verdict": "pass", "finding": "交代了弱一致窗口"},
                {"id": "reader_bottleneck", "verdict": "pass", "finding": "有下周三动作"},
            ]
            assess_path = tmp_p / "soft_assess.json"
            assess_path.write_text(json.dumps(_base_assessment(soft_probes), ensure_ascii=False), encoding="utf-8")
            html_dir = tmp_p / "html_out"
            p_lite = subprocess.run(
                [sys.executable, str(SCRIPTS / "grader.py"), "lite-score",
                 "--artifact", str(art), "--assessment", str(assess_path),
                 "--ablation-verdict", str(verdict_path),
                 "--title", "反事实抽删测试", "--html-out", str(html_dir)],
                capture_output=True, text=True, check=True,
            )
            lite_out = json.loads(p_lite.stdout)
            vm = lite_out["value_model"]
            self.assertLessEqual(vm["inputs"]["content"]["r_dry"], verdict["empirical_r_dry_cap"] + 1e-6)
            self.assertTrue(vm["probe_audit"]["ablation"]["clamped_r_dry"])
            self.assertGreater(vm["scores"]["P_bloat"], 0)
            html_text = Path(lite_out["html_report"]).read_text(encoding="utf-8")
            self.assertIn("反事实盲测抽删实证", html_text)
            self.assertIn("探针硬封顶已触发", html_text)
            self.assertIn("干货占比", html_text)
            # Zero internal code-variable leakage into user-facing HTML cards
            for leaked in ("content.r_dry", "scores.C_rigor", "readability.E1.lead_hit", "counterfactual_ablation", "dual_rigor_fail"):
                self.assertNotIn(leaked, html_text)

    def test_ablation_denoises_lark_resource_comments_urls_and_handles_zero_candidates(self):
        clean_doc = (
            "# 精炼报告\n\n"
            "<!-- resource {\"type\": \"whiteboard\", \"token\": \"AAA111\"} -->\n\n"
            "<!-- resource {\"type\": \"whiteboard\", \"token\": \"BBB222\"} -->\n\n"
            "→ 深入阅读：[第1章](https://example.com/a/b/c?x=1&y=2) ｜ [第2章](https://example.com/d/e/f?x=3&y=4)\n\n"
            "核心指标：收入 $4.5M（[明细](https://bi.example.com/reports/dataQuery?appId=1024&rid=1)），同比 +12%。\n"
        )
        plan = v2_probes.build_ablation_plan(clean_doc, max_candidates=4, lang="zh")
        self.assertEqual(plan["candidates"], [])
        with tempfile.TemporaryDirectory() as tmp:
            m = v2_probes.prepare_ablation_run(clean_doc, Path(tmp) / "p0", lang="zh")
            v = v2_probes.evaluate_ablation_run(m, {"block_results": []}, lang="zh")
            self.assertEqual(v["evaluation_mode"], "zero_candidates")
            self.assertEqual(v["confirmed_fluff_ratio"], 0.0)
            self.assertEqual(v["empirical_r_dry_cap"], 1.0)

    def test_calibrated_b_convex_fluff_curve_zero_double_counting(self):
        def _eval_dry(r_dry):
            return scoring.compute_value_score(
                cov_req=1.0, r_dry=r_dry, r_claim=1.0, r_numeric=1.0, r_boundary=1.0,
                s_judgment=10.0, s_action=10.0, s_insight=10.0, truth_gate=1.0,
                lead_hit=1.0, roadmap_preview=1.0, heading_nav=1.0,
                r_uniform=1.0, r_coherence=1.0, r_one_job=1.0,
                r_wall=0.0, s_anchor=1.0, s_layout=1.0, s_page=1.0,
                r_example_sub=1.0, s_purity=1.0, r_term=1.0, r_trace=1.0,
            )

        # v3.0 unified Purity Gate (0..41): exact same calibrated convex C curve with C_lean=0, zero double-counting
        # 0%..10% fluff (r_dry >= 0.90): completely free
        for rd in (1.0, 0.94, 0.90):
            s = _eval_dry(rd)
            self.assertEqual(s["C_lean"], 0.0)
            self.assertEqual(s["P_bloat"], 0.0)
            self.assertEqual(s["C"], 100)

        # Unified 3-factor SNR purity retention: C = C_ladder * [C_ladder / (C_ladder + 1.5 * P_bloat)]
        # 10%..35% fluff: smooth SNR retention with zero split points
        s22 = _eval_dry(0.78)  # 22% fluff
        self.assertEqual(s22["C_lean"], 0.0)
        self.assertAlmostEqual(s22["P_bloat"], 5.32, places=1)
        self.assertEqual(s22["C"], 93)

        s35 = _eval_dry(0.65)  # exact 35% mark -> P_bloat = 16.0 -> 100^2 / (100 + 24) = 80.6 -> 81
        self.assertEqual(s35["C_lean"], 0.0)
        self.assertEqual(s35["P_bloat"], 16.0)
        self.assertEqual(s35["C"], 81)

        # >35% fluff: continues smoothly without legacy 41-pt subtraction cap (verified by N=16 OOS blind test)
        s36 = _eval_dry(0.64)  # 36% fluff
        self.assertEqual(s36["C_lean"], 0.0)
        self.assertAlmostEqual(s36["P_bloat"], 16.97, places=1)
        self.assertEqual(s36["C"], 80)

        s50 = _eval_dry(0.50)  # 50% fluff -> 100^2 / (100 + 48.57) = 67.3 -> 67
        self.assertEqual(s50["C_lean"], 0.0)
        self.assertAlmostEqual(s50["P_bloat"], 32.38, places=1)
        self.assertEqual(s50["C"], 67)

        s65 = _eval_dry(0.35)  # 65% fluff -> uncapped P_bloat = 52.23 (>41) -> 100^2 / (100 + 78.35) = 56.1 -> 56
        self.assertEqual(s65["C_lean"], 0.0)
        self.assertAlmostEqual(s65["P_bloat"], 52.23, places=1)
        self.assertEqual(s65["C"], 56)

        s00 = _eval_dry(0.0)   # 100% fluff -> uncapped P_bloat = 109.29 -> 100^2 / (100 + 163.94) = 37.9 -> 38
        self.assertEqual(s00["C_lean"], 0.0)
        self.assertAlmostEqual(s00["P_bloat"], 109.29, places=1)
        self.assertEqual(s00["C"], 38)

    def test_p0_orthogonality_22_metrics_and_r_trace_removed_compat(self):
        # 1. Template omits r_trace (22-metric system)
        tpl = v2_model.template()
        self.assertEqual(set(tpl["readability"]["E4"].keys()), {"r_example_sub", "s_purity", "r_term"})

        # 2. Both omitted r_trace and legacy r_trace produce identical E4 (30/40/30)
        probes = [
            {"id": "delete_impact", "verdict": "pass", "finding": "精炼"},
            {"id": "non_obvious", "verdict": "pass", "finding": "有洞察", "evidence": ["关键数据"]},
            {"id": "boundary_counterexample", "verdict": "pass", "finding": "清楚"},
            {"id": "reader_bottleneck", "verdict": "pass", "finding": "顺畅"},
        ]
        a_new = _base_assessment(probes)
        a_new["readability"]["E4"] = {"r_example_sub": 0.80, "s_purity": 0.90, "r_term": 0.70}
        a_old = _base_assessment(probes)
        a_old["readability"]["E4"] = {"r_example_sub": 0.80, "s_purity": 0.90, "r_term": 0.70, "r_trace": 0.10}

        vm_new = v2_model.evaluate(a_new, _profile_cfg(), scoring, "functional", source_text="关键数据")
        vm_old = v2_model.evaluate(a_old, _profile_cfg(), scoring, "functional", source_text="关键数据")
        self.assertEqual(vm_new["scores"]["E4"], vm_old["scores"]["E4"])
        # 20% * (0.30*0.80 + 0.40*0.90 + 0.30*0.70) = 20 * (0.24 + 0.36 + 0.21) = 16.20
        self.assertAlmostEqual(vm_new["scores"]["E4"], 16.20, places=2)

        # 3. Rendered HTML uses 22-metric ledger and omits r_trace row
        html_str = rt.render_standard_html("22项测试", {"total_chars": 200, "density": {}, "wall_blocks": []}, vm_new, lang="zh")
        self.assertIn("全部 22 项底层指标", html_str)
        self.assertNotIn('"key": "r_trace"', html_str)

    def test_route2_accelerating_accuracy_cap_and_zero_double_counting(self):
        # 1. v2.4.1 Core-Only 5-step proportional-acceleration curve: 100 -> 83 -> 58 -> 37 -> 22 -> 0
        expected_caps = [100, 83, 58, 37, 22, 0]
        caps = [scoring.compute_accuracy_cap(flaws_core=n)[0] for n in range(6)]
        self.assertEqual(caps, expected_caps)
        # 1 core flaw strictly blocks >=85 excellent bar; 2 core flaws strictly drop below 60 passing bar
        self.assertLess(caps[1], 85)
        self.assertLess(caps[2], 60)
        # Relative drop against remaining score strictly accelerates each step (17% -> 30% -> 36% -> 41% -> 100%)
        rel_drops = [(caps[i - 1] - caps[i]) / caps[i - 1] for i in range(1, 6)]
        self.assertTrue(all(rel_drops[i] > rel_drops[i - 1] for i in range(1, len(rel_drops))))

        # 2. Local flaws are excluded from Accuracy Cap (audit-only); fabricated >= 1 fuses directly to 0
        self.assertEqual(scoring.compute_accuracy_cap(flaws_local=1)[:2], (100, 0))
        self.assertEqual(scoring.compute_accuracy_cap(flaws_local=5)[:2], (100, 0))
        self.assertEqual(scoring.compute_accuracy_cap(flaws_core=1, flaws_local=3)[:2], (83, 1))
        self.assertEqual(scoring.compute_accuracy_cap(flaws_core=2, flaws_local=2)[:2], (58, 2))
        self.assertEqual(scoring.compute_accuracy_cap(flaws_fabricated=1)[0], 0)

        # 3. Zero double-counting + local flaw never caps C; fluent high-base hallucination with core flaws locks at cap
        probes = [
            {"id": "delete_impact", "verdict": "pass", "finding": "精炼"},
            {"id": "non_obvious", "verdict": "pass", "finding": "有洞察", "evidence": ["关键数据"]},
            {"id": "boundary_counterexample", "verdict": "pass", "finding": "清楚"},
            {"id": "reader_bottleneck", "verdict": "pass", "finding": "顺畅"},
        ]
        # Case A: modest base + 2 local flaws (via accuracy_flaws) -> Accuracy Cap remains 100 (no cap interference)
        a_local = _base_assessment(probes)
        a_local["content"].pop("truth_gate", None)
        a_local["content"].update({
            "cov_req": 0.70, "r_dry": 0.85, "r_claim": 0.65, "r_numeric": 0.60, "r_boundary": 0.60,
            "s_judgment": 6.5, "s_action": 6.5, "s_insight": 6.5,
            "accuracy_flaws": [
                {"severity": "local", "summary": "单张配图数值与正文冲突"},
                {"severity": "local", "summary": "附录口径笔误"},
            ],
            "accuracy_cap_reason": "无核心硬伤（2 处局部瑕疵已在口径子项扣分）",
        })
        vm_local = v2_model.evaluate(a_local, _profile_cfg(), scoring, "functional", source_text="关键数据")
        self.assertEqual(vm_local["scores"]["accuracy_cap"], 100)
        self.assertEqual(vm_local["scores"]["flaws_core"], 0)
        self.assertEqual(vm_local["scores"]["accuracy_cap_loss"], 0)
        self.assertEqual(vm_local["scores"]["C"], vm_local["scores"]["C_uncapped"])

        # Case B: modest base (below 83) + 1 core flaw (cap 83) -> zero double-counting, still flags truth_gate bottleneck
        a_low = _base_assessment(probes)
        a_low["content"].pop("truth_gate", None)
        a_low["content"].update({
            "cov_req": 0.70, "r_dry": 0.85, "r_claim": 0.65, "r_numeric": 0.60, "r_boundary": 0.60,
            "s_judgment": 6.5, "s_action": 6.5, "s_insight": 6.5,
            "flaws_core": 1, "flaws_fabricated": 0,
            "accuracy_cap_reason": "1 条核心结论与实测数据方向相反",
        })
        vm_low = v2_model.evaluate(a_low, _profile_cfg(), scoring, "functional", source_text="关键数据")
        self.assertEqual(vm_low["scores"]["accuracy_cap"], 83)
        self.assertGreater(vm_low["scores"]["accuracy_cap_loss"], 0)
        self.assertLess(vm_low["scores"]["C"], vm_low["scores"]["C_uncapped"])
        self.assertAlmostEqual(vm_low["scores"]["G_trust"], 0.827, places=2)
        self.assertEqual(vm_low["diagnosis"]["primary"], "truth_gate")

        # Case C: fluent high-base hallucination + 2 core flaws -> smooth trust decay below 60 failing bar
        a_hal = _base_assessment(probes)
        a_hal["cognitive_gain"] = {"baseline_source": "unknown"}
        a_hal["content"].pop("truth_gate", None)
        a_hal["content"].update({
            "cov_req": 0.95, "r_dry": 0.95, "r_claim": 0.85, "r_numeric": 0.85, "r_boundary": 0.85,
            "s_judgment": 9.0, "s_action": 9.0, "s_insight": 8.5,
            "flaws_local": 0, "flaws_core": 2, "flaws_fabricated": 0,
            "accuracy_cap_reason": "2 条核心结论与实测数据方向相反",
        })
        vm_hal = v2_model.evaluate(a_hal, _profile_cfg(), scoring, "functional", source_text="关键数据")
        self.assertGreater(vm_hal["scores"]["C_uncapped"], 85)
        self.assertEqual(vm_hal["scores"]["accuracy_cap"], 58)
        self.assertLessEqual(vm_hal["scores"]["C"], 58)
        self.assertAlmostEqual(vm_hal["scores"]["G_trust"], 0.584, places=2)
        # Fixing the core flaws should be the top ROI lever
        self.assertIn("硬伤封顶", vm_hal["rewrite_roi"][0]["lever"])
        self.assertGreater(vm_hal["rewrite_roi"][0]["delta_v"], 20)

    def test_v243_objective_entry_structure_ledger_anti_halo(self):
        # 1. Exact deterministic derivation from objective binary/ratio ledgers
        res = scoring.compute_entry_structure_ledger(
            entry_ledger={
                "c1_core_conclusion": 1, "c2_action_or_impact": 1, "c3_scope_or_subject": 0,
                "has_section_order": 1, "has_jump_path": 0,
                "headings_total": 4, "headings_informative": 3,
            },
            structure_ledger={
                "parallel_total": 2, "parallel_consistent": 1,
                "coherence_breaks": 2,
                "sections_total": 4, "sections_focused": 3,
            },
            lang="zh",
        )
        self.assertAlmostEqual(res["E1"]["lead_hit"], 0.75, places=4)
        self.assertAlmostEqual(res["E1"]["roadmap_preview"], 0.55, places=4)
        self.assertAlmostEqual(res["E1"]["heading_nav"], 0.75, places=4)
        self.assertAlmostEqual(res["E2"]["r_uniform"], 0.50, places=4)
        self.assertAlmostEqual(res["E2"]["r_coherence"], 0.40, places=4)
        self.assertAlmostEqual(res["E2"]["r_one_job"], 0.75, places=4)
        self.assertIn("3/4 个标题自带信息量", res["notes"]["heading_nav"])
        self.assertIn("2 处显性跨节补丁", res["notes"]["r_coherence"])

        # Edge cases: single heading -> 0.20, 0 parallel groups -> 1.0, >=4 breaks -> 0.0
        edge = scoring.compute_entry_structure_ledger(
            entry_ledger={
                "c1_core_conclusion": 0, "c2_action_or_impact": 0, "c3_scope_or_subject": 0,
                "has_section_order": 0, "has_jump_path": 0,
                "headings_total": 1, "headings_informative": 1,
            },
            structure_ledger={
                "parallel_total": 0, "parallel_consistent": 0,
                "coherence_breaks": 5,
                "sections_total": 0, "sections_focused": 0,
            },
            lang="en",
        )
        self.assertEqual(edge["E1"]["heading_nav"], 0.20)
        self.assertEqual(edge["E2"]["r_uniform"], 1.0)
        self.assertEqual(edge["E2"]["r_coherence"], 0.0)
        self.assertEqual(edge["E2"]["r_one_job"], 1.0)

        # Validation rejects invalid counts and non-binary flags
        with self.assertRaises(ValueError):
            scoring.compute_entry_structure_ledger(entry_ledger={
                "c1_core_conclusion": 2, "c2_action_or_impact": 1, "c3_scope_or_subject": 1,
                "has_section_order": 1, "has_jump_path": 1, "headings_total": 3, "headings_informative": 3,
            })
        with self.assertRaises(ValueError):
            scoring.compute_entry_structure_ledger(entry_ledger={
                "c1_core_conclusion": 1, "c2_action_or_impact": 1, "c3_scope_or_subject": 1,
                "has_section_order": 1, "has_jump_path": 1, "headings_total": 3, "headings_informative": 4,
            })

        # 2. Full evaluate() + HTML render works even when E1/E2 float dicts are omitted (ledger populates them)
        probes = [
            {"id": "delete_impact", "verdict": "pass", "finding": "精炼"},
            {"id": "non_obvious", "verdict": "pass", "finding": "有洞察", "evidence": ["关键数据"]},
            {"id": "boundary_counterexample", "verdict": "pass", "finding": "清楚"},
            {"id": "reader_bottleneck", "verdict": "pass", "finding": "顺畅"},
        ]
        assess = _base_assessment(probes)
        assess["readability"].pop("E1", None)
        assess["readability"].pop("E2", None)
        assess["readability"]["entry_ledger"] = {
            "c1_core_conclusion": 1, "c2_action_or_impact": 1, "c3_scope_or_subject": 1,
            "has_section_order": 1, "has_jump_path": 1, "headings_total": 4, "headings_informative": 4,
        }
        assess["readability"]["structure_ledger"] = {
            "parallel_total": 3, "parallel_consistent": 3, "coherence_breaks": 0,
            "sections_total": 3, "sections_focused": 3,
        }
        vm = v2_model.evaluate(assess, _profile_cfg(), scoring, "functional", source_text="关键数据")
        self.assertEqual(vm["inputs"]["readability"]["E1"], {"lead_hit": 1.0, "roadmap_preview": 1.0, "heading_nav": 1.0})
        self.assertEqual(vm["inputs"]["readability"]["E2"], {"r_uniform": 1.0, "r_coherence": 1.0, "r_one_job": 1.0})
        self.assertAlmostEqual(vm["scores"]["E1"], 28.0, places=2)
        self.assertAlmostEqual(vm["scores"]["E2"], 24.0, places=2)

        html_out = rt.render_standard_html("抗晕轮账本测试", {"total_chars": 500, "density": {}, "wall_blocks": []}, vm, lang="zh")
        self.assertIn("客观账本：4/4 个标题自带信息量", html_out)
        self.assertIn("客观账本：0 处显性跨节补丁/因果硬断层", html_out)

    def test_v244_full_4dim_profile_aware_ledger_and_defect_dedup(self):
        # 1. Full 4-dim ledger derives E1..E4 deterministically even when E1..E4 dicts are omitted
        probes = [
            {"id": "delete_impact", "verdict": "pass", "finding": "精炼"},
            {"id": "non_obvious", "verdict": "pass", "finding": "有洞察", "evidence": ["关键数据"]},
            {"id": "boundary_counterexample", "verdict": "pass", "finding": "清楚"},
            {"id": "reader_bottleneck", "verdict": "pass", "finding": "顺畅"},
        ]
        assess = _base_assessment(probes)
        assess["readability"] = {
            "entry_ledger": {
                "c1_core_conclusion": 1, "c2_action_or_impact": 1, "c3_scope_or_subject": 1,
                "has_section_order": 1, "has_jump_path": 1, "headings_total": 4, "headings_informative": 4,
            },
            "structure_ledger": {
                "parallel_total": 2, "parallel_consistent": 2, "coherence_breaks": 0,
                "sections_total": 3, "sections_focused": 3,
            },
            "layout_ledger": {
                "r_wall": 0.0, "s_anchor": 1.0,
                "first_screen_clean": 1, "tables_compact": 1, "breathing_rhythm": 1, "visual_hierarchy": 1,
                "visuals_total": 2, "visuals_passed": 1,
            },
            "wording_ledger": {
                "bloated_examples": 1, "filler_hits": 2, "jargon_total": 4, "jargon_explained": 2,
            },
            "defect_ledger": [
                {"span": "第3段把全部400字塞成无换行文字墙", "dimension": "E3", "metric": "r_wall", "reason": "文字墙超长"},
                {"span": "从某种审慎辩证的全局维度加以考量", "dimension": "E4", "metric": "s_purity", "reason": "官僚防御套话"},
            ],
        }
        vm = v2_model.evaluate(assess, _profile_cfg(), scoring, "functional", source_text="关键数据")
        self.assertEqual(vm["inputs"]["readability"]["E3"], {"r_wall": 0.0, "s_anchor": 1.0, "s_layout": 1.0, "s_page": 0.5})
        self.assertEqual(vm["inputs"]["readability"]["E4"], {"r_example_sub": 0.65, "s_purity": 0.60, "r_term": 0.50})
        html_out = rt.render_standard_html("全四维账本测试", {"total_chars": 600, "density": {}, "wall_blocks": []}, vm, lang="zh")
        self.assertIn("客观账本：1/2 张图表通过 4 项快检", html_out)
        self.assertIn("客观账本：2 处官僚防御套话/绕弯病句", html_out)

        # 2. Profile-aware adaptation: message exempts multi-heading penalty & formal roadmap
        msg_res = scoring.compute_readability_ledger(
            entry_ledger={"c1_core_conclusion": 1, "c2_action_or_impact": 1, "c3_scope_or_subject": 1, "headings_total": 1, "headings_informative": 1},
            profile="message", lang="zh",
        )
        self.assertEqual(msg_res["E1"], {"lead_hit": 1.0, "roadmap_preview": 1.0, "heading_nav": 1.0})

        # Creative protects vivid imagery/metaphors in wording_ledger
        cre_res = scoring.compute_readability_ledger(
            wording_ledger={"bloated_examples": 3, "filler_hits": 0, "jargon_total": 0, "jargon_explained": 0},
            profile="creative", lang="zh",
        )
        self.assertEqual(cre_res["E4"]["r_example_sub"], 1.0)

        # Literary exempts inverted-pyramid/business ledgers and zeroes r_wall
        lit_res = scoring.compute_readability_ledger(
            entry_ledger={"c1_core_conclusion": 0, "c2_action_or_impact": 0, "c3_scope_or_subject": 0, "has_section_order": 0, "has_jump_path": 0, "headings_total": 1, "headings_informative": 0},
            structure_ledger={"parallel_total": 2, "parallel_consistent": 0, "coherence_breaks": 2, "sections_total": 1, "sections_focused": 0},
            layout_ledger={"r_wall": 0.85, "first_screen_clean": 1, "breathing_rhythm": 1},
            wording_ledger={"bloated_examples": 3, "filler_hits": 4, "jargon_total": 5, "jargon_explained": 0},
            profile="literary", lang="zh",
        )
        self.assertEqual(lit_res["E1"], {})  # semantic opening preserved
        self.assertEqual(lit_res["E2"], {})  # semantic narrative preserved
        self.assertEqual(lit_res["E4"], {})  # semantic voice preserved
        self.assertEqual(lit_res["E3"]["r_wall"], 0.0)  # wall text exempted

        # 3. Defect uniqueness guard rejects blaming the exact/near-identical span across two expression dimensions
        with self.assertRaisesRegex(ValueError, "不得跨表达维度重复归责"):
            scoring.validate_defect_ledger([
                {"span": "第3段把全部400字数据塞成一整块无换行文字墙", "dimension": "E3", "reason": "文字墙过长"},
                {"span": "第3段把全部400字数据塞成一整块无换行文字墙", "dimension": "E2", "reason": "感觉结构乱"},
            ], lang="zh")
        # Near-identical overlapping span (>=80% overlap, >=10 chars) is also caught
        with self.assertRaisesRegex(ValueError, "Duplicate cross-dimension defect"):
            scoring.validate_defect_ledger([
                {"span": "Section 2 merges four customer breakdowns into one wall", "dimension": "E3", "reason": "Dense text wall"},
                {"span": "Section 2 merges four customer breakdowns into one wall.", "dimension": "E1", "reason": "Hard to scan"},
            ], lang="en")


if __name__ == "__main__":
    unittest.main()
