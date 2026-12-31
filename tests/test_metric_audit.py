"""Audit regressions; fixtures and snippets are fictional."""
from copy import deepcopy
import hashlib
import importlib.metadata
import unittest

from test_grader import g


CATALOG = g.load(g.ROOT / "config/metric-standards.json")
CONFIG = g.load(g.ROOT / "config/metrics.json")
RESOURCES = g.ROOT / "config/general-language-resources.json"


def run(text, key, inputs=None, sources=(), presentation_count=0):
    result = g.metrics.measure(text, CONFIG, inputs, sources, presentation_count)
    return next(r for r in result["rows"] if r["id"] == key)


def locate(text, quote):
    a = text.index(quote)
    return {"start": a, "end": a + len(quote), "quote": quote}


class ContractAudit(unittest.TestCase):
    def test_all_sixty_have_a_calculation_and_a_decision_rule(self):
        specs = CATALOG["metrics"]
        self.assertEqual(len(specs), 60)
        for spec in specs:
            self.assertTrue(spec["standard"].strip(), spec["id"])
            self.assertTrue(spec.get("calculation", spec["formula"]).strip(), spec["id"])
        invalid = deepcopy(CATALOG)
        del next(s for s in invalid["metrics"] if s["id"] == "grammar")["calculation"]
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            g.metric_contract.build("正文。", g.metrics.measure("正文。", CONFIG),
                {"profile": "functional", "presentation": "not_applicable"}, invalid)

    def test_table_cells_keep_optional_trailing_cell_and_inline_pipes(self):
        text = "A | B\n---|---\n[see](https://example.test/a|b) | finish\n| one `a|b` | two"
        result = g.metrics.measure(text, CONFIG)
        cells = [b for b in result["block_units"] if b["kind"] == "cell"]
        self.assertEqual([b["quote"] for b in cells], ["A", "B", "see", "finish", "one", "two"])
        self.assertEqual(run(text, "cell")["values"]["count"], 6)

    def test_sentence_initial_decimal_and_etc_have_explicit_boundaries(self):
        text = "Dr. Ames has 2.5. This is I. Next comes etc. Then stop."
        result = g.metrics.measure(text, CONFIG)
        self.assertEqual([s["quote"] for s in result["sentence_units"]],
                         ["Dr. Ames has 2.5.", "This is I.", "Next comes etc.", "Then stop."])

    def test_empty_and_conflicting_lists_cannot_invent_vocabulary_rates(self):
        for table in ({"version": "1", "entries": []},
                      {"version": "1", "entries": ["go"], "lemma_basis": "v1",
                       "lemma_map": {"WENT": "go", "went": "be"}}):
            with self.assertRaises(ValueError):
                run("WENT", "en_word", {"wordlists": {"en_word": table}})
        table = {"version": "1", "entries": ["go"], "lemma_basis": "v1", "lemma_map": {"WENT": "GO"}}
        self.assertEqual(run("Went", "en_word", {"wordlists": {"en_word": table}})["values"]["outside"], 0)

    def test_term_anchor_excludes_code_substrings_and_cross_block_fake_explanation(self):
        text = "`ROI` ANDROID\n\nROI\n\n实际投入产出。"
        intro = text.index("ROI", text.index("ANDROID") + len("ANDROID"))
        result = run(text, "terms", {"terms": [{"term": "ROI",
            "explanation": {"start": intro, "end": len(text), "quote": text[intro:]}}]})["values"]
        self.assertEqual((result["explained"], result["locations"][0]["start"]), (0, intro))
        with self.assertRaisesRegex(ValueError, "first visible"):
            run(text, "terms", {"terms": [{"term": "ROI", "span": locate(text, "ROI")}]})

    def test_name_offsets_are_deduplicated_and_respect_ascii_word_edges(self):
        result = run("ZetaCorp vs Zeta", "names", {"names": [
            {"nonstandard": ["Zeta"]}, {"nonstandard": ["Zeta"]}]})
        self.assertEqual(result["values"]["occurrences"], 1)

    def test_source_number_cannot_use_bare_expected_value_or_part_of_larger_value(self):
        text = "增长10%。"
        field = {"span": locate(text, "10%"), "expected_literal": "10%"}
        for context in (None, "old: 110%", "old: -10%"):
            with self.subTest(context=context):
                values = run(text, "numbers", {"numeric_fields": [
                    {**field, "source_index": 0, "source_quote": context}]}, [context])["values"]
                self.assertEqual((values["matched"], values["pending"], values["denominator"]), (0, 1, 1))
        context = "old: 10 %."
        values = run(text, "numbers", {"numeric_fields": [
            {**field, "source_index": 0, "source_quote": context}]}, [context])["values"]
        self.assertEqual((values["matched"], values["pending"]), (1, 0))

    def test_rounding_bound_and_visible_markdown_arithmetic(self):
        calc = g.metrics.factual_checks.calculate
        text = "8÷3"
        spec = {"operation": "ratio", "operands": [locate(text, "8"), locate(text, "3")],
                "basis": "fictional same-unit ratio", "result": "2.67"}
        self.assertEqual(calc(spec, text)["status"], "match")
        with self.assertRaisesRegex(ValueError, "half"):
            calc({**spec, "result": "9", "tolerance": "7"}, text)
        self.assertEqual(run("2 * 3 = 6", "numeric_consistency", {"numeric_fields": []})["values"]["matched"], 1)

    def test_native_sheet_numeric_fields_are_parsed_by_columns(self):
        check = g.metrics.factual_checks.field_in_quote
        row = '[row=7] Test app,58.29,94.4%,48.5%,"1,441",110%,-10%'
        self.assertTrue(check("94.4%", row))
        self.assertTrue(check("1,441", row))
        self.assertFalse(check("10%", row))
        self.assertFalse(check("441", row))
        self.assertFalse(check("94.4", row))
        self.assertFalse(check("441", 'Raw prose amount 1,441.'))
        multiline = '[row=1] "first line\nsecond line, not a field",75%,44%\n[row=2] App,111%,44%'
        self.assertTrue(check("75%", multiline))
        self.assertTrue(check("111%", multiline))
        self.assertFalse(check("not a field", multiline))

    def test_date_format_invalid_timestamp_and_compact_digits_are_distinct(self):
        parse = g.metrics.date_checks.parse
        self.assertEqual(parse("2026-02-29T10:00:00Z")["status"], "invalid")
        self.assertEqual(parse("2026-01-10T10:00+01:60")["status"], "invalid")
        self.assertEqual(parse("20260110")["status"], "unsupported")
        self.assertEqual(parse("2026年1/10")["status"], "unsupported")

    def test_page_partial_does_not_invent_empty_screens(self):
        text = "甲乙。\n丙丁。"
        geometry = [{"state": "default", "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
                     "capture_method": "fictional line", "presentation_index": 0, "viewport_height": 100,
                     "content_height": 400, "unmeasured_content": ["first and third screens"],
                     "lines": [{"id": "one", "block_id": "b", "span": locate(text, "丙丁。"),
                                "y": 100, "height": 15, "font_size": 12, "line_height": 16}]}]
        observed = run(text, "screen_chars", {"geometry": geometry}, presentation_count=1)["values"][0]
        self.assertEqual((observed["first"], observed["median"], observed["observed_screens"]), (None, 3, 1))
        self.assertEqual(observed["total_screen_bins"], 4)

    def test_category_metric_rejects_generic_pass_instead_of_a_category(self):
        text = "Read it."
        unit = {"S": locate(text, text)}
        spec = [{"id": "voice", "label": "Voice", "formula": "category_rate", "unit_ids": ["S"],
                 "categories": ["active", "passive"], "positive": "passive"}]
        with self.assertRaisesRegex(ValueError, "status"):
            g.semantic_metrics.aggregate(text, unit, spec, {"voice": {"groups": [
                {"unit_ids": ["S"], "status": "pass", "reason": "no category"}]}})

    def test_defensive_issue_cannot_emit_zero_without_actual_excessive_span(self):
        text = "不能确认。"
        result = g.metrics.measure(text, CONFIG)
        candidate = next(s for s in result["signals"] if s["kind"] == "defensive")
        findings = [{"id": "F", "evidence": [{"kind": "quote", "start": 0, "end": len(text), "quote": text}]}]
        with self.assertRaisesRegex(ValueError, "exact excessive_span"):
            g.metric_report.reviewed(text, result, {"groups": [{"signal_ids": [candidate["id"]],
                "decision": "issue", "reason": "SYNTHETIC", "finding_ids": ["F"]}]}, findings)


class DownloadedResourceAudit(unittest.TestCase):
    def prepared(self, text, config):
        masked = g.metrics.visible_mask(text)
        sentences = g.metrics.sentences(text, masked, g.metrics.units(text, masked))
        prepared, receipts, paths = g.measurement_resources.prepare(text, masked, config, RESOURCES.parent,
            formula_text=g.metrics.prose_mask(masked, sentences))
        return masked, sentences, prepared, {r["resource"]: r for r in receipts}, paths

    def test_cmudict_can_measure_prose_but_not_guess_an_unknown_word(self):
        config = g.load(RESOURCES)
        config.pop("english_pos")
        text = "# Unlookedupxq Heading\n\nThe small cat jumps over the log.\n\n123"
        masked, sentences, inputs, receipts, _ = self.prepared(text, config)
        self.assertEqual(receipts["readability"]["status"], "ready")
        values = g.semantic_metrics.readability(text, masked, sentences, inputs["readability"], sentence_scope=True)["values"]
        self.assertEqual((values["words"], values["sentences"], values["syllables"]), (7, 1, 8))
        self.assertAlmostEqual(values["score"], 103.04428571428573)
        _, _, inputs, receipts, _ = self.prepared("The unlookedupxq moves.", config)
        self.assertNotIn("readability", inputs)
        self.assertEqual(receipts["readability"]["unresolved_forms"], ["unlookedupxq"])

    def test_corrupted_resource_is_not_an_empty_list_or_fabricated_score(self):
        config = g.load(RESOURCES)
        config.pop("english_pos")
        config["syllables"]["sha256"] = "0" * 64
        _, _, inputs, receipts, _ = self.prepared("The small cat jumps.", config)
        self.assertNotIn("readability", inputs)
        self.assertEqual(receipts["readability"]["status"], "unavailable")
        self.assertEqual(len(inputs["wordlists"]["en_word"]["entries"]), 10296)

    def test_real_mixed_pos_and_chinese_frequency_from_versioned_resources(self):
        for name in ("nltk", "jieba", "wordfreq"):
            try:
                importlib.metadata.version(name)
            except importlib.metadata.PackageNotFoundError:
                self.skipTest("Install optional language runtime for the public-resource integration test")
        text = "中文团队通过邮件确认，and the team can test it."
        masked, sentences, inputs, receipts, _ = self.prepared(text, g.load(RESOURCES))
        self.assertEqual(receipts["pos_tokens"]["status"], "ready")
        self.assertEqual(receipts["zh_words"]["status"], "ready")
        self.assertNotIn("readability", inputs)
        rows = {r["id"]: r for r in g.lexical_metrics.lexical(text, masked, inputs, sentences)}
        self.assertEqual(rows["function_words"]["state"], "measured")
        self.assertGreater(rows["zh_words"]["values"]["known"], 0)
        self.assertTrue({"en", "zh"} <= {t["tag"].split("/")[0] for t in inputs["pos_tokens"]["tokens"]})
