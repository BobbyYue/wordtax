"""Reuse unchanged expert measurements after page evidence changes; never reuse a reader trial."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import importlib.util
spec=importlib.util.spec_from_file_location('presentation_seed_grader',Path(__file__).with_name('grader.py'))
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)


def build(old,new,old_metrics,new_metrics,professional):
    g.need(old['artifact_sha256']==new['artifact_sha256'],'Changed text requires new review')
    g.need(old['task']==new['task'],'Task or policy changed; do not infer equal scope from prose')
    g.need(old_metrics['block_units']==new_metrics['block_units'] and old_metrics['sentence_units']==new_metrics['sentence_units'],'Counting units changed')
    page_ids={'screen_chars','block_lines','screens','line_chars','spacing'}
    stable=lambda m:[r for r in m['rows'] if r['id'] not in page_ids]
    g.need(stable(old_metrics)==stable(new_metrics),'Non-page measurements changed')
    old_sources=[f['sha256'] for f in old['files'] if f['role']=='source']
    new_sources=[f['sha256'] for f in new['files'] if f['role']=='source']
    g.need(old_sources==new_sources,'Sources changed; use a source review or new evaluation')
    files={'artifact.txt':'artifact.txt'}
    for item in old['files']:
        if item['role'] not in {'source','presentation','benchmark'}:continue
        match=next((f for f in new['files'] if f['role']==item['role'] and f['sha256']==item['sha256']),None)
        g.need(match is not None,'Keep prior evidence bound; do not lose old findings')
        files[item['snapshot']]=match['snapshot']
    indexes={i:i for i in range(len(old_sources))}
    seed=g.continuation.rebase(copy.deepcopy(professional),files,indexes)
    seed.pop('continuation_ack',None)
    seed.pop('metric_review',None)
    for dimension in seed['dimensions']:
        if dimension['id']=='presentation':dimension.update(status='unassessed',score=None,evidence=[],rationale='Changed page evidence requires current professional review')
    completion=seed['measurement_completion']
    for key in ('visual_obstacles','professional_checks'):
        completion['annotations'].pop(key,None)
    for key in page_ids | {'visual_obstacles','professional_checks','reading_burden'}:
        completion.get('dispositions',{}).pop(key,None)
    seed['packet_sha256']='pending-new-packet-binding'
    return seed


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base-run',type=Path,required=True);p.add_argument('--base-skill',type=Path,required=True)
    p.add_argument('--run',type=Path,required=True);p.add_argument('--out-dir',type=Path,required=True)
    a=p.parse_args()
    g.need(not a.out_dir.exists(),'Use a new seed directory')
    checked=subprocess.run([sys.executable,'-B',str(a.base_skill/'scripts/grader.py'),'verify','--run',str(a.base_run)],capture_output=True,text=True,timeout=120)
    g.need(checked.returncode==0,'Prior result must pass its frozen verifier')
    run,current=g.read_run(a.run)
    g.need(not (run/'reviews/reader-free.json').exists(),'Select reuse scope before the reader phase')
    for name in ('metric-standards.json','metrics.json','profiles.json','scoring.json'):
        before=g.load(a.base_skill/'config'/name);after=g.load(g.ROOT/'config'/name)
        if name in {'profiles.json','scoring.json'}:before.pop('version',None);after.pop('version',None)
        g.need(before==after,'Measurement or score rules changed')
    old=g.load(a.base_run/'manifest.json')
    professional=g.load(a.base_run/'reviews/professional.json')
    resolved=g.load(a.base_run/'reviews/verdict-resolved.json')
    for key in ('dimensions','findings','strengths','limits','measurement_completion','metric_review'):
        if key in resolved:professional[key]=resolved[key]
    seed=build(old,current,g.load(a.base_run/'metrics.json'),g.load(run/'metrics.json'),professional)
    seed['packet_sha256']=g.packet(run,'professional')[1]
    a.out_dir.mkdir()
    for name,value in [('professional-seed.json',seed),('receipt.json',{
        'base_manifest_sha256':hashlib.sha256((a.base_run/'manifest.json').read_bytes()).hexdigest(),
        'new_manifest_sha256':hashlib.sha256((run/'manifest.json').read_bytes()).hexdigest(),
        'required_professional_context':professional['context_id'],'fresh_reader_required':True,
        'invalid_until_reviewed':['presentation dimension','visual_obstacles','professional_checks','metric_review'],
        'instruction':'Return to the actual original professional context. Review changed page evidence and screening scope; retain prior findings. Do not put old reader responses into the new free-reading packet.'})]:
        (a.out_dir/name).write_bytes(g.encoded(value))
    print(json.dumps({'status':'expert-seed-only','fresh_reader_required':True,'out_dir':str(a.out_dir)}))


if __name__=='__main__':main()
