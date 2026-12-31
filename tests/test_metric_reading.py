"""Fictional interpretation fixtures: counts are not quality or incorrectness rates."""
import argparse
import copy
import csv
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

from test_grader import Fixture, g, ROOT

reading = g.metric_report.reading


def row(key, values, **extra):
    return {"id": key, "label": key, "state": "measured", "execution_complete": True,
            "scope": "fictional complete scope", "values": values, **extra}


class Interpretation(unittest.TestCase):
    def test_source_numbers_name_the_denominator_and_distinguish_missing_from_wrong(self):
        data = row("numbers", {"denominator": 20, "matched": 8, "pending": 12, "complete": False},
                   state="partial", execution_complete=False)
        before = copy.deepcopy(data)
        result = reading.explain(data)
        self.assertIn("20 个需来源的数字字段", result["result"])
        self.assertIn("8 个已与来源字面对齐，12 个待核", result["result"])
        self.assertIn("待核不是已确认错误", result["meaning"])
        self.assertNotIn("12 个与已登记来源不同", result["result"])
        self.assertEqual(data, before)
        data["values"].update(matched=6)
        self.assertIn("2 个与已登记来源不同", reading.explain(data)["result"])

    def test_terms_are_a_location_test_not_a_comprehension_percentage(self):
        view = reading.explain(row("terms", {"denominator": 8, "explained": 5}))
        self.assertIn("8 个必须解释的术语", view["result"])
        self.assertIn("3 项未满足这项位置要求", view["result"])
        self.assertIn("不等于该词没有解释", view["meaning"])
        self.assertNotIn("不合格率", view["result"])

    def test_word_frequency_declares_lookup_denominator_and_unknowns(self):
        value = {"reference_mode": "frequency", "denominator": 24, "known": 20, "low": 3, "unknown": 4}
        view = reading.explain(row("zh_words", value))
        self.assertIn("24 个词次", view["result"])
        self.assertIn("20 次查得词频", view["result"])
        self.assertIn("4 次未查得", view["result"])
        self.assertIn("只用查得词频的词次", view["meaning"])

    def test_reviewed_candidates_do_not_become_errors_or_a_global_no_filler_claim(self):
        value = {"candidates": 9, "reviewed": 9, "confirmed_unnecessary": 0, "pending": 0}
        view = reading.explain(row("defensive_review", value))
        self.assertIn("确认多余 0 处", view["result"])
        self.assertIn("只覆盖当前筛查候选", view["meaning"])
        self.assertNotIn("全文没有废话", view["result"])
        self.assertIn("没有据此新增评分问题", view["score_effect"])

    def test_pos_distribution_has_no_invented_good_bad_threshold(self):
        view = reading.explain(row("function_words", {"denominator": 100, "function": 13, "preposition": 4}))
        self.assertIn("100 个已标词性词元", view["result"])
        self.assertIn("没有经校准的比例", view["meaning"])
        self.assertNotIn("偏高", view["result"] + view["meaning"])

    def test_missing_original_page_and_excluded_human_data_are_distinct(self):
        missing = reading.explain(row("screen_chars", None, state="unmeasured", execution_complete=False))
        excluded = reading.explain(row("human_completion", None, state="not_applicable"))
        self.assertEqual(missing["kind"], "missing")
        self.assertEqual(excluded["kind"], "excluded")
        self.assertIn("没有生成真人", excluded["meaning"])
        self.assertNotIn("0", missing["result"])

    def test_actual_finding_not_raw_rate_supplies_recommendation_and_ceiling(self):
        finding = {"id": "F2", "severity": "material", "root_cause": "遗漏必要限定", "recommendation": "把限定条件放回对应结论。"}
        value = {"eligible": 4, "checked": 4, "denominator": 4, "issues": 1}
        source = row("grammar", value, finding_ids=["F2"])
        view = reading.explain(source, {"findings": [finding]})
        self.assertIn("F2", view["score_effect"])
        self.assertIn("上限 70", view["score_effect"])
        self.assertEqual(view["action"], finding["recommendation"])
        self.assertNotIn("上限 70", reading.explain(source)["score_effect"])

    def test_task_rate_is_not_converted_to_a_hundred_point_score(self):
        view = reading.explain(row("reader_tasks", {"denominator": 4, "met": 2, "partial": 2, "failed": 0, "unassessed": 0}),
                               {"score_decision": {"matrix_score": 55}})
        self.assertIn("2 项完成", view["result"])
        self.assertIn("基础档 55", view["score_effect"])
        self.assertIn("不能把完成比例", view["score_effect"])

    def test_unknown_metric_and_duplicate_cannot_silently_show_raw_json(self):
        with self.assertRaisesRegex(ValueError, "Missing reader interpretation"):
            reading.explain(row("unknown", {"number": 1}))
        entry = row("names", {"occurrences": 0})
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            reading.build([entry, entry])


class Delivery(unittest.TestCase):
    def deliver(self, temp):
        fixture = Fixture(temp)
        _, _, verdict = fixture.reviews()
        g.finish(argparse.Namespace(run=fixture.run, verdict=fixture.save("v.json", verdict)))
        output = Path(temp) / "report"
        result = g.render(argparse.Namespace(run=fixture.run, out_dir=output, title="Fictional metric report"))
        spec = importlib.util.spec_from_file_location("reading_delivery_audit", ROOT / "scripts/delivery_audit.py")
        audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(audit)
        return fixture, output, Path(result["html"]), audit

    def test_all_sixty_have_readings_without_changing_sealed_values(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture, out, path, audit = self.deliver(temp)
            grade = g.load(fixture.run / "grade.json")
            views = g.load(out / "assets/metric-readings.json")
            self.assertEqual(len(views["readings"]), 60)
            self.assertTrue(audit.audit(fixture.run, path)["html_checks"]["verified"])
            self.assertEqual((out / "assets/grade.json").read_bytes(), (fixture.run / "grade.json").read_bytes())
            records = list(csv.DictReader(io.StringIO((fixture.run / "metrics.csv").read_text("utf-8-sig"))))
            self.assertEqual(len(records), 60)
            self.assertTrue(all(r["查到了什么"] and r["怎样理解"] and r["是否需要处理"] and r["评分关系"] for r in records))
            self.assertEqual(grade["overall_score"], 95)

    def test_removing_or_altering_one_reading_is_a_delivery_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture, out, path, audit = self.deliver(temp)
            original = path.read_text("utf-8")
            for mutated in (original.replace('data-reading-part="meaning"', 'data-omitted="meaning"', 1),
                            original.replace('data-reading-version="1"', 'data-reading-version="0"', 1)):
                path.write_text(mutated, encoding="utf-8")
                checked = audit.audit(fixture.run, path)
                self.assertFalse(checked["html_checks"]["verified"])
                self.assertTrue(any("interpretation" in x for x in checked["html_checks"]["errors"]))

    def test_interpretation_export_cannot_be_reused_for_another_grade(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture, out, path, audit = self.deliver(temp)
            exported = g.load(out / "assets/metric-readings.json")
            exported["grade_sha256"] = "0" * 64
            (out / "assets/metric-readings.json").write_text(json.dumps(exported), encoding="utf-8")
            self.assertFalse(audit.audit(fixture.run, path)["html_checks"]["verified"])
