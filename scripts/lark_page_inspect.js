/* Collect actual mounted blocks and native reading controls, without changing the page. */
(function inspectGraderPage(input) {
  const root = document.querySelector('.bear-web-x-container');
  if (!root) throw new Error('The observed article reading viewport is missing');
  const rootRect = root.getBoundingClientRect();
  const index = new Map(input.blocks.map(b => [b.id, b]));
  const mounted = [];
  for (const e of root.querySelectorAll('[data-record-id]')) {
    const id = e.getAttribute('data-record-id');
    const block = index.get(id);
    if (!block || ['whiteboard', 'sheet', 'img', 'source', 'table'].includes(block.type)) continue;
    const target = block.type === 'title' ? e.querySelector('h1.page-block-content') : e;
    if (!target) continue;
    const selector = block.type === 'title' ? 'h1.page-block-content' : `[data-record-id="${id}"]`;
    mounted.push({...block, selector, y: target.getBoundingClientRect().top - rootRect.top + root.scrollTop});
  }
  mounted.sort((a,b) => a.start-b.start || b.end-a.end);
  const selected = [];
  for (const block of mounted) {
    if (!selected.some(other => other.start <= block.start && block.end <= other.end)) selected.push(block);
  }
  const bindings = selected.map(block => {
    const pair = input.gapPairs.find(p => p.from_block === block.id);
    const next = pair && selected.find(b => b.id === pair.to_block);
    return {id:block.id,start:block.start,end:block.end,selector:block.selector,
      ...(next ? {nextParagraphSelector:next.selector,nextBlockId:next.id} : {})};
  });
  const article = root.querySelector('.docx-page-block');
  const folds = Array.from(article.querySelectorAll('[aria-expanded],details,[class*="fold"],[class*="collaps"]'))
    .filter(e => /fold|collaps|expand/i.test(e.className + ' ' + e.getAttribute('aria-label')) || e.hasAttribute('aria-expanded') || e.tagName === 'DETAILS')
    .map(e => {const match=String(e.className).match(/fold-block-id-(\d+)/);const target=match&&article.querySelector(`[data-block-id="${match[1]}"]`);return {tag:e.tagName,cls:e.className,nativeId:target&&target.getAttribute('data-record-id'),localId:match&&match[1],collapsed:String(e.className).includes('fold-folded'),attrs:Array.from(e.attributes).filter(a=>/aria|data-record|open/.test(a.name)).map(a=>[a.name,a.value]),text:e.textContent.slice(0,100)};});
  const visuals = Array.from(root.querySelectorAll('[data-block-type="whiteboard"],[data-block-type="sheet"],[data-block-type="image"]'))
    .map(e => ({id:e.getAttribute('data-record-id'),type:e.getAttribute('data-block-type'),rect:{top:e.getBoundingClientRect().top-rootRect.top+root.scrollTop,width:e.getBoundingClientRect().width,height:e.getBoundingClientRect().height},images:Array.from(e.querySelectorAll('img')).map(i=>({loaded:i.complete,width:i.naturalWidth,height:i.naturalHeight}))}));
  return {bindings,folds,visuals,scroll:{top:root.scrollTop,height:root.clientHeight,width:root.clientWidth,contentHeight:root.scrollHeight},
    scrollPoint:[Math.round(rootRect.left+rootRect.width*.72),Math.round(rootRect.top+rootRect.height*.7)],
    nativeBlockIds:Array.from(root.querySelectorAll('[data-record-id]')).map(e=>e.getAttribute('data-record-id'))};
})
