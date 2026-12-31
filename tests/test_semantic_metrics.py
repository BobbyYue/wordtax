"""Synthetic arithmetic and integrity tests, not semantic-quality evaluations."""

import copy
import importlib.util
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("semantic_metrics", ROOT / "scripts/semantic_metrics.py")
metrics = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(metrics)


def span(text, quote):
    start = text.index(quote)
    return {"start": start, "end": start + len(quote), "quote": quote}


class SemanticAggregateTests(unittest.TestCase):
    def setUp(self):
        self.text = "Alpha. Beta. Gamma. Delta."
        self.units = {name: span(self.text, quote) for name, quote in zip("abcd", self.text.split())}
        self.specifications = [{"id": "logic", "label": "Synthetic logic annotations",
                                "unit_ids": list("abcd"), "formula": "issue_rate"}]
        self.findings = [{"id": "F1", "evidence": [{"kind": "quote", **self.units["b"]}]}]

    def group(self, ids, status, **extra):
        return {"unit_ids": list(ids), "status": status, "reason": "Synthetic contextual reason", **extra}

    def aggregate(self, groups=(), missing=None, specifications=None, findings=None):
        annotation = {"groups": list(groups)}
        if missing is not None:
            annotation["missing"] = missing
        return metrics.aggregate(self.text, self.units, specifications or self.specifications,
                                 {"logic": annotation}, self.findings if findings is None else findings)[0]

    def missing(self):
        return {"reason_code": "requires_human", "reason": "Synthetic scope needs review",
                "action": "Obtain the missing review"}

    def test_issue_rate_uses_units_not_group_count_and_excludes_na(self):
        result = self.aggregate([self.group("ac", "pass"), self.group("b", "issue", finding_ids=["F1"]),
                                 self.group("d", "not_applicable")])
        self.assertEqual(result["state"], "measured")
        values = result["values"]
        self.assertEqual((values["checked"], values["eligible"], values["denominator"]), (4, 4, 3))
        self.assertEqual((values["issues"], values["passed"], values["excluded"]), (1, 2, 1))
        self.assertEqual(values["numerator"], 1)
        self.assertEqual(values["ratio"], 1 / 3)
        self.assertEqual(values["coverage"], 1)
        self.assertEqual(values["confirmed_lower_bound"], values["possible_upper_bound"])
        self.assertTrue(values["complete"])
        self.assertEqual(result["review_records"][1]["spans"][0]["quote"], "Beta.")

    def test_pass_rate_keeps_uncertainty_in_denominator(self):
        spec = [{**self.specifications[0], "formula": "pass_rate"}]
        result = self.aggregate([self.group("ac", "pass"), self.group("b", "uncertain"),
                                 self.group("d", "not_applicable")], specifications=spec)
        self.assertEqual(result["state"], "partial")
        values = result["values"]
        self.assertEqual(values["denominator"], 3)
        self.assertEqual(values["numerator"], 2)
        self.assertEqual(values["ratio"], 2 / 3)
        self.assertEqual(values["uncertainty_ratio"], 1 / 3)
        self.assertEqual(values["possible_upper_bound"], 1)
        self.assertEqual(values["coverage"], 1)
        self.assertTrue(values["ratio_is_lower_bound"])
        self.assertFalse(values["complete"])

    def test_zero_confirmed_issues_with_uncertainty_is_only_lower_bound(self):
        result = self.aggregate([self.group("abcd", "uncertain")])
        self.assertEqual(result["state"], "partial")
        self.assertEqual(result["values"]["confirmed_lower_bound"], 0)
        self.assertEqual(result["values"]["possible_upper_bound"], 1)
        self.assertEqual(result["values"]["uncertain"], 4)
        self.assertTrue(result["values"]["ratio_is_lower_bound"])

    def test_category_rate_counts_configured_positive_without_guessing_valence(self):
        spec = [{**self.specifications[0], "formula": "category_rate", "categories": ["explicit", "implicit"],
                 "positive": "explicit"}]
        result = self.aggregate([self.group("a", "explicit"), self.group("b", "implicit"),
                                 self.group("c", "uncertain"), self.group("d", "not_applicable")], specifications=spec)
        self.assertEqual(result["values"]["categories"], {"explicit": 1, "implicit": 1})
        self.assertEqual(result["values"]["issues"], 0)
        self.assertEqual(result["values"]["ratio"], 1 / 3)
        self.assertEqual(result["values"]["possible_upper_bound"], 2 / 3)

    def test_voice_ratio_counts_only_active_and_passive_not_other_classifications(self):
        text = "Active. Passive. Mixed. Other. Unclear."
        units = {str(i): span(text, word) for i, word in enumerate(text.split())}
        spec = {"id": "voice", "label": "Voice", "formula": "category_rate", "unit_ids": list(units),
                "categories": ["active", "passive", "mixed", "other"], "positive": "passive",
                "denominator_categories": ["active", "passive"], "mode": "semantic", "units": "sentences",
                "standard": "P/(A+P)", "excluded_reason": None}
        groups = [self.group([str(i)], status) for i, status in enumerate(["active", "passive", "mixed", "other", "uncertain"])]
        result = metrics.aggregate(text, units, [spec], {"voice": {"groups": groups}})[0]
        self.assertEqual(result["state"], "partial")
        values = result["values"]
        self.assertEqual((values["checked"], values["denominator"], values["outside_denominator"]), (5, 2, 3))
        self.assertEqual(values["ratio"], .5)
        self.assertEqual(values["uncertain"], 1)
        self.assertEqual(values["uncertain_in_denominator"], 0)
        self.assertEqual(values["categories"], {"active": 1, "passive": 1, "mixed": 1, "other": 1})
        self.assertEqual(values["coverage"], 1)
        self.assertFalse(values["ratio_is_lower_bound"])

    def test_voice_without_active_or_passive_has_no_ratio(self):
        spec = [{**self.specifications[0], "formula": "category_rate", "categories": ["active", "passive", "mixed", "other"],
                 "positive": "passive", "denominator_categories": ["active", "passive"]}]
        result = self.aggregate([self.group("ab", "mixed"), self.group("cd", "other")], specifications=spec)
        self.assertEqual(result["values"]["denominator"], 0)
        self.assertIsNone(result["values"]["ratio"])
        self.assertEqual(result["values"]["outside_denominator"], 4)

    def test_issues_count_units_while_linked_findings_are_deduplicated(self):
        findings = [{"id": "F1", "evidence": [{"kind": "quote", **self.units[unit]} for unit in "ab"]}]
        result = self.aggregate([self.group("a", "issue", finding_ids=["F1"]),
                                 self.group("b", "issue", finding_ids=["F1"]), self.group("cd", "pass")], findings=findings)
        self.assertEqual(result["values"]["issues"], 2)
        self.assertEqual(result["values"]["linked_finding_count"], 1)
        self.assertEqual(result["finding_ids"], ["F1"])
        self.assertNotIn("error_density", result["values"])

    def test_missing_with_groups_is_partial_and_only_checked_units_enter_ratio(self):
        result = self.aggregate([self.group("ac", "pass"), self.group("b", "issue", finding_ids=["F1"])], self.missing())
        self.assertEqual(result["state"], "partial")
        self.assertEqual(result["values"]["coverage"], .75)
        self.assertEqual(result["values"]["unreviewed"], 1)
        self.assertEqual(result["values"]["denominator"], 3)
        self.assertEqual(result["values"]["ratio"], 1 / 3)
        self.assertEqual(result["missing"], self.missing())

    def test_full_pass_with_missing_work_cannot_be_measured(self):
        result = self.aggregate([self.group("abcd", "pass")], self.missing())
        self.assertEqual(result["state"], "partial")
        self.assertFalse(result["values"]["complete"])
        self.assertEqual(result["values"]["coverage"], 1)

    def test_missing_entirely_is_unmeasured_and_never_zero_error_rate(self):
        result = self.aggregate(missing=self.missing())
        self.assertEqual(result["state"], "unmeasured")
        self.assertEqual(result["values"]["checked"], 0)
        self.assertEqual(result["values"]["coverage"], 0)
        self.assertIsNone(result["values"]["ratio"])
        self.assertIsNone(result["values"]["possible_upper_bound"])

    def test_all_inapplicable_has_reasons_and_no_ratio(self):
        result = self.aggregate([self.group("abcd", "not_applicable")])
        self.assertEqual(result["state"], "not_applicable")
        self.assertEqual(result["values"]["denominator"], 0)
        self.assertIsNone(result["values"]["ratio"])
        self.assertEqual(result["reasons"], ["Synthetic contextual reason"])

    def test_empty_eligibility_is_not_applicable(self):
        result = self.aggregate(specifications=[{**self.specifications[0], "unit_ids": []}])
        self.assertEqual(result["state"], "not_applicable")
        self.assertIsNone(result["values"]["coverage"])
        self.assertTrue(result["reasons"])

    def test_missing_record_still_prevents_na_when_only_checked_units_are_na(self):
        result = self.aggregate([self.group("ab", "not_applicable")], self.missing())
        self.assertEqual(result["state"], "partial")
        self.assertIsNone(result["values"]["ratio"])
        self.assertEqual(result["values"]["coverage"], .5)

    def test_omitted_contradictory_unit_cannot_make_a_false_pass(self):
        with self.assertRaisesRegex(ValueError, "Incomplete unit coverage"):
            self.aggregate([self.group("acd", "pass")])
        with self.assertRaisesRegex(ValueError, "explicit missing"):
            metrics.aggregate(self.text, self.units, self.specifications, {})

    def test_duplicate_and_unknown_ids_fail_closed(self):
        cases = [[self.group("aacd", "pass")],
                 [self.group("abc", "pass"), self.group("cd", "uncertain")],
                 [self.group("abcx", "pass")]]
        for groups in cases:
            with self.subTest(groups=groups), self.assertRaises(ValueError):
                self.aggregate(groups)
        for ids in (list("abcx"), list("aabcd")):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                self.aggregate(specifications=[{**self.specifications[0], "unit_ids": ids}])
        with self.assertRaisesRegex(ValueError, "Duplicate specification"):
            self.aggregate(specifications=self.specifications * 2)
        with self.assertRaisesRegex(ValueError, "Unknown annotation metric"):
            metrics.aggregate(self.text, self.units, self.specifications, {"forged": {"groups": []}})

    def test_ineligible_known_unit_is_not_accepted(self):
        with self.assertRaisesRegex(ValueError, "ineligible"):
            self.aggregate([self.group("abcd", "pass")], specifications=[{**self.specifications[0], "unit_ids": list("abc")}])

    def test_issue_needs_real_known_findings_not_only_ids(self):
        groups = [self.group("acd", "pass"), self.group("b", "issue", finding_ids=["F1"])]
        for findings in ([], ["F1"], [{"id": "F1", "evidence": []}],
                         [{"id": "F1", "evidence": [{"kind": "quote", **self.units["a"]}]}],
                         [{"id": "F1", "evidence": [{"kind": "quote", "file": "source.txt", **self.units["b"]}]}]):
            with self.subTest(findings=findings), self.assertRaises(ValueError):
                self.aggregate(groups, findings=findings)
        with self.assertRaisesRegex(ValueError, "linked findings"):
            self.aggregate([self.group("acd", "pass"), self.group("b", "issue")])

    def test_issue_group_needs_support_for_every_unit(self):
        with self.assertRaisesRegex(ValueError, "Each issue unit"):
            self.aggregate([self.group("ad", "pass"), self.group("bc", "issue", finding_ids=["F1"])])

    def test_unrelated_finding_cannot_piggyback_on_supported_issue(self):
        findings = self.findings + [{"id": "F2", "evidence": [{"kind": "quote", **self.units["a"]}]}]
        with self.assertRaisesRegex(ValueError, "Each linked issue finding"):
            self.aggregate([self.group("acd", "pass"), self.group("b", "issue", finding_ids=["F1", "F2"])], findings=findings)

    def test_pass_cannot_link_a_contradictory_finding(self):
        with self.assertRaisesRegex(ValueError, "contradictory"):
            self.aggregate([self.group("abcd", "pass", finding_ids=["F1"])])

    def test_touching_evidence_is_not_overlapping(self):
        end = self.units["a"]["end"]
        findings = [{"id": "F1", "evidence": [{"kind": "quote", "start": end, "end": end + 1, "quote": " "}]}]
        with self.assertRaisesRegex(ValueError, "overlapping"):
            self.aggregate([self.group("bcd", "pass"), self.group("a", "issue", finding_ids=["F1"])], findings=findings)

    def test_forged_original_spans_and_findings_are_rejected(self):
        for change in ({"quote": "forged"}, {"start": True}, {"end": len(self.text) + 1}):
            units = copy.deepcopy(self.units)
            units["b"].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                metrics.aggregate(self.text, units, self.specifications, {"logic": {"groups": [self.group("abcd", "pass")]}})
        findings = copy.deepcopy(self.findings)
        findings[0]["evidence"][0]["quote"] = "forged"
        with self.assertRaises(ValueError):
            self.aggregate([self.group("abcd", "pass")], findings=findings)
        with self.assertRaisesRegex(ValueError, "Duplicate known finding"):
            self.aggregate([self.group("abcd", "pass")], findings=self.findings * 2)

    def test_raw_aggregate_values_are_never_trusted(self):
        for forged in ({"ratio": 1}, {"values": {"issues": 0}}, {"state": "measured"}, {"denominator": 1}):
            group = {**self.group("abcd", "pass"), **forged}
            with self.subTest(forged=forged), self.assertRaisesRegex(ValueError, "Unknown annotation group field"):
                self.aggregate([group])
            with self.assertRaisesRegex(ValueError, "Unknown annotation field"):
                metrics.aggregate(self.text, self.units, self.specifications,
                                  {"logic": {"groups": [self.group("abcd", "pass")], **forged}})
        with self.assertRaisesRegex(ValueError, "Unknown specification field"):
            self.aggregate(specifications=[{**self.specifications[0], "ratio": 1}])

    def test_invalid_status_reasons_and_missing_records_fail(self):
        for group in ({**self.group("abcd", "pass"), "status": "perfect"},
                      {**self.group("abcd", "not_applicable"), "reason": " "},
                      {**self.group("abcd", "pass"), "unit_ids": []}):
            with self.subTest(group=group), self.assertRaises(ValueError):
                self.aggregate([group])
        for missing in ({}, {**self.missing(), "reason_code": "skip"}, {**self.missing(), "action": ""},
                        {**self.missing(), "ratio": 1}):
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                self.aggregate(missing=missing)
        with self.assertRaises(ValueError):
            metrics.aggregate(self.text, self.units, self.specifications, {"logic": {"missing": None}})

    def test_invalid_categories_and_formulas_fail(self):
        for update in ({"formula": "guessed_rate"}, {"formula": []},
                       {"formula": "category_rate"},
                       {"formula": "category_rate", "categories": ["clear", "clear"], "positive": "clear"},
                       {"formula": "category_rate", "categories": ["uncertain"], "positive": "uncertain"},
                       {"formula": "category_rate", "categories": ["clear"], "positive": "other"},
                       {"formula": "category_rate", "categories": ["clear", "vague"], "positive": "clear", "denominator_categories": ["vague"]},
                       {"formula": "category_rate", "categories": ["clear"], "positive": "clear", "denominator_categories": ["unknown"]},
                       {"formula": "category_rate", "categories": ["clear"], "positive": "clear", "denominator_categories": ["clear", "clear"]},
                       {"positive": "pass"}):
            with self.subTest(update=update), self.assertRaises(ValueError):
                self.aggregate([self.group("abcd", "pass")], specifications=[{**self.specifications[0], **update}])

    def test_rows_follow_specification_order_and_do_not_mutate_inputs(self):
        specifications = self.specifications + [{**self.specifications[0], "id": "other", "formula": "pass_rate"}]
        annotations = {key: {"groups": [self.group("abcd", "pass")]} for key in ("logic", "other")}
        arguments = [self.text, self.units, specifications, annotations, self.findings]
        before = copy.deepcopy(arguments)
        rows = metrics.aggregate(*arguments)
        self.assertEqual([row["id"] for row in rows], ["logic", "other"])
        self.assertEqual(arguments, before)
        rows[0]["review_records"][0]["unit_ids"].append("forged")
        self.assertEqual(arguments, before)


class ReadabilityTests(unittest.TestCase):
    def fixture(self, text="The cat sat on the mat.", counts=None):
        words = list(metrics.WORD.finditer(text))
        data = {"formula": "flesch_reading_ease", "basis": "Synthetic manually supplied syllables",
                "syllables": [{"start": match.start(), "end": match.end(), "quote": match.group(), "count": count}
                              for match, count in zip(words, counts if counts is not None else [1] * len(words))]}
        return text, text, [span(text, text)], data

    def test_exact_flesch_calculation(self):
        row = metrics.readability(*self.fixture())
        self.assertEqual(row["state"], "measured")
        self.assertEqual((row["values"]["words"], row["values"]["sentences"], row["values"]["syllables"]), (6, 1, 6))
        self.assertAlmostEqual(row["values"]["score"], 116.145)
        self.assertEqual(row["values"]["coverage"], 1)

    def test_multiple_sentences_multisyllables_and_out_of_order_annotations(self):
        text, masked, _, data = self.fixture("Happy people read. We go.", [2, 2, 1, 1, 1])
        data["syllables"].reverse()
        row = metrics.readability(text, masked, [span(text, "Happy people read."), span(text, "We go.")], data)
        self.assertEqual(row["values"]["syllables"], 7)
        self.assertEqual(row["values"]["sentences"], 2)
        self.assertAlmostEqual(row["values"]["score"], 85.8575)
        self.assertEqual([item["quote"] for item in row["review_records"]], ["Happy", "people", "read", "We", "go"])

    def test_no_data_is_unmeasured_with_no_guessed_syllables(self):
        text, masked, sentences, _ = self.fixture()
        row = metrics.readability(text, masked, sentences, None)
        self.assertEqual(row["state"], "unmeasured")
        self.assertIsNone(row["values"]["syllables"])
        self.assertIsNone(row["values"]["score"])
        self.assertEqual(row["values"]["checked"], 0)
        self.assertEqual(row["missing"]["reason_code"], "missing_input")

    def test_no_english_is_not_applicable(self):
        for text in ("", "... 123", "\u4e2d\u6587\u53e5\u5b50\u3002"):
            with self.subTest(text=text):
                row = metrics.readability(text, text, [], None)
                self.assertEqual(row["state"], "not_applicable")
                self.assertIsNone(row["values"]["score"])
                self.assertTrue(row["reasons"])

    def test_english_and_han_data_are_incompatible(self):
        for text in ("Hello \u4e16\u754c.", "\U00030000 Hello.", "\u4e2d\u6587"):
            arguments = self.fixture(text)
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "Han"):
                metrics.readability(*arguments)
        row = metrics.readability("Hello \u4e16\u754c.", "Hello \u4e16\u754c.", [], None)
        self.assertEqual(row["state"], "unmeasured")

    def test_only_visible_tokens_are_counted_with_original_offsets(self):
        text = "`\u4e2d\u6587` The cat."
        masked = "     The cat."
        data = {"formula": "flesch_reading_ease", "basis": "Synthetic supplied counts",
                "syllables": [{**span(text, word), "count": 1} for word in ("The", "cat")]}
        row = metrics.readability(text, masked, [span(text, "The cat.")], data)
        self.assertEqual(row["state"], "measured")
        self.assertEqual(row["values"]["words"], 2)
        self.assertEqual(row["review_records"][0]["start"], 5)

    def test_hyphenated_and_apostrophe_tokens_use_standard_regex(self):
        arguments = self.fixture("Don't re-read Mary's note.")
        row = metrics.readability(*arguments, word_pattern=re.compile(r"[A-Za-z]+(?:['\u2019-][A-Za-z]+)*"))
        self.assertEqual(row["values"]["words"], 4)

    def test_missing_duplicate_and_non_token_syllables_raise(self):
        for change in (lambda items: items[:-1], lambda items: items + [items[0]],
                       lambda items: [{**items[0], "end": items[0]["end"] + 1, "quote": "The "}] + items[1:],
                       lambda items: [{**items[0], "quote": "forged"}] + items[1:]):
            text, masked, sentences, data = self.fixture()
            data["syllables"] = change(data["syllables"])
            with self.subTest(data=data), self.assertRaises(ValueError):
                metrics.readability(text, masked, sentences, data)

    def test_syllable_count_requires_positive_non_boolean_integer(self):
        for count in (0, -1, 1.5, True, "1", None):
            arguments = self.fixture()
            arguments[3]["syllables"][0]["count"] = count
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, "integer >= 1"):
                metrics.readability(*arguments)

    def test_sentence_count_and_exact_coverage_are_required(self):
        text, masked, sentences, data = self.fixture("The cat. We go.")
        for supplied in ([], 2, [span(text, "The cat.")], sentences * 2,
                         [span(text, "The cat."), span(text, ".")]):
            with self.subTest(sentences=supplied), self.assertRaises(ValueError):
                metrics.readability(text, masked, supplied, data)

    def test_forged_formula_counts_scores_and_unknown_fields_raise(self):
        for update in ({"formula": "chinese_readability"}, {"score": 100}, {"word_count": 6},
                       {"sentence_count": 1}, {"basis": ""}, {"syllables": None}):
            text, masked, sentences, data = self.fixture()
            data.update(update)
            with self.subTest(update=update), self.assertRaises(ValueError):
                metrics.readability(text, masked, sentences, data)
        with self.assertRaises(ValueError):
            metrics.readability("Word.", "Word.", [span("Word.", "Word.")], {})

    def test_mask_cannot_change_text_or_shift_offsets(self):
        for masked in ("The cat sat on the mat", "The dog sat on the mat."):
            text, _, sentences, data = self.fixture()
            with self.subTest(masked=masked), self.assertRaises(ValueError):
                metrics.readability(text, masked, sentences, data)

    def test_custom_regex_cannot_omit_or_redefine_tokens(self):
        for pattern in (r"[A-Za-z]{4,}", r"[", re.compile(b"[A-Za-z]+"), 3):
            with self.subTest(pattern=pattern), self.assertRaises(ValueError):
                metrics.readability(*self.fixture(), word_pattern=pattern)

    def test_readability_does_not_mutate_supplied_annotations(self):
        arguments = self.fixture()
        before = copy.deepcopy(arguments)
        row = metrics.readability(*arguments)
        row["review_records"][0]["count"] = 99
        self.assertEqual(arguments, before)


if __name__ == "__main__":
    unittest.main()
