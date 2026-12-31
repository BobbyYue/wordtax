"""Resolve native leaf IDs without changing canonical text or counting scope."""
import copy
import importlib.util
from pathlib import Path
import re
import xml.etree.ElementTree as ET
spec=importlib.util.spec_from_file_location('page_binding_ingest',Path(__file__).with_name('lark_ingest.py'))
ingest=importlib.util.module_from_spec(spec)
spec.loader.exec_module(ingest)
convert,INLINE=ingest.convert,ingest.INLINE


def extend(plan, content):
    text, _, _ = convert(content)
    if text != plan['text']:
        raise ValueError('Native content differs from the frozen article')
    result = copy.deepcopy(plan)
    root = ET.fromstring('<root>' + content + '</root>')
    masked = plan['counting_text']
    full = {b['id']: copy.deepcopy(b) for b in result['blocks']}
    additions, gaps = [], []

    def cell_value(element):
        table = ET.Element('table')
        td = ET.SubElement(ET.SubElement(table, 'tr'), 'td')
        if element.tag in {'p', 'li'}:
            td.append(copy.deepcopy(element))
        else:
            td.text = element.text
            for child in element:
                td.append(copy.deepcopy(child))
        return convert(ET.tostring(table, encoding='unicode'))[0].splitlines()[0][2:-2]

    for table in root.iter('table'):
        block = full.get(table.get('id'))
        if block is None:
            continue
        cursor = block['start']
        rows = [r for c in table for r in ([c] if c.tag == 'tr' else c.findall('tr'))]
        for row in rows:
            for cell in row:
                value = cell_value(cell)
                if not value.strip():
                    continue
                start = text.find(value, cursor, block['end'])
                if start < cursor:
                    gaps.append({'id': table.get('id'), 'reason': 'Cell content does not match its table scope'})
                    continue
                end = start + len(value)
                cursor, local, parts = end, start, []
                for leaf in cell.iter():
                    if leaf.tag not in {'p', 'li'} or not leaf.get('id'):
                        continue
                    rendered = cell_value(leaf)
                    at = text.find(rendered, local, end) if rendered else -1
                    if at < 0:
                        continue
                    parts.append(dict(id=leaf.get('id'), type=leaf.tag, start=at, end=at+len(rendered), quote=rendered))
                    local = at + len(rendered)
                expected = {i for i in range(start, end) if not masked[i].isspace()}
                covered = {i for b in parts for i in range(b['start'], b['end']) if not masked[i].isspace()}
                if expected - covered:
                    gaps.append({'id': table.get('id'), 'start': start, 'end': end, 'reason': 'Native cell leaves remain unmapped'})
                additions.extend(parts)
                result['gap_inventory']['pairs'].extend(
                    dict(from_block=a['id'], to_block=b['id']) for a, b in zip(parts, parts[1:])
                    if not masked[a['end']:b['start']].strip())
    result['blocks'].extend(additions)
    for block in result['blocks']:
        if block['type'] == 'li' and '\n\n' in block['quote']:
            block['end'] = block['start'] + block['quote'].index('\n\n')
            block['quote'] = text[block['start']:block['end']]
    parents = {c:p for p in root.iter() for c in p}
    bound = {b['id']:b for b in result['blocks']}
    for element in root.iter():
        key = element.get('id')
        if not key or key in bound or element.tag not in {'p', 'li'}:
            continue
        fragment = ET.Element('p')
        fragment.text = element.text
        for child in element:
            if child.tag not in INLINE:
                break
            fragment.append(copy.deepcopy(child))
        value = convert(ET.tostring(fragment, encoding='unicode'))[0].rstrip('\n')
        if not value:
            continue
        starts = [m.start() for m in re.finditer(re.escape(value), text)]
        starts = [a for a in starts if
                  (a == 0 or re.search(r'(?:^|\n)(?:\d+\. |- )?$', text[max(0,a-20):a])) and
                  (not text[a+len(value):].strip() or text[a+len(value):a+len(value)+2] == '\n\n')]
        ancestor = parents.get(element)
        while ancestor is not None:
            parent_id = ancestor.get('id')
            if parent_id in full and parent_id in bound:
                starts = [a for a in starts if bound[parent_id]['end'] <= a and a+len(value) <= full[parent_id]['end']]
                break
            ancestor = parents.get(ancestor)
        if len(starts) == 1:
            a = starts[0]
            block = dict(id=key, type=element.tag, start=a, end=a+len(value), quote=value)
            result['blocks'].append(block)
            bound[key] = block
        else:
            gaps.append({'id': key, 'reason': 'No unique native ancestor-scoped text match', 'candidate_starts': starts})
    # Only true native sibling paragraphs add paragraph boundaries, never adjacent columns.
    for parent in root.iter():
        for a,b in zip(list(parent), list(parent)[1:]):
            left,right=bound.get(a.get('id')),bound.get(b.get('id'))
            if a.tag == b.tag == 'p' and left and right and left['end'] <= right['start'] and not masked[left['end']:right['start']].strip():
                result['gap_inventory']['pairs'].append(dict(from_block=left['id'],to_block=right['id']))
    result['gap_inventory']['pairs'] = list({(p['from_block'],p['to_block']):p for p in result['gap_inventory']['pairs']}.values())
    result['binding_gaps'] = gaps
    result['native_mapping_method'] = 'Exact canonical cell order and native ancestor-scoped standalone leaves; unresolved IDs remain explicit'
    return result
