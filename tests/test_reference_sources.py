"""Reference integrity controls; synthetic reviews do not prove real comprehension."""
import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from test_grader import Fixture, g
from test_measurement_adapters import fetcher

spec = importlib.util.spec_from_file_location("hanzi_import_tests", g.ROOT / "scripts/import_hanzi.py")
importer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(importer)


class Hanzi(unittest.TestCase):
    def selection(self, name="tgh-2013-level1"):
        return {"builtin": name, "audience": "SYNTHETIC reader", "permission_basis": "SYNTHETIC authorized public data"}

    def test_real_numbered_sets_have_the_declared_scope_and_nesting(self):
        groups = [g.reference_sources.hanzi(self.selection(name))[0] for name in
                  ("tgh-2013-level1", "tgh-2013-general", "tgh-2013-all")]
        self.assertEqual([len(item["entries"]) for item in groups], [3500, 6500, 8105])
        self.assertEqual(groups[0]["entries"], groups[2]["entries"][:3500])
        self.assertEqual(groups[1]["entries"], groups[2]["entries"][:6500])
        self.assertEqual(groups[2]["entries"][0], "一")
        self.assertEqual(len(set(groups[2]["entries"])), 8105)
        self.assertIn("jjb.gdou.edu.cn", groups[0]["source"])
        self.assertIn("unicode.org", groups[0]["machine_source"])

    def test_missing_reader_or_overriding_edition_is_rejected(self):
        for field in ("audience", "permission_basis"):
            value = self.selection()
            del value[field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                g.reference_sources.hanzi(value)
        with self.assertRaises(ValueError):
            g.reference_sources.hanzi({**self.selection(), "version": "invented"})

    def test_bad_digest_prevents_loading_table(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(g.ROOT / "config", root / "config")
            shutil.copytree(g.ROOT / "assets", root / "assets")
            table = root / "assets/hanzi/tgh-2013.tsv"
            table.write_bytes(table.read_bytes() + "8106\t甲\n".encode())
            with self.assertRaisesRegex(ValueError, "digest"):
                g.reference_sources.hanzi(self.selection(), root)

    def test_contiguous_and_unique_rows_checked_even_with_changed_digest(self):
        data, index = g.reference_sources.catalog()
        raw = (g.ROOT / data["hanzi"]["path"]).read_bytes()
        changed = raw.replace(b"0002\t", b"0001\t", 1)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(g.ROOT / "config", root / "config")
            shutil.copytree(g.ROOT / "assets", root / "assets")
            (root / data["hanzi"]["path"]).write_bytes(changed)
            data["hanzi"]["sha256"] = hashlib.sha256(changed).hexdigest()
            (root / "config/source-catalog.json").write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "continuous"):
                g.reference_sources.hanzi(self.selection(), root)

    def test_importer_rejects_incomplete_wrong_property_and_duplicate_number(self):
        for raw in (b"U+4E00\tkTGH\t2013:1\n", b"U+4E00\tkTGHZ2013\t1\n",
                    b"U+4E00\tkTGH\t2014:1\n", b"U+4E00\tkTGH\t2013:1\nU+4E01\tkTGH\t2013:1\n"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                importer.entries(raw)

    def test_original_scan_excerpt_is_distinct_from_machine_table(self):
        data, _ = g.reference_sources.catalog()
        self.assertIn("scanned", data["hanzi"]["original_format"])
        self.assertIn("not a character-by-character", data["hanzi"]["original_inspection"])
        self.assertEqual(data["sources"]["tgh-2013-explanation"]["role"], "original_document_excerpt")


class References(unittest.TestCase):
    def selected(self, key="uw-subject-agreement"):
        return {"id": key, "permission_basis": "SYNTHETIC authorized selection"}

    def test_verified_notes_load_only_when_selected(self):
        self.assertEqual(g.reference_sources.prepare([], Path(".")), ([], [], []))
        paths, records, originals = g.reference_sources.prepare([self.selected()], Path("."))
        self.assertEqual(len(paths), 1)
        self.assertEqual(records[0]["status"], "ready")
        self.assertEqual(records[0]["evidence_mode"], "verified_excerpt_not_full_document")
        self.assertEqual(records[0]["semantic_support"], "requires_claim_by_claim_review")
        self.assertEqual(records[0]["source_role"], "independent_alternative")
        self.assertIn("Purdue原文内容", records[0]["does_not_establish"])
        self.assertTrue(originals)

    def test_located_pdf_does_not_become_readable_evidence(self):
        paths, records, _ = g.reference_sources.prepare([self.selected("gbt-15834-2011")], Path("."))
        self.assertFalse(paths)
        self.assertEqual(records[0]["status"], "unavailable")

    def test_available_original_purdue_pages_are_not_a_site_wide_denial(self):
        paths, records, _ = g.reference_sources.prepare([self.selected("purdue-subject-agreement"),
            self.selected("purdue-sentence-fragments")], Path("."))
        self.assertEqual(len(paths), 2)
        self.assertTrue(all(r["status"] == "ready" and r["source_role"] == "original_document_excerpt" for r in records))
        self.assertIn("Purdue时态页面已读", records[1]["does_not_establish"])

    def test_official_standard_metadata_has_a_different_scope_from_full_text(self):
        _, records, _ = g.reference_sources.prepare([self.selected("samr-gbt-15834-2011")], Path("."))
        self.assertEqual(records[0]["status"], "ready")
        self.assertEqual(records[0]["source_role"], "original_metadata_excerpt")
        self.assertIn("标准全文已核验", records[0]["does_not_establish"])

    def test_punctuation_excerpt_is_attributed_without_certifying_full_standard(self):
        paths, records, _ = g.reference_sources.prepare([self.selected("gbt-government-excerpt")], Path("."))
        self.assertEqual(len(paths), 1)
        self.assertEqual(records[0]["status"], "ready")
        self.assertIn("全标准转录完整且无误", records[0]["does_not_establish"])

    def test_explicit_excerpt_does_not_auto_repair_an_attribution_claim(self):
        paths, _, _ = g.reference_sources.prepare([self.selected()], Path("."))
        supplied = {"claims": [{"id": "synthetic", "span": {"start": 0, "end": 6, "quote": "某原文已核验"},
                               "source_index": None, "source_quote": None}]}
        measured = g.metrics.measure("某原文已核验", g.load(g.ROOT / "config/metrics.json"), supplied,
                                     sources=[paths[0].read_text("utf-8")], markdown=False)
        sources = next(r for r in measured["rows"] if r["id"] == "sources")
        self.assertFalse(sources["values"]["complete"])

    def test_unknown_and_duplicate_selections_block(self):
        for values in ([self.selected("unknown")], [self.selected(), self.selected()]):
            with self.assertRaises(ValueError):
                g.reference_sources.prepare(values, Path("."))

    def test_wrong_document_cannot_pass_on_download_or_sha_alone(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            path = base / "wrong.txt"
            path.write_text("SYNTHETIC successfully downloaded university document, unrelated to grammar.")
            selection = {**self.selected(), "path": path.name, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                         "source_url": "https://writing.wisc.edu/handbook/grammarandstyle/subjectverb/"}
            paths, records, _ = g.reference_sources.prepare([selection], base)
            self.assertFalse(paths)
            self.assertIn("identity", records[0]["reason"])

    def test_substitute_must_retain_actual_url(self):
        value = {**self.selected(), "path": "not-read.txt", "sha256": "synthetic",
                 "source_url": "https://owl.purdue.edu/not-the-actual-source"}
        _, records, _ = g.reference_sources.prepare([value], Path("."))
        self.assertIn("actual source URL", records[0]["reason"])

    def test_custom_valid_text_is_not_claimed_to_be_verified_full_document(self):
        data, _ = g.reference_sources.catalog()
        note = g.ROOT / data["sources"]["uw-subject-agreement"]["note_path"]
        value = {**self.selected(), "path": str(note), "sha256": hashlib.sha256(note.read_bytes()).hexdigest(),
                 "source_url": data["sources"]["uw-subject-agreement"]["url"]}
        _, records, _ = g.reference_sources.prepare([value], Path("."))
        self.assertEqual(records[0]["evidence_mode"], "provided_text_not_full_document_certification")

    def test_prepare_freezes_sources_and_preserves_blind_packet(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(temp)
            config = fixture.save("resources.json", {"wordlists": {"zh_char": Hanzi().selection()},
                                                       "references": [self.selected(), self.selected("nist-usability")]})
            run = fixture.root / "with-references"
            g.prepare(argparse.Namespace(task=fixture.task_path, artifact=fixture.candidate, run_dir=run,
                source=[fixture.source], original=[], presentation=[], benchmark=[], resources=config))
            manifest = g.load(run / "manifest.json")
            self.assertEqual(len([f for f in manifest["files"] if f["role"] == "source"]), 3)
            professional = g.load(run / "packets/professional.json")
            self.assertEqual([r["source_index"] for r in professional["reference_sources"]], [1, 2])
            free = g.load(run / "packets/reader-free.json")
            self.assertNotIn("reference_sources", free)
            self.assertNotIn("uw-subject-agreement", json.dumps(free))
            self.assertEqual(len(g.load(run / "metric-plan.json")["metrics"]), 60)
            g.read_run(run)

    def test_bundled_character_list_cannot_override_supplied_entries(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(temp)
            config = fixture.save("resources.json", {"wordlists": {"zh_char": Hanzi().selection()}})
            inputs = fixture.save("metrics-input.json", {"wordlists": {"zh_char": {"version": "SYNTHETIC", "entries": ["甲"]}}})
            with self.assertRaisesRegex(g.Blocked, "cannot replace"):
                g.prepare(argparse.Namespace(task=fixture.task_path, artifact=fixture.candidate, run_dir=fixture.root / "conflict",
                    source=[], original=[], presentation=[], benchmark=[], resources=config, metrics_input=inputs))

    def test_explicit_symlink_source_is_reused_with_the_correct_source_index(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(temp)
            data, _ = g.reference_sources.catalog()
            note = g.ROOT / data["sources"]["uw-subject-agreement"]["note_path"]
            link = fixture.root / "authorized-note.txt"
            link.symlink_to(note)
            config = fixture.save("resources.json", {"references": [self.selected()]})
            run = fixture.root / "symlink-reference"
            g.prepare(argparse.Namespace(task=fixture.task_path, artifact=fixture.candidate, run_dir=run,
                source=[link], original=[], presentation=[], benchmark=[], resources=config))
            manifest = g.load(run / "manifest.json")
            self.assertEqual(len([f for f in manifest["files"] if f["role"] == "source"]), 1)
            self.assertEqual(g.load(run / "packets/professional.json")["reference_sources"][0]["source_index"], 0)


class BinarySources(unittest.TestCase):
    def test_binary_formats_cannot_be_decoded_as_body_text(self):
        for raw in (b"%PDF-1.7\nfile", bytes.fromhex("d0cf11e0a1b11ae1") + b"file", b"PK\x03\x04data",
                    b"\xff\xd8\xffdata", b"\x89PNGdata"):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "native extraction"):
                g.source_quality.extract(raw)

    def test_control_character_soup_is_not_readable_text(self):
        self.assertFalse(g.source_quality.inspect("\x00\x01\x02a")["usable"])

    def test_downloaded_binary_retains_receipt_but_never_marks_usable(self):
        raw = b"%PDF-1.7\nSYNTHETIC not an actual PDF"
        response = Mock()
        response.status = 200
        response.read.return_value = raw
        response.geturl.return_value = "https://public.example/a.pdf"
        response.headers.get_content_charset.return_value = None
        response.headers.get_content_type.return_value = "application/pdf"
        opener = Mock()
        opener.open.return_value.__enter__ = Mock(return_value=response)
        opener.open.return_value.__exit__ = Mock(return_value=False)
        with tempfile.TemporaryDirectory() as temp, patch.object(fetcher, "build_opener", return_value=opener):
            output = Path(temp) / "new"
            record = fetcher.fetch("https://public.example/a.pdf", output)
            self.assertTrue(record["downloaded"])
            self.assertFalse(record["usable"])
            self.assertEqual(record["raw_sha256"], hashlib.sha256(raw).hexdigest())
            self.assertFalse((output / "source.txt").exists())
            self.assertEqual((output / "response.bin").read_bytes(), raw)


if __name__ == "__main__":
    unittest.main()
