"""WordTax v2.6.0 tests: M1 cognitive ladder, M2 rung BARS caps, M3 split ceilings & derivation guard, M4 3-tier spot-check."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_v2_value_model import V2Fixture, g


def make_clean_assessment(scenario="decision", *, s_judgment=9.0, s_insight=9.0, cov_req=0.95, quote="当前暂不发布。"):
    a = g.v2_model.template(scenario=scenario)
    for k, v in a["content"].items():
        if v is None:
            if k == "s_judgment":
                a["content"][k] = s_judgment
            elif k == "s_insight":
                a["content"][k] = s_insight
            elif k == "cov_req":
                a["content"][k] = cov_req
            else:
                a["content"][k] = 9.0 if k.startswith("s_") else 0.95
    a["content"]["accuracy_cap_reason"] = "测试对照样本，无核心硬伤"
    for sec in a["readability"].values():
        for k in sec:
            sec[k] = 0.0 if k == "r_wall" else 0.92
    for p in a["probes"]:
        p.update(verdict="pass", finding="测试对照通过", evidence=[quote])
    return a


class V26CognitiveGainTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_m1_routing_cognitive_targets_across_scenarios(self):
        cfg = g.v2_lenses.load_config(g.ROOT)
        cases = [
            ("functional", "biz_data_analysis", None, "D"),
            ("functional", "ops_sop_runbook", None, "N/A"),
            ("functional", "tech_deep_dive", None, "R"),
            ("creative", "opinion_essay", None, "R"),
            ("functional", "resource_pitch", None, "D"),
            ("literary", "fiction_essay", None, "N/A"),
        ]
        for prof, sub, scen, expected_rung in cases:
            r = g.v2_lenses.route(prof, None, scen, cfg, lang="zh", sub_scenario=sub)
            self.assertEqual(r["cognitive_target"]["target_rung"], expected_rung, msg=sub)
            self.assertTrue(bool(r["cognitive_target"]["default_baseline"]), msg=sub)
            r_en = g.v2_lenses.route(prof, None, scen, cfg, lang="en", sub_scenario=sub)
            self.assertEqual(r_en["cognitive_target"]["target_rung"], expected_rung)
            self.assertFalse(re.findall(r"[\u4e00-\u9fff]", r_en["cognitive_target"]["default_baseline"]))

    def test_m2_decision_rung_caps_block_data_dump_inflation(self):
        """High-contrast pair: identical accurate numbers, data dump (I) vs full causal-decision (D)."""
        prof = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]
        a_dump = make_clean_assessment("decision", s_judgment=9.0)
        a_dump["cognitive_gain"] = {
            "baseline_assumption": "默认读者已知本平台预算降 200 万，尚不知跨渠道大盘与归因。",
            "baseline_source": "inferred",
            "target_rung": "D",
            "reached_rung": "I",
            "next_step_gap": "补总量 vs 份额拆解（跨入 R）及先查哪项的反转条件（跨入 D）。",
        }
        a_full = make_clean_assessment("decision", s_judgment=9.0)
        a_full["cognitive_gain"] = {
            "baseline_assumption": "默认读者已知本平台预算降 200 万，尚不知跨渠道大盘与归因。",
            "baseline_source": "inferred",
            "target_rung": "D",
            "reached_rung": "D",
            "evidence": {
                "mechanism_quote": "群体份额下降可由权重变化造成。",
                "alternative_ruled_out": "排除客户群整体缩减预算，两期总额维持不变。",
                "decision_quote": "当前暂不发布。",
                "alternative_option": "放弃立即发放全量补贴。",
                "reversal_condition": "若逐户拆分确认主动降占比且 ROI 为正再重启。",
            },
        }
        src_txt = "群体份额下降可由权重变化造成。当前暂不发布。"
        vm_dump = g.v2_model.evaluate(a_dump, prof, g.scoring, "functional", scenario="decision", source_text=src_txt)
        vm_full = g.v2_model.evaluate(a_full, prof, g.scoring, "functional", scenario="decision", source_text=src_txt)
        self.assertEqual(vm_dump["inputs"]["content"]["s_judgment"], 5.5)
        self.assertEqual(len(vm_dump["cognitive_gain"]["caps_applied"]), 1)
        self.assertEqual(vm_full["inputs"]["content"]["s_judgment"], 9.0)
        self.assertEqual(vm_full["cognitive_gain"]["caps_applied"], [])
        self.assertGreaterEqual(vm_full["scores"]["C"] - vm_dump["scores"]["C"], 6)
        self.assertGreaterEqual(vm_full["scores"]["V"] - vm_dump["scores"]["V"], 5)

    def test_m2_unknown_baseline_and_na_target_never_cap(self):
        prof = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]
        a_unk = make_clean_assessment("decision", s_judgment=9.0)
        a_unk["cognitive_gain"] = {
            "baseline_source": "unknown",
            "target_rung": "D",
            "reached_rung": "I",
        }
        vm_unk = g.v2_model.evaluate(a_unk, prof, g.scoring, "functional", scenario="decision", source_text="当前暂不发布。")
        self.assertEqual(vm_unk["inputs"]["content"]["s_judgment"], 9.0)
        self.assertEqual(vm_unk["cognitive_gain"]["caps_applied"], [])

        # Persuasion opinion_essay has target_rung=R -> reaching R with grounded evidence must NOT cap s_judgment
        a_op = make_clean_assessment("persuasion", s_judgment=9.0)
        a_op["cognitive_gain"] = {
            "baseline_source": "provided",
            "target_rung": "R",
            "reached_rung": "R",
            "evidence": {
                "mechanism_quote": "当前暂不发布。",
                "alternative_ruled_out": "排除仅因样本波动造成的短期错觉。",
            },
        }
        vm_op = g.v2_model.evaluate(a_op, prof, g.scoring, "functional", scenario="persuasion", source_text="当前暂不发布。")
        self.assertEqual(vm_op["inputs"]["content"]["s_judgment"], 9.0)
        self.assertEqual(vm_op["cognitive_gain"]["caps_applied"], [])

        # Comprehension target R -> I caps s_insight at 6.5, R does not cap
        a_comp_i = make_clean_assessment("comprehension", s_insight=9.0)
        a_comp_i["cognitive_gain"] = {"baseline_source": "inferred", "target_rung": "R", "reached_rung": "I"}
        vm_ci = g.v2_model.evaluate(a_comp_i, prof, g.scoring, "functional", scenario="comprehension", source_text="当前暂不发布。")
        self.assertEqual(vm_ci["inputs"]["content"]["s_insight"], 6.5)

    def test_m3_split_ceilings_and_existing_data_derivation_guard(self):
        prof = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]
        a = make_clean_assessment("decision", cov_req=0.60, s_judgment=5.5)
        a["cognitive_gain"] = {
            "baseline_source": "provided",
            "target_rung": "D",
            "reached_rung": "I",
            "external_research_gap_pts": 0.0,
        }
        vm = g.v2_model.evaluate(a, prof, g.scoring, "functional", scenario="decision", source_text="当前暂不发布。")
        self.assertEqual(vm["ceilings"]["gap_mode"], "split")
        self.assertEqual(vm["ceilings"]["locked_external_gap"], 0.0)
        self.assertGreater(vm["ceilings"]["derivation_editable_gap"], 0.0)
        self.assertEqual(vm["ceilings"]["rewrite_cap"], 100)
        self.assertEqual(vm["scores"]["rewrite_cap"], 100)

        # Revision: existing-data derivation moving I -> D exempts s_judgment, still guards r_claim
        scan_stub = {"total_chars": 800, "density": {"table_chars": 100, "avg_prose_chars": 40}}
        prev_c = {"cov_req": 0.8, "r_claim": 0.8, "s_judgment": 5.5, "s_action": 8.0, "s_insight": 0.0}
        new_c = {"cov_req": 0.9, "r_claim": 0.8, "s_judgment": 9.0, "s_action": 8.0, "s_insight": 0.0}
        diff_ok = g.v2_model.compare_revision(
            scan_stub, scan_stub,
            prev_content=prev_c, new_content=new_c,
            new_derivation_from_existing=True,
            prev_cognitive_gain={"reached_rung": "I"},
            new_cognitive_gain={"reached_rung": "D"},
        )
        self.assertTrue(diff_ok["derivation_exemption"])
        self.assertTrue(diff_ok["rung_advanced"])
        self.assertFalse(diff_ok["content_halo_risk"])

        # Gaming attempt: claim new_derivation_from_existing WITHOUT rung jump or derivation_evidence -> rejected!
        diff_bad = g.v2_model.compare_revision(
            scan_stub, scan_stub,
            prev_content=prev_c, new_content=new_c,
            new_derivation_from_existing=True,
            prev_cognitive_gain={"reached_rung": "I"},
            new_cognitive_gain={"reached_rung": "I"},
        )
        self.assertFalse(diff_bad["derivation_exemption"])
        self.assertTrue(diff_bad["content_halo_risk"])

        # Even with valid derivation, fabricating higher r_claim without new external evidence STILL alerts!
        new_c_clm = dict(new_c, r_claim=0.95)
        diff_clm = g.v2_model.compare_revision(
            scan_stub, scan_stub,
            prev_content=prev_c, new_content=new_c_clm,
            new_derivation_from_existing=True,
            derivation_evidence="补齐原表总量与份额算术分解",
            prev_cognitive_gain={"reached_rung": "I"},
            new_cognitive_gain={"reached_rung": "R"},
        )
        self.assertTrue(diff_clm["content_halo_risk"])

    def test_m4_spot_check_template_and_lite_veto_zh_and_en(self):
        tpl = g.spot_check_template(argparse.Namespace(scenario=None, sub_scenario="biz_data_analysis", lang="zh"))
        self.assertEqual(tpl["target_rung"], "D")
        self.assertEqual([x["tier"] for x in tpl["items"]], ["I", "R", "D"])

        tpl_comp = g.spot_check_template(argparse.Namespace(scenario="comprehension", sub_scenario=None, lang="en"))
        self.assertEqual([x["tier"] for x in tpl_comp["items"]], ["I", "R"])

        f = V2Fixture(self.root)
        en_art = self.root / "candidate_en.md"
        en_art.write_text("# Budget Review\n\nTotal client budget stayed flat at 10M while platform share fell from 60% to 40%.\n", encoding="utf-8")
        for lang in ("zh", "en"):
            q_txt = "Total client budget stayed flat at 10M" if lang == "en" else "当前暂不发布。"
            art_p = en_art if lang == "en" else f.candidate
            a = make_clean_assessment("decision", s_judgment=9.0, quote=q_txt)
            a["content"]["accuracy_cap_reason"] = "No flaws" if lang == "en" else "无硬伤"
            for p in a["probes"]:
                p["finding"] = "Pass" if lang == "en" else "通过"
            a["cognitive_gain"] = {
                "baseline_assumption": "Reader knows platform spend dropped 2M." if lang == "en" else "读者已知本平台降200万。",
                "baseline_source": "provided",
                "target_rung": "D",
                "reached_rung": "D",
                "next_step_gap": "",
                "external_research_gap_pts": 0.0,
            }
            spot = {
                "reader_context": "subagent-blind-01",
                "items": [
                    {
                        "id": "I_fact", "tier": "I", "critical": True,
                        "question": "Total budget?" if lang == "en" else "两期总预算分别是多少？",
                        "status": "met",
                        "reader_answer_quote": "10M both periods" if lang == "en" else "两期均为 1000 万",
                        "rationale": "Exact" if lang == "en" else "准确提取",
                    },
                    {
                        "id": "R_variant", "tier": "R", "critical": True,
                        "question": "If total drops to 8M?" if lang == "en" else "若总预算降至 800 万如何分解？",
                        "status": "failed",
                        "reader_answer_quote": "Still all share loss" if lang == "en" else "全归份额下降",
                        "rationale": "Parroted draft without decomposing" if lang == "en" else "照抄原结论未按公式分解",
                    },
                ],
            }
            md_path = self.root / f"lite_{lang}.md"
            html_dir = self.root / f"html_{lang}"
            res = g.lite_score(argparse.Namespace(
                artifact=art_p,
                assessment=f.save(f"a_{lang}.json", a),
                profile="functional", audience="peer", scenario="decision", sub_scenario="biz_data_analysis",
                lang=lang, spot_check=f.save(f"spot_{lang}.json", spot),
                out_md=md_path, html_out=html_dir, title="Budget Review" if lang == "en" else "预算复盘",
            ))
            vm = res["value_model"]
            self.assertTrue(vm["spot_check_blocked"])
            self.assertIsNone(vm["formal_score"])
            self.assertEqual(vm["reader_outcome"]["status"], "blocked")
            self.assertEqual(vm["band_action"], "Hold Publication" if lang == "en" else "暂缓发布")

            html_txt = (html_dir / "evaluation.html").read_text("utf-8")
            md_txt = md_path.read_text("utf-8")
            self.assertIn('id="spot-check-panel"', html_txt)
            self.assertIn('id="cognitive-ladder"', html_txt)
            # Layout order: verdict banner & 4 KPI cards MUST come before full spot-check Q&A in Tab 3
            self.assertLess(html_txt.index('class="wt-banner'), html_txt.index('class="wt-grid-4"'))
            self.assertLess(html_txt.index('class="wt-grid-4"'), html_txt.index('id="cognitive-ladder"'))
            self.assertLess(html_txt.index('id="panel-probes"'), html_txt.index('id="spot-check-panel"'))
            # Guard against bare single-letter B/I/R/D leaking into user-facing HTML/MD
            for forbidden in (">B · ", ">I · ", ">R · ", ">D · ", "[I 阶]", "[R 阶]", "[D 阶]", "B → I → R → D", "B -> I -> R -> D"):
                self.assertNotIn(forbidden, html_txt)
                self.assertNotIn(forbidden, md_txt)
            if lang == "zh":
                self.assertIn("暂缓发布", html_txt)
                self.assertIn("换条件推演", html_txt)
                self.assertNotIn("变式迁移", html_txt)
                self.assertNotIn("· MET", html_txt)
                self.assertIn("全归份额下降", html_txt)
                self.assertNotIn("可直接发布", html_txt)
                self.assertIn("暂缓发布", md_txt)
            else:
                self.assertIn("Hold Publication", html_txt)
                self.assertIn("Still all share loss", html_txt)
                self.assertNotIn("Ready to Publish", html_txt)
                cjk = re.findall(r"[\u4e00-\u9fff]", html_txt)
                self.assertEqual(cjk, [], f"CJK leaked into EN HTML: {cjk[:10]}")
                cjk_md = re.findall(r"[\u4e00-\u9fff]", md_txt)
                self.assertEqual(cjk_md, [], f"CJK leaked into EN MD: {cjk_md[:10]}")

            # Verify embedded JS syntax passes node --check
            scripts = "\n".join(re.findall(r"<script>(.*?)</script>", html_txt, flags=re.S))
            js_file = self.root / f"check_{lang}.js"
            js_file.write_text(scripts, encoding="utf-8")
            rc = subprocess.run(["node", "--check", str(js_file)], capture_output=True, text=True)
            self.assertEqual(rc.returncode, 0, rc.stderr)

    def test_v261_first_screen_jargon_whiteboard_overload_and_surface_jump(self):
        cfg = g.load(g.ROOT / "config/metrics.json")
        prof = g.load(g.ROOT / "config/profiles.json")["profiles"]["functional"]
        bad_opening = (
            "# IAP 客户的用户结构理解\n\n"
            "**核心发现**\n\n"
            "- 先切纯拉新（A 类）低耦合场景，再扩至重装（B 类）与拉活（C/D）。\n"
            "- AF App 级 90 款 A→D，CNOB 实访 26/36 款仅 2 款真认拉活。\n\n"
            '<!-- resource {"type": "whiteboard", "id": "wb1", "token": "t1"} -->\n\n'
            "# 第一章 规则\n\n正文开始。\n"
            '<!-- resource {"type": "whiteboard", "id": "wb2", "token": "t2"} -->\n'
        )
        scan = g.metrics.markdown_scannability(bad_opening, cfg, profile="functional")
        self.assertTrue(scan["density"]["opening_undefined_jargon_alert"])
        self.assertTrue(scan["density"]["first_screen_visual_overload"])
        self.assertEqual(scan["density"]["pre_h1_whiteboards"], 1)
        self.assertEqual(scan["density"]["opening_whiteboards"], 2)

        # Evaluate with scan -> lead_hit auto-capped <= 0.50 and s_layout <= 0.65
        a = make_clean_assessment("comprehension", quote="正文开始。")
        a["readability"]["E1"]["lead_hit"] = 1.0
        a["readability"]["E3"]["s_layout"] = 0.95
        vm = g.v2_model.evaluate(
            a, prof, g.scoring, "functional", scenario="comprehension",
            source_text=bad_opening, scan=scan,
        )
        self.assertLessEqual(vm["inputs"]["readability"]["E1"]["lead_hit"], 0.50)
        self.assertLessEqual(vm["inputs"]["readability"]["E3"]["s_layout"], 0.65)
        self.assertTrue(bool((vm.get("probe_audit") or {}).get("first_screen_caps")))

        # v3.1.0 causal alpha_s: comprehension (alpha=0.10) naturally outscores decision (alpha=0.22)
        # when opening summary is weak (E1=0.355) and body is readable (ZERO ad-hoc +45% patch!)
        eff_comp = g.scoring.compute_effective_readability(0.355, 0.78, 0.83, 0.795, scenario="comprehension")
        eff_dec = g.scoring.compute_effective_readability(0.355, 0.78, 0.83, 0.795, scenario="decision")
        self.assertLess(eff_comp["E_alpha"], eff_dec["E_alpha"])
        self.assertGreater(eff_comp["E"], eff_dec["E"])

        # Low-body-churn large score jump alert when >=85% lines unchanged & delta_V >= 20 without spot-check
        body_lines = "\n".join(f"这是第 {i} 行完全没有改动过的正文核心分析内容与数据表格明细。" for i in range(20))
        prev_txt = "# 标题\n\n" + body_lines
        new_txt = "# 标题\n\n开头加了两行总结。\n\n" + body_lines
        stub_scan = {"total_chars": 800, "density": {"table_chars": 0, "avg_prose_chars": 30}}
        diff_unv = g.v2_model.compare_revision(
            stub_scan, stub_scan,
            prev_scores={"C": 91, "E": 55, "V": 50, "tax": 41},
            new_scores={"C": 92, "E": 90, "V": 83, "tax": 9},
            prev_text=prev_txt, new_text=new_txt, spot_check_passed=False,
        )
        self.assertTrue(diff_unv["surface_jump_unverified"])
        self.assertGreaterEqual(diff_unv["body_retention_ratio"], 0.90)

        diff_ver = g.v2_model.compare_revision(
            stub_scan, stub_scan,
            prev_scores={"C": 91, "E": 55, "V": 50, "tax": 41},
            new_scores={"C": 92, "E": 90, "V": 83, "tax": 9},
            prev_text=prev_txt, new_text=new_txt, spot_check_passed=True,
        )
        self.assertFalse(diff_ver["surface_jump_unverified"])


if __name__ == "__main__":
    unittest.main()
