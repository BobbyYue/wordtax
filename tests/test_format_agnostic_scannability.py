"""Unit tests for format-agnostic scannability and equivalent-length smooth short-doc handling.

Covers:
1. Plain-text Chinese/English structural recognition (PDF single-newline paragraphing, '•' bullets
   with wrapped continuations, standalone headings, official '一、' headings, space-numbered SOP
   headings '1 开机', and left-edge colon anchors).
2. 80-col English hard-wrapped RFC prose: 40-word 4-line wrapped paragraph is NOT falsely flagged
   as a text wall, while 75-word wrapped paragraph IS still flagged.
3. Equivalent EN/ZH length units (1 CJK = 1.0, 1 EN word = 1.6) and smooth short-doc transition
   (<=350 exempt -> 1.0, 350..700 linear ramp, >=700 -> full long-doc scrutiny).
4. Anti-Goodhart safeguards:
   - Long flat plain-text wall (>=700 equiv. units, ZH or EN) still scores f_left_edge=0.0, s_anchor=0.0.
   - Slapping a heading above a single giant prose wall does NOT earn structural anchor credit.
   - Over-bolded Markdown (rho_bold > 0.28) still gets penalized.
5. Bold-free clean Markdown engineering doc (headings + bullets + tables, zero **bold**) earns
   structural anchor credit without forcing artificial **bold** markup.
6. Short-doc E1 exemption & smooth 350..700 transition in scoring.compute_readability_ledger and
   end-to-end v2_model.evaluate().
"""
import unittest

from test_v2_value_model import g


class FormatAgnosticScannabilityTests(unittest.TestCase):
    def setUp(self):
        self.cfg = g.load(g.ROOT / "config/metrics.json")
        self.profiles = g.load(g.ROOT / "config/profiles.json")["profiles"]

    def test_plain_text_pdf_single_newline_headings_and_bullets(self):
        pdf_text = (
            "某公司公布 2024 年第四季度财务业绩\n"
            "中国杭州，2025 年 2 月 20 日——某科技公司今天公布截至 2024 年 12 月 31 日的第四季度财务业绩。\n"
            "2024 年第四季度主要财务业绩\n"
            "• 净收入为人民币 271 亿元，同比增加 7.0%。\n"
            "• 游戏及相关增值服务净收入为人民币 209 亿元，同比\n"
            "增加 9.6%。\n"
            "• 毛利润为人民币 168 亿元，同比增加 27.0%。\n"
            "净收入\n"
            "2024 年第四季度净收入为人民币 271 亿元，上一季度和去年同期分别为人民币\n"
            "273 亿元和人民币 254 亿元。\n"
            "毛利润\n"
            "2024 年第四季度毛利润为人民币 168 亿元，同比增长主要来自自研产品。\n"
            "营业费用\n"
            "2024 年第四季度营业费用合计为人民币 100 亿元，同比增长 13.0%。\n"
        )
        scan = g.metrics.markdown_scannability(pdf_text, self.cfg, profile="functional")
        self.assertEqual(scan["format_mode"], "plain_text")
        self.assertEqual(scan["r_wall"], 0.0)
        self.assertLess(scan["lead_chars"], 100)
        self.assertGreaterEqual(scan["headings"]["count"], 4)
        self.assertIn("净收入", scan["headings"]["titles"])
        self.assertIn("毛利润", scan["headings"]["titles"])
        self.assertGreaterEqual(scan["f_left_edge"], 0.85)
        self.assertGreaterEqual(scan["s_anchor"], 0.85)

    def test_plain_text_sop_space_numbered_headings_and_colon_anchors(self):
        sop_text = (
            "日立扫描电镜操作规范\n\n"
            "1 开机\n"
            "开形貌电脑：打开循环水并按下电源键。\n"
            "开能谱电脑：按下主机背后开关并启动软件。\n\n"
            "2 制样\n"
            "平面台选择：常规表面观察选长柱样品台。\n"
            "导电胶选择：粉末样品用红色导电胶，块体用蓝色。\n\n"
            "3 镀金\n"
            "开机：依次打开电源开关并确认真空读数。\n"
            "关机：抽真空至指定值后关闭挡板与电源。\n\n"
            "4 进样\n"
            "高度校准：调节螺母使样品台低于测高仪一到两毫米。\n"
            "表面清理：用洗耳球向四周轻吹去除浮尘。\n"
        )
        # Repeat sections conceptually or test directly: >= 180 chars with plain headings + colon anchors
        scan = g.metrics.markdown_scannability(sop_text, self.cfg, profile="functional")
        self.assertEqual(scan["format_mode"], "plain_text")
        self.assertGreaterEqual(scan["headings"]["count"], 4)
        self.assertIn("1 开机", scan["headings"]["titles"])
        self.assertIn("3 镀金", scan["headings"]["titles"])
        self.assertGreaterEqual(scan["f_left_edge"], 0.90)
        self.assertGreaterEqual(scan["s_anchor"], 0.90)

    def test_plain_text_official_chinese_numbered_headings(self):
        policy_text = (
            "某市供应链金融实施方案\n\n"
            "一、明确支持重点\n\n"
            "各行业主管部门梳理核心企业与中小微企业白名单，推动金融机构按链授信。\n\n"
            "二、加强金融科技支撑\n\n"
            "推动应收账款融资平台对接，探索在线保理与全流程风控监控。\n\n"
            "三、强化风险防控\n\n"
            "严格审核交易真实性，防范虚假仓单与重复质押风险。\n"
        )
        scan = g.metrics.markdown_scannability(policy_text, self.cfg, profile="functional")
        self.assertEqual(scan["format_mode"], "plain_text")
        self.assertIn("一、明确支持重点", scan["headings"]["titles"])
        self.assertIn("三、强化风险防控", scan["headings"]["titles"])
        self.assertGreaterEqual(scan["f_left_edge"], 0.90)

    def test_english_80col_hard_wrapped_rfc_prose_vs_true_long_wall(self):
        # 40 words hard-wrapped at ~70 cols across 4 lines -> NOT a wall
        wrapped_short = (
            "Section 1: Overview\n\n"
            "This specification defines a standard mechanism for asynchronous task\n"
            "cancellation across worker pools. When a parent scope terminates early,\n"
            "every active child receives a deterministic signal before cleanup runs\n"
            "to release file handles cleanly.\n"
        )
        scan_short = g.metrics.markdown_scannability(wrapped_short, self.cfg, profile="functional")
        self.assertEqual(scan_short["r_wall"], 0.0)
        self.assertIn("Section 1: Overview", scan_short["headings"]["titles"])

        # 102 words hard-wrapped at ~70 cols across 9 lines -> STILL flagged as wall (> 85 words)
        wrapped_long = (
            "Section 1: Overview\n\n"
            "This specification defines a standard mechanism for asynchronous task\n"
            "cancellation across worker pools in distributed services. When a parent\n"
            "scope terminates early because of a timeout or upstream abort, every\n"
            "active child receives a deterministic signal before cleanup handlers\n"
            "execute to release sockets, file handles, memory buffers, and database\n"
            "locks cleanly without leaking resources or corrupting shared state\n"
            "during high concurrency failovers across multiple availability zones.\n"
            "Furthermore, downstream queues must drain pending acknowledgments and\n"
            "emit structured telemetry records before the supervisor marks the job\n"
            "complete for audit inspection.\n\n"
            "Section 2: Scope\n\n"
            "Applies to all production worker pools.\n"
        )
        scan_long = g.metrics.markdown_scannability(wrapped_long, self.cfg, profile="functional")
        self.assertGreater(scan_long["r_wall"], 0.80)

    def test_equivalent_units_and_smooth_short_doc_transition_with_anti_goodhart(self):
        # 1) ~95-word concise English Q&A (~560 raw chars, ~152 equiv. units <= 350) -> exempt (1.0)
        en_qa = (
            'Syntactically speaking, in both sentences "they" could refer back to either '
            "the authorities or the demonstrators as the antecedent. However, based on the "
            "semantics of the sentence, there is a more likely antecedent in either case. "
            'In sentence (a), "they" likely refers to the authorities, because it makes '
            "little sense for the demonstrators to fear violence and for that to cause "
            'the authorities to deny authorization. In sentence (b), "they" probably '
            "refers to the demonstrators, because belligerent demonstrators are a typical "
            "reason to deny authorization."
        )
        scan_qa = g.metrics.markdown_scannability(en_qa, self.cfg, profile="functional")
        self.assertTrue(scan_qa["short_doc_exempt"])
        self.assertLess(scan_qa["effective_units"], 350.0)
        self.assertEqual(scan_qa["f_left_edge"], 1.0)
        self.assertEqual(scan_qa["s_anchor"], 1.0)

        # 2) Mid-length flat Chinese prose (~525 chars, inside 350..700 ramp) -> smooth (~0.50), no binary cliff
        mid_para = "这是一个没有任何标题和列表的平铺中文段落，用来检验等效字数在三百五到七百之间的平滑过渡区间。"
        # 45 chars per para * 11 = ~495 chars across blank-line paragraphs (no headings, no bullets, no colons)
        mid_flat = "\n\n".join([mid_para] * 11)
        scan_mid = g.metrics.markdown_scannability(mid_flat, self.cfg, profile="functional")
        self.assertGreater(scan_mid["effective_units"], 350.0)
        self.assertLess(scan_mid["effective_units"], 700.0)
        self.assertGreater(scan_mid["f_left_edge"], 0.25)
        self.assertLess(scan_mid["f_left_edge"], 0.75)
        self.assertGreater(scan_mid["s_anchor"], 0.25)
        self.assertLess(scan_mid["s_anchor"], 0.75)

        # 3) Anti-Goodhart: Long flat plain-text wall (>= 700 equiv. units) MUST still get 0.0
        long_flat_zh = "\n\n".join([mid_para] * 20)
        scan_flat_zh = g.metrics.markdown_scannability(long_flat_zh, self.cfg, profile="functional")
        self.assertGreaterEqual(scan_flat_zh["effective_units"], 700.0)
        self.assertEqual(scan_flat_zh["f_left_edge"], 0.0)
        self.assertEqual(scan_flat_zh["s_anchor"], 0.0)

        # 4) Anti-Goodhart: Long flat English prose (>= 460 words -> >= 736 equiv. units) MUST get 0.0
        en_sent = "Systems operating under heavy load gradually accumulate queue latency across worker threads. "
        long_flat_en = "\n\n".join([en_sent * 4] * 10)  # ~480 words -> ~768 equiv. units
        scan_flat_en = g.metrics.markdown_scannability(long_flat_en, self.cfg, profile="functional")
        self.assertGreaterEqual(scan_flat_en["effective_units"], 700.0)
        self.assertEqual(scan_flat_en["f_left_edge"], 0.0)
        self.assertEqual(scan_flat_en["s_anchor"], 0.0)

        # 5) Anti-Goodhart: Slapping H2 above one giant 900-char wall must NOT earn structural s_anchor
        giant_wall = "## 唯一章节\n\n" + ("这是一段超过九百字不换行也不拆分的超级大文字墙用于测试防刷分底线机制。" * 28)
        scan_gw = g.metrics.markdown_scannability(giant_wall, self.cfg, profile="functional")
        self.assertEqual(scan_gw["r_wall"], 1.0)
        self.assertEqual(scan_gw["s_anchor"], 0.0)

    def test_bold_free_clean_markdown_gets_structural_anchor_credit_and_overbold_still_penalized(self):
        # Clean engineering postmortem in Markdown with H2s, bullets, table, zero **bold**
        clean_md = (
            "# Incident Postmortem\n\n"
            "## Summary\n\n"
            "A configuration change caused a 14-minute outage across edge proxies.\n\n"
            "## Timeline\n\n"
            "| Time (UTC) | Event |\n|---|---|\n| 11:20 | Config pushed |\n| 11:34 | Rollback done |\n\n"
            "## Root Cause\n\n"
            "- Feature file exceeded the 200-entry static limit.\n"
            "- Parser panicked instead of falling back to the cached bundle.\n"
            "- Health checks retried every 5 seconds and amplified CPU load.\n\n"
            "## Follow-up Actions\n\n"
            "- Enforce hard schema size limits in CI before rollout.\n"
            "- Add graceful fallback when config parsing fails.\n"
        ) * 8
        scan_clean = g.metrics.markdown_scannability(clean_md, self.cfg, profile="functional")
        self.assertEqual(scan_clean["format_mode"], "markdown")
        self.assertGreaterEqual(scan_clean["effective_units"], 700.0)
        self.assertEqual(scan_clean["rho_bold"], 0.0)
        self.assertGreaterEqual(scan_clean["s_anchor"], 0.65)
        self.assertLessEqual(scan_clean["s_anchor"], 0.85)

        # Over-bolded Markdown (rho_bold > 0.28) MUST still be penalized
        overbold_md = "# 标题\n\n" + ("**整段几乎全部都是加粗文字没有任何留白和重点区分的过度加粗文本。**\n\n" * 15)
        scan_ob = g.metrics.markdown_scannability(overbold_md, self.cfg, profile="functional")
        self.assertGreater(scan_ob["rho_bold"], 0.80)
        self.assertLess(scan_ob["s_anchor"], 0.25)

    def test_short_doc_e1_exemption_and_smooth_ramp_in_ledger_and_evaluate(self):
        base_entry = {
            "c1_core_conclusion": 1, "c2_action_or_impact": 1, "c3_scope_or_subject": 1,
            "has_section_order": 0, "has_jump_path": 0,
            "headings_total": 1, "headings_informative": 0,
        }
        # 1) Short functional doc (<=350 equiv. units) exempts formal roadmap & multi-heading penalty
        short_res = g.scoring.compute_readability_ledger(
            entry_ledger=base_entry, profile="functional", lang="en", effective_units=160.0
        )
        self.assertEqual(short_res["E1"]["roadmap_preview"], 1.0)
        self.assertEqual(short_res["E1"]["heading_nav"], 1.0)
        self.assertIn("exempted", short_res["notes"]["roadmap_preview"])

        # 2) Mid-length (525 equiv. units -> short_w = 0.50) smoothly blends
        mid_res = g.scoring.compute_readability_ledger(
            entry_ledger=base_entry, profile="functional", lang="zh", effective_units=525.0
        )
        self.assertAlmostEqual(mid_res["E1"]["roadmap_preview"], 0.5, places=3)
        self.assertAlmostEqual(mid_res["E1"]["heading_nav"], 0.6, places=3)
        self.assertIn("平滑过渡", mid_res["notes"]["roadmap_preview"])

        # 3) Long functional doc (>=700 equiv. units) keeps strict full penalty
        long_res = g.scoring.compute_readability_ledger(
            entry_ledger=base_entry, profile="functional", lang="zh", effective_units=900.0
        )
        self.assertEqual(long_res["E1"]["roadmap_preview"], 0.0)
        self.assertEqual(long_res["E1"]["heading_nav"], 0.2)

        # 4) End-to-end v2_model.evaluate() automatically passes scan['effective_units']
        short_en = (
            'In sentence (a), "they" refers to the authorities because fearing violence explains '
            'why authorities deny a permit. In sentence (b), "they" refers to the demonstrators '
            "because belligerent demonstrators are a standard reason to refuse authorization."
        )
        scan = g.metrics.markdown_scannability(short_en, self.cfg, profile="functional")
        assess = {
            "content": {
                "cov_req": 1.0, "r_dry": 0.95, "r_claim": 1.0, "r_numeric": 1.0, "r_boundary": 0.90,
                "s_judgment": 9.0, "s_action": 8.0, "s_insight": 8.5,
                "flaws_local": 0, "flaws_core": 0, "flaws_fabricated": 0,
                "accuracy_cap_reason": "Verified clean reasoning.",
            },
            "readability": {
                "entry_ledger": base_entry,
                "E2": {"r_uniform": 0.95, "r_coherence": 0.95, "r_one_job": 1.0},
                "E3": {"r_wall": scan["r_wall"], "s_anchor": scan["s_anchor"], "s_layout": 0.95, "s_page": 1.0, "f_left_edge": scan["f_left_edge"]},
                "E4": {"r_example_sub": 1.0, "s_purity": 0.95, "r_term": 1.0},
            },
            "probes": [
                {"id": "delete_impact", "verdict": "pass", "finding": "Zero filler.", "evidence": ["fearing violence explains"]},
                {"id": "non_obvious", "verdict": "pass", "finding": "Contrasts both semantic antecedents.", "evidence": ["belligerent demonstrators"]},
                {"id": "boundary_counterexample", "verdict": "pass", "finding": "Distinguishes syntax vs semantics.", "evidence": ["sentence (a)"]},
                {"id": "reader_bottleneck", "verdict": "pass", "finding": "Immediate direct answer.", "evidence": ["sentence (b)"]},
            ],
            "cognitive_gain": {
                "baseline_source": "provided",
                "baseline_assumption": "Reader asking Winograd disambiguation",
                "target_rung": "R",
                "reached_rung": "R",
                "evidence": {
                    "fact_quote": "fearing violence explains",
                    "reasoning_quote": "belligerent demonstrators are a standard reason to refuse authorization.",
                },
            },
        }
        vm = g.v2_model.evaluate(
            assess, self.profiles["functional"], g.scoring, "functional",
            require_probes=True, lang="en", source_text=short_en, scenario="comprehension", scan=scan,
        )
        # Compare against same assessment evaluated as a long doc (900 equiv. units, no short-doc exemption)
        assess_long = dict(assess)
        assess_long["readability"] = dict(assess["readability"])
        assess_long["readability"]["E3"] = {"r_wall": 0.0, "s_anchor": 0.0, "s_layout": 0.95, "s_page": 1.0, "f_left_edge": 0.0}
        vm_long = g.v2_model.evaluate(
            assess_long, self.profiles["functional"], g.scoring, "functional",
            require_probes=True, lang="en", source_text=short_en, scenario="comprehension",
            scan={"total_chars": 900, "effective_units": 900.0, "f_left_edge": 0.0},
        )
        self.assertEqual(vm["inputs"]["readability"]["E1"]["roadmap_preview"], 1.0)
        self.assertEqual(vm["inputs"]["readability"]["E1"]["heading_nav"], 1.0)
        self.assertGreaterEqual(vm["scores"]["E"], 95)
        self.assertGreater(vm["scores"]["E"], vm_long["scores"]["E"] + 15)
        self.assertGreater(vm["scores"]["V"], vm_long["scores"]["V"] + 10)


if __name__ == "__main__":
    unittest.main()
