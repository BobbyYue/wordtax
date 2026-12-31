"""Compare authorized native snapshots; no network, normalization or invented versions."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path


def compare(before, after):
    records=[]
    docs=[]
    for file in (before, after):
        file=Path(file).resolve()
        raw=file.read_bytes()
        envelope=json.loads(raw)
        if envelope.get('ok') is not True:
            raise ValueError('Native fetch was unsuccessful')
        doc=envelope['data']['document']
        if not isinstance(doc.get('content'),str) or not doc['content'].strip() or doc.get('revision_id') is None or not doc.get('document_id'):
            raise ValueError('Require full native content, document identity and actual revision')
        docs.append(doc)
        records.append(dict(path=str(file),sha256=hashlib.sha256(raw).hexdigest(),revision_id=str(doc['revision_id'])))
    equal=docs[0]['document_id']==docs[1]['document_id'] and docs[0]['content']==docs[1]['content']
    return dict(version=1,document_id=docs[0]['document_id'],native_content_equal=equal,
                native_content_sha256=hashlib.sha256(docs[0]['content'].encode()).hexdigest(),snapshots=records,
                limitation='Exact exported native content equality; embedded resource contents and render state require their own evidence. Revision change cause is not inferred.')


def validate(record, document_id, revisions, text=None):
    if record.get('version')!=1 or record.get('document_id')!=document_id or not record.get('native_content_equal'):
        raise ValueError('Missing native version-equivalence proof')
    paths=[]
    for item in record['snapshots']:
        path=Path(item['path'])
        if hashlib.sha256(path.read_bytes()).hexdigest()!=item['sha256']:
            raise ValueError('Native equivalence snapshot changed')
        paths.append(path)
    if len(paths)!=2 or compare(*paths)!=record:
        raise ValueError('Native equivalence receipt does not match actual snapshots')
    if not set(map(str,revisions)) <= {x['revision_id'] for x in record['snapshots']}:
        raise ValueError('Unobserved revision cannot be inferred from two endpoints')
    if text is not None:
        spec=importlib.util.spec_from_file_location('equivalence_ingest',Path(__file__).with_name('lark_ingest.py'))
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        content=json.loads(paths[0].read_bytes())['data']['document']['content']
        if module.convert(content)[0] != text:
            raise ValueError('Native version proof does not bind this article text')
    return paths


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--before',type=Path,required=True);p.add_argument('--after',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();result=compare(a.before,a.after)
    with a.out.open('x') as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(result,ensure_ascii=False))
