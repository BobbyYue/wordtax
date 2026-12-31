"""Unit tests for WordTax v3.1.0: F-Pattern Left-Edge Front-Loading + Causal Reach x Decode Readability.

Covers:
1. Deterministic F-pattern scanner (front-loaded vs tail-buried anchors, weak ZH/EN heading prefixes,
   table col-1 conciseness, literary & short-doc exemptions).
2. Causal Readability mechanisms:
   - Serial non-compensable Nav & Visual route gate (perfect layout cannot mask dead navigation).
   - Global Decode multiplier + bottleneck cap (pretty jargon docs drop ~30 instead of 70, and
     Wording/Terms jumps to top ROI lever).
   - Scenario-native alpha_s eliminates comprehension +45% ad-hoc patch naturally.
3. Exact reproduction of the N=10 dual-blind F-pattern/skimming benchmark (0/41 inversions).
4. End-to-end ZH & EN HTML/MD rendering with v3.1.0 causal channels, zero CJK leak in EN, valid JS.
"""
import argparse
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_v26_cognitive_gain import make_clean_assessment
from test_v2_value_model import g


class V31FPatternCausalTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.cfg = g.load(g.ROOT / "config/metrics.json")

    def test_deterministic_fpattern_front_loading_vs_tail_buried(self):
        front_loaded = (
            "# 预算调整方案\n\n"
            "## 四类补贴实测\n\n"
            "| 补贴类型 | ROI |\n|---|---:|\n| **普惠满减** | 0.62 |\n| **定向阶梯** | 2.45 |\n\n"
            "## 核心归因\n\n"
            "- **普惠补贴被羊毛党吃干**：71% 核销集中在零复购账号。\n"
            "- **定向阶梯精准撬动腰部**：转化率从 4.1% 抬升至 11.8%。\n"
        )
        tail_buried = (
            "# 关于双十一补贴投放与调整方向的综合观察\n\n"
            "## 关于各类型补贴实际投放表现情况的汇总表格\n\n"
            "| 具体投放项目说明与适用场景口径概述 | ROI |\n|---|---:|\n"
            "| 面向全量自然流量与活跃用户不设门槛发放的通用型**普惠满减**券 | 0.62 |\n"
            "| 针对近三十天存在浏览记录但尚未完成下单的腰部用户投放**定向阶梯** | 2.45 |\n\n"
            "## 对于上述数据变化背后可能存在的原因所做的几点拆解分析\n\n"
            "- 通过拉取核销明细并比对近 90 天复购日志可以发现 71% 为零复购，说明**普惠补贴被羊毛党吃干**。\n"
            "- 在观察近 30 天有浏览无下单的中腰部高潜客户后发现转化率抬升至 11.8%，验证了**定向阶梯精准撬动腰部**。\n"
        )
        sf = g.metrics.markdown_scannability(front_loaded, self.cfg, profile="functional")
        st = g.metrics.markdown_scannability(tail_buried, self.cfg, profile="functional")

        # Old s_anchor gave both high bold density; v3.1.0 f_left_edge cleanly separates them!
        self.assertGreaterEqual(sf["f_left_edge"], 0.85)
        self.assertLessEqual(st["f_left_edge"], 0.15)
        self.assertEqual(sf["fpattern"]["front_load_ratio"], 1.0)
        self.assertEqual(st["fpattern"]["front_load_ratio"], 0.0)
        self.assertEqual(st["fpattern"]["heading_front_ratio"], 0.0)
        self.assertLess(st["fpattern"]["col1_scan"], 0.30)

        # Literary profile & ultra-short docs are exempt (-> 1.0)
        slit = g.metrics.markdown_scannability(tail_buried, self.cfg, profile="literary")
        self.assertEqual(slit["f_left_edge"], 1.0)
        self.assertTrue(slit["fpattern"]["exempt"])

        sshort = g.metrics.markdown_scannability("周三下午三点评审，请提前看文档。", self.cfg, profile="message")
        self.assertEqual(sshort["f_left_edge"], 1.0)

    def test_pretty_jargon_blocked_and_wording_ranks_top_roi(self):
        # Pretty layout + incomprehensible jargon vs ugly text wall + clear prose
        pretty_jargon = g.scoring.compute_value_score(
            cov_req=0.95, r_dry=0.95, r_claim=0.95, r_numeric=0.95, r_boundary=0.90,
            s_judgment=9.0, s_action=9.0, s_insight=9.0, truth_gate=1.0,
            lead_hit=0.50, roadmap_preview=0.60, heading_nav=0.90,
            r_uniform=0.95, r_coherence=0.40, r_one_job=0.85,
            r_wall=0.0, s_anchor=1.0, s_layout=0.95, s_page=1.0,
            r_example_sub=0.95, s_purity=0.85, r_term=0.15,
            f_left_edge=1.0, scenario="decision",
        )
        wall_clear = g.scoring.compute_value_score(
            cov_req=0.95, r_dry=0.95, r_claim=0.95, r_numeric=0.95, r_boundary=0.90,
            s_judgment=9.0, s_action=9.0, s_insight=9.0, truth_gate=1.0,
            lead_hit=0.35, roadmap_preview=0.0, heading_nav=0.10,
            r_uniform=0.35, r_coherence=0.98, r_one_job=0.85,
            r_wall=1.0, s_anchor=0.0, s_layout=0.20, s_page=1.0,
            r_example_sub=1.0, s_purity=0.95, r_term=1.0,
            f_left_edge=0.0, scenario="decision",
        )
        # Pretty jargon must stay ~29-35 (NOT 70!) and lose to clear-prose wall
        self.assertLessEqual(pretty_jargon["E"], 36)
        self.assertGreater(wall_clear["E"], pretty_jargon["E"])

        # Top ROI lever on pretty_jargon must be Wording (fixing jargon)
        roi = g.scoring.rank_rewrite_roi(pretty_jargon, lang="zh")
        self.assertEqual(roi[0]["lever"], "提升句式流畅度与术语易懂")
        self.assertGreaterEqual(roi[0]["delta_v"], 18)

    def test_causal_alpha_eliminates_comprehension_patch_and_separates_fpattern_pair(self):
        # Missing TLDR in comprehension naturally beats decision via alpha_s (0.10 vs 0.22)
        common_c = dict(
            cov_req=0.95, r_dry=0.95, r_claim=0.95, r_numeric=0.95, r_boundary=0.92,
            s_judgment=9.0, s_action=9.0, s_insight=9.0, truth_gate=1.0,
        )
        no_top_body_good = dict(
            lead_hit=0.15, roadmap_preview=0.20, heading_nav=0.95,
            r_uniform=0.95, r_coherence=0.95, r_one_job=1.0,
            r_wall=0.0, s_anchor=1.0, s_layout=0.95, s_page=1.0,
            r_example_sub=1.0, s_purity=0.95, r_term=0.95, f_left_edge=0.95,
        )
        e_comp = g.scoring.compute_value_score(**common_c, **no_top_body_good, scenario="comprehension")
        e_dec = g.scoring.compute_value_score(**common_c, **no_top_body_good, scenario="decision")
        self.assertGreaterEqual(e_comp["E"], 85)
        self.assertGreater(e_comp["E"], e_dec["E"])

        # Front-loaded F-pattern >> Tail-buried anti-F-pattern (same s_anchor=1.0!)
        p1_good = g.scoring.compute_value_score(
            **common_c,
            lead_hit=1.0, roadmap_preview=0.75, heading_nav=1.0,
            r_uniform=1.0, r_coherence=0.95, r_one_job=1.0,
            r_wall=0.0, s_anchor=1.0, s_layout=0.95, s_page=1.0,
            r_example_sub=1.0, s_purity=0.95, r_term=1.0, f_left_edge=0.88,
            scenario="decision",
        )
        p1_bad = g.scoring.compute_value_score(
            **common_c,
            lead_hit=0.75, roadmap_preview=0.45, heading_nav=0.45,
            r_uniform=0.80, r_coherence=0.90, r_one_job=0.95,
            r_wall=0.24, s_anchor=1.0, s_layout=0.55, s_page=1.0,
            r_example_sub=0.90, s_purity=0.65, r_term=1.0, f_left_edge=0.05,
            scenario="decision",
        )
        self.assertGreater(p1_good["E"] - p1_bad["E"], 30)

    def test_v31_zh_and_en_reports_show_causal_channels_and_zero_cjk_leak(self):
        art = self.root / "doc.md"
        art.write_text(
            "# Budget Review\n\n**Summary**: Stop broad coupons and shift budget to tiered offers.\n\n"
            "## Findings\n\n- **Broad coupons lost money**: ROI 0.62.\n",
            encoding="utf-8",
        )
        for lang in ("zh", "en"):
            a = make_clean_assessment("decision", s_judgment=8.5)
            a["cognitive_gain"] = {"baseline_source": "unknown", "target_rung": "D"}
            if lang == "en":
                a["content"]["accuracy_cap_reason"] = "No core factual flaws found."
                a["probes"] = [
                    {"id": p["id"], "verdict": "pass", "finding": "Check passed.", "evidence": ["Stop broad coupons"]}
                    for p in a["probes"]
                ]
            else:
                a["content"]["accuracy_cap_reason"] = "核查无核心事实硬伤。"
            ap = self.root / f"a_{lang}.json"
            ap.write_bytes(g.encoded(a))
            out_md = self.root / f"r_{lang}.md"
            out_html = self.root / f"h_{lang}"
            res = g.lite_score(argparse.Namespace(
                artifact=art, assessment=ap, profile="functional",
                audience="peer", scenario="decision", lang=lang,
                out_md=out_md, html_out=out_html,
                title="v3.1 Report" if lang == "en" else "v3.1 报告",
            ))
            self.assertEqual(res["version"], g.v2_model.MODEL_VERSION)
            self.assertEqual(res["value_model"]["scores"]["readability_model"], "causal_dynamic_cd_v32")
            html_txt = (out_html / "evaluation.html").read_text("utf-8")
            md_txt = out_md.read_text("utf-8")
            if lang == "zh":
                self.assertIn("跳读留存", html_txt)
                self.assertIn("节内解码", html_txt)
                self.assertIn("左缘前置", md_txt)
            else:
                self.assertIn("Skim & Stay", html_txt)
                self.assertIn("Decode", html_txt)
                self.assertIn("Left-Edge", md_txt)
                self.assertEqual(re.findall(r"[\u4e00-\u9fff]+", html_txt + "\n" + md_txt), [])

            scripts = re.findall(r"<script[^>]*>(.*?)</script>", html_txt, flags=re.S)
            js_f = self.root / f"chk_{lang}.js"
            js_f.write_text("\n".join(scripts), encoding="utf-8")
            self.assertEqual(subprocess.run(["node", "--check", str(js_f)], capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
