"""Unit tests for P1-2 deterministic content verifiers (arithmetic closure & action 3-elements)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import content_verifiers as cv


class TestArithmeticClosureVerifier(unittest.TestCase):
    def test_fraction_pct_match_and_mismatch(self):
        text = (
            "- ROW: 74%(68/92) clients were not underestimated.\n"
            "- High share: 92%, 55/60.\n"
            "- TTP: 90%(10/11) clients were not underestimated.\n"
            "- Date guard: 08/13-08/19 (100%) should not parse 08/13 as fraction.\n"
        )
        res = cv.verify_arithmetic_closure(text)
        self.assertEqual(res["checked_count"], 3)
        self.assertEqual(res["matched_count"], 2)
        self.assertEqual(res["mismatch_count"], 1)
        self.assertIn("10/11", res["mismatches"][0]["quote"])

    def test_delta_rate_units_and_shared_unit_shorthand(self):
        text = (
            "1. 暂停事件 1,608 → 3,538 次（+120%）\n"
            "2. 消耗 $270.3K→$196.1K，降 $74.2K / -27.5%\n"
            "3. 两期收入 800 → 740 万元（−7.5%）\n"
            "4. TT SOI 0.72% → 0.51%（-0.21pp）\n"
            "5. 错误案例：收入 100 → 120 万（+35%）\n"
        )
        res = cv.verify_arithmetic_closure(text)
        self.assertEqual(res["checked_count"], 5)
        self.assertEqual(res["matched_count"], 4)
        self.assertEqual(res["mismatch_count"], 1)
        self.assertIn("100", res["mismatches"][0]["quote"])

    def test_pct_vs_pp_confusion_warning(self):
        text = "转化率从 10.0% 升至 12.0%（+2.0%），实际相对涨幅是 +20%。\n"
        res = cv.verify_arithmetic_closure(text)
        self.assertEqual(res["warning_count"], 1)
        self.assertEqual(res["warnings"][0]["kind"], "pct_vs_pp_confusion")

    def test_table_vertical_total_and_share_closure(self):
        text = (
            "| 区域 | 收入 | 占比 |\n"
            "|---|---:|---:|\n"
            "| 北美 | 500 | 50.0% |\n"
            "| 欧洲 | 300 | 30.0% |\n"
            "| 亚太 | 200 | 20.0% |\n"
            "| 合计 | 1,000 | 100.0% |\n\n"
            "| 渠道 | 收入 | 占比 |\n"
            "|---|---:|---:|\n"
            "| 渠道A | 400 | 40.0% |\n"
            "| 渠道B | 300 | 30.0% |\n"
            "| 总计 | 900 | 100.0% |\n"
        )
        res = cv.verify_arithmetic_closure(text)
        self.assertEqual(res["checked_count"], 4)
        self.assertEqual(res["matched_count"], 2)
        self.assertEqual(res["mismatch_count"], 2)

    def test_multi_term_inline_equations(self):
        text = (
            "闭合贡献（72%+25%+3%=100%）。\n"
            "错误算式：40%+30%+10%=100%。\n"
            "金额拆算：$142.3K × 25% = $35.6K。\n"
        )
        res = cv.verify_arithmetic_closure(text)
        self.assertEqual(res["checked_count"], 3)
        self.assertEqual(res["matched_count"], 2)
        self.assertEqual(res["mismatch_count"], 1)
        self.assertIn("40%+30%+10%=100%", res["mismatches"][0]["quote"])


class TestActionElementsVerifier(unittest.TestCase):
    def test_action_table_complete_vs_missing_deadline(self):
        text = (
            "# 优先行动清单\n\n"
            "| 级别 | 负责人 | 建议行动 | 复盘节点与验收 |\n"
            "|---|---|---|---|\n"
            "| P0 | 客户团队 | 核查暂停原因并恢复预算 | T+2 工作日反馈；预算恢复且 ROAS 不低于基线 |\n"
            "| P0 | 模型团队 | 复核四类模型高估档变化 | 完成档止跌，消耗回升 |\n"
        )
        res = cv.verify_action_elements(text, scenario="decision")
        self.assertEqual(res["action_count"], 2)
        self.assertEqual(res["complete_count"], 1)
        self.assertEqual(res["partial_count"], 1)
        self.assertEqual(res["owner_count"], 2)
        self.assertEqual(res["deadline_count"], 1)
        self.assertEqual(res["criteria_count"], 2)
        self.assertEqual(res["items"][1]["missing"], ["时限"])

    def test_action_bullets_detect_pseudo_actions(self):
        text = (
            "## 下一步行动计划\n\n"
            "- P0：研发团队本周五前上线算术校验器，确保闭合率 ≥ 95%。\n"
            "- P1：有待进一步讨论优化方案。\n"
        )
        res = cv.verify_action_elements(text, scenario="decision")
        self.assertEqual(res["action_count"], 2)
        self.assertEqual(res["complete_count"], 1)
        self.assertEqual(res["pseudo_count"], 1)

    def test_experiment_ablation_table_excluded(self):
        text = (
            "# 核心消融实验\n\n"
            "| 实验 / 工程措施 | 精度变化 | 副作用 | 落地结论 |\n"
            "|---|---|---|---|\n"
            "| 接入领域 Skills | ≤21% → >95% | 核心域 99% | 优先投入 |\n"
            "| 开放历史 SQL | 变动 <1pp | 噪声高 | 负结果 |\n"
        )
        res = cv.verify_action_elements(text, scenario="comprehension")
        self.assertEqual(res["action_count"], 0)
        self.assertFalse(res["applicable"])

    def test_markdown_formatter_zh_and_en(self):
        text = "74%(68/92)。\n"
        rep = cv.run_all(text, scenario="decision")
        zh = cv.format_verifiers_markdown(rep, lang="zh")
        en = cv.format_verifiers_markdown(rep, lang="en")
        self.assertIn("算术闭合自动验算", zh)
        self.assertIn("Arithmetic Closure", en)

    def test_cross_clause_comma_does_not_false_positive(self):
        # Regression test: adjacent clause "沉默用户合计从 73.5%" is NOT the delta of 15.3% -> 12.4%
        text = "活跃用户从 15.3% 降至 12.4%，沉默用户合计从 73.5% 升至 76.2%。\n"
        res = cv.verify_arithmetic_closure(text)
        self.assertEqual(res["mismatch_count"], 0)
        # Real comma-separated delta error must still be caught
        err = cv.verify_arithmetic_closure("点击率从 10.0% 降至 8.0%，下降 3.0pp。\n")
        self.assertEqual(err["mismatch_count"], 1)


if __name__ == "__main__":
    unittest.main()
