"use strict";
const by = id => document.getElementById(id);
const labels = {resolved:"Resolved",retired:"Retired",ambiguous:"Ambiguous",missing:"Missing"};
const clues = {
  resolved:"Linked to a current document.", retired:"This document is retired. Check the replacement before editing.",
  ambiguous:"More than one current document uses this label. Choose the intended target.",
  missing:"No exact match. Review suggestions before changing the reference."
};
let catalog;
function put(p,tag,text,cls){
  const el=document.createElement(tag); if(text!==undefined)el.textContent=text;
  if(cls)el.className=cls; p.append(el); return el;
}
async function api(path, options){
  const res=await fetch(path,options);
  const data=await res.json();
  if(!res.ok)throw Error(data.error || "The request could not be completed.");
  return data;
}
function feedback(msg,error=false){by("feedback").textContent=msg;by("feedback").classList.toggle("error",error);}
function render(result){
  by("scan-label").textContent=result.label;
  by("results-empty").hidden=Boolean(result.findings.length);
  by("results-empty").textContent="No reference markers found. Try [[OPS-101]].";
  by("summary").replaceChildren(); by("findings").replaceChildren();
  for(const [key, label] of Object.entries(labels))
    put(by("summary"),"span",result.summary[key]+" "+label,"pill "+key);
  for(const f of result.findings){
    const li=put(by("findings"),"li");
    const row=put(li,"div",undefined,"row-head");
    put(row,"code",f.reference,"code"); put(row,"span",labels[f.status],"pill "+f.status);
    if(f.occurrences>1)put(row,"span",f.occurrences+" occurrences","hint");
    put(li,"div",clues[f.status],"hint");
    if(f.candidates.length)put(li,"div",f.candidates.map(x=>x.id+" · "+x.title).join("  /  "),"label");
  }
}
async function history(){
  const res=await api("/api/scans");
  by("history").replaceChildren();
  if(!res.items.length)put(by("history"),"li","No scans yet.","hint");
  for(const item of res.items){
    const btn=put(put(by("history"),"li"),"button",item.label,"history-button");
    btn.type="button";
    const needs=item.summary.retired+item.summary.ambiguous+item.summary.missing;
    put(btn,"small",needs+" to review · scan #"+item.id);
    btn.addEventListener("click",async()=>{try{render(await api("/api/scans/"+item.id)); feedback("Opened saved scan #"+item.id+".");}catch(e){feedback(e.message,true);}});
  }
}
function sample(){by("label").value="Workshop induction";by("draft").value=catalog.sample;}
by("sample").addEventListener("click",()=>{if(catalog){sample();feedback("Sample draft loaded.");}});
by("scan-form").addEventListener("submit",async e=>{
  e.preventDefault();
  by("scan-button").disabled=true;
  feedback("Checking references…");
  try{
    const result=await api("/api/scans", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({label:by("label").value,text:by("draft").value})});
    render(result); feedback("Saved as scan #"+result.id+".");
    try{await history();}catch{feedback("Scan saved. Refresh to see the updated history.");}
  }catch(e){feedback(e.message,true);}
  finally{by("scan-button").disabled=false;}
});
(async()=>{
  try{
    catalog=await api("/api/catalog");
    for(const d of catalog.documents){
      const li=put(by("documents"),"li"); put(li,"code",d.id,"code");
      put(li,"span",d.title);
      if(d.state==="retired")put(li,"div","Retired · replaced by "+d.replacement,"hint");
      else if(d.aliases.length)put(li,"div","Alias: "+d.aliases.join(", "),"hint");
    }
    sample(); await history();
  }catch(e){feedback(e.message,true);}
})();
