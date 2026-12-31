"""Synthetic regression cases for mapping, evidence identity and report delivery."""
import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from test_grader import g
from test_page_geometry import complete_plan, frames


def module(name):
    spec=importlib.util.spec_from_file_location('test_'+name,g.ROOT/'scripts'/f'{name}.py')
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value


bindings=module('lark_page_bindings');equivalence=module('native_equivalence');delivery=module('delivery_audit')
seed_tools=module('presentation_seed')


class MappingTests(unittest.TestCase):
    def plan(self,xml):
        text,inputs,native=bindings.convert(xml)
        native.update(document_id='fictional',revision_id=1)
        masked=g.metrics.visible_mask(text,True,inputs['exclude_spans'])
        return g.metrics.page_geometry.plan(text,masked,native,'https://example.com/doc')
    def test_duplicate_labels_resolved_inside_native_parent(self):
        xml='<ul><li id="a">One<p id="p1">Label</p><p id="p2">First detail</p></li><li id="b">Two<p id="p3">Label</p><p id="p4">Second detail</p></li></ul>'
        plan=bindings.extend(self.plan(xml),xml);by={b['id']:b for b in plan['blocks']}
        self.assertNotEqual(by['p1']['start'],by['p3']['start'])
        self.assertEqual(by['a']['quote'],'- One')
        self.assertIn(dict(from_block='p1',to_block='p2'),plan['gap_inventory']['pairs'])
    def test_table_leaf_and_ordered_list_ids_are_bound(self):
        xml='<table id="t"><tr><th><p id="h">Name</p></th></tr><tr><td><p id="x">Same</p><p id="y">Same</p></td></tr></table><ol><li id="one">Step one</li><li id="two">Step two</li></ol>'
        plan=bindings.extend(self.plan(xml),xml);by={b['id']:b for b in plan['blocks']}
        self.assertLess(by['x']['start'],by['y']['start'])
        self.assertEqual(by['one']['quote'],'Step one')
        self.assertEqual(by['two']['quote'],'Step two')
    def test_unresolved_duplicate_remains_explicit(self):
        xml='<p id="a">Same</p><p id="b">Same</p>'
        p=bindings.extend(self.plan(xml),xml)
        self.assertEqual({x['id'] for x in p['binding_gaps']},{'a','b'})
    def test_changed_native_text_is_not_remapped(self):
        with self.assertRaises(ValueError):bindings.extend(self.plan('<p id="a">One</p>'),'<p id="a">Two</p>')
    def test_full_scroll_does_not_hide_missing_text(self):
        fs=frames()
        for f in fs:f['lines']=[l for l in f['lines'] if l['block_id']!='P2']
        result=g.metrics.page_geometry.merge(complete_plan(),fs,3)[0]
        self.assertFalse(result['capture_summary']['capture_complete'])
        self.assertTrue(result['unmeasured_content'])


class VersionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.a=self.root/'a.json';self.b=self.root/'b.json'
        self.xml='<p id="p">Unchanged</p><whiteboard id="w" token="fictional" />'
        for path,rev in [(self.a,1),(self.b,3)]:
            path.write_text(json.dumps({'ok':True,'data':{'document':{'document_id':'test','revision_id':rev,'content':self.xml}}}))
    def tearDown(self):self.tmp.cleanup()
    def test_exact_equality_and_observed_revisions(self):
        receipt=equivalence.compare(self.a,self.b)
        equivalence.validate(receipt,'test',{1,3},bindings.convert(self.xml)[0])
        with self.assertRaises(ValueError):equivalence.validate(receipt,'test',{1,2,3})
    def test_snapshot_tampering_rejected(self):
        r=equivalence.compare(self.a,self.b);self.b.write_text('{}')
        with self.assertRaises(ValueError):equivalence.validate(r,'test',{1,3})
    def test_text_or_resource_change_not_equivalent(self):
        for replacement in ['Changed','<p>Unchanged</p><whiteboard token="other"/>']:
            d=json.loads(self.b.read_text());d['data']['document']['content']=replacement;self.b.write_text(json.dumps(d))
            self.assertFalse(equivalence.compare(self.a,self.b)['native_content_equal'])
    def test_proof_cannot_bind_other_article(self):
        with self.assertRaises(ValueError):equivalence.validate(equivalence.compare(self.a,self.b),'test',{1,3},'Other text')
    def test_merge_checks_revision_receipt_and_retains_actual_versions(self):
        xml='<p>甲乙。</p><p>丙丁。</p><p>戊己。</p>'
        for file in [self.a,self.b]:
            d=json.loads(file.read_text());d['data']['document']['content']=xml;file.write_text(json.dumps(d))
        text=bindings.convert(xml)[0];plan=complete_plan();plan.update(document_id='test',revision_id='1',text=text,counting_text=text,text_sha256=g.metrics.page_geometry.sha(text))
        fs=frames()
        for i,f in enumerate(fs):f.update(text_sha256=plan['text_sha256'],revision_id='1' if i==0 else '3')
        with self.assertRaises(ValueError):g.metrics.page_geometry.merge(plan,fs,3)
        plan['revision_equivalence']=equivalence.compare(self.a,self.b)
        result=g.metrics.page_geometry.merge(plan,fs,3)[0]
        self.assertEqual([x['observed_revision_id'] for x in result['capture_audit']['snapshots']],['1','3','3'])
        self.assertTrue(result['capture_summary']['capture_complete'])


class PresentationSeedTests(unittest.TestCase):
    def test_changed_page_requires_fresh_checks_without_copying_reader(self):
        old={'artifact_sha256':'synthetic','task':{'scope':'whole'},'files':[{'role':'source','sha256':'s','snapshot':'old-s'},{'role':'presentation','sha256':'p','snapshot':'old-p'}]}
        new=copy.deepcopy(old);new['files'][0]['snapshot']='new-s';new['files'].append({'role':'presentation','sha256':'p2','snapshot':'new-p'})
        metrics={'block_units':[],'sentence_units':[],'rows':[{'id':'text','values':1},{'id':'screen_chars','values':1}]}
        changed=copy.deepcopy(metrics);changed['rows'][-1]['values']=2
        professional={'context_id':'synthetic-expert','dimensions':[{'id':'presentation','status':'scored','score':95}],
            'measurement_completion':{'annotations':{'grammar':{'kept':True},'visual_obstacles':{'old':True},'professional_checks':{'old':True}},'dispositions':{}},'metric_review':{'old':True},'findings':[{'id':'old','evidence':[{'file':'old-s'}]}]}
        seed=seed_tools.build(old,new,metrics,changed,professional)
        self.assertEqual(seed['measurement_completion']['annotations'],{'grammar':{'kept':True}})
        self.assertEqual(seed['dimensions'][0]['status'],'unassessed')
        self.assertNotIn('metric_review',seed)
        self.assertEqual(seed['findings'][0]['evidence'][0]['file'],'new-s')
        self.assertEqual(professional['dimensions'][0]['score'],95)
        changed['rows'][0]['values']=2
        with self.assertRaises(seed_tools.g.Blocked):seed_tools.build(old,new,metrics,changed,professional)


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.run=self.root/'run';self.out=self.root/'report';self.run.mkdir();(self.out/'assets').mkdir(parents=True)
        rows=[dict(id='a',label='Alpha',state='measured',execution_complete=True),dict(id='b',label='Beta',state='not_applicable',execution_complete=True)]
        self.grade={'overall_score':85,'quantitative_details':{'coverage':{'pending_ids':[]},'rows':rows,'review_summary':{'unreviewed':7}}}
        data={'grade.json':self.grade,'gap-recovery.json':{'groups':[]}}
        for name in ['grade.json','gap-recovery.json','metrics.csv','sentences.csv','metrics-details.md','report.md']:
            raw=json.dumps(data[name]) if name in data else 'synthetic\n'
            (self.run/name).write_text(raw);(self.out/'assets'/name).write_text(raw)
        self.html=self.out/'report.html'
        self.body='<section id="judgment"><h2>85/100</h2></section><table><tr class="metric-row" data-state="measured"><th>Alpha</th><td>1</td><td>done</td><td>synthetic scope</td></tr><tr class="metric-row" data-state="not_applicable"><th>Beta</th><td>N/A</td><td>N/A</td><td>synthetic excluded scope</td></tr></table>'
        self.body+=''.join('<a href="assets/'+n+'">'+n+'</a>' for n in ('grade.json','metrics.csv','sentences.csv','metrics-details.md'))
        self.html.write_text(self.body)
    def tearDown(self):self.tmp.cleanup()
    def test_blocked_preview_is_distinct_from_complete_assessment(self):
        r=delivery.audit(self.run,self.html,{'status':'blocked'})
        self.assertTrue(r['assessment_complete']);self.assertTrue(r['html_checks']['verified'])
        self.assertEqual(r['status'],'assessment_complete_delivery_partial')
        self.assertEqual(r['candidate_review']['unreviewed'],7)
    def test_missing_duplicate_and_wrong_status_metric_rows_fail(self):
        for body in [self.body.replace('<th>Beta</th>','<th>Alpha</th>'),self.body.replace('not_applicable','measured'),self.body.split('<tr class="metric-row" data-state="not_applicable">')[0]]:
            self.html.write_text(body);self.assertEqual(delivery.audit(self.run,self.html)['status'],'blocked')
    def test_wrong_score_and_tampered_packaged_data_fail(self):
        self.html.write_text(self.body.replace('85/100','95/100'))
        self.assertEqual(delivery.audit(self.run,self.html)['status'],'blocked')
        self.html.write_text(self.body);(self.out/'assets/metrics.csv').write_text('changed')
        self.assertEqual(delivery.audit(self.run,self.html)['status'],'blocked')
    def test_browser_success_requires_artifact_binding(self):
        self.assertEqual(delivery.audit(self.run,self.html,{'status':'verified','evidence':['test.png']})['status'],'blocked')
    def test_values_and_download_entries_cannot_be_omitted(self):
        for body in [self.body.replace('<td>1</td>','<td></td>'),self.body.replace('href="assets/metrics.csv"','data-link="assets/metrics.csv"')]:
            self.html.write_text(body);self.assertEqual(delivery.audit(self.run,self.html)['status'],'blocked')


if __name__=='__main__':unittest.main()
