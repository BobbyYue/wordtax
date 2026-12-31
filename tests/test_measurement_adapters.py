"""Adapters use mocked responses and explicitly synthetic DOM records."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from test_grader import Fixture, g


spec = importlib.util.spec_from_file_location("source_fetch_tests", g.ROOT / "scripts/source_fetch.py")
fetcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetcher)


class SourceFetchTests(unittest.TestCase):
    def test_private_and_credential_urls_require_authorized_connector(self):
        for url in ("http://public.example/a", "https://localhost/a", "https://127.0.0.1/a", "https://u:p@public.example/a", "https://tenant.larkoffice.com/docx/example"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                fetcher.authorized_url(url)

    def test_access_denial_is_not_retried_or_redirected_through_another_route(self):
        opener = Mock()
        opener.open.side_effect = HTTPError("https://public.example/source", 403, "Denied", {}, None)
        with tempfile.TemporaryDirectory() as temp, patch.object(fetcher, "build_opener", return_value=opener):
            record = fetcher.fetch("https://public.example/source", Path(temp) / "new")
            self.assertEqual(opener.open.call_count, 1)
            self.assertFalse(record["usable"])
            self.assertEqual(record["http_status"], 403)

    def test_transient_status_has_only_one_extra_attempt(self):
        opener = Mock()
        opener.open.side_effect = HTTPError("https://public.example/source", 503, "Temporary", {}, None)
        with tempfile.TemporaryDirectory() as temp, patch.object(fetcher, "build_opener", return_value=opener), patch.object(fetcher.time, "sleep"):
            record = fetcher.fetch("https://public.example/source", Path(temp) / "new")
            self.assertEqual(opener.open.call_count, 2)
            self.assertEqual(record["attempts"], 2)


class ResourceIntegration(unittest.TestCase):
    def test_frequency_adapter_reuses_complete_supplied_segmentation(self):
        with tempfile.TemporaryDirectory() as temp:
            provider = Mock()
            provider.prepare.return_value = ({"method": "SYNTHETIC", "version": "1", "tokens": []}, {"resource": "zh_words", "status": "ready"}, [])
            supplied = {"pos_tokens": {"method": "SYNTHETIC complete spans", "version": "1", "tokens": [
                {"start": 0, "end": 1, "quote": "甲", "tag": "synthetic"}, {"start": 1, "end": 2, "quote": "乙", "tag": "synthetic"}]}}
            with patch.object(g.measurement_resources, "frequency_module", return_value=provider), patch.object(g.measurement_resources, "annotate") as annotate:
                values, _, _ = g.measurement_resources.prepare("甲乙", "甲乙", {"frequencies": {"zh_words": {"synthetic": True}}}, Path(temp), supplied=supplied)
            annotate.assert_not_called()
            self.assertIn("tokenization", values)
            self.assertEqual(len(provider.prepare.call_args.args[0]), 2)

    def test_frequency_resource_failure_remains_explicitly_unavailable(self):
        with tempfile.TemporaryDirectory() as temp:
            provider = Mock()
            provider.prepare.side_effect = OSError("SYNTHETIC absent frequency package")
            supplied = {"pos_tokens": {"method": "SYNTHETIC", "version": "1", "tokens": [{"start": 0, "end": 1, "quote": "甲", "tag": "synthetic"}]}}
            with patch.object(g.measurement_resources, "frequency_module", return_value=provider):
                values, records, _ = g.measurement_resources.prepare("甲", "甲", {"frequencies": {"zh_words": {}}}, Path(temp), supplied=supplied)
            self.assertNotIn("tokenization", values)
            self.assertEqual(records[-1]["status"], "unavailable")
            self.assertIn("absent", records[-1]["reason"])

    def test_loaded_entries_and_configuration_are_frozen_and_stale_files_block(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(temp)
            resource = fixture.root / "chars.txt"
            raw = "甲\n乙\n".encode()
            resource.write_bytes(raw)
            config = {"wordlists": {"zh_char": {"path": "chars.txt", "sha256": hashlib.sha256(raw).hexdigest(),
                "version": "SYNTHETIC", "audience": "SYNTHETIC test", "permission_basis": "fictional fixture"}}}
            config_path = fixture.save("resources.json", config)
            run = fixture.root / "prepared-resource-run"
            g.prepare(argparse.Namespace(task=fixture.task_path, artifact=fixture.candidate, run_dir=run,
                source=[fixture.source], original=[], presentation=[], benchmark=[], resources=config_path))
            g.read_run(run)
            preflight = g.load(run / "measurement-preflight.json")
            self.assertEqual(next(r for r in preflight["metrics"] if r["id"] == "zh_char")["state"], "ready")
            self.assertTrue(any(f["original"] == str(resource.resolve()) for f in g.load(run / "manifest.json")["files"]))
            resource.write_text("改动", encoding="utf-8")
            with self.assertRaisesRegex(g.Blocked, "Original input changed"):
                g.read_run(run)

    def test_http200_error_page_cannot_support_a_passing_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(temp)
            fixture.source.write_text("Request Rejected\nSYNTHETIC denied request", encoding="utf-8")
            run = fixture.root / "source-denied-run"
            g.prepare(argparse.Namespace(task=fixture.task_path, artifact=fixture.candidate, run_dir=run,
                source=[fixture.source], original=[], presentation=[], benchmark=[]))
            preflight = g.load(run / "measurement-preflight.json")
            self.assertFalse(preflight["sources"][0]["usable"])
            measured = g.measure_run(run, g.load(run / "manifest.json"))
            self.assertEqual(measured["text_sha256"], fixture.manifest["artifact_sha256"])
            fixture.run, fixture.manifest = run, g.load(run / "manifest.json")
            completion = fixture.completion()
            completion["inputs"]["claims"] = [{"id": "claim1", "span": {k: fixture.quote[k] for k in ("start", "end", "quote")},
                "source_index": 0, "source_quote": "SYNTHETIC denied request"}]
            completion["inventory_audits"]["claims"]["groups"][0]["entry_ids"] = ["claim1"]
            completion["annotations"]["claim_support"] = {"groups": [{"unit_ids": ["C00001"], "status": "pass", "reason": "SYNTHETIC unsupported claim"}]}
            priority = measured["review_signal_ids"]
            value = {"measurement_completion": completion, "findings": [], "metric_review": {"groups": [
                {"signal_ids": priority, "decision": "retain", "reason": "SYNTHETIC candidate review"}] if priority else []}}
            with self.assertRaisesRegex(g.Blocked, "readable bound source"):
                g.metric_completion(run, fixture.manifest, value, g.metric_review(run, value))


class GeometryAdapterTests(unittest.TestCase):
    def test_gap_measurement_requires_actual_visible_adjacency_and_records_native_ids(self):
        script = r"""
const fs = require('fs'); const vm = require('vm'); const assert = require('assert');
const parent = {};
const rect = (top, height=24) => ({top,bottom:top+height,left:10,right:90,width:80,height});
const p={parentElement:parent,closest:()=>null,getBoundingClientRect:()=>rect(100)};
const q={parentElement:parent,closest:()=>null,getBoundingClientRect:()=>rect(150),nextElementSibling:null};
p.nextElementSibling=q;
const elements={p,q}; const nodes=new Map([[p,{data:'甲',parentElement:p}],[q,{data:'乙',parentElement:q}]]);
const root={scrollTop:0,clientHeight:600,scrollHeight:600,clientWidth:800,
 getBoundingClientRect:()=>rect(100,600),querySelector:key=>elements[key]};
const context={document:{querySelector:()=>root,
 createTreeWalker:element=>{let done=false;return{nextNode:()=>done?null:(done=true,nodes.get(element))}},
 createRange:()=>{let current;return{setStart(node){current=node},setEnd(){},getClientRects:()=>[current.parentElement.getBoundingClientRect()]}}},
 NodeFilter:{SHOW_TEXT:4},getComputedStyle:()=>({display:'block',visibility:'visible',fontSize:'16px',lineHeight:'24px'}),
 location:{href:'https://synthetic.example/document#part'}};
const capture=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),context);
const input={rootSelector:'root',bindings:[{id:'P1',selector:'p',start:0,end:1,nextParagraphSelector:'q',nextBlockId:'P2'},
 {id:'P2',selector:'q',start:1,end:2}],text:'甲乙',countingText:'甲乙',textSha256:'SYNTHETIC',
 state:'default',captureId:'observation1',revisionId:7,presentationIndex:0};
let result=capture(input);
assert.equal(result.document_url,'https://synthetic.example/document');
assert.equal(result.paragraph_gaps.length,1); assert.equal(result.paragraph_gaps[0].gap,26);
assert.equal(result.paragraph_gaps[0].from_block,'P1'); assert.equal(result.paragraph_gaps[0].to_block,'P2');
const middle={nextElementSibling:q,getBoundingClientRect:()=>rect(130,12)};
p.nextElementSibling=middle;
assert.equal(capture(input).paragraph_gaps.length,0);
middle.getBoundingClientRect=()=>({top:130,bottom:130,left:10,right:10,width:0,height:0});
assert.equal(capture(input).paragraph_gaps.length,1);
"""
        result = subprocess.run(["node", "-e", script, str(g.ROOT / "scripts/geometry_capture.js")], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_read_only_adapter_maps_unicode_codepoints_and_marks_mismatch(self):
        script = r"""
const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const source = fs.readFileSync(process.argv[1], 'utf8');
const parent = {closest: () => null};
const node = {data:'𠀀甲',parentElement:parent};
const element = {};
const root = {scrollTop:0, clientHeight:600,scrollHeight:600,clientWidth:800,
 getBoundingClientRect:()=>({top:100}),querySelector:()=>element};
const context = {document:{querySelector:()=>root,
 createTreeWalker:()=>{let read=false;return{nextNode:()=>read?null:(read=true,node)}} ,
 createRange:()=>({setStart(){},setEnd(){},getClientRects:()=>[{top:100,width:8,height:24}]})},
 NodeFilter:{SHOW_TEXT:4}, getComputedStyle:()=>({display:'block',visibility:'visible',fontSize:'16px',lineHeight:'24px'}),
 location:{href:'https://synthetic.example/article'}};
const capture = vm.runInNewContext(source,context);
const input={rootSelector:'[data-synthetic]',bindings:[{selector:'p',start:0,end:2,paragraphGap:12}],text:'𠀀甲',countingText:'𠀀甲',textSha256:'synthetic',state:'default',presentationIndex:0};
const result=capture(input);
assert.equal(result.lines.length,1);
assert.equal(result.lines[0].span.end,2);
assert.equal(result.lines[0].span.quote,'𠀀甲');
assert.equal(result.unmeasured_content.length,0);
root.scrollTop=50;
root.getBoundingClientRect=()=>({top:-50});
context.document.scrollingElement=root;
assert.equal(capture(input).lines[0].y,150);
node.data='另一段';
assert.equal(capture(input).unmeasured_content.length,1);
assert.equal(capture(input).lines.length,0);
node.data='𠀀甲';
input.hiddenSpans=[{start:0,end:2,quote:'𠀀甲',reason:'SYNTHETIC observed fold'}];
context.getComputedStyle=()=>({display:'none',visibility:'visible',fontSize:'16px',lineHeight:'24px'});
assert.equal(capture(input).unmeasured_content.length,0);
assert.equal(capture(input).lines.length,0);
context.getComputedStyle=()=>({display:'block',visibility:'visible',fontSize:'16px',lineHeight:'24px'});
assert.throws(()=>capture(input), /actually visible/);
context.window={innerHeight:100};
assert.throws(()=>capture(input), /actual reading viewport/);
"""
        result = subprocess.run(["node", "-e", script, str(g.ROOT / "scripts/geometry_capture.js")], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
