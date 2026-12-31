"""Coverage, calculations and fail-closed delivery; fixtures are explicitly synthetic."""
import argparse
import copy
import csv
import io
import tempfile
import unittest

from test_grader import Fixture, g


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.f = Fixture(self.temp.name)

    def initial(self, change=None):
        old = self.f.completion
        def completion():
            value = old()
            if change:
                change(value)
            return value
        self.f.completion = completion
        return self.f.reviews()

    def test_original_eleven_groups_exactly_cover_registered_items(self):
        catalog = g.load(g.ROOT / "config/metric-standards.json")
        self.assertEqual(len(catalog["original_groups"]), 11)
        self.assertEqual({m["id"] for m in catalog["metrics"]}, {i for group in catalog["original_groups"].values() for i in group})
        plan = g.load(self.f.run / "metric-plan.json")
        self.assertEqual(len(plan["metrics"]), len(catalog["metrics"]))

    def test_missing_completion_is_not_optional(self):
        p, _, _ = self.initial()
        p.pop("measurement_completion")
        with self.assertRaisesRegex(g.Blocked, "measurement_completion"):
            g.professional(self.f.run, self.f.manifest, p)

    def test_metric_cannot_disappear_from_annotations(self):
        with self.assertRaisesRegex(g.Blocked, "semantic metric annotations"):
            self.initial(lambda c: c["annotations"].pop("grammar"))

    def test_omitted_sentence_cannot_claim_complete_review(self):
        with self.assertRaisesRegex(g.Blocked, "coverage"):
            self.initial(lambda c: c["annotations"]["grammar"]["groups"][0]["unit_ids"].pop())

    def test_unknown_and_duplicate_units_rejected(self):
        for chosen in (["S99999"], ["S00001", "S00001"]):
            with self.subTest(chosen=chosen), tempfile.TemporaryDirectory() as temp:
                f = Fixture(temp)
                old = f.completion
                def bad():
                    value = old()
                    value["annotations"]["grammar"]["groups"][0]["unit_ids"] = chosen
                    return value
                f.completion = bad
                with self.assertRaises(g.Blocked):
                    f.reviews()

    def test_fabricated_ratio_not_accepted(self):
        def bad(c):
            c["annotations"]["grammar"]["ratio"] = 0
        with self.assertRaisesRegex(g.Blocked, "Unknown annotation"):
            self.initial(bad)

    def test_empty_inventory_still_requires_full_scope_audit(self):
        def bad(c):
            c["inventory_audits"]["claims"]["groups"] = []
        with self.assertRaisesRegex(g.Blocked, "omitted blocks"):
            self.initial(bad)

    def test_missing_inventory_cannot_report_zero(self):
        def bad(c):
            del c["inputs"]["numeric_fields"]
            del c["inventory_audits"]["numeric_fields"]
        with self.assertRaisesRegex(g.Blocked, "numbers"):
            self.initial(bad)

    def test_missing_wordlist_delivers_partial_without_full_score(self):
        def missing(c):
            del c["inputs"]["wordlists"]["zh_char"]
            c["dispositions"]["zh_char"] = {"reason_code": "missing_input", "reason": "未取得适用版本字表。", "action": "加载获准字表并固定版本后复算。"}
        _, _, v = self.initial(missing)
        v.pop("overall_score")
        path = self.f.save("partial.json", v)
        result = g.finish(argparse.Namespace(run=self.f.run, verdict=path))
        self.assertEqual(result["status"], "partial")
        self.assertIsNone(result["overall_score"])
        grade = g.load(self.f.run / "grade.json")
        self.assertIn("zh_char", grade["quantitative_details"]["coverage"]["blocking_ids"])
        self.assertIn("| 中文单字表外情况 | 缺少适用字表", (self.f.run / "report.md").read_text())
        self.assertEqual(result["verification"], "verified")

    def test_missing_item_needs_specific_reason_and_action(self):
        def bad(c):
            del c["inputs"]["wordlists"]["zh_char"]
            c["dispositions"]["zh_char"] = {"reason_code": "missing_input", "reason": "缺资料", "action": ""}
        with self.assertRaisesRegex(g.Blocked, "cause and next action"):
            self.initial(bad)

    def test_missing_ai_resource_cannot_be_waived_as_human_only(self):
        def bad(c):
            del c["inputs"]["wordlists"]["zh_char"]
            c["dispositions"]["zh_char"] = {"reason_code": "requires_human", "reason": "需要人。", "action": "找人。"}
        with self.assertRaisesRegex(g.Blocked, "human-only"):
            self.initial(bad)

    def test_completed_metric_cannot_be_hidden_with_disposition(self):
        def bad(c):
            c["dispositions"]["text"] = {"reason_code": "missing_input", "reason": "不想展示", "action": "隐藏"}
        with self.assertRaisesRegex(g.Blocked, "suppress"):
            self.initial(bad)

    def test_no_late_exclusion_changes_denominator(self):
        def bad(c):
            c["inputs"]["exclude_spans"] = [{**{k: self.f.quote[k] for k in ("start", "end", "quote")}, "reason": "试图缩小分母"}]
        with self.assertRaisesRegex(g.Blocked, "late exclusions"):
            self.initial(bad)

    def test_all_rows_and_calculation_standards_survive_delivery(self):
        _, _, v = self.initial()
        grade = g.calculate(self.f.run, self.f.manifest, v)
        rows = grade["quantitative_details"]["rows"]
        catalog = g.load(g.ROOT / "config/metric-standards.json")
        self.assertEqual({r["id"] for r in rows}, {s["id"] for s in catalog["metrics"]})
        self.assertEqual(grade["quantitative_details"]["coverage"]["blocking_ids"], [])
        report = g.report(grade).decode()
        for row in rows:
            self.assertTrue(row["formula"] and row["standard"])
            self.assertIn("| " + row["label"] + " |", report)
        table = list(csv.reader(io.StringIO(g.detail_files(grade)["metrics.csv"].decode("utf-8-sig"))))
        self.assertEqual(len(table), len(rows) + 1)
        self.assertIn("计算方法", table[0])

    def test_initial_packet_does_not_repeat_whole_document_per_question(self):
        packet = g.packet(self.f.run, "professional")[0]
        for item in packet["metric_plan"]["units"].values():
            self.assertNotIn("quote", item)
        free = g.packet(self.f.run, "reader-free")[0]
        for private in ("metric_plan", "quantitative_measurement", "measurement_completion", "requirements"):
            self.assertNotIn(private, free)

    def test_partial_geometry_cannot_claim_complete_page_measurement(self):
        text = "首句。\n\n第二段。"
        page = {"state": "default", "text_sha256": g.digest(text.encode()), "capture_method": "SYNTHETIC partial physical lines",
                "presentation_index": 0, "viewport_height": 900, "content_height": 900, "unmeasured_content": [],
                "lines": [{"id": "L1", "span": {"start": 0, "end": 3, "quote": "首句。"}, "y": 0, "height": 24,
                           "font_size": 16, "line_height": 24, "block_id": "P1", "paragraph_gap": 12}]}
        measured = g.metrics.measure(text, g.load(g.ROOT / "config/metrics.json"), {"geometry": [page]}, presentation_count=1)
        row = next(r for r in measured["rows"] if r["id"] == "screen_chars")
        self.assertLess(row["values"][0]["text_coverage"], 1)

    def test_full_chinese_segmentation_required(self):
        text = "甲乙。"
        partial = {"method": "synthetic", "version": "1", "tokens": [{"start": 0, "end": 1, "quote": "甲"}],
                   "wordlist": {"version": "synthetic", "entries": ["甲"]}}
        with self.assertRaisesRegex(ValueError, "omitted"):
            g.lexical_metrics.lexical(text, text, {"tokenization": partial})

    def test_pos_statistics_use_tokens_not_character_hints(self):
        text = "在公司工作。"
        items = [{"start": 0, "end": 1, "quote": "在", "tag": "p"}, {"start": 1, "end": 3, "quote": "公司", "tag": "n"},
                 {"start": 3, "end": 5, "quote": "工作", "tag": "v"}]
        rows = g.lexical_metrics.lexical(text, text, {"pos_tokens": {"method": "synthetic", "version": "1", "tokens": items,
             "categories": {"function": ["p"], "preposition": ["p"]}}})
        values = next(r for r in rows if r["id"] == "function_words")["values"]
        self.assertEqual(values["denominator"], 3)
        self.assertEqual(values["function_ratio"], 1 / 3)
        self.assertEqual(values["preposition_ratio"], 1 / 3)

    def test_explicit_missing_with_full_annotation_coverage_still_withholds_score(self):
        def missing(c):
            c["annotations"]["grammar"]["missing"] = {"reason_code": "missing_input", "reason": "语境依据仍未齐全。", "action": "补齐对应句子的上下文后重核。"}
        _, _, v = self.initial(missing)
        v.pop("overall_score")
        grade = g.calculate(self.f.run, self.f.manifest, v)
        self.assertIsNone(grade["overall_score"])
        self.assertIn("grammar", grade["quantitative_details"]["coverage"]["blocking_ids"])

    def test_a_whole_english_sentence_is_not_one_pos_token(self):
        text = "The cat sat."
        data = {"method": "synthetic bad tokens", "version": "1", "tokens": [{"start": 0, "end": len(text), "quote": text, "tag": "p"}],
                "categories": {"function": ["p"], "preposition": ["p"]}}
        with self.assertRaisesRegex(ValueError, "boundaries"):
            g.lexical_metrics.lexical(text, text, {"pos_tokens": data})

    def test_unknown_event_cannot_be_passed(self):
        def bad(c):
            c["inputs"]["events"] = [{"id": "event1", "span": {k: self.f.quote[k] for k in ("start", "end", "quote")},
                "event_time": None, "reference_time": None, "report_time": None, "status": "unknown", "condition": None, "basis": "unknown"}]
            c["inventory_audits"]["events"]["groups"][0]["entry_ids"] = ["event1"]
            c["annotations"]["tense"] = {"groups": [{"unit_ids": ["E00001"], "status": "pass", "reason": "试图将未知当一致"}]}
        with self.assertRaisesRegex(g.Blocked, "Unresolved event"):
            self.initial(bad)

    def test_unknown_time_strings_are_not_resolved_internal_events(self):
        def bad(c):
            c["inputs"]["events"] = [{"id": "event1", "span": {k: self.f.quote[k] for k in ("start", "end", "quote")},
                "event_time": "unknown", "reference_time": "未知", "report_time": "待定", "status": "completed", "condition": None, "basis": "internal"}]
            c["inventory_audits"]["events"]["groups"][0]["entry_ids"] = ["event1"]
            c["annotations"]["tense"] = {"groups": [{"unit_ids": ["E00001"], "status": "pass", "reason": "SYNTHETIC unresolved placeholders"}]}
        with self.assertRaisesRegex(g.Blocked, "Unresolved event"):
            self.initial(bad)

    def test_readability_score_and_denominators_are_visible(self):
        text = "The cat sat."
        syllables = [{"start": m.start(), "end": m.end(), "quote": m[0], "count": 1} for m in g.metrics.WORD.finditer(text)]
        sentence = [{"start": 0, "end": len(text), "quote": text}]
        row = g.semantic_metrics.readability(text, text, sentence, {"formula": "flesch_reading_ease", "basis": "SYNTHETIC syllable labels", "syllables": syllables})
        rendered = g.metric_report.values_text(row)
        self.assertIn("119.19", rendered)
        self.assertIn("词3", rendered)
        self.assertIn("音节3", rendered)

    def test_error_density_counts_explicit_error_not_context_quotes(self):
        p, _, _ = self.initial()
        s = g.load(self.f.run / "metric-plan.json")["units"]["S00001"]
        extra = {"kind": "quote", "start": self.f.text.index("日期待定"), "end": self.f.text.index("日期待定") + 4, "quote": "日期待定"}
        p["findings"] = [{"id": "F1", "dimension": "expression", "severity": "minor", "reading_effect": "none", "root_cause": "SYNTHETIC error",
            "impact": "SYNTHETIC", "recommendation": "SYNTHETIC", "evidence": [{"kind": "quote", **s}, extra]}]
        next(d for d in p["dimensions"] if d["id"] == "expression")["score"] = 85
        annotation = p["measurement_completion"]["annotations"]["grammar"]
        original = annotation["groups"][0]["unit_ids"]
        annotation["groups"] = [{"unit_ids": ["S00001"], "status": "issue", "reason": "SYNTHETIC local issue", "finding_ids": ["F1"]}]
        rest = [u for u in original if u != "S00001"]
        if rest:
            annotation["groups"].append({"unit_ids": rest, "status": "pass", "reason": "SYNTHETIC other units"})
        p["measurement_completion"]["error_spans"] = {"grammar": [{"start": 0, "end": 2, "quote": self.f.text[:2], "finding_id": "F1"}]}
        details = g.metric_completion(self.f.run, self.f.manifest, p, g.metric_review(self.f.run, p))
        row = next(r for r in details["rows"] if r["id"] == "grammar")
        self.assertEqual(row["values"]["error_positions"], 1)
        self.assertEqual(row["values"]["errors_per_1000_characters"], 1000 / g.load(self.f.run / "metrics.json")["visible_characters"])

    def test_anomaly_from_new_inventory_cannot_skip_context_review(self):
        with tempfile.TemporaryDirectory() as temp:
            f = Fixture(temp, candidate_text="共有20次测试，19次成功。上线日期待定。")
            previous = f.completion
            def completion():
                value = previous()
                start = f.text.index("20")
                value["inputs"]["numeric_fields"] = [{"id": "n1", "span": {"start": start, "end": start + 2, "quote": "20"}, "expected_literal": "21"}]
                value["inventory_audits"]["numeric_fields"]["groups"][0]["entry_ids"] = ["n1"]
                return value
            f.completion = completion
            _, _, verdict = f.reviews()
            verdict.pop("overall_score")
            grade = g.calculate(f.run, f.manifest, verdict)
            details = grade["quantitative_details"]
            self.assertIsNone(grade["overall_score"])
            self.assertIn("numbers", details["coverage"]["blocking_ids"])
            self.assertEqual(details["review_summary"]["candidates"], len(details["signals"]))
            self.assertTrue(any(s["kind"] == "numeric_field" and s["review_decision"] == "unreviewed" for s in details["signals"]))

    def test_requested_human_evaluation_without_data_stays_pending(self):
        with tempfile.TemporaryDirectory() as temp:
            f = Fixture(temp, human_evaluation=True)
            previous = f.completion
            def completion():
                value = previous()
                for spec in g.load(f.run / "metric-plan.json")["metrics"]:
                    if spec["mode"] == "human":
                        value["dispositions"][spec["id"]] = {"reason_code": "requires_human", "reason": "没有实际参与者观测。", "action": "按已获准协议取得去身份化观测。"}
                return value
            f.completion = completion
            _, _, verdict = f.reviews()
            verdict.pop("overall_score")
            grade = g.calculate(f.run, f.manifest, verdict)
            self.assertIsNone(grade["overall_score"])
            self.assertIn("human_comprehension", grade["quantitative_details"]["coverage"]["blocking_ids"])

    def test_one_reading_problem_on_two_paths_is_counted_once(self):
        _, _, v = self.initial()
        v["findings"] = [{"id": "F1", "reading_effect": "extra_burden", "root_cause": "SYNTHETIC scattered context",
            "dimension": "structure", "severity": "minor", "impact": "同一处表达在两个阅读路径造成回查。", "recommendation": "将必要条件与结论放近。", "evidence": [self.f.quote]}]
        next(d for d in v["dimensions"] if d["id"] == "structure")["score"] = 85
        for key in ("entry", "body"):
            v["paths"][key]["status"] = "minor_friction"
        v["overall_score"] = 85
        grade = g.calculate(self.f.run, self.f.manifest, v)
        row = next(r for r in grade["quantitative_details"]["rows"] if r["id"] == "reading_burden")
        self.assertEqual(row["values"]["extra_burden"], 1)
        self.assertEqual(row["values"]["extra_burden_finding_ids"], ["F1"])
        self.assertEqual(len(row["values"]["extra_burden_paths"]), 2)


if __name__ == "__main__":
    unittest.main()
