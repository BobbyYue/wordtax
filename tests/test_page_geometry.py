"""Synthetic scroll observations test data controls, not a live Lark page."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_grader import Fixture, g

page = g.metrics.page_geometry
TEXT = "甲乙。\n\n丙丁。\n\n戊己。"


def at(quote):
    start = TEXT.index(quote)
    return {"start": start, "end": start + len(quote), "quote": quote}


def complete_plan():
    native = {"document_id": "synthetic-doc", "revision_id": 7, "resources": [],
              "blocks": [{"id": "P%d" % i, "type": "p", "starts": [at(q)["start"]], "length": len(q)}
                         for i, q in enumerate(("甲乙。", "丙丁。", "戊己。"), 1)]}
    value = page.plan(TEXT, TEXT, native, "https://synthetic.example/document")
    for name in ("fold_inventory", "gap_inventory", "navigation_inventory"):
        value[name].update(checked=True, basis="SYNTHETIC fixed fixture inventory, not an actual observation")
    return value


def line(number):
    return {"id": "P%d-L1" % number, "span": at(("甲乙。", "丙丁。", "戊己。")[number - 1]),
            "y": (number - 1) * 80, "height": 24, "font_size": 16, "line_height": 24, "block_id": "P%d" % number}


def frames():
    value = []
    for i, (top, numbers) in enumerate(((0, [1, 2]), (70, [2, 3]), (140, [3]))):
        value.append({"state": "default", "text_sha256": page.sha(TEXT), "document_url": "https://synthetic.example/document",
                      "revision_id": "7", "capture_id": "capture-%d" % i, "scroll_top": top,
                      "presentation_index": i, "viewport_width": 800, "viewport_height": 100, "content_height": 240,
                      "capture_method": "SYNTHETIC rectangles, not a browser capture", "lines": [line(n) for n in numbers],
                      "unmeasured_content": [], "paragraph_gaps": []})
    for i in (0, 1):
        value[i]["paragraph_gaps"].append({"from_block": "P%d" % (i + 1), "to_block": "P%d" % (i + 2),
            "gap": 56, "line_height": 24, "presentation_index": i, "method": "SYNTHETIC sibling rectangles"})
    return value


def measure(pages):
    return g.metrics.measure(TEXT, g.load(g.ROOT / "config/metrics.json"), {"geometry": pages}, presentation_count=3)


class PageGeometry(unittest.TestCase):
    def test_native_plan_freezes_revision_and_does_not_invent_fold_or_navigation_checks(self):
        value = page.plan(TEXT, TEXT, {"document_id": "synthetic", "revision_id": 8,
            "blocks": [], "resources": [{"type": "whiteboard", "token": "fake-board"}]}, "https://synthetic.example/doc")
        self.assertEqual(value["revision_id"], "8")
        self.assertFalse(value["fold_inventory"]["checked"])
        self.assertFalse(value["navigation_inventory"]["checked"])
        self.assertEqual(value["visual_inventory"]["items"][0]["status"], "unobserved")

    def test_overlapping_viewports_merge_once_with_full_original_text_coverage(self):
        merged = page.merge(complete_plan(), frames(), 3)
        self.assertEqual(len(merged[0]["lines"]), 3)
        rows = {r["id"]: r for r in measure(merged)["rows"]}
        for key in g.measurement_preflight.PAGE_METRICS:
            self.assertEqual(rows[key]["values"][0]["text_coverage"], 1)
            self.assertTrue(rows[key]["values"][0]["capture_complete"])
        self.assertTrue(rows["spacing"]["values"][0]["spacing_complete"])
        self.assertAlmostEqual(rows["spacing"]["values"][0]["paragraph_ratio_median"], 56 / 24)

    def test_virtualized_missing_blocks_are_resolved_only_if_later_actually_captured(self):
        observations = frames()
        observations[0]["unmeasured_content"] = [{"block": "P3", "reason_code": "not_loaded", "reason": "SYNTHETIC not in first DOM"}]
        self.assertFalse(page.merge(complete_plan(), observations, 3)[0]["unmeasured_content"])
        observations[0]["unmeasured_content"][0]["reason_code"] = "text_mismatch"
        self.assertTrue(page.merge(complete_plan(), observations, 3)[0]["unmeasured_content"])

    def test_partial_capture_names_exact_uncovered_source_spans(self):
        merged = page.merge(complete_plan(), frames()[:1], 3)
        record = next(r for r in measure(merged)["rows"] if r["id"] == "screen_chars")["values"][0]
        self.assertLess(record["text_coverage"], 1)
        self.assertEqual(record["missing_text_spans"], [{"start": at("戊己。")["start"], "end": len(TEXT)}])
        self.assertFalse(record["capture_complete"])
        self.assertTrue(record["missing_scroll_ranges"])

    def test_single_full_dom_does_not_require_repeated_scrolling_or_duplicate_measurements(self):
        observation = frames()[0]
        observation["lines"] = [line(n) for n in (1, 2, 3)]
        observation["paragraph_gaps"].extend(frames()[1]["paragraph_gaps"])
        result = measure(page.merge(complete_plan(), [observation], 3))
        value = next(r for r in result["rows"] if r["id"] == "screen_chars")["values"][0]
        self.assertTrue(value["capture_complete"])
        self.assertEqual(value["collection_mode"], "full_dom_capture")

    def test_adding_another_full_dom_observation_does_not_revoke_complete_coverage(self):
        one = frames()[0]
        one["lines"] = [line(n) for n in (1, 2, 3)]
        one["paragraph_gaps"].extend(frames()[1]["paragraph_gaps"])
        another = copy.deepcopy(one)
        another["capture_id"] = "another-full-observation"
        for observations in ([one], [one, another]):
            value = next(r for r in measure(page.merge(complete_plan(), observations, 3))["rows"] if r["id"] == "screen_chars")["values"][0]
            self.assertTrue(value["capture_complete"])
            self.assertFalse(value["missing_scroll_ranges"])

    def test_later_exact_same_scope_capture_resolves_loading_text_mismatch_not_style_gaps(self):
        for code, resolved in (("text_mismatch", True), ("mixed_metrics", False)):
            observations = frames()
            observations[0]["unmeasured_content"] = [{"block": "P3", "span": at("戊己。"), "reason_code": code,
                                                      "reason": "SYNTHETIC temporary loading or real style gap"}]
            merged = page.merge(complete_plan(), observations, 3)
            self.assertEqual(not merged[0]["unmeasured_content"], resolved)

    def test_folded_middle_paragraph_creates_a_new_measured_visible_boundary(self):
        value = complete_plan()
        value["fold_inventory"]["items"] = [{"id": "fold-mid", "span": at("丙丁。"), "default_collapsed": True}]
        default = frames()[0]
        default["content_height"] = 104
        default["lines"] = [line(1), {**line(3), "y": 80}]
        default["hidden_spans"] = [{**at("丙丁。"), "reason": "SYNTHETIC hidden middle paragraph"}]
        default["paragraph_gaps"] = [{"from_block": "P1", "to_block": "P3", "gap": 56, "line_height": 24,
                                     "presentation_index": 0, "method": "SYNTHETIC measured new visible sibling boundary"}]
        expanded = frames()
        for f in expanded:
            f.update(state="expanded", capture_id="expanded-" + f["capture_id"])
        result = page.merge(value, [default, *expanded], 3)[0]
        self.assertEqual(result["capture_audit"]["gap_inventory"]["pairs"], [{"from_block": "P1", "to_block": "P3"}])
        self.assertEqual(len(result["capture_audit"]["paragraph_gaps"]), 1)
        self.assertTrue(result["capture_summary"]["spacing_complete"])
        default["paragraph_gaps"] = []
        self.assertFalse(page.merge(value, [default, *expanded], 3)[0]["capture_summary"]["spacing_complete"])

    def test_cross_state_viewport_and_downstream_cross_revision_mixing_are_rejected(self):
        value = complete_plan()
        value["fold_inventory"]["items"] = [{"id": "fold1", "span": at("戊己。"), "default_collapsed": True}]
        default = frames()[0]
        default["content_height"] = 100
        default["hidden_spans"] = [{**at("戊己。"), "reason": "SYNTHETIC actual default fold"}]
        expanded = frames()
        for f in expanded:
            f.update(state="expanded", capture_id="expanded-" + f["capture_id"])
        pages = page.merge(value, [default, *expanded], 3)
        for field in ("revision_id", "document_url", "viewport_width"):
            changed = copy.deepcopy(pages)
            if field == "viewport_width":
                changed[1][field] = 400
            else:
                changed[1]["capture_audit"][field] = "different"
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "different documents, revisions or viewport"):
                measure(changed)
        expanded[0]["viewport_width"] = 400
        with self.assertRaisesRegex(ValueError, "same viewport"):
            page.merge(value, [default, *expanded], 3)

    def test_changing_url_revision_text_width_or_layout_cannot_be_merged(self):
        for field, bad in (("document_url", "https://another.example/doc"), ("revision_id", "8"),
                           ("text_sha256", "changed"), ("viewport_width", 700), ("content_height", 250)):
            observations = frames()
            observations[1][field] = bad
            with self.subTest(field=field), self.assertRaises(ValueError):
                page.merge(complete_plan(), observations, 3)

    def test_duplicate_capture_ids_and_conflicting_line_coordinates_are_rejected(self):
        for change in ("capture-id", "line-y", "line-wrap"):
            observations = frames()
            if change == "capture-id":
                observations[1]["capture_id"] = observations[0]["capture_id"]
            elif change == "line-y":
                observations[1]["lines"][0]["y"] += 10
            else:
                observations[1]["lines"][0]["span"] = {"start": 6, "end": 8, "quote": TEXT[6:8]}
            with self.subTest(change=change), self.assertRaises(ValueError):
                page.merge(complete_plan(), observations, 3)

    def test_one_gap_measurement_cannot_complete_all_paragraph_boundaries(self):
        observations = frames()
        observations[1]["paragraph_gaps"] = []
        value = next(r for r in measure(page.merge(complete_plan(), observations, 3))["rows"] if r["id"] == "spacing")["values"][0]
        self.assertIsNotNone(value["paragraph_ratio_median"])
        self.assertFalse(value["spacing_complete"])
        self.assertEqual(value["missing_paragraph_pairs"], [{"from_block": "P2", "to_block": "P3"}])

    def test_unchecked_folds_cannot_be_assumed_absent(self):
        value = complete_plan()
        value["fold_inventory"]["checked"] = False
        merged = page.merge(value, frames(), 3)
        result = next(r for r in measure(merged)["rows"] if r["id"] == "screen_chars")["values"][0]
        self.assertFalse(result["capture_complete"])

    def test_missing_expanded_state_stays_incomplete_even_when_default_text_is_full(self):
        value = complete_plan()
        value["fold_inventory"]["items"] = [{"id": "fold1", "span": at("戊己。"), "default_collapsed": True}]
        merged = page.merge(value, frames(), 3)
        self.assertFalse(merged[0]["capture_summary"]["capture_complete"])
        self.assertTrue(all(not r["values"][0]["capture_complete"] for r in measure(merged)["rows"]
                            if r["id"] in g.measurement_preflight.PAGE_METRICS))

    def test_default_and_expanded_are_separate_and_hidden_text_is_not_missing(self):
        value = complete_plan()
        value["fold_inventory"]["items"] = [{"id": "fold1", "span": at("戊己。"), "default_collapsed": True}]
        default = frames()[0]
        default["content_height"] = 100
        default["hidden_spans"] = [{**at("戊己。"), "reason": "SYNTHETIC actual fold span"}]
        expanded = frames()
        for f in expanded:
            f.update(state="expanded", capture_id="expanded-" + f["capture_id"])
        merged = page.merge(value, [default, *expanded], 3)
        result = next(r for r in measure(merged)["rows"] if r["id"] == "screen_chars")["values"]
        self.assertEqual([r["state"] for r in result], ["default", "expanded"])
        self.assertTrue(all(r["text_coverage"] == 1 and r["capture_complete"] for r in result))

    def test_geometry_does_not_certify_unseen_figures_or_unchecked_navigation(self):
        value = complete_plan()
        value["visual_inventory"]["items"] = [{"id": "chart1", "status": "unobserved"}]
        merged = page.merge(value, frames(), 3)
        record = next(r for r in measure(merged)["rows"] if r["id"] == "screen_chars")["values"][0]
        self.assertTrue(record["capture_complete"])
        self.assertFalse(record["presentation_complete"])
        value["visual_inventory"]["items"][0].update(status="observed", presentation_index=2, observation="SYNTHETIC chart inspected")
        self.assertTrue(page.merge(value, frames(), 3)[0]["capture_summary"]["presentation_complete"])
        value["navigation_inventory"]["checked"] = False
        self.assertFalse(page.merge(value, frames(), 3)[0]["capture_summary"]["presentation_complete"])

    def test_page_observations_must_reference_real_bound_evidence_indices(self):
        value = complete_plan()
        value["visual_inventory"]["items"] = [{"id": "chart1", "status": "observed", "presentation_index": 99, "observation": "SYNTHETIC"}]
        with self.assertRaisesRegex(ValueError, "bound presentation"):
            page.merge(value, frames(), 3)

    def test_legacy_full_text_lines_are_preserved_but_not_certified_complete(self):
        legacy = frames()[0]
        legacy["lines"] = [line(i) for i in (1, 2, 3)]
        value = next(r for r in measure([legacy])["rows"] if r["id"] == "screen_chars")["values"][0]
        self.assertEqual(value["text_coverage"], 1)
        self.assertFalse(value["capture_complete"])

    def test_page_preflight_gets_ready_only_after_full_data_and_gap_coverage(self):
        observations = page.merge(complete_plan(), frames(), 3)
        measured = measure(observations)
        plan = {"text_sha256": page.sha(TEXT), "metrics": [{"id": key, "label": key, "mode": "geometry", "excluded_reason": ""}
                for key in sorted(g.measurement_preflight.PAGE_METRICS)]}
        checked = g.measurement_preflight.build(plan, {"geometry": observations}, [], [], measured)
        self.assertTrue(all(row["state"] == "ready" for row in checked["metrics"]))
        self.assertTrue(checked["page_evidence_complete"])

    def test_collector_not_another_reviewer_owns_missing_visual_evidence(self):
        details = {"coverage": {"blocking_ids": ["visual_obstacles"]}, "rows": [{"id": "visual_obstacles", "label": "Checks",
                   "missing": {"reason_code": "missing_input"}}]}
        preflight = {"page_evidence_complete": False, "sources": [], "metrics": [
            {"id": key, "state": "ready"} for key in g.measurement_preflight.PAGE_METRICS]}
        result = g.measurement_preflight.repairable(details, preflight, {"metrics": [{"id": "visual_obstacles", "mode": "semantic"}]})
        self.assertFalse(result["candidates"])
        self.assertEqual(result["unavailable"][0]["owner"], "page_collector")

    def test_complete_page_reaches_existing_checks_but_unseen_objects_cannot_be_bypassed(self):
        for unseen in (False, True):
            with self.subTest(unseen=unseen), tempfile.TemporaryDirectory() as temp:
                fixture = Fixture(temp, presentation="available", candidate_text=TEXT)
                capture_plan = complete_plan()
                if unseen:
                    capture_plan["visual_inventory"]["items"] = [{"id": "diagram1", "status": "unobserved"}]
                pages = page.merge(capture_plan, frames(), 3)
                metrics_input = fixture.save("page-input.json", {"geometry": pages})
                evidence = []
                for i in range(3):
                    path = fixture.root / ("view%d.txt" % i)
                    path.write_text("SYNTHETIC bound viewport observation, not a browser screenshot", encoding="utf-8")
                    evidence.append(path)
                fixture.run = fixture.root / "page-run"
                g.prepare(argparse.Namespace(task=fixture.task_path, artifact=fixture.candidate, run_dir=fixture.run,
                    source=[fixture.source], original=[], presentation=evidence, benchmark=[], metrics_input=metrics_input))
                fixture.manifest = g.load(fixture.run / "manifest.json")
                completion = fixture.completion()
                completion["inputs"]["geometry"] = pages
                value = {"measurement_completion": completion, "findings": [], "metric_review": {"groups": []}}
                base = g.metric_review(fixture.run, value)
                if unseen:
                    with self.assertRaisesRegex(g.Blocked, "Missing metric needs a concrete cause.*(visual_obstacles|professional_checks)"):
                        g.metric_completion(fixture.run, fixture.manifest, value, base)
                else:
                    result = g.metric_completion(fixture.run, fixture.manifest, value, base)
                    selected = {"professional_checks", "visual_obstacles", *g.measurement_preflight.PAGE_METRICS}
                    self.assertTrue(all(r["execution_complete"] for r in result["rows"] if r["id"] in selected))

    def test_cli_preserves_raw_captures_and_refuses_overwriting_an_existing_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "plan.json").write_text(json.dumps(complete_plan()), encoding="utf-8")
            (root / "captures.json").write_text(json.dumps(frames()), encoding="utf-8")
            command = [sys.executable, "-B", str(g.ROOT / "scripts/page_geometry.py"), "merge", "--plan", str(root / "plan.json"),
                       "--capture", str(root / "captures.json"), "--out-dir", str(root / "output")]
            for i in range(3):
                item = root / ("view%d.txt" % i)
                item.write_text("SYNTHETIC evidence, not a real screenshot", encoding="utf-8")
                command.extend(["--presentation", str(item)])
            first = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(json.loads((root / "output/raw-captures.json").read_bytes()), frames())
            self.assertIn("geometry", json.loads((root / "output/metrics-input.json").read_bytes()))
            pages = json.loads((root / "output/metrics-input.json").read_bytes())["geometry"]
            files = page.bound_files(pages, root)
            self.assertEqual({f.name for f in files}, {"raw-captures.json", "plan.json"})
            fixture = Fixture(root, presentation="available", candidate_text=TEXT)
            frozen = root / "frozen-page-run"
            g.prepare(argparse.Namespace(task=fixture.task_path, artifact=fixture.candidate, run_dir=frozen,
                source=[fixture.source], original=[], presentation=[root / ("view%d.txt" % i) for i in range(3)],
                benchmark=[], metrics_input=root / "output/metrics-input.json"))
            originals = {Path(item["original"]).resolve() for item in g.load(frozen / "manifest.json")["files"] if item["role"] == "original"}
            self.assertTrue(set(files) <= originals)
            (root / "output/raw-captures.json").write_text("SYNTHETIC changed file", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "capture file changed"):
                page.bound_files(pages, root)
            with self.assertRaisesRegex(g.Blocked, "Original input changed"):
                g.read_run(frozen)
            self.assertEqual(subprocess.run(command, capture_output=True, text=True).returncode, 1)


if __name__ == "__main__":
    unittest.main()
