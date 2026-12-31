/* Convert original Chrome layout records to source-bound measurements; no browser actions. */
export default function snapshotFrame(snapshot, inspection, plan, options) {
  const strings = snapshot.strings;
  const doc = snapshot.documents.find(d => strings[d.documentURL].split('#')[0] === plan.document_url);
  if (!doc) throw Error('The snapshot does not contain the authorized original');
  const n = doc.nodes, layout = doc.layout, boxes = doc.textBoxes;
  const original = Array.from(plan.text), masked = Array.from(plan.counting_text);
  const attrs = n.attributes.map(values => Object.fromEntries(Array.from({length: values.length/2}, (_,i) => [strings[values[2*i]],strings[values[2*i+1]]])));
  const byId = new Map(attrs.map((a,i)=>[a['data-record-id'],i]).filter(([id])=>id));
  const layoutByNode = new Map(layout.nodeIndex.map((node,i)=>[node,i]));
  const inside = (node,parent) => { for(let p=node;p>=0;p=n.parentIndex[p]) if(p===parent) return true; return false; };
  const tag = i => strings[n.nodeName[i]];
  const invisible = char => /[\s\u200b\ufeff]/u.test(char);
  const expected = binding => Array.from({length:binding.end-binding.start}, (_,i)=>i+binding.start).filter(i=>!invisible(masked[i]));
  const rootNode = attrs.findIndex(a=>(a.class||'').split(' ').includes('bear-web-x-container'));
  const rootLayout = layoutByNode.get(rootNode);
  if (rootLayout===undefined) throw Error('Missing actual reading viewport');
  const rootBounds = layout.bounds[rootLayout];
  const top = inspection.scroll.top;
  const wrapper = i => i;
  const boxEntries = new Map();
  boxes.layoutIndex.forEach((li,i) => { if(!boxEntries.has(li)) boxEntries.set(li,[]); boxEntries.get(li).push(i); });
  const lines = [], missing = [], paragraphGaps = [], capturedBlocks = new Set(), excludedOverlays=[];
  const actualBindings = new Map();
  for(const binding of inspection.bindings) {
    let element = byId.get(binding.id);
    if(element===undefined) continue;
    const isTitle=binding.selector==='h1.page-block-content';
    if(isTitle) {
      element = n.nodeName.findIndex((_,i)=>tag(i)==='H1' && inside(i,element) && (attrs[i].class||'').includes('page-block-content'));
      if(element<0) continue;
    }
    // Native sticky headers move with the viewport; capture their natural position only.
    let sticky=-1,container=-1;
    for(let p=element;p>=0;p=n.parentIndex[p]) {
      const classes=(attrs[p].class||'').split(' ');
      if(classes.includes('sticky-row-wrapper')) sticky=p;
      if(sticky>=0 && classes.includes('docx-table-inner-wrapper')) {container=p;break;}
    }
    if(sticky>=0 && container>=0 && layoutByNode.has(sticky) && layoutByNode.has(container)) {
      const sy=layout.bounds[layoutByNode.get(sticky)][1], cy=layout.bounds[layoutByNode.get(container)][1];
      if(sy>cy+.5) {excludedOverlays.push({block:binding.id,reason:'Native sticky header away from natural container position',sticky_y:sy,container_y:cy});continue;}
    }
    const exp = expected(binding), glyphs = [];
    for(const [li,indices] of boxEntries) {
      const node = layout.nodeIndex[li];
      if(n.nodeType[node]!==3 || !inside(node,element)) continue;
      let owner=node;
      while(owner>=0 && !attrs[owner]['data-record-id']) owner=n.parentIndex[owner];
      if(!isTitle && owner!==element) continue;
      let skip=false;
      for(let p=n.parentIndex[node];p!==element && p>=0;p=n.parentIndex[p]) if(['SCRIPT','STYLE','TEMPLATE','CODE','PRE','BUTTON'].includes(tag(p)) || /(^|\s)(bullet|number|number-list|bullet-dot-style|inline-code)(\s|$)/.test(attrs[p].class||'')) { skip=true;break; }
      if(skip) continue;
      const text = strings[layout.text[li]];
      const styles = layout.styles[li].map(k=>strings[k]);
      let leaf=node;
      while(leaf>=0 && !attrs[leaf]['data-record-id']) leaf=n.parentIndex[leaf];
      const leafId=attrs[leaf]?.['data-record-id']||binding.id;
      let offset=0;
      for(const char of text) {
        const at=offset; offset+=char.length;
        if(invisible(char)) continue;
        const bi=indices.find(i=>boxes.start[i]<=at && at<boxes.start[i]+boxes.length[i]);
        if(bi===undefined || boxes.bounds[bi][2]<=0 || boxes.bounds[bi][3]<=0) continue;
        glyphs.push({char,at,node,leafId,bounds:boxes.bounds[bi],styles});
      }
    }
    glyphs.sort((a,b)=>a.node-b.node || a.at-b.at);
    if(glyphs.map(g=>g.char).join('')!==exp.map(i=>masked[i]).join('')) {
      missing.push({block:binding.id,span:{start:binding.start,end:binding.end,quote:original.slice(binding.start,binding.end).join('')},reason_code:'text_mismatch',
        reason:'Mounted original layout text does not exactly match the frozen counting scope',
        expected_chars:exp.length,observed_chars:glyphs.length,observed_preview:glyphs.map(g=>g.char).join('').slice(0,120)});
      continue;
    }
    const groups=[];
    glyphs.forEach((g,i)=>{
      const y=g.bounds[1]-rootBounds[1]+top;
      let line=groups.find(l=>l.block_id===g.leafId && Math.abs(l.y-y)<1);
      const font=Number.parseFloat(g.styles[0]);
      let height=Number.parseFloat(g.styles[1]);
      if(!Number.isFinite(height)) {
        for(let p=n.parentIndex[g.node];p>=0;p=n.parentIndex[p]) {
          const parentLayout=layoutByNode.get(p);
          const h=parentLayout===undefined ? NaN : Number.parseFloat(strings[layout.styles[parentLayout][1]]);
          if(Number.isFinite(h)) {height=h;break;}
        }
      }
      if(!Number.isFinite(font)||!Number.isFinite(height)) throw Error('No actual font metrics for '+binding.id);
      if(!line) {line={id:options.captureId+'-L'+(lines.length+groups.length+1),y,height:g.bounds[3],font_size:font,line_height:height,
        block_id:g.leafId,start:exp[i],end:exp[i]+1,source_binding:binding.id};groups.push(line);}
      else {line.end=exp[i]+1;line.height=Math.max(line.height,g.bounds[3]);}
    });
    for(const line of groups) {line.span={start:line.start,end:line.end,quote:original.slice(line.start,line.end).join('')};delete line.start;delete line.end;lines.push(line);}
    capturedBlocks.add(binding.id);
    actualBindings.set(binding.id,{element,wrapper:wrapper(element),lines:groups});
  }
  for(const pair of plan.gap_inventory.pairs) {
    const left=actualBindings.get(pair.from_block), right=actualBindings.get(pair.to_block);
    if(!left||!right||!left.lines.length||!right.lines.length) continue;
    const a=left.wrapper,b=right.wrapper;
    const sameParent=n.parentIndex[a]===n.parentIndex[b];
    const parent=n.parentIndex[a];
    const between=n.parentIndex.some((p,i)=>i>a&&i<b&&p===parent&&n.nodeType[i]===1&&layoutByNode.has(i)&&layout.bounds[layoutByNode.get(i)][2]>0&&layout.bounds[layoutByNode.get(i)][3]>0&&layout.nodeIndex.some((node,li)=>n.nodeType[node]===3&&inside(node,i)&&strings[layout.text[li]].replace(/[\s\u200b\ufeff]/gu,'')!==''));
    if(sameParent && between) continue;
    const la=layoutByNode.get(a),lb=layoutByNode.get(b);
    if(la===undefined||lb===undefined) continue;
    const ra=layout.bounds[la],rb=layout.bounds[lb],gap=rb[1]-(ra[1]+ra[3]);
    if(gap<-.01 || Math.min(ra[0]+ra[2],rb[0]+rb[2])<=Math.max(ra[0],rb[0])) continue;
    paragraphGaps.push({...pair,gap:Math.max(0,gap),line_height:left.lines[0].line_height,
      visible_text_gap:Math.min(...right.lines.map(l=>l.y))-Math.max(...left.lines.map(l=>l.y+l.height)),
      presentation_index:options.presentationIndex,method:sameParent?'Original adjacent sibling native-block layout rectangles; visible glyph gap retained separately':'Original source-adjacent paragraphs across nested native wrappers; actual rectangles, vertical order and horizontal overlap checked; no intervening source prose'});
  }
  return {state:options.state||'default',text_sha256:plan.text_sha256,document_url:plan.document_url,revision_id:plan.revision_id,
    capture_id:options.captureId,presentation_index:options.presentationIndex,scroll_top:top,
    viewport_height:inspection.scroll.height,viewport_width:inspection.scroll.width,content_height:inspection.scroll.contentHeight,
    capture_method:'Authorized original DOMSnapshot text-box bounds, exact source-character alignment; no page changes or estimated wrapping',
    hidden_spans:options.hiddenSpans||[],paragraph_gaps:paragraphGaps,unmeasured_content:missing,lines,
    observed_native_blocks:[...capturedBlocks],excluded_overlays:excludedOverlays,dom_observation:inspection};
};
