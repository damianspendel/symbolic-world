#!/usr/bin/env python3
"""Local reading app for the v3.0.0 samples (backlog v3.0.0, items 5 and 6).

  python3 tools/review/server.py --mode refs                       # 100 references
  python3 tools/review/server.py --mode refs --annotator <name>    # blind second reader
  python3 tools/review/server.py --mode recall                     # 40 paragraphs
  python3 tools/review/server.py --mode stages                     # reading C, 110 proposals

then open http://127.0.0.1:8792. Binds to 127.0.0.1 only. The paragraph text
comes from data/paragraphs.jsonl at serve time and never leaves this machine.
Records go to pipeline/review/v3_<mode>_<annotator>.json and hold no paragraph
text, only answers, ids and sentence numbers.

Blinding. The browser never receives the pipeline's voice label, its confidence
or the sample stratum (which names the voice). In stages mode it never receives
the proposal's group (what the pipeline did with it), its batch or ids, and for
a gate correction it gets the two versions as A and B without saying which is
the proposal.

Stages mode reads each proposal (triple and quote) from the local pipeline/work
record named in the sample, checks it against the sample's item id, and reads a
gate correction from the window's gate file. None of it is written to a record. A reader sees only their own
records: the server opens no other annotator's file. The protocol for both
samples is docs/READING_PROTOCOL_v3.md.

Successor to tools/review_server.py (the July 2026 gold-set tool, experiment
E10), which stays as it was so that record keeps its instrument.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REVIEW = os.path.join(ROOT, "pipeline", "review")
CORPUS = os.path.join(ROOT, "data", "paragraphs.jsonl")
SAMPLES = {"refs": "v3_reference_sample.json", "recall": "v3_recall_sample.json",
           "stages": "v3_stages_sample.json"}
HIDDEN = {"pipeline_claim_type", "pipeline_confidence", "stratum", "weight", "in_july_sample"}
# stages mode sends only these fields of a sample item to the browser
STAGES_SHOWN = ("item", "volume", "paragraph")
SPLITTER = "v1"  # sentence numbering; recorded with every recall record
SENTENCE_END = re.compile(r'(?<=[.!?])["”’)]?\s+(?=["“‘(]?[A-Z0-9])')


def sentences(text: str) -> list[str]:
    return [s for s in SENTENCE_END.split(text.strip()) if s]


def load_corpus():
    paras = {}
    for line in open(CORPUS):
        p = json.loads(line)
        paras[(str(p["volume"]), int(p["paragraph"]))] = (p["text"], p.get("page"))
    return paras


def resolve_proposals(sample):
    """Item -> (subject, relation, object, quote, source) as proposed, and the gate's
    corrected triple for a node or relation correction. Read from pipeline/work at
    serve time; the item id in the sample must match the record."""
    import sys
    sys.path.insert(0, os.path.join(ROOT, "tools", "findings"))
    from extract_stage_items import flat_refs, item_id  # the table's own id rule
    cache, out, bad = {}, {}, []

    def load(path):
        if path not in cache:
            cache[path] = json.load(open(os.path.join(ROOT, path), encoding="utf-8"))
        return cache[path]

    for it in sample["items"]:
        flat = flat_refs(load(it["proposal_record"]))
        i = it["proposal_index"]
        if i >= len(flat):
            bad.append(it["item"])
            continue
        e, r = flat[i]
        vol = str(r.get("volume") or it["volume"])
        prop = (e["subject"], e["relation"], e["object"], vol, int(r["paragraph"]))
        rep = sum(1 for e2, r2 in flat[:i + 1]
                  if (e2["subject"], e2["relation"], e2["object"], str(r2.get("volume") or it["volume"]),
                      int(r2["paragraph"])) == prop)
        if item_id(it["batch"], *prop, rep) != it["id"]:
            bad.append(it["item"])
            continue
        res = {"proposal": {"subject": prop[0], "relation": prop[1], "object": prop[2]},
               "quote": r.get("quote", ""), "source": r.get("source_author") or r.get("source")}
        if it.get("ab_order"):
            base = it["batch"][:-len("-pass2")] if it["batch"].endswith("-pass2") else it["batch"]
            gate = load(f"pipeline/work/{base}_gate.json")
            g = next((v for v in gate["verdicts"] if (v["subject"], v["relation"], v["object"], int(v["paragraph"]))
                      == (prop[0], prop[1], prop[2], prop[4]) and v["verdict"] == "CORRECTED"), None)
            if g is None:
                bad.append(it["item"])
                continue
            c = g.get("corrections") or {}
            res["correction"] = {k: c.get(k, res["proposal"][k]) for k in ("subject", "relation", "object")}
        out[it["item"]] = res
    if bad:
        raise SystemExit(f"stages: items {bad} do not match their local records; is pipeline/work the one "
                         "the sample was drawn from?")
    return out


def public_stage_item(item, res, paras):
    out = {k: item[k] for k in STAGES_SHOWN}
    text, page = paras.get((item["volume"], int(item["paragraph"])), ("(paragraph not found)", None))
    out.update({"page": page, "paragraph_text": text, "quote": res["quote"], "source": res["source"]})
    if item.get("ab_order"):
        a, b = ((res["proposal"], res["correction"]) if item["ab_order"] == "proposal-A"
                else (res["correction"], res["proposal"]))
        out["claims"] = [{"label": "A", **a}, {"label": "B", **b}]
    else:
        out["claims"] = [{"label": None, **res["proposal"]}]
    return out


def public_item(item, paras, mode):
    out = {k: v for k, v in item.items() if k not in HIDDEN}
    text, page = paras.get((item["volume"], int(item["paragraph"])), ("(paragraph not found)", None))
    out["page"] = page
    if mode == "refs":
        out["paragraph_text"] = text
    else:
        out["sentences"] = sentences(text)
        out["graph_claims"] = [{k: v for k, v in c.items() if k not in HIDDEN}
                               for c in item["graph_claims"]]
    return out


def make_handler(mode, annotator, sample, out_path):
    paras = load_corpus()
    if mode == "stages":
        res = resolve_proposals(sample)
        items = [public_stage_item(it, res[it["item"]], paras) for it in sample["items"]]
    else:
        items = [public_item(it, paras, mode) for it in sample["items"]]
    by_item = {it["item"]: it for it in sample["items"]}

    def read_records():
        return json.load(open(out_path)) if os.path.exists(out_path) else []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body: bytes, ctype: str, code=200):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                page = PAGE.replace("__MODE__", mode).replace("__ANNOTATOR__", annotator)
                self._send(page.encode(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                state = {"mode": mode, "annotator": annotator,
                         "release": sample.get("graph_release") or sample.get("stage_items_release"),
                         "items": items, "done": read_records()}
                self._send(json.dumps(state, ensure_ascii=False).encode(), "application/json")
            else:
                self._send(b"", "text/plain", 404)

        def do_POST(self):
            if self.path != "/api/save":
                return self._send(b"", "text/plain", 404)
            rec = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            src = by_item.get(rec.get("item"))
            if not src:
                return self._send(b'{"ok":false,"error":"unknown item"}', "application/json", 400)
            # Ids come from the sample file, never from the browser.
            rec.update({"item": src["item"], "volume": src["volume"], "paragraph": src["paragraph"],
                        "annotator": annotator,
                        "saved": datetime.datetime.now().isoformat(timespec="seconds")})
            if mode == "stages":
                # which side was the proposal is recorded here, never shown
                rec.update({"id": src["id"], "batch": src["batch"],
                            "stage_items_sha256": sample["stage_items_sha256"]})
                if src.get("ab_order"):
                    rec["ab_order"] = src["ab_order"]
            else:
                rec.update({"graph_release": sample["graph_release"], "seed_sha256": sample["seed_sha256"]})
            if mode == "refs":
                rec.update({k: src[k] for k in ("claim_id", "edge_index", "ref_index",
                                                "subject", "relation", "object")})
            elif mode == "recall":
                rec["sentence_splitter"] = SPLITTER
            done = [r for r in read_records() if r["item"] != rec["item"]] + [rec]
            done.sort(key=lambda r: r["item"])
            tmp = out_path + ".tmp"
            with open(tmp, "w") as f:
                json.dump(done, f, indent=1, ensure_ascii=False)
                f.write("\n")
            os.replace(tmp, out_path)
            self._send(json.dumps({"ok": True, "count": len(done)}).encode(), "application/json")

    return H


PAGE = r"""<!doctype html><html><head><meta charset="utf-8"><title>v3 reading: __MODE__</title>
<style>
body{font-family:Georgia,serif;max-width:900px;margin:1.5rem auto;padding:0 1rem;background:#0e1116;color:#c9d0d6;line-height:1.55}
h1{color:#e8e2d0;font-size:1.1rem;margin:.2rem 0} .prog{color:#7a828b;font-family:monospace;font-size:.8rem}
.edge{font-size:1.25rem;color:#f0ead8;margin:.8rem 0 .2rem} .rel{color:#d9b25f;font-style:italic}
.meta{font-family:monospace;font-size:.75rem;color:#a9863f;margin-bottom:.6rem}
blockquote{border-left:3px solid #d9b25f;padding:.4rem .8rem;margin:.6rem 0;color:#e8e2d0;font-style:italic;background:rgba(217,178,95,.06)}
.para{background:#161c24;border:1px solid #2a323c;border-radius:8px;padding:1rem;font-size:.95rem;max-height:46vh;overflow-y:auto}
.para mark{background:#4a3d1e;color:#f0e6c8} .sn{font:.65rem monospace;color:#7a828b;vertical-align:super;margin-right:.15rem}
.q{margin-top:1rem;color:#e8e2d0;font-weight:bold} .hint{font-weight:normal;color:#7a828b;font-size:.8rem}
.btns{margin:.4rem 0 1rem}
button,select,input{font:inherit;font-size:.85rem;border-radius:7px;border:1px solid #2a323c;background:#161c24;color:#c9d0d6}
button{margin:.2rem .3rem .2rem 0;padding:.4rem .8rem;cursor:pointer} button:hover{border-color:#d9b25f}
button.sel{border-color:#7fc9a0;color:#7fc9a0} button:disabled{opacity:.45;cursor:default}
input,select{padding:.3rem .4rem} input.w{width:9.5rem} input.n{width:3.2rem}
.key{color:#7a828b;font-size:.7rem;font-family:monospace}
textarea{width:100%;background:#161c24;color:#c9d0d6;border:1px solid #2a323c;border-radius:7px;padding:.5rem;font:inherit;font-size:.85rem}
#save{background:#20342a;border-color:#5f9c78;color:#c9e8d4;font-weight:bold;padding:.55rem 1.3rem}
.row{display:flex;gap:.35rem;align-items:center;margin:.3rem 0;flex-wrap:wrap}
.gc{background:#141a21;border:1px solid #2a323c;border-radius:7px;padding:.5rem .7rem;margin:.4rem 0}
.gc .t{color:#f0ead8} .gc i{color:#b9b2a0}
.done{color:#7fc9a0} .warn{color:#d98f5f;font-size:.8rem}
nav{display:flex;gap:.4rem;align-items:center;flex-wrap:wrap}
</style></head><body>
<h1>__MODE__ sample, reader: __ANNOTATOR__ <span class="prog" id="prog"></span></h1>
<nav id="nav"></nav>
<div id="app">loading…</div>
<script>
const MODE='__MODE__';
let S=null, items=[], done={}, idx=0, ans={}, t0=0;
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function init(){
  S=await (await fetch('/api/state')).json(); items=S.items;
  S.done.forEach(r=>done[r.item]=r);
  idx=items.findIndex(it=>!done[it.item]); if(idx<0) idx=0; render();
}
function nav(){
  const n=Object.keys(done).length;
  document.getElementById('prog').textContent=` · ${n}/${items.length} saved · release ${S.release}`;
  document.getElementById('nav').innerHTML=
    `<button onclick="go(-1)">‹ previous (b)</button><button onclick="go(1)">next unsaved ›</button>
     <span class="key">item</span><select onchange="jump(this.value)">${items.map((it,i)=>
       `<option value="${i}" ${i===idx?'selected':''}>${it.item}${done[it.item]?' ✓':''}</option>`).join('')}</select>`;
}
function go(d){ if(d<0){idx=(idx-1+items.length)%items.length;} else {
  for(let k=1;k<=items.length;k++){const j=(idx+k)%items.length; if(!done[items[j].item]){idx=j;break;}} } render(); }
function jump(i){idx=+i; render();}
function pick(group,v){ans[group]=v; document.querySelectorAll(`[data-g="${group}"]`).forEach(b=>b.classList.toggle('sel',b.dataset.v===v));}
function btn(group,v,label){return `<button data-g="${group}" data-v="${v}" onclick="pick('${group}','${v}')">${label}</button>`;}
async function post(rec){
  rec.seconds=Math.round((Date.now()-t0)/1000);
  const r=await fetch('/api/save',{method:'POST',body:JSON.stringify(rec)}); const d=await r.json();
  if(!d.ok){alert('not saved: '+(d.error||'?'));return;}
  done[rec.item]=rec; go(1);
}
const NOTE_PH='optional. No text copied from the paragraph: this record is committed to the repository.';

/* ---------- questions: the one list for refs and stages ---------- */
/* Each question: key (the record field), text, options [value, label, keyboard key].
   A question added here is shown, required before saving, saved, and given its keys. */
const SUPPORT=k=>[['supported','Supported',k[0]],['partly','Partly, needs correction',k[1]],['not-supported','Not supported',k[2]]];
const VOICE=[['jung-asserts','Jung asserts it','q'],['jung-reports-parallel','Jung reports others','w'],['jung-quotes-source','Jung quotes a named source','e']];
function questionsFor(it){
  if(MODE==='stages' && it.claims.length===2) return [
    {key:'support_A', text:'1a. Does the paragraph support claim A as stated?', options:SUPPORT('123')},
    {key:'support_B', text:'1b. Does the paragraph support claim B as stated?', options:SUPPORT('456')},
    {key:'voice', text:'2. Whose claim is it?', options:VOICE},
    {key:'prefer', text:'3. Which does the paragraph support better?', options:[['A','A','a'],['B','B','s'],['both','Both equally','d'],['neither','Neither','f']]},
  ];
  return [
    {key:'support', text:'1. Does the paragraph support this claim as stated?', options:SUPPORT('123')},
    {key:'voice', text:'2. Whose claim is it?', options:VOICE},
  ];
}
let QS=[];

/* ---------- references and stages ---------- */
function hl(text,quote){
  let t=esc(text);
  for(const frag of quote.split('...')){const f=frag.trim(); if(f.length<8) continue;
    const i=t.toLowerCase().indexOf(esc(f).toLowerCase().slice(0,60));
    if(i>=0) t=t.slice(0,i)+'<mark>'+t.slice(i,i+esc(f).length)+'</mark>'+t.slice(i+esc(f).length);}
  return t;
}
function claimLine(c){return `<div class="edge">${c.label?`<span class="key">${c.label}</span> `:''}${esc(c.subject)} <span class="rel">${esc(c.relation)}</span> ${esc(c.object)}</div>`;}
function renderRefs(){
  const it=items[idx], prev=done[it.item]||{};
  QS=questionsFor(it); ans={}; QS.forEach(q=>ans[q.key]=prev[q.key]);
  const claims=MODE==='stages'?it.claims:[{label:null,subject:it.subject,relation:it.relation,object:it.object}];
  document.getElementById('app').innerHTML=`
  ${claims.map(claimLine).join('')}
  <div class="meta">item ${it.item} · CW ${esc(it.volume)} §${it.paragraph}${it.page?` · Bollingen p.${it.page}`:''}${it.source?` · source named: ${esc(it.source)}`:''}${prev.saved?` · saved ${esc(prev.saved)}`:''}</div>
  <blockquote>${esc(it.quote)} <button id="cpq" style="font-size:.7rem;padding:.1rem .45rem">copy opening (c)</button></blockquote>
  <div class="para" id="para">${hl(it.paragraph_text,it.quote)}</div>
  ${QS.map(q=>`<div class="q">${esc(q.text)} <span class="key">${q.options.map(o=>o[2]).join(' ')}</span></div>
    <div class="btns">${q.options.map(([v,l,k])=>btn(q.key,v,`${k} · ${l}`)).join('')}</div>`).join('')}
  <div class="q">Notes</div><textarea id="notes" rows="2" placeholder="${NOTE_PH}">${esc(prev.notes||'')}</textarea>
  <div class="btns"><button id="save">Save and next (Enter)</button></div>`;
  QS.forEach(q=>{ if(ans[q.key]) pick(q.key,ans[q.key]); });
  document.getElementById('cpq').onclick=()=>{navigator.clipboard.writeText(it.quote.split('...')[0].trim().split(/\s+/).slice(0,8).join(' '));
    document.getElementById('cpq').textContent='copied';};
  document.getElementById('save').onclick=()=>{
    if(QS.some(q=>!ans[q.key])){alert('Answer every question.');return;}
    const rec={item:it.item,notes:document.getElementById('notes').value.trim()};
    QS.forEach(q=>rec[q.key]=ans[q.key]);
    post(rec);
  };
}

/* ---------- recall ---------- */
let rows=[], revealed=false, gans={}, revealAt=null, blindSnapshot=null, noRelation=false, recNotes='';
const VOICES=[['jung-asserts','asserts'],['jung-reports-parallel','reports'],['jung-quotes-source','quotes']];
function renderRecall(){
  const it=items[idx], prev=done[it.item];
  rows=prev?JSON.parse(JSON.stringify(prev.listed)):[]; revealed=!!prev; gans=prev?{...prev.graph_judgements}:{};
  revealAt=prev?prev.revealed_at_seconds:null; blindSnapshot=prev?prev.blind_list:null; noRelation=prev?!!prev.no_relation:false; recNotes=prev?prev.notes:'';
  if(!rows.length && !prev) rows=[blankRow()];
  drawRecall();
}
function blankRow(){return {subject:'',relation:'',object:'',voice:'',sentence:''};}
function drawRecall(){
  const it=items[idx], prev=done[it.item];
  const gc=it.graph_claims;
  const opts=r=>[['', '- match -'],...gc.map((g,i)=>[`G${i+1}`,`in the graph as G${i+1}`]),['missing','missing from the graph'],['withdrawn','withdrawn: not a relation after all']]
     .map(([v,l])=>`<option value="${v}" ${r.match===v?'selected':''}>${l}</option>`).join('');
  document.getElementById('app').innerHTML=`
  <div class="meta">item ${it.item} · CW ${esc(it.volume)} §${it.paragraph}${it.page?` · Bollingen p.${it.page}`:''}${prev&&prev.saved?` · saved ${esc(prev.saved)}`:''}</div>
  <div class="para">${it.sentences.map((s,i)=>`<span class="sn">${i+1}</span>${esc(s)} `).join('')}</div>
  <div class="q">Step 1. List every relation between two things that this paragraph states. <span class="hint">Blind: the graph's claims stay hidden until you press the button. One row each; the sentence number is the small figure in the text.</span></div>
  <div id="rows">${rows.map((r,i)=>`<div class="row">
     <input class="w" placeholder="subject" value="${esc(r.subject)}" ${revealed?'disabled':''} oninput="rows[${i}].subject=this.value">
     <input class="w" placeholder="relation" value="${esc(r.relation)}" ${revealed?'disabled':''} oninput="rows[${i}].relation=this.value">
     <input class="w" placeholder="object" value="${esc(r.object)}" ${revealed?'disabled':''} oninput="rows[${i}].object=this.value">
     <select ${revealed?'disabled':''} onchange="rows[${i}].voice=this.value"><option value="">voice</option>${VOICES.map(([v,l])=>`<option value="${v}" ${r.voice===v?'selected':''}>${l}</option>`).join('')}</select>
     <input class="n" placeholder="sent." value="${esc(r.sentence)}" ${revealed?'disabled':''} oninput="rows[${i}].sentence=this.value">
     ${revealed?`<select onchange="rows[${i}].match=this.value">${opts(r)}</select>`:`<button onclick="rows.splice(${i},1);drawRecall()">remove</button>`}
   </div>`).join('')}</div>
  ${revealed?'':`<div class="btns"><button onclick="rows.push(blankRow());drawRecall()">+ add a relation</button>
    <label><input type="checkbox" ${noRelation?'checked':''} onchange="noRelation=this.checked"> this paragraph states no relation between two things</label></div>
    <div class="btns"><button onclick="reveal()">Done listing: show the graph's claims</button></div>`}
  ${revealed?`<div class="q">Step 2. The graph's claims on this paragraph at ${esc(S.release)} <span class="hint">Match each of your rows above, then judge each claim below.</span></div>
   ${gc.length?gc.map((g,i)=>`<div class="gc"><span class="key">G${i+1}</span> <span class="t">${esc(g.subject)} <span class="rel">${esc(g.relation)}</span> ${esc(g.object)}</span><br><i>${esc(g.quote)}</i>
     <div class="btns">${['supported','partly','not-supported'].map(v=>`<button data-g="G${i+1}" data-v="${v}" class="${gans['G'+(i+1)]===v?'sel':''}" onclick="gans['G${i+1}']='${v}';drawRecall()">${v.replace('-',' ')}</button>`).join('')}</div></div>`).join('')
     :'<p class="hint">The graph has no claim on this paragraph.</p>'}
   <div class="q">Notes</div><textarea id="notes" rows="2" placeholder="${NOTE_PH}" oninput="recNotes=this.value">${esc(recNotes)}</textarea>
   <div class="btns"><button id="save" onclick="saveRecall()">Save and next</button></div>`:''}`;
}
function cleanRows(){return rows.filter(r=>r.subject.trim()||r.relation.trim()||r.object.trim());}
function reveal(){
  const rs=cleanRows();
  if(!rs.length && !noRelation){alert('List at least one relation, or tick "states no relation".');return;}
  const bad=rs.find(r=>!r.subject.trim()||!r.relation.trim()||!r.object.trim()||!r.voice||!r.sentence.trim());
  if(bad){alert('Each row needs subject, relation, object, voice and sentence number.');return;}
  rows=rs; blindSnapshot=JSON.parse(JSON.stringify(rs)); revealAt=Math.round((Date.now()-t0)/1000); revealed=true; drawRecall();
}
function saveRecall(){
  const it=items[idx];
  if(rows.some(r=>!r.match)){alert('Match every row: a graph claim, missing, or withdrawn.');return;}
  if(it.graph_claims.some((g,i)=>!gans['G'+(i+1)])){alert('Judge every graph claim.');return;}
  post({item:it.item,no_relation:noRelation,blind_list:blindSnapshot,listed:rows,graph_judgements:gans,
        graph_claim_ids:it.graph_claims.map(g=>g.claim_id),revealed_at_seconds:revealAt,
        notes:recNotes.trim()});
}

function render(){ t0=Date.now(); nav(); (MODE==='recall'?renderRecall:renderRefs)(); window.scrollTo(0,0); }
document.addEventListener('keydown',e=>{
  if(['TEXTAREA','INPUT','SELECT'].includes(e.target.tagName)) return;
  if(e.key==='b'){go(-1);return;}
  if(MODE==='recall') return;
  for(const q of QS) for(const [v,,k] of q.options) if(e.key===k) pick(q.key,v);
  if(e.key==='Enter'){e.preventDefault(); document.getElementById('save').click();}
  if(e.key==='c'){const b=document.getElementById('cpq'); if(b) b.click();}
});
init();
</script></body></html>"""


class ReusableServer(HTTPServer):
    allow_reuse_address = True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=sorted(SAMPLES), required=True)
    ap.add_argument("--annotator", default="author",
                    help="lowercase letters, digits and hyphens; each reader gets their own record file")
    ap.add_argument("--port", type=int, default=8792)
    args = ap.parse_args()
    if not re.fullmatch(r"[a-z0-9-]+", args.annotator):
        raise SystemExit("annotator: lowercase letters, digits and hyphens only")
    sample = json.load(open(os.path.join(REVIEW, SAMPLES[args.mode])))
    out_path = os.path.join(REVIEW, f"v3_{args.mode}_{args.annotator}.json")
    try:
        srv = ReusableServer(("127.0.0.1", args.port), make_handler(args.mode, args.annotator, sample, out_path))
    except OSError:
        raise SystemExit(f"Port {args.port} is busy. Pass --port, or free it: lsof -ti :{args.port} | xargs kill")
    print(f"{args.mode} reading, {sample['n']} items from {sample.get('graph_release') or sample.get('stage_items_release')} -> http://127.0.0.1:{args.port}"
          f"  (reader: {args.annotator}; records: {os.path.relpath(out_path, ROOT)}; local only)")
    srv.serve_forever()


if __name__ == "__main__":
    main()
