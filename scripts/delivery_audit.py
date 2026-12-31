"""Verify a sealed evaluation and its HTML delivery without network or browser workarounds."""
import argparse
import hashlib
import importlib.util
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import sys
from urllib.parse import unquote, urlsplit


class Report(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[];self.row=None;self.cell=False;self.label=[];self.td=None
        self.links=[];self.assets=[];self.ids=[];self.scores=[]
        self.judgment=False;self.score=False;self.part=None
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if d.get('id'):self.ids.append(d['id'])
        if tag=='section':self.judgment=d.get('id')=='judgment'
        if self.judgment and tag=='h2':self.score=True;self.scores.append('')
        if d.get('href'):self.links.append(d['href'])
        if d.get('src'):self.assets.append(d['src'])
        if tag=='tr' and ('metric-row' in d.get('class','').split() or 'data-metric-id' in d):
            self.row=dict(id=d.get('data-metric-id'),state=d.get('data-state'),cells=[],
                          reading_version=d.get('data-reading-version'),reading={});self.label=[]
        if self.row is not None and d.get('data-reading-part'):
            self.part=d['data-reading-part'];self.row['reading'][self.part]=''
        if self.row is not None and tag=='th':self.cell=True
        if self.row is not None and tag=='td':self.td=[]
    def handle_data(self,data):
        if self.cell:self.label.append(data)
        if self.td is not None:self.td.append(data)
        if self.score:self.scores[-1]+=data
        if self.part is not None:self.row['reading'][self.part]+=data
    def handle_endtag(self,tag):
        if tag=='th':self.cell=False
        if tag=='td' and self.td is not None:
            self.row['cells'].append(''.join(self.td).strip());self.td=None
        if tag=='tr' and self.row is not None:
            self.row['label']=''.join(self.label).strip();self.rows.append(self.row);self.row=None
        if tag=='h2':self.score=False
        if tag=='section':self.judgment=False
        if tag=='p':self.part=None


def audit(run, html=None, browser_qa=None):
    run=Path(run)
    grade=json.loads((run/'grade.json').read_bytes())
    coverage=grade['quantitative_details']['coverage']
    recovery=json.loads((run/'gap-recovery.json').read_bytes())
    result=dict(assessment_complete=not coverage['pending_ids'] and grade['overall_score'] is not None,
        overall_score=grade['overall_score'],coverage=coverage,
        source_gaps=[g for g in recovery['groups'] if g['cause']=='source_evidence'],
        candidate_review=grade['quantitative_details']['review_summary'],
        candidate_note='Non-priority unreviewed candidates are disclosed screening leads, not confirmed defects or missing registered metrics.',
        html_checks=None,browser_checks=browser_qa or {'status':'not_performed'})
    if html is None:
        result['status']='assessment_complete' if result['assessment_complete'] else 'assessment_partial'
        return result
    html=Path(html).resolve();root=html.parent
    parser=Report();parser.feed(html.read_text('utf-8'))
    rows=grade['quantitative_details']['rows']
    labels={r['label']:r['id'] for r in rows}
    expected={r['id']:r for r in rows}
    reading_spec=importlib.util.spec_from_file_location('delivery_metric_reading',Path(__file__).with_name('metric_reading.py'))
    reading=importlib.util.module_from_spec(reading_spec);reading_spec.loader.exec_module(reading)
    reading_required=tuple(int(n) for n in grade.get('version','0.0.0').split('.')) >= (0,17,0)
    errors=[];seen=[]
    for row in parser.rows:
        key=row['id'] or labels.get(row['label'])
        seen.append(key)
        if key not in expected:errors.append('Unknown rendered metric: '+str(key));continue
        item=expected[key]
        state='not_applicable' if item['state']=='not_applicable' else 'measured' if item['execution_complete'] else item['state']
        if row['state'] != state:errors.append('Rendered metric state differs: '+key)
        if len(row['cells'])<3 or not row['cells'][0] or not row['cells'][2]:
            errors.append('Metric lacks displayed values or scope/method: '+key)
        if reading_required or row['reading_version']:
            if row['reading_version']!='1':errors.append('Metric lacks current reader interpretation: '+key)
            expected_reading=reading.explain(item,grade)
            for field in ('result','meaning','action','score_effect'):
                if row['reading'].get(field)!=expected_reading[field]:
                    errors.append('Metric interpretation missing or differs from actual inputs: '+key+'.'+field)
    if len(seen)!=len(set(seen)) or set(seen)!=set(expected):errors.append('Rendered metric rows are missing, duplicated or extra')
    score='正式总分暂缓' if grade.get('evaluation_status') == 'blocked' else '整体分待评' if grade['overall_score'] is None else str(grade['overall_score'])+'/100'
    if parser.scores != [score]:errors.append('Visible overall score differs from the sealed result')
    if grade.get('scoring_model')=='v2':
        vm=grade.get('value_model')
        if not isinstance(vm,dict) or 'scores' not in vm:
            errors.append('v2 grade is missing value_model payload')
        elif grade['overall_score'] is not None and grade['overall_score']!=vm['scores'].get('V'):
            errors.append('v2 overall_score disagrees with value_model.scores.V')
        outcome = grade.get("reader_outcome")
        if outcome:
            if "reader-outcome" not in parser.ids:
                errors.append("Missing reader outcome in the opening")
            if outcome["status"] in {"pending", "blocked"} and grade["overall_score"] is not None:
                errors.append("Reader veto conflicts with overall score")
        for anchor in ('probes','roi'):
            if anchor not in parser.ids:
                errors.append('v2 HTML report missing section anchor: '+anchor)
    if len(parser.ids)!=len(set(parser.ids)):errors.append('Duplicate HTML anchors')
    for link in parser.links+parser.assets:
        parsed=urlsplit(link)
        if parsed.scheme=='data':
            continue
        if parsed.scheme or parsed.netloc:
            if link in parser.assets:errors.append('Remote or absolute asset is not offline: '+link)
            continue
        if not parsed.path:
            if parsed.fragment and unquote(parsed.fragment) not in parser.ids:errors.append('Missing anchor: '+link)
            continue
        file=(root/unquote(parsed.path)).resolve()
        if root not in file.parents or not file.is_file():errors.append('Missing or out-of-package local target: '+link)
    for name in ('grade.json','metrics.csv','sentences.csv','metrics-details.md','report.md','gap-recovery.json'):
        asset=root/'assets'/name
        if not asset.is_file() or asset.read_bytes()!=(run/name).read_bytes():errors.append('Delivered data changed: '+name)
    linked={unquote(urlsplit(link).path) for link in parser.links}
    for name in ('grade.json','metrics.csv','sentences.csv','metrics-details.md'):
        if 'assets/'+name not in linked:errors.append('Reader cannot reach the packaged detail: '+name)
    if reading_required or any(row['reading_version'] for row in parser.rows):
        path=root/'assets/metric-readings.json'
        if not path.is_file():
            errors.append('Missing metric interpretation export')
        else:
            saved=json.loads(path.read_bytes())
            if (saved.get('version')!=1 or saved.get('grade_sha256')!=hashlib.sha256((run/'grade.json').read_bytes()).hexdigest()
                    or saved.get('readings')!=reading.build(rows,grade)):
                errors.append('Metric interpretation export differs from bound grade')
    qa=result['browser_checks']
    if qa.get('status')=='verified':
        if qa.get('html_sha256')!=hashlib.sha256(html.read_bytes()).hexdigest() or not qa.get('evidence'):
            errors.append('Browser verification lacks current HTML binding or evidence')
        for item in qa.get('evidence',[]):
            if not isinstance(item,dict) or not item.get('path') or not item.get('sha256'):
                errors.append('Browser evidence needs a real file and hash');continue
            path=Path(item['path'])
            if not path.is_absolute():path=root/path
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:
                errors.append('Browser evidence file missing or changed')
    result['html_checks']=dict(verified=not errors,errors=errors,metric_rows=len(seen),html_sha256=hashlib.sha256(html.read_bytes()).hexdigest(),
        scope='Score, metric identities/states, packaged records and local links. Not a semantic proof of arbitrary prose or a browser layout test.')
    result['status']='blocked' if errors else 'complete' if result['assessment_complete'] and qa.get('status')=='verified' else 'assessment_complete_delivery_partial' if result['assessment_complete'] else 'assessment_partial'
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',type=Path,required=True)
    p.add_argument('--skill',type=Path,required=True,help='The exact frozen package used by this run, not automatically the newest installation')
    p.add_argument('--html',type=Path)
    p.add_argument('--browser-qa',type=Path)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args()
    verification=subprocess.run([sys.executable,'-B',str(a.skill/'scripts/grader.py'),'verify','--run',str(a.run)],capture_output=True,text=True)
    if verification.returncode:
        print(verification.stdout+verification.stderr,file=sys.stderr);return 1
    result=audit(a.run,a.html,json.loads(a.browser_qa.read_bytes()) if a.browser_qa else None)
    result['evaluation_verification']=json.loads(verification.stdout)
    with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(result,ensure_ascii=False))
    return int(bool((result.get('html_checks') or {}).get('errors')))


if __name__=='__main__':raise SystemExit(main())
