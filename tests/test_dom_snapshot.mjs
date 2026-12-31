import assert from 'node:assert/strict';
import frame from '../scripts/dom_snapshot_frame.js';

function fixture(sticky=false,pinned=false) {
  const strings=[]; const s=x=>{const i=strings.indexOf(x);if(i>=0)return i;strings.push(x);return strings.length-1;};
  const names=sticky?['DIV','DIV','TABLE','DIV','#text']:['DIV','DIV','#text'];
  const attrs=sticky?[
    ['class','bear-web-x-container'],['class','docx-table-inner-wrapper'],['class','sticky-row-wrapper'],['data-record-id','p'],[]
  ]:[['class','bear-web-x-container'],['data-record-id','p'],[]];
  const styles=['16px','24px','block','visible'].map(s);
  const count=names.length,owner=count-2;
  const document={documentURL:s('https://example.com/doc'),nodes:{nodeName:names.map(s),nodeType:names.map(x=>x==='#text'?3:1),parentIndex:names.map((_,i)=>i-1),attributes:attrs.map(a=>a.map(s))},
    layout:{nodeIndex:names.map((_,i)=>i),bounds:names.map((_,i)=>[0,i===0?0:sticky&&i===2&&pinned?50:10,300,24]),styles:names.map(()=>styles),text:names.map((_,i)=>s(i===count-1?'字😀':''))},
    textBoxes:{layoutIndex:[count-1,count-1],start:[0,1],length:[1,2],bounds:[[0,10,16,20],[16,10,16,20]]}};
  const inspection={bindings:[{id:'p',start:0,end:2,selector:'[data-record-id="p"]'}],scroll:{top:0,height:100,width:300,contentHeight:300}};
  const plan={text:'字😀',counting_text:'字😀',text_sha256:'synthetic',document_url:'https://example.com/doc',revision_id:1,gap_inventory:{pairs:[]}};
  return frame({strings,documents:[document]},inspection,plan,{captureId:'synthetic',presentationIndex:0});
}
const ordinary=fixture();
assert.equal(ordinary.lines.length,1);
assert.deepEqual(ordinary.lines[0].span,{start:0,end:2,quote:'字😀'});
assert.equal(fixture(true,false).lines.length,1);
const pinned=fixture(true,true);
assert.equal(pinned.lines.length,0);
assert.equal(pinned.excluded_overlays.length,1);
console.log('4 synthetic DOM snapshot checks passed');
