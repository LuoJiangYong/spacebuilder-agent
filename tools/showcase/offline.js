// Imported by the built workbench only. No global network patches and no production API.
export const scene = new URLSearchParams(location.search).get('case')==='daylight' ? 'daylight' : 'home';
const source = await fetch(scene+'.json',{cache:'no-cache'});
if (!source.ok) throw Error('案例数据未能加载');
const book = await source.json();
export const recording = book.recording;
export const exampleOnly = recording && new URLSearchParams(location.search).get('view')==='merged';
if(exampleOnly){
  book.data.example=recording.example;
  book.data.revision=recording.example.selection.model;
  book.quality.readonly=true;
  for(const k of ['comparison','opening','furniture','preview','library/choices','stills','walkthrough']) book[k]=null;
}
const rows = new Map(book.data.rows.map(r=>[r.id,r]));
const stacks = {opening:[], furniture:[]};
const initialMerge = structuredClone(book.merge?.current);
let sequence = 0;
const next = () => 'demo-'+(++sequence);
function check(value) {
  if(!value) throw Error('演示选项已变化，请重新选择。');
}
function edits(route, state, cmd) {
  const stack=stacks[route];
  if(cmd.action==='draft') {
    const v=cmd.values;
    if(route==='opening'){
      check(cmd.id===state.info.id && Number.isInteger(v.x) && v.x>=state.info.low && v.x<=state.info.high);
    }else{
      check(state.ids.includes(cmd.id) && [v.x,v.y,v.angle].every(Number.isInteger));
      check(Math.max(Math.abs(v.x),Math.abs(v.y))<=1000 && Math.abs(v.angle)<=180 && /^#[a-f0-9]{6}$/i.test(v.tint));
      if(state.trials) check(Object.hasOwn(state.trials[cmd.id],v.asset));
    }
    state.draft={id:cmd.id,values:v};
  }else if(cmd.action==='discard'){
    state.draft=null;
  }else{
    const undo=cmd.action==='undo';
    let result=null;
    if(undo){
      check(stack.length && !state.draft);
      stack.pop();
    }else{
      check(state.draft && cmd.action==='apply');
      result={...state.draft,revision:next(),points:[]};
      if(route==='furniture'){
        result.source=state.trials?.[result.id][result.values.asset] || result.id;
        result.sha=rows.get(result.source).model;
      }
      stack.push(result);
      state.draft=null;
    }
    state.history.push({result});
    state.current=stack.at(-1);
    state.changes=Object.fromEntries(stack.map(r=>[r.id,r]));
    if(route==='opening') state.actual=state.current ? [state.current.values.x] : null;
  }
}
function merge(state,cmd){
  const {action,selected,manual}=cmd;
  if(action==='check' || action==='apply'){
    const changes=initialMerge.objects.filter(v=>selected.includes(v.revision));
    check(!state.current && changes.length && changes.length===selected.length);
    if(manual) changes.push(initialMerge.objects.find(v=>v.id===state.manual.id));
    check(new Set(changes.map(v=>v.id)).size===changes.length);
    const token=JSON.stringify([state.head,selected,manual]);
    if(action==='check') return {head:state.head,check:token};
    check(cmd.check===token);
    state.current={...initialMerge,revision:next(),model:'网页演示',manual,objects:changes};
  }else{
    check(state.current && state.current.revision===cmd.revision);
    if(action==='undo'){
      check(!state.adopted);
      state.current=null;
      state.selection=null;
    }else{
      check(['adopt','withdraw'].includes(action));
      state.adopted=action==='adopt';
    }
  }
  state.history.push({action,operation:cmd.operation,revision:state.current?.revision||'底版'});
}
function change(route,cmd){
  const state=book[route];
  check(state && cmd.head===state.head);
  if(route==='quality'){
    const item=state.items.find(r=>r.key===cmd.key);
    const stage={request:'waiting',attach:'evidence',link:'ready',retest:'verified',reopen:'reopened'}[cmd.action];
    check(item && stage && cmd.note.trim() && cmd.version===state.version);
    if(cmd.action==='attach') check(state.sources.includes(cmd.source));
    if(cmd.action==='retest') check(item.stage==='ready' && item.proof);
    item.stage=stage;
    state.events.push({...cmd,at:new Date().toISOString()});
  }else if(route==='library/choices'){
    check(cmd.version===book.data.revision && book.data.library.items.some(i=>i.key===cmd.key));
    state.history.push(cmd);
  }else if(route==='merge'){
    const result=merge(state,cmd);
    if(result) return result;
  }else{
    check(Object.hasOwn(stacks,route));
    edits(route,state,cmd);
  }
  state.head=next();
  return state;
}
function handoff(){
  if(recording) return book.handoff;
  const facts=book.handoff.facts;
  facts.quality.events=book.quality.events.length;
  facts.quality.verified=book.quality.items.filter(i=>i.stage==='verified').length;
  const current=book.merge?.current;
  if(current) facts.merge={selection:{revision:current.revision},changes:current.objects.length,
    manual:current.manual,adoption:'pending'};
  else delete facts.merge;
  return book.handoff;
}
function mesh(route) {
  const [,group,key]=route.match(/^(media|merge\/model|furniture\/model)\/([a-f0-9]{64})$/)||[];
  if(group) return key;
  const [,index,side]=route.match(/^comparison\/(\d+)\/(a|b)$/)||[];
  if(side) {
    const item=book['comparison/'+index];
    return side==='b'?item.sha:item.left?.sha||rows.get(item.id).sha;
  }
  const [,version]=route.match(/^preview\/([\w-]+)\/model.glb$/)||[];
  if(version) return book.preview.versions.find(v=>v.revision===version)?.model;
}
export async function requestPage(path,options={}) {
  try {
    if(options.method==='POST') return Response.json(change(path,JSON.parse(options.body)));
    if(['status','rescan','refresh'].includes(path)) return Response.json({pending:false,failed:{}});
    if(path==='handoff') return Response.json(handoff());
    if(Object.hasOwn(book,path)) return Response.json(book[path]);
    const key=mesh(path);
    if(key && /^[a-f0-9]{64}$/.test(key)) return fetch('media/'+key);
    if(['opening','merge','library/choices'].includes(path)) return Response.json(null);
    return Response.json({error:'没有这项演示记录'},{status:404});
  }catch(e){
    return Response.json({error:e.message},{status:409});
  }
}
