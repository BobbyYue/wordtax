"""Offline method delivery and evidence separation; not a human-reading benchmark."""
import argparse
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from test_grader import Fixture, g


class ReviewMethods(unittest.TestCase):
    def test_original_excerpts_are_ready_without_visiting_either_site(self):
        selections = [{"id": key, "permission_basis": "SYNTHETIC authorized local excerpt"}
                      for key in ("purdue-verb-tense", "iso-9241-11-2018")]
        with patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("No network")) as network:
            paths, records, _ = g.reference_sources.prepare(selections, Path("."))
        network.assert_not_called()
        self.assertEqual(len(paths), 2)
        self.assertTrue(all(r["status"] == "ready" for r in records))
        self.assertEqual(records[1]["source_role"], "original_standard_preview_excerpt")

    def test_method_scope_is_selected_from_prose_and_profile(self):
        cases = [("发布已完成，当前状态正常。", "functional", ["chinese-grammar", "reader-outcomes"]),
                 ("发布已完成。", "message", ["chinese-grammar", "reader-outcomes"]),
                 ("他放下碗，等她回来。", "literary", ["chinese-grammar"]),
                 ("角色台词。", "creative", ["chinese-grammar"]),
                 ("I resigned.", "functional", ["tense-consistency", "reader-outcomes"]),
                 ("Yesterday the service failed.", "functional", ["tense-consistency", "reader-outcomes"]),
                 ("Yesterday the service failed.", "literary", ["tense-consistency"])]
        for text, profile, expected in cases:
            with self.subTest(profile=profile, text=text):
                methods, paths = g.reference_sources.prepare_methods(text, profile)
                self.assertEqual([m["id"] for m in methods], expected)
                self.assertEqual(bool(paths), bool(expected))
                self.assertTrue(all(m["role"] == "method_guidance_not_claim_evidence" for m in methods))

    def test_code_urls_and_a_single_acronym_do_not_load_english_method(self):
        text = "当前ROI保持不变。\n\n```text\nYesterday the service failed.\n```\nhttps://example.test/a/b/c"
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(temp, candidate_text=text)
            expert = g.packet(fixture.run, "professional")[0]
            self.assertEqual([m["id"] for m in expert["review_methods"]], ["chinese-grammar", "reader-outcomes"])

    def test_automatic_methods_are_frozen_but_not_evidence_or_blind_reader_hints(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("No network")) as network:
                fixture = Fixture(temp, candidate_text="We released the update yesterday. It works now.")
            network.assert_not_called()
            expert = g.packet(fixture.run, "professional")[0]
            self.assertEqual(len(expert["review_methods"]), 2)
            self.assertFalse(expert["reference_sources"])
            sources = [f for f in fixture.manifest["files"] if f["role"] == "source"]
            self.assertEqual(len(sources), 1)
            self.assertEqual(sources[0]["original"], str(fixture.source))
            original_paths = {f["original"] for f in fixture.manifest["files"] if f["role"] == "original"}
            self.assertIn(str(g.ROOT / "references/methods/tense.md"), original_paths)
            free = g.packet(fixture.run, "reader-free")[0]
            self.assertNotIn("review_methods", free)
            self.assertNotIn("Purdue", json.dumps(free))
            g.read_run(fixture.run)

    def test_missing_or_changed_applicable_method_cannot_silently_pass(self):
        for change in ("missing", "changed"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                shutil.copytree(g.ROOT / "config", root / "config")
                shutil.copytree(g.ROOT / "references", root / "references")
                path = root / "references/methods/reader-outcomes.md"
                if change == "missing":
                    path.unlink()
                else:
                    path.write_text(path.read_text("utf-8") + "\nSYNTHETIC changed instruction\n", encoding="utf-8")
                with self.assertRaises((OSError, ValueError)):
                    g.reference_sources.prepare_methods("中文工作稿。", "functional", root)

    def test_required_method_registration_and_source_identity_cannot_be_dropped(self):
        data, index = g.reference_sources.catalog()
        for change in ("registration", "source"):
            value = copy.deepcopy(data)
            if change == "registration":
                del value["review_methods"]["reader-outcomes"]
            else:
                value["review_methods"]["reader-outcomes"]["basis_source"] = "invented"
            with self.subTest(change=change), patch.object(g.reference_sources, "catalog", return_value=(value, index)):
                with self.assertRaises(ValueError):
                    g.reference_sources.prepare_methods("中文工作稿。", "functional")

    def test_all_method_bindings_use_existing_metrics_not_new_scoring_dimensions(self):
        data, _ = g.reference_sources.catalog()
        ids = {m["id"] for m in g.load(g.ROOT / "config/metric-standards.json")["metrics"]}
        self.assertEqual(len(ids), 60)
        for method in data["review_methods"].values():
            self.assertTrue(set(method["metric_ids"]) <= ids)

    def test_explicit_original_citations_use_local_notes_and_keep_real_source_indices(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(temp)
            resources = fixture.save("resources.json", {"references": [
                {"id": key, "permission_basis": "SYNTHETIC selected original excerpt"}
                for key in ("purdue-verb-tense", "iso-9241-11-2018")]})
            run = fixture.root / "with-local-originals"
            g.prepare(argparse.Namespace(task=fixture.task_path, artifact=fixture.candidate, run_dir=run,
                source=[fixture.source], original=[], presentation=[], benchmark=[], resources=resources))
            expert = g.packet(run, "professional")[0]
            self.assertEqual([r["source_index"] for r in expert["reference_sources"]], [1, 2])
            self.assertTrue(all(r["semantic_support"] == "requires_claim_by_claim_review"
                                for r in expert["reference_sources"]))
            self.assertEqual([m["id"] for m in expert["review_methods"]], ["chinese-grammar", "reader-outcomes"])
            g.read_run(run)

    def test_full_verdict_recovers_methods_while_delta_reuses_the_same_context(self):
        for mode in ("full", "delta"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as temp:
                fixture = Fixture(temp)
                fixture.reviews(packet_mode=mode)
                verdict = g.packet(fixture.run, "verdict")[0]
                if mode == "full":
                    self.assertEqual(verdict["review_methods"], g.packet(fixture.run, "professional")[0]["review_methods"])
                else:
                    self.assertNotIn("review_methods", verdict)
                    self.assertEqual(verdict["prior_context"]["professional_packet"]["file"], "packets/professional.json")


if __name__ == "__main__":
    unittest.main()
