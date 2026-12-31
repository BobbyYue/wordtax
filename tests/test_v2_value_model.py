"""End-to-end tests for The Grader v2.0 Content x Expression value model (Lite & Strict)."""
import argparse
import json
from pathlib import Path
import tempfile
import unittest

from test_grader import Fixture, g


SAMPLE_V2_ASSESSMENT = {
    "content": {
        "cov_req": 0.90,
        "r_dry": 0.70,
        "r_claim": 0.90,
        "r_numeric": 0.83,
        "r_boundary": 0.75,
        "s_judgment": 8.0,
        "s_action": 7.0,
        "s_insight": 7.0,
        "truth_gate": 1.00,
        "truth_gate_reason": "核心事实与数字均与来源对齐，无致命错误。",
    },
    "readability": {
        "E1": {"lead_hit": 0.75, "roadmap_preview": 0.40, "heading_nav": 0.60},
        "E2": {"r_uniform": 0.50, "r_coherence": 0.75, "r_one_job": 0.50},
        "E3": {"r_wall": 0.67, "s_anchor": 0.40, "s_layout": 0.60, "s_page": 0.80},
        "E4": {"r_example_sub": 0.75, "s_purity": 0.75, "r_term": 0.80, "r_trace": 0.60},
    },
    "probes": [
        {"id": "delete_impact", "finding": "第三段背景铺垫可整段删除，不影响结论。"},
        {"id": "non_obvious", "finding": "给出了表达税量化拆解，具备增量洞察。"},
        {"id": "boundary_counterexample", "finding": "缺少样本量边界说明。"},
        {"id": "reader_bottleneck", "finding": "缺少落地排期负责人，读者执行卡在交接步骤。"},
    ],
}


class V2ScannabilityTests(unittest.TestCase):
    def setUp(self):
        self.cfg = g.load(g.ROOT / "config/metrics.json")

    def test_character_weighted_wall_ratio_and_long_list_item(self):
        short_a = "短句一。"
        short_b = "短句二。"
        wall_prose = "这是一个非常长的连续中文段落" * 12  # > 110 chars
        long_bullet = "- " + ("这是一个超长的列表项内容用于测试一百三十字阈值" * 8)  # > 130 chars
        text = f"# 标题\n\n{short_a}\n\n{short_b}\n\n{wall_prose}\n\n{long_bullet}\n"
        res = g.metrics.markdown_scannability(text, self.cfg)
        self.assertEqual(len(res["wall_blocks"]), 2)
        self.assertEqual({w["kind"] for w in res["wall_blocks"]}, {"prose", "list_item"})
        # Character-weighted wall ratio must reflect heavy wall dominance (far above 0.85)
        self.assertGreater(res["r_wall"], 0.85)

    def test_defensive_occurrences_parallel_sublabels_and_examples(self):
        text = (
            "# 方案结论\n\n"
            "**核心结论**：直接上线。\n\n"
            "---\n\n"
            "- **作用**：降低延迟（如 P99 降 20%）。\n"
            "- **代价**：增加 5% 内存。\n\n"
            "- **作用**：提高吞吐。\n"
            "- **代价**：部署复杂度上升。\n\n"
            "这并不能简单说明问题，而且不是偶然波动而是结构瓶颈；不能简单忽略。\n"
        )
        res = g.metrics.markdown_scannability(text, self.cfg)
        self.assertEqual(res["headings"]["count"], 1)
        self.assertEqual(res["headings"]["hr_separators"], 1)
        self.assertEqual(res["parallel_sublabels"]["groups_detected"], 2)
        self.assertEqual(res["parallel_sublabels"]["uniformity_hint"], 1.0)
        self.assertGreaterEqual(res["example_signals"]["count"], 1)
        # "不能简单" appears twice + "不是…而是" appears once => >= 3 occurrences
        self.assertGreaterEqual(res["defensive_hit_count"], 3)
        self.assertIn("不能简单", res["defensive_hits"])
        self.assertGreater(res["defensive_char_ratio"], 0.0)

    def test_frontmatter_and_adjacent_list_not_misclassified_as_prose_wall(self):
        text = (
            "---\n"
            "name: demo\n"
            "description: \"" + ("很长的元数据说明" * 20) + "\"\n"
            "---\n\n"
            "# 标题\n\n"
            "导语一行：\n"
            "1. **步骤一**：执行扫描。\n"
            "2. **步骤二**：输出得分。\n"
        )
        res = g.metrics.markdown_scannability(text, self.cfg)
        self.assertEqual(res["wall_blocks"], [])
        self.assertEqual(res["r_wall"], 0.0)
        self.assertEqual(res["lead_chars"], 5)


class V2ScoringAndLiteCLITests(unittest.TestCase):
    def test_value_formula_and_profile_exemptions(self):
        profiles = g.load(g.ROOT / "config/profiles.json")["profiles"]
        vm_func = g.v2_model.evaluate(SAMPLE_V2_ASSESSMENT, profiles["functional"], g.scoring, "functional")
        self.assertEqual(vm_func["scores"]["C"], 59)
        self.assertEqual(round(vm_func["scores"]["E_linear"]), 60)
        self.assertEqual(vm_func["scores"]["E"], 59)
        self.assertEqual(vm_func["scores"]["V"], 35)
        self.assertEqual(vm_func["scores"]["tax"], 24)
        self.assertIn(vm_func["rewrite_roi"][0]["lever"], ("删去注水消除纯度扣分（注水扣分 → 0）", "统一结构与连贯性", "拆文字墙与优化版面"))

        # Literary exempts wall penalty, so E3 ratio rises even with r_wall=0.67
        vm_lit = g.v2_model.evaluate(SAMPLE_V2_ASSESSMENT, profiles["literary"], g.scoring, "literary")
        self.assertTrue(vm_lit["exemptions"]["exempt_wall_penalty"])
        # Legacy r_anti_wall input remains compatible and yields identical score
        legacy = json.loads(json.dumps(SAMPLE_V2_ASSESSMENT))
        legacy["readability"]["E3"].pop("r_wall")
        legacy["readability"]["E3"]["r_anti_wall"] = 0.33
        vm_legacy = g.v2_model.evaluate(legacy, profiles["functional"], g.scoring, "functional")
        self.assertEqual(vm_legacy["scores"]["V"], vm_func["scores"]["V"])
        self.assertEqual(vm_legacy["inputs"]["readability"]["E3"]["r_wall"], 0.67)
        # Message exempts r_trace
        vm_msg = g.v2_model.evaluate(SAMPLE_V2_ASSESSMENT, profiles["message"], g.scoring, "message")
        self.assertTrue(vm_msg["exemptions"]["exempt_trace"])

    def test_lite_scan_and_lite_score_cli_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            art = root / "draft.md"
            art.write_text("# 标题\n\n**结论**：建议采用方案 B。\n\n详细说明短段。\n", encoding="utf-8")
            scan_out = g.lite_scan(argparse.Namespace(artifact=art, profile="functional"))
            self.assertEqual(scan_out["mode"], "lite-scan")
            self.assertEqual(scan_out["scannability"]["r_wall"], 0.0)
            self.assertEqual(len(scan_out["probes"]), 4)  # v3.0 decision scorecard enables non_obvious for L2 mechanism
            self.assertEqual(scan_out["disabled_probes"], [])

            assess = root / "v2.json"
            assess.write_text(json.dumps(SAMPLE_V2_ASSESSMENT, ensure_ascii=False), encoding="utf-8")
            md_out = root / "lite-report.md"
            html_dir = root / "lite-html"
            score_out = g.lite_score(argparse.Namespace(
                artifact=art, assessment=assess, profile="functional",
                out_md=md_out, html_out=html_dir, title="Lite 诊断测试",
            ))
            self.assertEqual(score_out["value_model"]["scores"]["V"], 41)
            self.assertEqual(score_out["value_model"]["formula_name"], "WordTax 表达税公式")
            self.assertEqual(score_out["value_model"]["diagnosis"]["primary"], "both")
            self.assertTrue(md_out.is_file())
            md_text = md_out.read_text("utf-8")
            self.assertIn("实际得分：`41/100`", md_text)
            self.assertIn("先补核心内容，再改排版", md_text)
            html_file = html_dir / "evaluation.html"
            self.assertTrue(html_file.is_file())
            html_text = html_file.read_text("utf-8")
            self.assertIn("44", html_text)
            self.assertIn("先补核心内容，再改排版", html_text)
            self.assertIn("<svg ", html_text)
            self.assertIn("1. 改稿处方单", html_text)
            self.assertIn("wt-ledger-body", html_text)
            self.assertIn("id=\"probes\"", html_text)
            self.assertIn("id=\"roi\"", html_text)

    def test_bottleneck_diagnosis_distinguishes_content_vs_expression_vs_dual(self):
        d_expr = g.v2_model.diagnose_bottleneck({"C": 80, "E": 60, "V": 48, "tax": 32, "truth_gate": 1.0, "P_bloat": 2.0})
        self.assertEqual(d_expr["primary"], "expression")
        self.assertIn("先降表达税", d_expr["label"])

        d_content = g.v2_model.diagnose_bottleneck({"C": 55, "E": 88, "V": 48, "tax": 7, "truth_gate": 1.0, "P_bloat": 6.0})
        self.assertEqual(d_content["primary"], "content")
        self.assertIn("先补内容缺口", d_content["label"])

        d_both = g.v2_model.diagnose_bottleneck({"C": 58, "E": 55, "V": 32, "tax": 26, "truth_gate": 1.0, "P_bloat": 5.0})
        self.assertEqual(d_both["primary"], "both")
        self.assertIn("先补核心内容", d_both["label"])

        d_strong = g.v2_model.diagnose_bottleneck({"C": 88, "E": 90, "V": 79, "tax": 9, "truth_gate": 1.0, "P_bloat": 0.0})
        self.assertEqual(d_strong["primary"], "both_strong")

        d_gate = g.v2_model.diagnose_bottleneck({"C": 50, "E": 90, "V": 45, "tax": 5, "truth_gate": 0.7, "P_bloat": 0.0})
        self.assertEqual(d_gate["primary"], "truth_gate")


class V2Fixture(Fixture):
    def __init__(self, root, **context):
        self.root = Path(root)
        self.candidate = self.root / "candidate.md"
        self.candidate.write_text("当前暂不发布。回滚演练尚未完成。补齐记录后再评审，日期待定。\n必要解释清楚，可按需查阅。", encoding="utf-8")
        self.source = self.root / "source.txt"
        self.source.write_text("回滚演练未完成，补齐后再评审。日期待定。", encoding="utf-8")
        self.task = {"profile": "functional", "stage": "final", "genre": "测试文稿", "scope": "全文文字",
            "goal": "确认暂不发布且日期待定", "reader_goal": "判断当前发布状态、条件和时间",
            "reader": {"background": "理解业务，不知道项目约定", "language": "zh-CN"},
            "basis": "user", "presentation": "not_applicable", "author_context_ids": ["synthetic-author-context"],
            "scoring_model": "v2", **context,
            "requirements": [{"id": "decision", "question": "当前能否发布，缺什么条件？", "expected": "当前暂不发布，回滚演练未完成", "critical": True, "basis": "supplied_material"},
                             {"id": "date", "question": "日期是否确定？", "expected": "日期待定", "critical": True, "basis": "supplied_material"}],
            "constraints": []}
        self.task_path = self.root / "task.json"
        self.task_path.write_bytes(g.encoded(self.task))
        self.run = self.root / "run"
        self.page = self.root / "page.txt"
        self.page.write_text("SYNTHETIC page evidence")
        self.benchmark = self.root / "approved-reference.md"
        self.benchmark.write_text("当前暂不发布。", encoding="utf-8")
        args = argparse.Namespace(task=self.task_path, artifact=self.candidate, run_dir=self.run,
                                  source=[self.source], original=[], presentation=[], benchmark=[],
                                  scoring_model="v2")
        g.prepare(args)
        self.manifest = g.load(self.run / "manifest.json")
        self.text = (self.run / "artifact.txt").read_text("utf-8")
        self.quote = {"kind": "quote", "start": 0, "end": 7, "quote": self.text[:7]}


class V2StrictPipelineTests(unittest.TestCase):
    def test_strict_v2_full_pipeline_render_and_delivery_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = V2Fixture(tmp)
            # Blind reader packet must remain strictly blind
            free = g.packet(f.run, "reader-free")[0]
            for secret in ("v2_scannability", "v2_probes", "v2_assessment_contract"):
                self.assertNotIn(secret, free)
            # Professional packet receives v2 scannability & probes
            prof_pkt = g.packet(f.run, "professional")[0]
            self.assertIn("v2_scannability", prof_pkt)
            self.assertIn("v2_probes", prof_pkt)

            _, _, verdict = f.reviews()
            # Verdict form includes unresolved v2_assessment template
            v_form = g.load(f.run / "forms/verdict.json")
            self.assertIn("v2_assessment", v_form)
            self.assertIsNone(v_form["v2_assessment"]["content"]["cov_req"])

            # Missing v2_assessment must be blocked
            with self.assertRaisesRegex(g.Blocked, "v2_assessment"):
                g.calculate(f.run, f.manifest, verdict)

            # Supply v2_assessment and finish + verify + render + audit
            verdict["v2_assessment"] = SAMPLE_V2_ASSESSMENT
            verdict.pop("overall_score", None)
            res = g.finish(argparse.Namespace(run=f.run, verdict=f.save("verdict-v2.json", verdict)))
            self.assertEqual(res["verification"], "verified")
            self.assertEqual(res["overall_score"], 41)

            grade = g.load(f.run / "grade.json")
            self.assertEqual(grade["scoring_model"], "v2")
            self.assertEqual(grade["value_model"]["scores"]["C"], 59)
            self.assertEqual(grade["value_model"]["scores"]["E"], 69)
            self.assertEqual(grade["value_model"]["scores"]["V"], 41)

            report_md = (f.run / "report.md").read_text("utf-8")
            self.assertIn("WordTax 表达税公式拆解", report_md)
            self.assertNotIn("## 先改哪里", report_md)
            self.assertIn("先补核心内容，再改排版", report_md)
            self.assertIn("改稿提分优先级", report_md)

            out_html_dir = Path(tmp) / "strict-v2-html"
            rendered = g.render(argparse.Namespace(run=f.run, out_dir=out_html_dir, title="Strict v2 终评报告"))
            html_path = Path(rendered["html"])
            html_content = html_path.read_text("utf-8")
            self.assertIn("41/100", html_content)
            self.assertIn("v2-card-primary", html_content)
            self.assertIn("id=\"probes\"", html_content)
            self.assertIn("id=\"roi\"", html_content)
            self.assertNotIn('class="wt-opening"', html_content)

            # delivery_audit must pass with zero errors
            import importlib.util
            spec = importlib.util.spec_from_file_location("delivery_audit", g.ROOT / "scripts/delivery_audit.py")
            da = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(da)
            audited = da.audit(f.run, html_path)
            self.assertTrue(audited["html_checks"]["verified"], audited["html_checks"]["errors"])

    def test_strict_v2_blocks_truth_gate_one_when_critical_finding_exists(self):
        bad = json.loads(json.dumps(SAMPLE_V2_ASSESSMENT))
        bad["content"]["truth_gate"] = 1.00
        with self.assertRaisesRegex(ValueError, "truth_gate < 1.00"):
            g.v2_model.validate_assessment(bad, critical_failure=True)


class V2LensRoutingTests(unittest.TestCase):
    def test_general_comprehension_activates_lexical_and_modifier_lenses(self):
        zh_text = (
            "关于对于在系统治理方面所进行的幂等性与饕餮效应的深度优化的全面评估已经完成。\n"
            "最终方案已被搁置，需要进一步确认。\n"
        )
        rep = g.v2_lenses.run(
            zh_text, profile="functional", audience="general", scenario="comprehension",
            root=g.ROOT, metrics_mod=g.metrics, ref_sources_mod=g.reference_sources,
        )
        active_ids = {x["id"] for x in rep["active"]}
        self.assertIn("lexical_accessibility", active_ids)
        self.assertIn("modifier_chain_hotspots", active_ids)
        # TGH-3500 should flag rare chars like 饕/餮/幂
        zh_lex = rep["findings"]["lexical_accessibility"]["zh"]
        self.assertGreater(zh_lex["outside_count"], 0)
        self.assertTrue(any(ch in zh_lex["outside_unique"] for ch in ("饕", "餮", "幂")))
        # High modifier nesting must be detected
        self.assertGreaterEqual(rep["findings"]["modifier_chain_hotspots"]["hotspot_count"], 1)

        # Pure English comprehension computes real CMUdict FRE + NGSL outside words
        en_text = "The reconfiguration of distributed synchronization protocols was decided yesterday. Supercalifragilistic mechanisms require careful calibration."
        en_rep = g.v2_lenses.run(
            en_text, profile="functional", audience="esl_or_youth", scenario="comprehension",
            root=g.ROOT, metrics_mod=g.metrics, ref_sources_mod=g.reference_sources,
        )
        lex_en = en_rep["findings"]["lexical_accessibility"]
        self.assertIsNotNone(lex_en["en"])
        self.assertIsNotNone(lex_en["fre"])
        self.assertIn("score", lex_en["fre"])

    def test_expert_suppresses_lexical_and_literary_suppresses_all_tool_lenses(self):
        text = "幂等性方案已被搁置，将进行进一步评审。"
        exp = g.v2_lenses.run(
            text, profile="functional", audience="expert", scenario="decision",
            root=g.ROOT, metrics_mod=g.metrics, ref_sources_mod=g.reference_sources,
        )
        self.assertIn("lexical_accessibility", {x["id"] for x in exp["suppressed"]})
        self.assertIn("responsibility_voice", {x["id"] for x in exp["active"]})
        self.assertGreaterEqual(exp["findings"]["responsibility_voice"]["candidate_count"], 1)

        lit = g.v2_lenses.run(
            text, profile="literary", audience="general", scenario="aesthetic",
            root=g.ROOT, metrics_mod=g.metrics, ref_sources_mod=g.reference_sources,
        )
        self.assertEqual(lit["active"], [])
        self.assertEqual(len(lit["suppressed"]), 3)

    def test_strict_v2_wires_v2_lenses_into_report_html_and_keeps_reader_blind(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = V2Fixture(tmp)
            free = g.packet(f.run, "reader-free")[0]
            self.assertNotIn("v2_lenses", free)
            prof = g.packet(f.run, "professional")[0]
            self.assertIn("v2_lenses", prof)
            _, _, verdict = f.reviews()
            verdict["v2_assessment"] = SAMPLE_V2_ASSESSMENT
            verdict.pop("overall_score", None)
            g.finish(argparse.Namespace(run=f.run, verdict=f.save("verdict-lenses.json", verdict)))
            report_md = (f.run / "report.md").read_text("utf-8")
            self.assertIn("场景 × 读者专科指标路由", report_md)
            rendered = g.render(argparse.Namespace(run=f.run, out_dir=Path(tmp) / "html-out", title="Lens HTML"))
            html_text = Path(rendered["html"]).read_text("utf-8")
            self.assertIn('id="lenses"', html_text)
            import importlib.util
            spec = importlib.util.spec_from_file_location("delivery_audit", g.ROOT / "scripts/delivery_audit.py")
            da = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(da)
            audited = da.audit(f.run, Path(rendered["html"]))
            self.assertTrue(audited["html_checks"]["verified"], audited["html_checks"]["errors"])


class V22DensityStyleBudgetAndDenoiseTests(unittest.TestCase):
    def setUp(self):
        self.cfg = g.load(g.ROOT / "config/metrics.json")

    def test_markup_noise_stripped_from_wall_ratio_and_ngsl(self):
        text = (
            "# 标题\n\n"
            "正文短句参见说明[[1]](https://docs.example.com/docx/SampleDocToken01#block01)。\n\n"
            "<!-- resource {\"type\": \"img\", \"name\": \"contribution.png\", \"src\": \"V6igb29JYoiG47xdkLDlAtQNgsd\", \"caption\": \"长图注内容" + ("测试" * 40) + "\"} -->\n\n"
            "另一段干净的中文短句，仅含一个常用词 AI。\n"
        )
        scan = g.metrics.markdown_scannability(text, self.cfg)
        self.assertEqual(scan["wall_blocks"], [])
        self.assertEqual(scan["r_wall"], 0.0)
        lens = g.v2_lenses.run(
            text, profile="functional", audience="peer", scenario="comprehension",
            root=g.ROOT, metrics_mod=g.metrics, ref_sources_mod=g.reference_sources,
        )
        en = lens["findings"]["lexical_accessibility"]["en"]
        self.assertEqual(en["total_words"], 1)
        self.assertEqual(en["outside_unique"], ["AI"])

    def test_density_probes_flag_heavy_pre_h1_dense_tables_and_fragmented_h2(self):
        long_intro = ("导语说明文字很长" * 20) + "\n\n" + ("再来一段很长的导语和阅读提示" * 16)
        dense_cell = "这是一个在表格单元格里塞了整整一大段超长解释文字并且没有任何短语化拆分的典型反例，读者扫读时非常密非常累人"
        text = (
            f"# 总标题\n\n{long_intro}\n\n"
            "# 01 / 第一章\n\n"
            "## 小节一\n\n短句。\n\n"
            "## 小节二\n\n短句。\n\n"
            "## 小节三\n\n短句。\n\n"
            "## 小节四\n\n短句。\n\n"
            f"| 列一 | 列二 |\n|---|---|\n| {dense_cell} | {dense_cell} |\n| {dense_cell} | 短词 |\n"
        )
        scan = g.metrics.markdown_scannability(text, self.cfg)
        d = scan["density"]
        self.assertTrue(d["pre_h1_over_limit"])
        self.assertGreater(d["pre_h1_chars"], 280)
        self.assertEqual(d["table_count"], 1)
        self.assertGreater(d["table_cell_avg_chars"], 28)
        self.assertGreaterEqual(len(d["dense_table_cells"]), 3)
        self.assertTrue(d["h2_fragmented"])
        self.assertGreaterEqual(len(d["alerts"]), 3)

    def test_lark_ingest_extracts_visual_fingerprint_and_detects_style_regression(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("lark_ingest", g.ROOT / "scripts/lark_ingest.py")
        li = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(li)

        orig_xml = (
            '<title>标题</title>'
            + ''.join(f'<p id="p{i}"><b><span text-color="rgb(36,91,219)">要点{i}</span></b></p><p id="e{i}"></p>' for i in range(12))
            + '<callout id="c1" emoji="💡" background-color="rgb(240,251,239)" border-color="rgb(142,224,133)"><p>提示</p></callout>'
        )
        new_xml = (
            '<title>标题</title>'
            + ''.join(f'<p id="n{i}"><b>要点{i}</b></p>' for i in range(12))
        )
        _, _, orig_info = li.convert(orig_xml)
        _, _, new_info = li.convert(new_xml)
        self.assertEqual(orig_info["visual_fingerprint"]["detail_hint"], "full")
        self.assertEqual(orig_info["visual_fingerprint"]["text_color_spans"]["total"], 12)
        self.assertEqual(orig_info["visual_fingerprint"]["empty_p_spacers"], 12)
        self.assertEqual(new_info["visual_fingerprint"]["text_color_spans"]["total"], 0)

        # Simulate bloated rewrite (+30% chars) + stripped visual styles
        prev_scan = g.metrics.markdown_scannability("# 标题\n\n" + ("这是原稿的紧凑内容句子。" * 40), self.cfg)
        new_scan = g.metrics.markdown_scannability("# 标题\n\n" + ("这是膨胀后的更长修订内容句子。" * 50), self.cfg)
        diff = g.v2_model.compare_revision(
            prev_scan, new_scan,
            prev_scores={"C": 85, "E": 80, "V": 68, "tax": 17},
            new_scores={"C": 90, "E": 85, "V": 77, "tax": 13},
            prev_style=orig_info["visual_fingerprint"],
            new_style=new_info["visual_fingerprint"],
        )
        self.assertTrue(diff["over_word_budget"])
        self.assertTrue(diff["style_regression"])
        self.assertGreaterEqual(len(diff["alerts"]), 3)
        self.assertIsNotNone(diff["v_per_kchar_before"])
        self.assertIsNotNone(diff["v_per_kchar_after"])

    def test_lite_score_cli_revision_diff_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_md = root / "base.md"
            rev_md = root / "rev.md"
            base_md.write_text("# 标题\n\n" + ("原稿紧凑句子，清晰明了。" * 35) + "\n", encoding="utf-8")
            rev_md.write_text("# 标题\n\n" + ("修订后更加精炼的短句。" * 30) + "\n", encoding="utf-8")
            assess = root / "assess.json"
            assess.write_text(json.dumps(SAMPLE_V2_ASSESSMENT, ensure_ascii=False), encoding="utf-8")
            base_score = root / "base_score.json"
            base_score.write_text(json.dumps({"scores": {"C": 60, "E": 44, "V": 26, "tax": 34}}), encoding="utf-8")
            md_out = root / "rev_report.md"
            html_dir = root / "rev_html"
            out = g.lite_score(argparse.Namespace(
                artifact=rev_md, assessment=assess, profile="functional",
                audience="peer", scenario="decision",
                baseline_artifact=base_md, baseline_score=base_score,
                baseline_import=None, current_import=None,
                out_md=md_out, html_out=html_dir, title="v2.2 复评测试",
            ))
            self.assertEqual(out["version"], g.v2_model.MODEL_VERSION)
            self.assertIn("revision_diff", out)
            self.assertFalse(out["revision_diff"]["over_word_budget"])
            self.assertEqual(out["revision_diff"]["score_delta"]["delta_V"], out["value_model"]["scores"]["V"] - 26)
            self.assertGreater(out["revision_diff"]["score_delta"]["delta_V"], 0)
            self.assertIn("修订前后对比与字数预算核查", md_out.read_text("utf-8"))
            html_body = (html_dir / "evaluation.html").read_text("utf-8")
            self.assertIn('id="revision"', html_body)
            self.assertIn("<style>", html_body)
            self.assertNotIn('href="assets/report.css"', html_body)
            # Dual-environment parity: no external CDN, no bare host-only CSS tokens, no :root token collision
            self.assertNotIn("tailwindcss.min.js", html_body)
            self.assertNotIn("https://", html_body)
            for host_var in ("var(--background)", "var(--card)", "var(--primary)", "var(--success)", "var(--accent)"):
                self.assertNotIn(host_var, html_body)
            self.assertNotIn(":root{", html_body)

    def test_lite_score_full_english_output_has_no_chinese_leakage(self):
        import re
        han_re = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]")
        en_assess = {
            "content": {
                "cov_req": 0.90, "r_dry": 0.72, "r_claim": 0.90, "r_numeric": 0.85, "r_boundary": 0.80,
                "s_judgment": 8.0, "s_action": 7.5, "s_insight": 7.5,
                "truth_gate": 1.00, "truth_gate_reason": "All core claims and figures align with source evidence.",
            },
            "readability": {
                "E1": {"lead_hit": 0.75, "roadmap_preview": 0.50, "heading_nav": 0.65},
                "E2": {"r_uniform": 0.60, "r_coherence": 0.75, "r_one_job": 0.65},
                "E3": {"r_wall": 0.40, "s_anchor": 0.50, "s_layout": 0.65, "s_page": 0.80},
                "E4": {"r_example_sub": 0.80, "s_purity": 0.75, "r_term": 0.85, "r_trace": 0.70},
            },
            "probes": [
                {"id": "delete_impact", "finding": "Background paragraph can be trimmed without losing decisions."},
                {"id": "non_obvious", "finding": "Provides concrete Word Tax breakdown beyond generic advice."},
                {"id": "boundary_counterexample", "finding": "Missing rollout threshold for small teams."},
                {"id": "reader_bottleneck", "finding": "Owner for step 3 handoff is unspecified."},
            ],
            "prescriptions": [
                {
                    "title": "Lead with the ship decision",
                    "location": "Opening paragraph",
                    "delta_v": 6,
                    "before": "We should ship the cache layer soon.",
                    "why": "Vague timing forces busy reviewers to hunt for the deadline.",
                    "after": "Decision: Ship the cache layer on Friday to cut p99 latency by 40%.",
                }
            ],
            "visual_checks": [
                {"asset": "Latency Chart", "summary": "Title, ms units, and baseline verified.", "status": "Passed"}
            ],
            "scope_limits": [
                "Static Markdown review only; live browser wrapping not measured."
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prev_md = root / "prev.md"
            curr_md = root / "curr.md"
            prev_md.write_text("# Proposal\n\n" + ("We should ship the cache layer soon. " * 15) + "\n", encoding="utf-8")
            curr_md.write_text("# Proposal\n\n**Decision**: Ship the cache layer on Friday.\n\n- **Impact**: Cuts p99 latency by 40%.\n", encoding="utf-8")
            assess_path = root / "assess_en.json"
            assess_path.write_text(json.dumps(en_assess), encoding="utf-8")
            base_score = root / "base_en.json"
            base_score.write_text(json.dumps({"scores": {"C": 78, "E": 60, "V": 47, "tax": 31}}), encoding="utf-8")
            md_out = root / "report_en.md"
            html_dir = root / "html_en"
            scan_out = g.lite_scan(argparse.Namespace(
                artifact=curr_md, profile="functional", audience="peer", scenario="decision", lang="en",
            ))
            self.assertEqual(scan_out["lang"], "en")
            self.assertEqual(scan_out["profile_label"], "Functional Document")
            self.assertIn("What breaks if we cut this?", scan_out["probes"][0]["question"])

            out = g.lite_score(argparse.Namespace(
                artifact=curr_md, assessment=assess_path, profile="functional",
                audience="peer", scenario="decision", lang="en",
                baseline_artifact=prev_md, baseline_score=base_score,
                baseline_import=None, current_import=None,
                out_md=md_out, html_out=html_dir, title="WordTax English Report",
            ))
            self.assertEqual(out["lang"], "en")
            md_text = md_out.read_text("utf-8")
            html_text = (html_dir / "evaluation.html").read_text("utf-8")
            for needle in ("Final Score", "Content Score", "Readability Rate", "Word Tax", "Text Wall Rate", "Score Gain", "Score per 1k"):
                self.assertIn(needle, md_text)
                self.assertIn(needle, html_text)
            self.assertIn('<html lang="en">', html_text)
            self.assertIn("Full Score Waterfall", html_text)
            self.assertIn("1. Revision &amp; Word Tax Reduction", html_text)
            self.assertIn("Lead with the ship decision", html_text)
            self.assertIn("Latency Chart", html_text)
            self.assertNotIn("https://", html_text)
            self.assertNotIn(":root", html_text)
            # Zero Chinese leakage in English output
            self.assertIsNone(han_re.search(md_text), f"Chinese leaked into EN markdown: {han_re.findall(md_text)[:10]}")
            self.assertIsNone(han_re.search(html_text), f"Chinese leaked into EN HTML: {han_re.findall(html_text)[:10]}")

    def test_revision_anti_double_counting_guardrail(self):
        """Pure rewrites flag Content double-counting when s_insight rises or C sub-metrics over-inflate without new external evidence."""
        prev_scan = {"total_chars": 1000, "density": {"table_chars": 400, "avg_prose_chars": 90.0}}
        new_scan = {"total_chars": 800, "density": {"table_chars": 300, "avg_prose_chars": 60.0}}
        prev_c = {"cov_req": 0.90, "r_dry": 0.76, "r_claim": 0.82, "r_numeric": 0.74, "r_boundary": 0.88,
                  "s_judgment": 7.8, "s_action": 7.6, "s_insight": 8.6}
        # 1. Inflated pure rewrite triggers all 5 alerts (s_insight, cov_req, r_claim, s_judgment, s_action)
        inflated_c = {"cov_req": 0.96, "r_dry": 0.93, "r_claim": 0.91, "r_numeric": 0.94, "r_boundary": 0.94,
                      "s_judgment": 9.0, "s_action": 8.9, "s_insight": 8.8}
        diff_zh = g.v2_model.compare_revision(
            prev_scan, new_scan, prev_content=prev_c, new_content=inflated_c, lang="zh"
        )
        self.assertTrue(diff_zh["content_halo_checked"])
        self.assertTrue(diff_zh["content_halo_risk"])
        self.assertEqual(len(diff_zh["content_halo_warnings"]), 5)
        self.assertTrue(any("启发深度" in w for w in diff_zh["alerts"]))

        diff_en = g.v2_model.compare_revision(
            prev_scan, new_scan, prev_content=prev_c, new_content=inflated_c, lang="en"
        )
        self.assertTrue(diff_en["content_halo_risk"])
        self.assertEqual(len(diff_en["content_halo_warnings"]), 5)
        self.assertTrue(all("Content double-counting alert" in w for w in diff_en["content_halo_warnings"]))

        # 2. Strictly calibrated pure rewrite (locked s_insight, bounded deltas, legitimate r_numeric/r_dry/r_boundary gains) passes
        strict_c = {"cov_req": 0.92, "r_dry": 0.93, "r_claim": 0.86, "r_numeric": 0.94, "r_boundary": 0.94,
                    "s_judgment": 8.3, "s_action": 8.2, "s_insight": 8.6}
        diff_ok = g.v2_model.compare_revision(
            prev_scan, new_scan, prev_content=prev_c, new_content=strict_c, lang="zh"
        )
        self.assertTrue(diff_ok["content_halo_checked"])
        self.assertFalse(diff_ok["content_halo_risk"])
        self.assertEqual(diff_ok["content_halo_warnings"], [])

        # 3. Declaring new_external_evidence=True exempts genuine new-evidence revisions
        diff_ext = g.v2_model.compare_revision(
            prev_scan, new_scan, prev_content=prev_c, new_content=inflated_c,
            new_external_evidence=True, lang="zh"
        )
        self.assertTrue(diff_ext["new_external_evidence"])
        self.assertFalse(diff_ext["content_halo_risk"])
        self.assertEqual(diff_ext["content_halo_warnings"], [])

    def test_dual_track_prescriptions_content_and_expression_zh_and_en(self):
        """Dual-track prescriptions render distinct Content Fix vs Word Tax sections and labels in both zh and en."""
        cfg = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]
        scan = g.metrics.markdown_scannability("# Title\n\nShort summary.\n", g.load(g.ROOT / "config/metrics.json"))
        dual_assess = {
            "content": {
                "cov_req": 0.68, "r_dry": 0.85, "r_claim": 0.65, "r_numeric": 0.60, "r_boundary": 0.70,
                "s_judgment": 7.0, "s_action": 4.0, "s_insight": 8.0, "truth_gate": 1.0, "truth_gate_reason": "OK",
            },
            "readability": {
                "E1": {"lead_hit": 0.70, "roadmap_preview": 0.40, "heading_nav": 0.60},
                "E2": {"r_uniform": 0.60, "r_coherence": 0.60, "r_one_job": 0.65},
                "E3": {"r_wall": 0.15, "s_anchor": 1.0, "s_layout": 0.60, "s_page": 0.50},
                "E4": {"r_example_sub": 0.80, "s_purity": 0.70, "r_term": 0.60, "r_trace": 0.65},
            },
            "probes": [
                {"id": "delete_impact", "question": "Q1", "finding": "F1"},
                {"id": "non_obvious", "question": "Q2", "finding": "F2"},
                {"id": "boundary_counterexample", "question": "Q3", "finding": "F3"},
                {"id": "reader_bottleneck", "question": "Q4", "finding": "F4"},
            ],
            "prescriptions": [
                {
                    "track": "content", "title": "Add Next Steps and EU analysis", "location": "Results",
                    "delta_v": 8.0, "before": "No recommendations.", "why": "Actionability is 4.0/10.",
                    "after": "Add three actions: ① Sales pitch by SOI; ② Expand CLS apps; ③ Audit EU divergence.",
                },
                {
                    "track": "expression", "title": "Fix chart labels", "location": "Charts",
                    "delta_v": 5.0,
                    "before": ["Missing chart titles: readers guess axes.", "Legend clipped: two colors indistinguishable."],
                    "why": "Readers cannot tell sides of y=x.",
                    "after": ["Add explicit titles and units on both axes.", "Use distinct low-saturation colors with full legend labels."],
                },
            ],
        }
        vm_zh = g.v2_model.evaluate(dual_assess, cfg, g.scoring, "functional", require_probes=True, lang="zh")
        vm_en = g.v2_model.evaluate(dual_assess, cfg, g.scoring, "functional", require_probes=True, lang="en")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            g.v2_model.render_standalone_lite_html("双轨测试", scan, vm_zh, root / "zh", "", lang="zh")
            html_zh = (root / "zh" / "evaluation.html").read_text("utf-8")
            md_zh = g.v2_model.format_lite_markdown("双轨测试", scan, vm_zh, lang="zh")
            self.assertIn("一、内容本身修改建议（提内容分", html_zh)
            self.assertIn("二、降表达税修改建议（提读懂率", html_zh)
            self.assertIn("为什么拉低内容分（依据 / 逻辑 / 决策缺口）", html_zh)
            self.assertIn("为什么交了表达税（读者体感）", html_zh)
            self.assertIn('class="wt-rx-why-bar"', html_zh)
            self.assertIn('class="wt-rx-pairs"', html_zh)
            self.assertIn('class="wt-rx-pair-row"', html_zh)
            self.assertIn('class="wt-rx-num wt-rx-num-err">1</span>', html_zh)
            self.assertIn('class="wt-rx-num wt-rx-num-ok">2</span>', html_zh)
            self.assertIn('<ol class="wt-rx-ol">', html_zh)
            self.assertLess(html_zh.index('id="rx-content"'), html_zh.index('id="rx-expression"'))
            self.assertIn("### 一、内容本身修改建议（提内容分）", md_zh)
            self.assertIn("为什么拉低内容分", md_zh)

            g.v2_model.render_standalone_lite_html("Dual Track Test", scan, vm_en, root / "en", "", lang="en")
            html_en = (root / "en" / "evaluation.html").read_text("utf-8")
            md_en = g.v2_model.format_lite_markdown("Dual Track Test", scan, vm_en, lang="en")
            self.assertIn("Content Fixes — Raise Content Score", html_en)
            self.assertIn("Word Tax Fixes — Raise Readability Rate", html_en)
            self.assertIn("Why It Hurts Content Score", html_en)
            self.assertIn("Why It Pays Word Tax", html_en)
            self.assertIn("### Content Fixes (Raise Content Score)", md_en)
            import re
            han_re = re.compile(r"[\u4e00-\u9fff]")
            self.assertIsNone(han_re.search(html_en))
            self.assertIsNone(han_re.search(md_en))

    def test_report_readability_hierarchy_and_english_preview_spacing(self):
        """Verify sticky tabs, filter/collapse toolbar, bottleneck pills, visual bars, human tags, and readable EN previews."""
        cfg = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]
        en_wall_md = "# Title\n\n- " + ("The lower TikTok market share is, the more likely MMP overestimates incremental conversions. " * 3) + "\n"
        en_scan = g.metrics.markdown_scannability(en_wall_md, g.load(g.ROOT / "config/metrics.json"))
        self.assertTrue(en_scan["wall_blocks"])
        self.assertIn("The lower TikTok market share", en_scan["wall_blocks"][0]["preview"])

        assess = {
            "content": {
                "cov_req": 0.65, "r_dry": 0.82, "r_claim": 0.65, "r_numeric": 0.55, "r_boundary": 0.72,
                "s_judgment": 7.0, "s_action": 3.8, "s_insight": 8.2, "truth_gate": 1.0, "truth_gate_reason": "OK",
            },
            "readability": {
                "E1": {"lead_hit": 0.78, "roadmap_preview": 0.35, "heading_nav": 0.58},
                "E2": {"r_uniform": 0.55, "r_coherence": 0.52, "r_one_job": 0.62},
                "E3": {"r_wall": 0.19, "s_anchor": 1.0, "s_layout": 0.54, "s_page": 0.38},
                "E4": {"r_example_sub": 0.78, "s_purity": 0.62, "r_term": 0.54, "r_trace": 0.62},
            },
            "probes": [
                {"id": "delete_impact", "question": "Q1", "finding": "F1"},
                {"id": "non_obvious", "question": "Q2", "finding": "F2"},
                {"id": "boundary_counterexample", "question": "Q3", "finding": "F3"},
                {"id": "reader_bottleneck", "question": "Q4", "finding": "F4"},
            ],
            "prescriptions": [
                {"track": "content", "title": "Add Next Steps", "location": "End", "delta_v": 6.5, "before": "None", "why": "Low action", "after": "Do ① A ② B"},
                {"track": "expression", "title": "Fix chart", "location": "Fig 1", "delta_v": 5.5, "before": "No title", "why": "Hard to read", "after": "Add title"},
            ],
            "visual_checks": [
                {"asset": "Fig 1", "summary": "Missing title; wrong axis", "status": "未通过"},
            ],
        }
        vm_zh = g.v2_model.evaluate(assess, cfg, g.scoring, "functional", require_probes=True, lang="zh")
        vm_en = g.v2_model.evaluate(assess, cfg, g.scoring, "functional", require_probes=True, lang="en")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            g.v2_model.render_standalone_lite_html("可读性测试", en_scan, vm_zh, root / "zh", "", lang="zh")
            html_zh = (root / "zh" / "evaluation.html").read_text("utf-8")
            self.assertIn('id="wt-rx-toggle-all"', html_zh)
            self.assertIn('data-src="bottleneck"', html_zh)
            self.assertIn("wt-val-pill", html_zh)
            self.assertIn("干货纯度", html_zh)
            self.assertIn("超长列表项", html_zh)
            self.assertIn("未通过 1", html_zh)
            self.assertIn("先改哪里", html_zh)
            self.assertIn("第一步改法", html_zh)
            self.assertIn('data-rx-jump="rx-card-1"', html_zh)
            self.assertNotIn("round(clamp(", html_zh)

            assess_en = json.loads(json.dumps(assess))
            assess_en["visual_checks"][0]["status"] = "Failed"
            vm_en = g.v2_model.evaluate(assess_en, cfg, g.scoring, "functional", require_probes=True, lang="en")
            g.v2_model.render_standalone_lite_html("Readability Test", en_scan, vm_en, root / "en", "", lang="en")
            html_en = (root / "en" / "evaluation.html").read_text("utf-8")
            self.assertIn('id="wt-rx-toggle-all"', html_en)
            self.assertIn('data-src="bottleneck"', html_en)
            self.assertIn("Trim Test", html_en)
            self.assertIn("List item", html_en)
            self.assertIn("What to fix first", html_en)
            self.assertIn('data-rx-jump="rx-card-1"', html_en)
            self.assertNotIn("round(clamp(", html_en)
            import re
            self.assertIsNone(re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]").search(html_en))


class OpeningSummaryTests(unittest.TestCase):
    def test_lite_pairs_each_priority_problem_with_its_edit_and_detail_card(self):
        model = g.v2_model
        cfg = g.load(g.ROOT / "config/metrics.json")
        assessment = dict(SAMPLE_V2_ASSESSMENT, prescriptions=[
            {"track": "expression", "title": "改图例", "location": "图 1", "delta_v": 6,
             "problem": "两条线共用图例，读者分不清平台。", "first_edit": "把 iOS 和 AOS 写到各自曲线末端。"},
            {"track": "content", "title": "补上线条件", "location": "开头结论", "delta_v": 5,
             "problem": "结论只写了风险可控，评审者无法决定要不要上线。", "first_edit": "首句写出上线建议，再补放量和回滚条件。"},
            {"track": "content", "title": "补次要注释", "delta_v": 2, "problem": "注释不易找。", "first_edit": "移到表下。"},
        ])
        scan = g.metrics.markdown_scannability("# 上线计划\n\n风险可控。", cfg)
        vm = model.evaluate(assessment, cfg, g.scoring, "functional", lang="zh")
        vm["diagnosis"]["primary"] = "both"
        markdown = model.format_lite_markdown("上线计划", scan, vm)
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            model.render_standalone_lite_html("上线计划", scan, vm, out, "")
            html = (out / "evaluation.html").read_text("utf-8")
        opening = html[html.index('<div class="wt-opening">'):html.index('<div class="wt-grid-4">')]
        self.assertIn("评审者无法决定要不要上线", opening)
        self.assertIn("首句写出上线建议", opening)
        self.assertIn("把 iOS 和 AOS 写到各自曲线末端", opening)
        self.assertNotIn("注释不易找", opening)
        self.assertIn("首句写出上线建议", markdown)
        for card, title in [("rx-card-2", "补上线条件"), ("rx-card-1", "改图例")]:
            self.assertIn(f'href="#{card}"', opening)
            target = html.split(f'id="{card}"', 1)[1].split('class="wt-rx-body"', 1)[0]
            self.assertIn(title, target)

    def test_lite_does_not_lift_an_item_without_a_concrete_edit(self):
        vm = {"prescriptions": [{"title": "补内容", "problem": "缺少上线条件"}]}
        self.assertEqual(g.v2_model.opening_prescriptions(vm), [])

    def test_strict_opening_uses_confirmed_problem_and_recommendation(self):
        findings = [{"id": "F-1", "evidence": [{"quote": "风险可控。"}],
                     "root_cause": "没有明确上线建议。", "recommendation": "首句写清是否建议上线。"}]
        html = g.v2_model.opening_html(g.v2_model.opening_findings(findings))
        self.assertIn("风险可控。", html)
        self.assertIn("没有明确上线建议。", html)
        self.assertIn("首句写清是否建议上线。", html)
        self.assertIn('href="#finding-F-1"', html)

    def test_two_tier_text_fatigue_and_profile_exemptions(self):
        cfg = g.load(g.ROOT / "config/metrics.json")
        # 20 short non-wall paragraphs (~80 chars each = ~1,600 chars) with zero visual relief
        short_para = "这是一段长度完全符合反文字墙要求的短段落，用来测试连续无图表或紧凑表换气时的视觉疲劳检测机制是否准确触发。"
        long_text = "# 主标题\n\n## 第一章 连续纯文本\n\n" + "\n\n".join([short_para] * 30)
        scan_func = g.metrics.markdown_scannability(long_text, cfg, profile="functional")
        self.assertEqual(scan_func["r_wall"], 0.0)
        self.assertTrue(scan_func["density"]["text_fatigue_alert"])
        self.assertIn("第一章 连续纯文本", scan_func["density"]["max_unbroken_text_section"])
        self.assertTrue(any("连续文字疲劳" in a for a in scan_func["density"]["alerts"]))

        # Literary and message profiles are exempt
        scan_lit = g.metrics.markdown_scannability(long_text, cfg, profile="literary")
        self.assertFalse(scan_lit["density"]["text_fatigue_alert"])
        self.assertTrue(scan_lit["density"]["pacing_exempt"])
        scan_msg = g.metrics.markdown_scannability(long_text, cfg, profile="message")
        self.assertFalse(scan_msg["density"]["text_fatigue_alert"])

        # Inserting compact tables every 10 short paras clears Tier-1 alert, while Tier-2 advisory still fires if >2,500 chars with zero charts
        compact_tbl = "| 指标 | 数值 |\n|---|---|\n| 准确率 | 95% |"
        chunked = "# 主标题\n\n## 第一章 有表无图\n\n" + ("\n\n".join([short_para] * 10) + "\n\n" + compact_tbl + "\n\n") * 5
        scan_tbl = g.metrics.markdown_scannability(chunked, cfg, profile="functional")
        self.assertFalse(scan_tbl["density"]["text_fatigue_alert"])
        self.assertTrue(scan_tbl["density"]["visual_gap_advisory"])
        self.assertTrue(any("长文视觉换气建议" in a for a in scan_tbl["density"]["advisories"]))

    def test_smart_first_screen_detection(self):
        cfg = g.load(g.ROOT / "config/metrics.json")
        # 1) Untitled preamble before first section -> pre_h1
        doc_pre = "# 标题\n\n这是一段首章前导语，用于测试无标题导语区。\n\n# 一、正文\n\n正文内容。"
        s_pre = g.metrics.markdown_scannability(doc_pre, cfg)
        self.assertEqual(s_pre["density"]["first_screen_source"], "pre_h1")
        self.assertGreater(s_pre["density"]["first_screen_chars"], 0)
        self.assertFalse(s_pre["density"]["first_screen_over_limit"])

        # 2) Direct into # TLDR -> opening_section (fires alert if >650 chars)
        bloat_tldr = "# 文档标题\n\n# TLDR\n\n" + ("这是一条冗长的摘要内容，用来验证摘要节超长时触发首屏告警。" * 30) + "\n\n# 数据总结\n\n正文。"
        s_tldr = g.metrics.markdown_scannability(bloat_tldr, cfg)
        self.assertEqual(s_tldr["density"]["pre_h1_chars"], 0)
        self.assertEqual(s_tldr["density"]["first_screen_source"], "opening_section")
        self.assertEqual(s_tldr["density"]["first_screen_section"], "TLDR")
        self.assertTrue(s_tldr["density"]["first_screen_over_limit"])
        self.assertTrue(any("开篇摘要节「TLDR」" in a for a in s_tldr["density"]["alerts"]))

        # 3) Direct into non-summary body section -> lead fallback (never 0)
        doc_body = "# 文档标题\n\n# 整体架构设计\n\n架构直接切入核心模块拆解说明。\n\n# 附录\n\n补充。"
        s_body = g.metrics.markdown_scannability(doc_body, cfg)
        self.assertEqual(s_body["density"]["first_screen_source"], "lead")
        self.assertEqual(s_body["density"]["first_screen_chars"], s_body["lead_chars"])
        self.assertGreater(s_body["density"]["first_screen_chars"], 0)

    def test_full_100_to_final_waterfall_closure(self):
        import report_template as rt
        cfg = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]
        for gate in (1.0, 0.70, 0.40):
            assess = {
                "content": {
                    "cov_req": 0.72, "r_dry": 0.75, "r_claim": 0.70, "r_numeric": 0.62, "r_boundary": 0.50,
                    "s_judgment": 7.0, "s_action": 6.0, "s_insight": 7.4, "truth_gate": gate, "truth_gate_reason": "test",
                },
                "readability": {
                    "E1": {"lead_hit": 0.85, "roadmap_preview": 0.45, "heading_nav": 0.75},
                    "E2": {"r_uniform": 0.65, "r_coherence": 0.65, "r_one_job": 0.58},
                    "E3": {"r_wall": 0.13, "s_anchor": 1.0, "s_layout": 0.58, "s_page": 0.52},
                    "E4": {"r_example_sub": 0.78, "s_purity": 0.74, "r_term": 0.72, "r_trace": 0.66},
                },
            }
            vm = g.v2_model.evaluate(assess, cfg, g.scoring, "functional", require_probes=False, lang="zh")
            c_leaks = rt._compute_content_leaks(vm, lang="zh")
            t_leaks = rt._compute_waterfall_leaks(vm, lang="zh")
            s = vm["scores"]
            self.assertAlmostEqual(100.0 - sum(p for _, _, p in c_leaks), float(s["C"]), places=1)
            self.assertAlmostEqual(float(s["C"]) - sum(p for _, p in t_leaks), float(s["V"]), places=1)
            svg = rt._build_waterfall_svg(vm, lang="zh")
            self.assertIn("理论上限", svg)
            self.assertIn("研究价值缺口（需补研究）", svg)
            self.assertIn("当前改稿上限（不动研究）", svg)
            self.assertNotIn("85 优秀发布线", svg)
            self.assertIn("内容分（税前小计）", svg)
            self.assertIn("实际得分", svg)
            if s["accuracy_cap_loss"] > 0:
                self.assertTrue("核心硬伤封顶" in svg or "硬伤封顶锁扣" in svg or "核心硬伤可信度衰减" in svg)
            elif gate < 1.0:
                self.assertEqual(s["C"], s["C_uncapped"])

    def test_rewrite_ceiling_and_research_track_zh_and_en(self):
        cfg = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]
        scan = g.metrics.markdown_scannability("# Title\n\n# TLDR\n\nSummary text.\n", g.load(g.ROOT / "config/metrics.json"))
        assess = {
            "content": {
                "cov_req": 0.72, "r_dry": 0.78, "r_claim": 0.72, "r_numeric": 0.62, "r_boundary": 0.50,
                "s_judgment": 7.0, "s_action": 6.2, "s_insight": 7.4, "truth_gate": 1.0, "truth_gate_reason": "OK",
            },
            "readability": {
                "E1": {"lead_hit": 0.85, "roadmap_preview": 0.45, "heading_nav": 0.76},
                "E2": {"r_uniform": 0.66, "r_coherence": 0.65, "r_one_job": 0.58},
                "E3": {"r_wall": 0.13, "s_anchor": 1.0, "s_layout": 0.58, "s_page": 0.52},
                "E4": {"r_example_sub": 0.78, "s_purity": 0.74, "r_term": 0.72, "r_trace": 0.66},
            },
            "probes": [
                {"id": "delete_impact", "question": "Q1", "finding": "F1"},
                {"id": "non_obvious", "question": "Q2", "finding": "F2"},
                {"id": "boundary_counterexample", "question": "Q3", "finding": "F3"},
                {"id": "reader_bottleneck", "question": "Q4", "finding": "F4"},
            ],
            "prescriptions": [
                {"track": "content", "title": "Fix internal contradiction", "delta_v": 4.5, "before": "Conflict", "why": "Hurts C", "after": "Align"},
                {"track": "expression", "title": "Split giant table", "delta_v": 4.5, "before": "Giant table", "why": "Word tax", "after": "Compact table"},
                {"track": "research", "title": "Add iOS dual-platform validation", "delta_v": 6.0, "before": "Android only", "why": "Needs new data", "after": "Pull iOS top 50"},
            ],
        }
        vm_zh = g.v2_model.evaluate(assess, cfg, g.scoring, "functional", require_probes=True, lang="zh")
        vm_en = g.v2_model.evaluate(assess, cfg, g.scoring, "functional", require_probes=True, lang="en")
        c_meta = vm_zh["ceilings"]
        self.assertTrue(c_meta["has_explicit_research"])
        self.assertEqual(c_meta["rewrite_cap"], vm_zh["scores"]["rewrite_cap"])
        self.assertAlmostEqual(
            vm_zh["scores"]["C_research"] + vm_zh["scores"]["research_gap"],
            vm_zh["scores"]["C_research_max"],
            places=1,
        )
        self.assertLessEqual(vm_zh["scores"]["V"], vm_zh["scores"]["C"])
        self.assertLessEqual(vm_zh["scores"]["C"], c_meta["rewrite_cap"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            g.v2_model.render_standalone_lite_html("上限测试", scan, vm_zh, root / "zh", "", lang="zh")
            html_zh = (root / "zh" / "evaluation.html").read_text("utf-8")
            self.assertIn('class="wt-ceiling-bar"', html_zh)
            self.assertIn("当前改稿上限", html_zh)
            self.assertIn('id="rx-research"', html_zh)
            self.assertIn("只看补充研究", html_zh)
            self.assertIn("需补充的研究内容", html_zh)
            self.assertNotIn("85 优秀发布线", html_zh)

            g.v2_model.render_standalone_lite_html("Ceiling Test", scan, vm_en, root / "en", "", lang="en")
            html_en = (root / "en" / "evaluation.html").read_text("utf-8")
            self.assertIn("Rewrite Ceiling", html_en)
            self.assertIn("Research Value", html_en)
            self.assertIn("Additional Research Needed", html_en)
            self.assertNotIn("85 Publish Bar", html_en)
            import re
            self.assertIsNone(re.search(r"[\u4e00-\u9fff]", html_en))

    def test_p1_layout_calibrated_thresholds_and_plain_callout_non_relief(self):
        cfg = g.load(g.ROOT / "config/metrics.json")
        self.assertEqual(cfg["max_prose_chars_zh"], 125)
        self.assertEqual(cfg["max_table_cell_avg_chars"], 20)
        self.assertEqual(cfg["max_unbroken_text_chars_zh"], 1200)

        # 1) 120-char prose is NOT a text wall (<=125), 130-char prose IS a text wall (>125)
        p120 = "测" * 120
        p130 = "测" * 130
        s120 = g.metrics.markdown_scannability(f"# 标题\n\n{p120}\n", cfg)
        s130 = g.metrics.markdown_scannability(f"# 标题\n\n{p130}\n", cfg)
        self.assertEqual(s120["r_wall"], 0.0)
        self.assertGreater(s130["r_wall"], 0.0)

        # 2) Table avg 18 chars/cell passes (<=20), avg 22 chars/cell triggers dense table alert (>20)
        t18 = "| 列甲 | 列乙 |\n|---|---|\n| " + "甲" * 18 + " | " + "乙" * 18 + " |\n"
        t22 = "| 列甲 | 列乙 |\n|---|---|\n| " + "甲" * 22 + " | " + "乙" * 22 + " |\n"
        st18 = g.metrics.markdown_scannability(f"# 标题\n\n{t18}", cfg)
        st22 = g.metrics.markdown_scannability(f"# 标题\n\n{t22}", cfg)
        self.assertFalse(any("表格文字墙" in a for a in st18["density"]["alerts"]))
        self.assertTrue(any("表格文字墙" in a for a in st22["density"]["alerts"]))

        # 3) Single-line plain blockquote '>' does NOT break continuous plain-text fatigue
        short_para = "这是一段用于测试连续纯文本疲劳的常规短段落，字数控制在六十个字以内，不会触发单段文字墙规则。"
        with_quotes = "# 主标题\n\n## 第一章\n\n" + ("\n\n".join([short_para] * 10) + "\n\n> 单行普通引用块不能当图表换气。\n\n") * 4
        sq = g.metrics.markdown_scannability(with_quotes, cfg, profile="functional")
        self.assertTrue(sq["density"]["text_fatigue_alert"])

    def test_plan_b_bottleneck_tolerance_cap_and_abandonment_curve(self):
        # v3.1.0 Causal F-Pattern Readability checks (replaces Plan B black-box 1.5-power curve)
        # 1) High-quality doc (>=78% nav & visual): zero route gate loss, E stays ~94-95%
        hi = g.scoring.compute_effective_readability(0.96, 0.95, 0.96, 0.94)
        self.assertEqual(hi["E_bottleneck_loss"], 0.0)
        self.assertEqual(hi["E_abandon_loss"], 0.0)
        self.assertGreaterEqual(hi["E"], 94)

        # 2) Balanced moderate drag: partial route gate & skim loss, E lands in ~65-72%
        bal = g.scoring.compute_effective_readability(0.57, 0.82, 0.70, 0.87)
        self.assertGreater(bal["E_bottleneck_loss"], 10.0)
        self.assertGreater(bal["E_abandon_loss"], 5.0)
        self.assertTrue(60 <= bal["E"] <= 72)

        # 3) Single-dimension route collapse (Entry=31%, Layout=96%, Decode~87%):
        #    Serial non-compensable route gate min(0.31/0.78, 0.96/0.78) = 39.7% -> sharp drop (<55%)
        t2 = g.scoring.compute_effective_readability(0.31, 0.83, 0.96, 0.92)
        self.assertEqual(t2["E_min_dim"], "E1")
        self.assertLess(t2["E_route_gate"], 45.0)
        self.assertGreater(t2["E_bottleneck_loss"], 50.0)
        self.assertLess(t2["E"], 55)

        # 4) rank_rewrite_roi automatically ranks the collapsed Entry dimension #1
        res = g.scoring.compute_value_score(
            cov_req=1.0, r_dry=0.95, r_claim=1.0, r_numeric=1.0, r_boundary=1.0,
            s_judgment=10.0, s_action=10.0, s_insight=10.0,
            lead_hit=0.31, roadmap_preview=0.31, heading_nav=0.31,
            r_uniform=0.85, r_coherence=0.85, r_one_job=0.85,
            r_wall=0.0, s_anchor=1.0, s_layout=0.95, s_page=0.95,
            r_example_sub=0.92, s_purity=0.92, r_term=0.92,
        )
        roi = g.scoring.rank_rewrite_roi(res, lang="zh")
        self.assertEqual(roi[0]["lever"], "补齐入口（开头结论与目录跳读）")
        self.assertGreaterEqual(roi[0]["delta_v"], 35)

    def test_scenario_taxonomy_5x22_and_routed_content_weights(self):
        lcfg = g.load(g.ROOT / "config/lenses.json")
        scfg = g.load(g.ROOT / "config/scoring.json")
        sw_cfg = scfg["C_content"]["scenario_weights"]
        # 1) All 5 major scenarios align 100% between config/scoring.json and scripts/scoring.py, and normalized weights sum to 100
        self.assertEqual(set(lcfg["scenarios"].keys()), {"decision", "execution", "comprehension", "persuasion", "aesthetic"})
        self.assertEqual(set(sw_cfg.keys()), set(g.scoring.SCENARIO_SCORECARDS.keys()))
        for scen, card in g.scoring.SCENARIO_SCORECARDS.items():
            cw_default = g.scoring.get_content_weights(scenario=scen)
            self.assertAlmostEqual(sum(cw_default["weights"].values()), 100.0, places=4)
            # Also verify every conditional toggle keeps total strictly 100.0
            for cond_k in card["conditional"]:
                for flag in (True, False):
                    cw_tog = g.scoring.get_content_weights(scenario=scen, conditional_active={cond_k: flag})
                    self.assertAlmostEqual(sum(cw_tog["weights"].values()), 100.0, places=4)
                    self.assertEqual(cw_tog["item_status"][cond_k], "active" if flag else "not_applicable")
            for k, v in card["weights"].items():
                self.assertAlmostEqual(float(sw_cfg[scen][k]), float(v), places=4)

        # 2) Exactly 22 canonical sub-scenarios, every one cleanly referencing valid scenario/profile/audience
        subs = lcfg["sub_scenarios"]
        self.assertEqual(len(subs), 22)
        profiles = g.load(g.ROOT / "config/profiles.json")["profiles"]
        for sid, spec in subs.items():
            self.assertIn(spec["scenario"], lcfg["scenarios"], sid)
            self.assertIn(spec["default_profile"], profiles, sid)
            self.assertIn(spec["default_audience"], lcfg["audiences"], sid)

        # 3) Deterministic sub-scenario routing & conflict rejection
        aud, scen, sub = g.v2_lenses.resolve_context("functional", None, None, lcfg, sub_scenario="delivery_prd_spec")
        self.assertEqual((aud, scen, sub), ("peer", "execution", "delivery_prd_spec"))
        aud2, scen2, sub2 = g.v2_lenses.resolve_context("functional", None, None, lcfg, sub_scenario="proposal_prd")
        self.assertEqual((aud2, scen2, sub2), ("peer", "decision", "proposal_prd"))
        aud3, scen3, sub3 = g.v2_lenses.resolve_context("functional", None, None, lcfg, sub_scenario="tech_rfc_selection")
        self.assertEqual((aud3, scen3, sub3), ("expert", "decision", "tech_rfc_selection"))
        with self.assertRaises(ValueError):
            g.v2_lenses.resolve_context("functional", None, "decision", lcfg, sub_scenario="delivery_prd_spec")

        # 4) High-contrast archetype discrimination
        # Perfect SOP/Detailed PRD (low insight=3, low numeric=50%, high boundary=98%, high action=9.8)
        sop_exec = g.scoring.compute_value_score(
            cov_req=0.95, r_dry=0.94, r_claim=0.90, r_numeric=0.50, r_boundary=0.98,
            s_judgment=8.5, s_action=9.8, s_insight=3.0,
            lead_hit=0.95, roadmap_preview=0.95, heading_nav=0.95,
            r_uniform=0.95, r_coherence=0.95, r_one_job=0.95,
            r_wall=0.0, s_anchor=0.95, s_layout=0.95, s_page=0.95,
            r_example_sub=0.95, s_purity=0.95, r_term=0.95,
            scenario="execution",
        )
        sop_comp = g.scoring.compute_value_score(
            cov_req=0.95, r_dry=0.94, r_claim=0.90, r_numeric=0.50, r_boundary=0.98,
            s_judgment=8.5, s_action=9.8, s_insight=3.0,
            lead_hit=0.95, roadmap_preview=0.95, heading_nav=0.95,
            r_uniform=0.95, r_coherence=0.95, r_one_job=0.95,
            r_wall=0.0, s_anchor=0.95, s_layout=0.95, s_page=0.95,
            r_example_sub=0.95, s_purity=0.95, r_term=0.95,
            scenario="comprehension",
        )
        self.assertGreaterEqual(sop_exec["C"], 92)
        self.assertGreaterEqual(sop_exec["C"] - sop_comp["C"], 15)

        # Perfect Deep-Dive (high insight=9.5, high claim=96%, low action=3.0)
        dd_comp = g.scoring.compute_value_score(
            cov_req=0.95, r_dry=0.94, r_claim=0.96, r_numeric=0.80, r_boundary=0.92,
            s_judgment=8.0, s_action=3.0, s_insight=9.5,
            lead_hit=0.95, roadmap_preview=0.95, heading_nav=0.95,
            r_uniform=0.95, r_coherence=0.95, r_one_job=0.95,
            r_wall=0.0, s_anchor=0.95, s_layout=0.95, s_page=0.95,
            r_example_sub=0.95, s_purity=0.95, r_term=0.95,
            scenario="comprehension",
        )
        dd_exec = g.scoring.compute_value_score(
            cov_req=0.95, r_dry=0.94, r_claim=0.96, r_numeric=0.80, r_boundary=0.92,
            s_judgment=8.0, s_action=3.0, s_insight=9.5,
            lead_hit=0.95, roadmap_preview=0.95, heading_nav=0.95,
            r_uniform=0.95, r_coherence=0.95, r_one_job=0.95,
            r_wall=0.0, s_anchor=0.95, s_layout=0.95, s_page=0.95,
            r_example_sub=0.95, s_purity=0.95, r_term=0.95,
            scenario="execution",
        )
        self.assertGreaterEqual(dd_comp["C"], 91)
        self.assertGreaterEqual(dd_comp["C"] - dd_exec["C"], 14)

        # 5) CLI list-scenarios & v2.4 active-only scorecard behavior (None/omitted N/A items + conditional gating)
        res_ls = g.list_scenarios(argparse.Namespace())
        self.assertEqual(len(res_ls["sub_scenarios"]), 22)
        self.assertEqual(len(res_ls["disambiguation_rules"]), 4)

        # Pure UI PRD (no metrics) -> r_numeric N/A & s_insight N/A; both omitted cleanly without error!
        ui_prd_text = "# 弹窗状态机 PRD\n\n点击提交后进入加载态，超时 3 秒失败弹重试按钮，幂等键防重复提交，验收通过即可发布。\n"
        ui_cond = g.v2_lenses.detect_conditional_items(ui_prd_text, "execution", sub_scenario="delivery_prd_spec")
        self.assertFalse(ui_cond["r_numeric"]["active"])

        # Billing PRD (with metrics/percentages) -> r_numeric auto-activated & normalized to 100!
        bill_prd_text = "# 分账计费 PRD\n\n平台抽成 15%，渠道返点 5%，单笔上限 500 元，日流水超 100 万触发风控阈值。\n"
        bill_cond = g.v2_lenses.detect_conditional_items(bill_prd_text, "execution", sub_scenario="delivery_prd_spec")
        self.assertTrue(bill_cond["r_numeric"]["active"])

        # Omitting disabled fields (s_insight=None, r_numeric=None) and disabled probe (non_obvious) passes validation cleanly!
        clean_exec_assess = {
            "probes": [
                {"id": "delete_impact", "verdict": "pass", "finding": "步骤紧凑无废话"},
                {"id": "boundary_counterexample", "verdict": "pass", "finding": "异常与回滚完备"},
                {"id": "reader_bottleneck", "verdict": "pass", "finding": "研测可直接开发验收"},
            ],
            "content": {
                "cov_req": 0.96, "r_dry": 0.94, "r_claim": 0.92,
                "r_boundary": 0.98, "s_judgment": 8.8, "s_action": 9.8,
                "flaws_local": 0, "flaws_core": 0, "flaws_fabricated": 0,
                "accuracy_cap_reason": "0 条硬伤",
            },
            "readability": {
                "E1": {"lead_hit": 0.95, "roadmap_preview": 0.95, "heading_nav": 0.95},
                "E2": {"r_uniform": 0.95, "r_coherence": 0.95, "r_one_job": 0.95},
                "E3": {"r_wall": 0.0, "s_anchor": 0.95, "s_layout": 0.95, "s_page": 0.95},
                "E4": {"r_example_sub": 0.95, "s_purity": 0.95, "r_term": 0.95},
            },
        }
        vm_ui = g.v2_model.evaluate(
            clean_exec_assess, profiles["functional"], g.scoring, "functional",
            scenario="execution", sub_scenario="delivery_prd_spec", conditional_active=ui_cond,
        )
        self.assertGreaterEqual(vm_ui["scores"]["C"], 95)
        self.assertEqual(vm_ui["scores"]["item_status"]["s_insight"], "not_applicable")
        self.assertEqual(vm_ui["scores"]["item_status"]["r_numeric"], "not_applicable")
        # Render HTML and confirm N/A items do NOT trigger severe-gap errors and show 不适用
        html_ui = g.v2_model.render_standalone_lite_html
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "ui_prd"
            html_ui("UI PRD", {"total_chars": 200, "density": {}, "wall_blocks": []}, vm_ui, out_dir, "", lang="zh")
            h_txt = (out_dir / "evaluation.html").read_text("utf-8")
            self.assertIn("本场景不适用", h_txt)
            self.assertIn("本场景已关闭的探针", h_txt)


class V245CraftAndHeadingGateTests(unittest.TestCase):
    def test_overlong_headings_detected_and_penalized(self):
        cfg = g.load(g.ROOT / "config/metrics.json")
        bloated_md = (
            "# 文档总标题\n\n"
            "## 第一章：这是一个非常非常冗长并且塞满括号与数据的句子型小标题示例\n正文。\n\n"
            "## 第二章：这是第二个超过十八个字并且会在飞书目录被截断的句子型标题\n正文。\n\n"
            "## 第三章：这是第三个塞了数字门槛与完整判断结论的超长小标题演示\n正文。\n\n"
            "## 第四章：这是第四个为了刷信息量把一整句结论都塞进去的小标题\n正文。\n"
        )
        scan = g.metrics.markdown_scannability(bloated_md, cfg)
        self.assertTrue(scan["headings"]["heading_bloat_alert"])
        self.assertEqual(scan["headings"]["overlong_count"], 4)
        self.assertTrue(any("小标题过长" in a for a in scan["density"]["alerts"]))

        # Ledger penalizes overlong sentence-headings so they cannot game heading_nav=1.0
        derived = g.scoring.compute_readability_ledger(
            entry_ledger={
                "c1_core_conclusion": 1, "c2_action_or_impact": 1, "c3_scope_or_subject": 1,
                "has_section_order": 1, "has_jump_path": 1,
                "headings_total": 8, "headings_informative": 8, "overlong_headings": 4,
            },
            profile="functional",
        )
        self.assertLessEqual(derived["E1"]["heading_nav"], 0.80)

    def test_table_craft_fingerprint_and_regression_gate(self):
        import xml.etree.ElementTree as ET
        import lark_ingest

        v1_xml = (
            "<root><title>T</title>"
            "<table><colgroup><col width='120'/><col width='120'/></colgroup>"
            "<thead><tr><th background-color='rgb(240,244,255)' vertical-align='middle'><p align='center'>A</p></th>"
            "<th background-color='rgb(237,249,240)' vertical-align='middle'><p align='center'>B</p></th></tr></thead>"
            "<tbody>"
            + "".join(
                f"<tr><td background-color='rgb(24{i},250,255)' vertical-align='middle'><p align='right'>{i}%</p></td>"
                f"<td background-color='rgb(20{i},220,240)' vertical-align='middle'><p align='right'>{i*10}%</p></td></tr>"
                for i in range(6)
            )
            + "</tbody></table>"
            "<table><colgroup><col width='120'/><col width='120'/></colgroup>"
            "<tbody>"
            + "".join(
                f"<tr><td background-color='rgb(23{i},245,255)' vertical-align='middle'><p align='right'>{i}%</p></td>"
                f"<td background-color='rgb(19{i},215,235)' vertical-align='middle'><p align='right'>{i*5}%</p></td></tr>"
                for i in range(6)
            )
            + "</tbody></table></root>"
        )
        v2_xml = (
            "<root><title>T</title>"
            "<table><colgroup><col width='120'/><col width='120'/></colgroup>"
            "<tbody><tr><td vertical-align='top'><p>1%</p></td><td vertical-align='top'><p>10%</p></td></tr></tbody></table></root>"
        )
        fp1 = lark_ingest.extract_visual_fingerprint(ET.fromstring(v1_xml))
        fp2 = lark_ingest.extract_visual_fingerprint(ET.fromstring(v2_xml))
        self.assertEqual(fp1["table_craft"]["heatmap_tables"], 2)
        self.assertGreaterEqual(fp1["table_craft"]["middle_ratio"], 0.99)
        self.assertGreaterEqual(fp1["table_craft"]["right_cells"], 24)
        self.assertEqual(fp2["table_craft"]["heatmap_tables"], 0)

        diff = g.v2_model.compare_revision(
            {"total_chars": 1000, "headings": {"avg_chars": 6.5, "overlong_count": 0}},
            {"total_chars": 950, "headings": {"avg_chars": 18.0, "overlong_count": 4}},
            prev_style=fp1,
            new_style=fp2,
            lang="zh",
        )
        self.assertTrue(diff["table_craft_regression"])
        self.assertTrue(diff["heading_bloat_regression"])
        self.assertTrue(diff["style_regression"])
        self.assertTrue(any("热力底色" in a for a in diff["alerts"]))
        self.assertTrue(any("小标题冗长退化" in a for a in diff["alerts"]))

    def test_recommend_rewrite_mode_routing(self):
        r_surg = g.v2_model.recommend_rewrite_mode({"C": 78, "E2": 18.5}, {"table_craft": {"heatmap_tables": 4}})
        self.assertEqual(r_surg["mode"], "surgical_patch")
        r_hyb = g.v2_model.recommend_rewrite_mode({"C": 60, "E2": 12.0}, {"table_craft": {"heatmap_tables": 2}})
        self.assertEqual(r_hyb["mode"], "hybrid_section_refactor")
        r_full = g.v2_model.recommend_rewrite_mode({"C": 42, "E2": 10.0}, {"table_craft": {"heatmap_tables": 0}})
        self.assertEqual(r_full["mode"], "full_rewrite")


class V246DeepPrinciplesTests(unittest.TestCase):
    def test_formula_blocks_exempted_from_text_wall(self):
        cfg = g.load(g.ROOT / "config/metrics.json")
        md_with_latex = (
            "# 指标说明\n\n"
            "## 计算公式\n\n"
            r"\begin{aligned}&\text{delta GMV progress ratio}\\[4pt]&=1-\frac{\dfrac{\sum_{\text{用户}}\left|\text{用户 D28 GMV}-\text{用户当前窗口 GMV}\times\frac{\text{App D28 GMV}}{\text{App 当前窗口 GMV}}\right|}{\text{App D28 GMV}}}{\dfrac{\sum_{\text{用户}}\left|\text{用户 D28 GMV}-\text{用户 D7 GMV}\times\frac{\text{App D28 GMV}}{\text{App D7 GMV}}\right|}{\text{App D28 GMV}}}\end{aligned}"
            "\n\n简短结论句。\n"
        )
        scan = g.metrics.markdown_scannability(md_with_latex, cfg)
        self.assertEqual(scan["formula_blocks_exempted"], 1)
        self.assertEqual(len(scan["wall_blocks"]), 0)
        self.assertEqual(scan["r_wall"], 0.0)

    def test_opening_disclaimer_detected_and_penalized_in_entry_ledger(self):
        cfg = g.load(g.ROOT / "config/metrics.json")
        md_cluttered = (
            "# 混变增长空间\n\n"
            "核心结论：优先落地 IAA D7。口径提醒：第 2 章数据分区为 2026-10-20，附录沿用旧版 D0 分母。\n\n"
            "# 正文\n\n正常正文。\n"
        )
        scan = g.metrics.markdown_scannability(md_cluttered, cfg)
        self.assertTrue(scan["density"]["opening_disclaimer_alert"])
        self.assertTrue(any("首屏防御性免责告警" in a for a in scan["density"]["alerts"]))

        derived = g.scoring.compute_readability_ledger(
            entry_ledger={
                "c1_core_conclusion": 1, "c2_action_or_impact": 1, "c3_scope_or_subject": 1,
                "opening_disclaimer_clutter": 1,
                "has_section_order": 1, "has_jump_path": 1,
                "headings_total": 4, "headings_informative": 4,
            },
            profile="functional",
        )
        self.assertAlmostEqual(derived["E1"]["lead_hit"], 0.85, places=4)

    def test_ablation_protects_cognitive_scaffolding(self):
        manifest = {
            "total_chars": 1000,
            "ablated_all_removed_chars": 200,
            "candidates": [
                {"block_id": "b1", "chars": 120},
                {"block_id": "b2", "chars": 80},
            ],
        }
        # batch_compare: comprehension_drop blocks fluff confirmation even if avg coverage drop is 0
        v_batch = g.v2_probes.evaluate_ablation_run(manifest, {
            "question_scores": [
                {"question_id": "q1", "orig_score": 1.0, "ablated_score": 1.0, "comprehension_drop": True}
            ]
        })
        self.assertFalse(v_batch["zero_coverage_drop"])
        self.assertTrue(v_batch["scaffolding_protected"])
        self.assertEqual(v_batch["confirmed_fluff_chars"], 0)

        # per_block: b1 is cognitive scaffolding (protected), b2 is real fluff
        v_per = g.v2_probes.evaluate_ablation_run(manifest, {
            "block_results": [
                {"block_id": "b1", "zero_coverage_drop": True, "is_cognitive_scaffolding": True},
                {"block_id": "b2", "zero_coverage_drop": True},
            ]
        })
        self.assertEqual(v_per["confirmed_fluff_blocks"], ["b2"])
        self.assertEqual(v_per["protected_scaffolding_blocks"], ["b1"])
        self.assertEqual(v_per["confirmed_fluff_chars"], 80)

    def test_sheet_loss_and_toc_auto_numbering_gates(self):
        import xml.etree.ElementTree as ET
        import lark_ingest

        v1_xml = (
            "<root><title>T</title><h1>一</h1><h2>二</h2><h3>三</h3>"
            "<sheet sheet-id='s1' token='tk'/><sheet sheet-id='s2' token='tk'/>"
            "<sheet sheet-id='s3' token='tk'/><sheet sheet-id='s4' token='tk'/></root>"
        )
        v2_xml = (
            "<root><title>T</title><h1 seq='auto'>一</h1><h2 seq='auto'>二</h2>"
            "<h3 seq='auto'>三</h3><h4 seq='auto'>四</h4></root>"
        )
        fp1 = lark_ingest.extract_visual_fingerprint(ET.fromstring(v1_xml))
        fp2 = lark_ingest.extract_visual_fingerprint(ET.fromstring(v2_xml))
        self.assertEqual(fp1["embedded_assets"]["sheet_count"], 4)
        self.assertEqual(fp2["embedded_assets"]["sheet_count"], 0)
        self.assertEqual(fp2["embedded_assets"]["deep_auto_numbered_headings"], 2)

        diff = g.v2_model.compare_revision(
            {"total_chars": 1000}, {"total_chars": 900},
            prev_style=fp1, new_style=fp2, lang="zh",
        )
        self.assertTrue(diff["sheet_loss_regression"])
        self.assertTrue(diff["toc_numbering_regression"])
        self.assertTrue(any("内嵌电子表格流失" in a for a in diff["alerts"]))
        self.assertTrue(any("飞书目录序号臃肿" in a for a in diff["alerts"]))

    def test_v247_cite_html5_ingest_and_rewrite_mode_html_rendering(self):
        import xml.etree.ElementTree as ET
        import lark_ingest

        v1_xml = (
            "<root><title>T</title><p>校验客户明细："
            "<cite doc-id='DocABC' title='AppList明细' type='doc'/></p>"
            "<html5-block id='h5_1' alt='交互对比卡片'/></root>"
        )
        v2_xml = "<root><title>T</title><p>校验客户明细：已改写</p></root>"
        text, _, meta1 = lark_ingest.convert(v1_xml)
        self.assertIn("[@AppList明细](lark://doc/DocABC)", text)
        self.assertIn('"type": "html5-block"', text)
        self.assertEqual(meta1["visual_fingerprint"]["embedded_assets"]["html5_count"], 1)
        self.assertEqual(meta1["visual_fingerprint"]["embedded_assets"]["cite_count"], 1)

        fp2 = lark_ingest.extract_visual_fingerprint(ET.fromstring(v2_xml))
        diff = g.v2_model.compare_revision(
            {"total_chars": 1000},
            {"total_chars": 950, "density": {"opening_disclaimer_alert": True}},
            prev_style=meta1["visual_fingerprint"], new_style=fp2, lang="zh",
        )
        self.assertTrue(diff["html5_loss_regression"])
        self.assertTrue(diff["opening_disclaimer_alert"])
        self.assertTrue(any("HTML5" in a for a in diff["alerts"]))
        self.assertTrue(any("防御性免责" in a for a in diff["alerts"]))

        # Verify rewrite_mode & anti-regression gate pills render in HTML template
        prof = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]
        vm = g.v2_model.evaluate(SAMPLE_V2_ASSESSMENT, prof, g.scoring, "functional", lang="zh")
        vm["rewrite_mode"] = g.v2_model.recommend_rewrite_mode(vm["scores"], lang="zh")
        scan = g.metrics.markdown_scannability("# T\n\n正文内容。\n", g.load(g.ROOT / "config/metrics.json"))
        with tempfile.TemporaryDirectory() as td:
            html_base = g.v2_model.render_standalone_lite_html(
                "Base", scan, vm, Path(td) / "base", g.render_report.CSS, lang="zh"
            )
            base_text = Path(html_base["html"]).read_text("utf-8")
            self.assertIn("建议改稿策略路由", base_text)
            self.assertIn("WordTax v" + g.v2_model.MODEL_VERSION, base_text)

            html_rev = g.v2_model.render_standalone_lite_html(
                "Rev", scan, vm, Path(td) / "rev", g.render_report.CSS, revision_diff=diff, lang="zh"
            )
            rev_text = Path(html_rev["html"]).read_text("utf-8")
            self.assertIn("内嵌表/交互件", rev_text)
            self.assertIn("首屏零免责", rev_text)
            self.assertIn("表格工艺", rev_text)

    def test_surgical_target_separates_ore_from_packaged_draft(self):
        # Ore draft: high content (~92) x low readability (~60%) -> high surgical_gain
        ore = g.scoring.compute_value_score(
            cov_req=0.95, r_dry=0.92, r_claim=0.92, r_numeric=0.92, r_boundary=0.90,
            s_judgment=9.0, s_action=9.0, s_insight=9.0,
            lead_hit=0.50, roadmap_preview=0.50, heading_nav=0.60,
            r_uniform=0.70, r_coherence=0.70, r_one_job=0.70,
            r_wall=0.40, s_anchor=0.70, s_layout=0.50, s_page=0.80,
            r_example_sub=0.80, s_purity=0.75, r_term=0.65,
            scenario="decision",
        )
        # Packaged draft: low content (~60) x high readability (~92%) -> near-zero surgical_gain
        pkg = g.scoring.compute_value_score(
            cov_req=0.55, r_dry=0.82, r_claim=0.50, r_numeric=0.55, r_boundary=0.50,
            s_judgment=6.0, s_action=5.0, s_insight=5.0,
            lead_hit=1.0, roadmap_preview=1.0, heading_nav=0.95,
            r_uniform=0.95, r_coherence=0.95, r_one_job=0.95,
            r_wall=0.05, s_anchor=1.0, s_layout=0.95, s_page=1.0,
            r_example_sub=0.95, s_purity=0.95, r_term=0.95,
            scenario="decision",
        )
        self.assertEqual(ore["surgical_target"], max(ore["V"], round(ore["C"] * 0.92)))
        self.assertGreaterEqual(ore["surgical_gain"], 20)
        self.assertLessEqual(pkg["surgical_gain"], 3)

        # Verify both zh and en HTML rendering (zero Chinese leakage in en)
        prof = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]
        vm_zh = g.v2_model.evaluate(SAMPLE_V2_ASSESSMENT, prof, g.scoring, "functional", lang="zh")
        vm_en = g.v2_model.evaluate(SAMPLE_V2_ASSESSMENT, prof, g.scoring, "functional", lang="en")
        scan = g.metrics.markdown_scannability("# Title\n\nBody text.\n", g.load(g.ROOT / "config/metrics.json"))
        with tempfile.TemporaryDirectory() as td:
            h_zh = Path(g.v2_model.render_standalone_lite_html("ZH", scan, vm_zh, Path(td) / "zh", g.render_report.CSS, lang="zh")["html"]).read_text("utf-8")
            h_en = Path(g.v2_model.render_standalone_lite_html("EN", scan, vm_en, Path(td) / "en", g.render_report.CSS, lang="en")["html"]).read_text("utf-8")
            self.assertIn("手术可达", h_zh)
            self.assertIn("Surgical Target", h_en)
            self.assertNotIn("手术可达", h_en)


if __name__ == "__main__":
    unittest.main()
