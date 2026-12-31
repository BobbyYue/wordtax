/* Read-only DOM adapter. Call only on an authorized, actually rendered article. */
(function collectGraderGeometry(input) {
  'use strict';
  const root = document.querySelector(input.rootSelector);
  if (!root || !Array.isArray(input.bindings)) throw new Error('Provide an observed article root and explicit block bindings');
  const original = Array.from(input.text);
  const masked = Array.from(input.countingText);
  if (original.length !== masked.length) throw new Error('Counting mask must preserve codepoint positions');
  const lines = [];
  const paragraphGaps = [];
  const missing = [];
  const used = new Set();
  const baseRect = root.getBoundingClientRect();
  if (typeof window !== 'undefined' && root.clientHeight > window.innerHeight + 1) {
    throw new Error('Select the actual reading viewport, not a tall article content wrapper');
  }
  const viewportTop = root === document.scrollingElement ? 0 : baseRect.top;
  for (const binding of input.bindings) {
    const element = root.querySelector(binding.selector);
    if (!Number.isInteger(binding.start) || !Number.isInteger(binding.end) || binding.start < 0 || binding.start >= binding.end || binding.end > original.length) {
      throw new Error('Invalid original block span');
    }
    const blockId = binding.id || binding.selector;
    const sourceSpan = {start: binding.start, end: binding.end, quote: original.slice(binding.start, binding.end).join('')};
    const declaredHidden = input.state === 'default' && (input.hiddenSpans || []).some(span => span.start <= binding.start && binding.end <= span.end);
    if (!element) {
      if (!declaredHidden) missing.push({block: blockId, span: sourceSpan, reason_code: 'not_loaded', reason: 'Block is not loaded in the current DOM'});
      continue;
    }
    const expected = [];
    for (let i = binding.start; i < binding.end; i += 1) {
      if (!/\s/u.test(masked[i])) expected.push({char: masked[i], index: i});
    }
    const glyphs = [];
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walker.nextNode())) {
      if (node.parentElement.closest('script,style,template,code,pre')) continue;
      const style = getComputedStyle(node.parentElement);
      if (style.display === 'none' || style.visibility === 'hidden') continue;
      let offset = 0;
      for (const char of Array.from(node.data)) {
        const start = offset;
        offset += char.length;
        if (/\s/u.test(char)) continue;
        const range = document.createRange();
        range.setStart(node, start);
        range.setEnd(node, offset);
        const rects = Array.from(range.getClientRects()).filter(r => r.width > 0 && r.height > 0);
        if (rects.length !== 1) continue;
        glyphs.push({char, rect: rects[0], style});
      }
    }
    if (declaredHidden) {
      if (glyphs.length) throw new Error('A declared hidden source block is actually visible');
      continue;
    }
    if (glyphs.map(g => g.char).join('') !== expected.map(g => g.char).join('')) {
      missing.push({block: blockId, span: sourceSpan, reason_code: 'text_mismatch', reason: 'Visible DOM text does not exactly match the bound counting scope'});
      continue;
    }
    let paragraphGap = binding.paragraphGap;
    let measuredGap;
    if (binding.nextParagraphSelector) {
      const next = root.querySelector(binding.nextParagraphSelector);
      if (next && next.parentElement === element.parentElement) {
        const currentRect = element.getBoundingClientRect();
        const nextRect = next.getBoundingClientRect();
        let sibling = element.nextElementSibling;
        let intervening = false;
        while (sibling && sibling !== next) {
          const rect = sibling.getBoundingClientRect();
          if (rect.width > 0 && rect.height > 0) { intervening = true; break; }
          sibling = sibling.nextElementSibling;
        }
        if (!intervening && sibling === next && nextRect.top >= currentRect.bottom && Math.min(nextRect.right, currentRect.right) > Math.max(nextRect.left, currentRect.left)) {
          paragraphGap = nextRect.top - currentRect.bottom;
          measuredGap = {
            from_block: blockId, to_block: binding.nextBlockId || binding.nextParagraphSelector,
            gap: paragraphGap, presentation_index: input.presentationIndex,
            method: 'Adjacent sibling DOM block rectangles with horizontal overlap'};
        }
      }
    }
    const blockLines = [];
    glyphs.forEach((glyph, i) => {
      const index = expected[i].index;
      if (used.has(index)) throw new Error('Overlapping source block bindings');
      used.add(index);
      const y = glyph.rect.top - viewportTop + root.scrollTop;
      let line = blockLines.find(l => Math.abs(l.y - y) < 1);
      if (!line) {
        const fontSize = Number.parseFloat(glyph.style.fontSize);
        const lineHeight = Number.parseFloat(glyph.style.lineHeight);
        if (!Number.isFinite(fontSize) || !Number.isFinite(lineHeight)) throw new Error('Actual font size and line height are required; normal is not guessed');
        line = {id: 'L' + (lines.length + blockLines.length + 1), y, height: glyph.rect.height,
          font_size: fontSize, line_height: lineHeight, block_id: blockId, start: index, end: index + 1};
        if (!blockLines.length && Number.isFinite(paragraphGap)) line.paragraph_gap = paragraphGap;
        blockLines.push(line);
      } else {
        line.end = index + 1;
        line.height = Math.max(line.height, glyph.rect.height);
        if (line.font_size !== Number.parseFloat(glyph.style.fontSize) || line.line_height !== Number.parseFloat(glyph.style.lineHeight)) {
          missing.push({block: blockId, reason_code: 'mixed_metrics', reason: 'Mixed font metrics on a physical line require a richer spacing measurement'});
        }
      }
    });
    if (measuredGap && blockLines.length) paragraphGaps.push({...measuredGap, line_height: blockLines[0].line_height});
    blockLines.forEach(line => {
      line.span = {start: line.start, end: line.end, quote: original.slice(line.start, line.end).join('')};
      delete line.start;
      delete line.end;
      lines.push(line);
    });
  }
  return {state: input.state, text_sha256: input.textSha256, capture_method: 'Authorized DOM Range character rectangles; exact codepoint mapping; ' + location.href,
    document_url: location.href.split('#')[0], revision_id: input.revisionId,
    capture_id: input.captureId, scroll_top: root.scrollTop,
    presentation_index: input.presentationIndex, viewport_height: root.clientHeight, content_height: root.scrollHeight,
    viewport_width: root.clientWidth, hidden_spans: input.hiddenSpans || [], paragraph_gaps: paragraphGaps,
    unmeasured_content: missing, lines};
})
