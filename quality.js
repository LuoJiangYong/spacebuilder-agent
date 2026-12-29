import { requestPage as fetch } from './offline.js';
const groups={basis:'空间基准',shape:'外形',support:'安装支撑',asset:'资产检查'};
const findings={assumed:'暂估',review:'待核',mismatch:'差异',failed:'失败',not_checked:'未检查',
  gap:'留缝',overlap:'越面',missing:'缺依据'};
const stages={open:'待跟进',waiting:'待补证',evidence:'资料待核',ready:'待复测',
  verified:'复测通过',failed:'需再处理',reopened:'已重开'};
const actions={request:'请求补证',attach:'登记资料',link:'关联复验',retest:'复测凭据',reopen:'重新打开'};
const healthNames={current:'演示快照',checking:'核对来源中',history:'历史记录 · 来源异常'};
const count=values=>Object.values(values).reduce((a,b)=>a+b,0);

export async function qualityBrowser({data,modal,show,node,button,names,byID,calibrationView,recheck,versions,locate}) {
  const entry=document.getElementById('quality');
  let report,active,healthState,busy=false,generation=0;
  // A background source check or a trip to another instance must not discard an unfinished note.
  const drafts=new Map();
  async function read() {
    const response=await fetch('quality',{cache:'no-store'});
    if(!response.ok) throw Error();
    return response.json();
  }
  try {report=await read();if(!report)return;} catch {report=null;}
  entry.hidden=false;
  if (!data.example) document.querySelector('header .tag').textContent='底版只读';
  const title=item=>names.get(byID.get(item.instance))||item.label;
  const enabled=()=>report && report.state==='current' && !busy;
  function health(value) {
    const state=!value.failed||Object.keys(value.failed).length?'history':value.pending?'checking':'current';
    if(state===healthState && !(state==='current' && report?.state==='checking'))return;
    healthState=state;
    if(!modal.matches('.quality[open]') || !report)return;
    if(state==='current' && report.state!=='current') refresh(false,true);
    else if(state!=='current'){
      report.state=state;
      const panel=modal.querySelector('.qPanel');
      if(panel)panel.dataset.state=state;
      const badge=modal.querySelector('.qStatus');
      if(badge)badge.textContent=healthNames[state];
      modal.querySelectorAll('[data-action]').forEach(el=>el.disabled=true);
      if(state==='history')refresh();
    }
  }
  const filters={group:'',stage:'',room:'',search:''};
  function options(label,list,initial,change) {
    const el=node('select');
    el.setAttribute('aria-label',label);
    for(const [key,value] of Object.entries(list))el.add(new Option(value,key));
    el.value=initial;
    el.onchange=()=>change(el.value);
    return el;
  }
  function render(message=''){
    const panel=node('div','','qPanel'),bar=node('div','','qBar');
    panel.dataset.state=report.state;
    const badge=node('span',healthNames[report.state],'qStatus');
    badge.setAttribute('role','status');
    bar.append(node('b',data.label+' · '+(data.assumed?'尺度暂估':'图纸尺度已登记')+' · 现场待核'),
      badge,button('重新核对',()=>refresh(true)));
    if(report.state==='history')bar.append(button('查看异常来源',()=>document.getElementById('history').click()));
    const basis=node('details'), summary=report.summary, metrics=node('div','','qMetrics');
    basis.append(node('summary','建档依据 · '+report.sources.length+' 份指定资料'+(report.previous?' · 有前一档案':'')),
      node('p','当前档案 '+report.version),node('p','底版快照 '+(data.example?.selection.review || data.revision)));
    if(report.previous)basis.append(node('p','前一档案 '+report.previous.digest));
    for(const text of [...report.sources,...report.missing])basis.append(node('p',text));
    for(const [label,n,note] of [
      ['资产定义',count(summary.definitions),'外形未查 '+(summary.definitions.not_checked||0)+' · 原失败 '+(summary.definitions.failed||0)],
      ['摆放实例',count(summary.instances),'外形未查 '+(summary.instances.not_checked||0)+' · 原生单列 '+(summary.instances.native||0)],
      ['支撑记录',count(summary.contacts||{}),'含历史资产 '+(summary.historical||0)+' · 接触 '+(summary.contacts?.touch||0)],
      ['复测通过',report.items.filter(i=>i.stage==='verified').length+' 项',
        '累计复测 '+report.events.filter(e=>e.action==='retest').length+' 次 · 采用另核']
    ]){
      const metric=node('div');
      metric.append(node('span',label),node('strong',n),node('small',note));metrics.append(metric);
    }
    const toolbar=node('div','','qFilters'),search=node('input');
    search.type='search';search.placeholder='查找名称或实例 ID';search.value=filters.search;
    search.setAttribute('aria-label','查找质量问题');
    search.oninput=()=>{filters.search=search.value;draw()};
    toolbar.append(search);
    for(const [key,label,values] of [['group','全部类别',groups],['room','全部空间',data.rooms],['stage','全部进度',stages]]){
      toolbar.append(options(label,{'':label,...values},filters[key],v=>{filters[key]=v;draw()}));
    }
    const split=node('div','','qSplit'),list=node('div','','qList'),card=node('section','','qCard');
    split.append(list,card);
    const notice=node('div',report.state==='history'?'下列均为历史结果。请恢复档案、图纸或异常来源，重新核对。':message,'qNotice');notice.setAttribute('role','status');
    panel.append(bar,metrics,basis,toolbar,notice,split);
    show('工程质量与跟进',panel);
    modal.className='quality';
    function draw(){
      const subset=report.items.filter(i=>['group','room','stage'].every(k=>!filters[k]||filters[k]===i[k]) &&
        [title(i),i.asset,i.instance,i.target,i.detail].join(' ').toLowerCase().includes(filters.search.trim().toLowerCase()));
      if(!subset.some(i=>i.key===active))active=subset[0]?.key;
      list.replaceChildren(node('p',subset.length+' 条问题 · 同一位置可有多项检查'));
      for(const i of subset){
        const b=button('',()=>{active=i.key;draw();if(innerWidth<740)card.scrollIntoView({block:'nearest'})});
        b.dataset.key=i.key;
        b.setAttribute('aria-pressed',String(active===i.key));
        b.append(node('span',title(i)),node('small',groups[i.group]+' · '+findings[i.result]+'　'+(i.affected?'直接依据变化':stages[i.stage])));
        list.append(b);
      }
      card.replaceChildren();
      const item=subset.find(i=>i.key===active);
      if(!item){card.append(node('p','没有匹配的问题。可清除筛选或查看其他进度。'));return;}
      const row=byID.get(item.instance), proof=item.proof;
      card.dataset.key=item.key;
      const location=row?data.rooms[row.room]+' · '+row.version:'空间与历史依据';
      const tools=node('div','','qTools');
      if(row){
        tools.append(button('平面定位',()=>locate(row,'plan')),button('三维定位',()=>locate(row,'perspective')));
        if(!document.getElementById('versions').hidden)tools.append(button('版本与成果',()=>versions(row.id)));
      }
      if(item.tab)tools.append(button('查看测量',()=>calibrationView(item.tab)));
      if(proof)tools.append(button('原位对照',()=>recheck.open(row)));
      card.append(node('small',location+' · '+groups[item.group]),node('h2',title(item)),
        node('code',item.instance||String(item.target)),tools,
        node('p','原记录 · '+findings[item.result]+'　'+item.detail),node('p',item.next));
      if(proof){
        const note=node('div','','qProof');
        note.append(node('b',(proof.mode==='repair'?'独立修正候选':'原件补证')+' · '+proof.version),
          node('p',proof.views+' 个视角 · '+proof.total+' 分 · '+(proof.meets?'原复验达标':'原复验未达标')),
          node('p',proof.reason),node('p',proof.limit));
        card.append(note);
      }
      const past=report.events.filter(e=>e.key===item.key);
      card.append(node('h3','跟进记录 · '+stages[item.stage]));
      for(const e of past){
        const event=node('p',actions[e.action]+' · '+e.note+(e.source?' · '+e.source:''),'qRecord');
        if(e.at)event.append(node('small',new Date(e.at).toLocaleString()));
        card.append(event);
      }
      if(report.readonly) {
        card.append(node('p','交接只读。请在原工程的质量档案中追加跟进。','qRecord'));
        return;
      }
      const note=node('textarea');
      const draft=drafts.get(item.key)||{text:'',source:''};
      note.value=draft.text;
      note.oninput=()=>{draft.text=note.value;drafts.set(item.key,draft)};
      note.rows=2;note.maxLength=400;note.placeholder='说明核对依据、待补资料或重开原因';
      note.setAttribute('aria-label','本次跟进说明');
      card.append(note);
      const allowed=['request'];
      let source;
      if(report.sources.length){
        source=options('选择档案资料',{'':'选择已登记资料',...Object.fromEntries(report.sources.map(s=>[s,s]))},
          draft.source,value=>{draft.source=value;drafts.set(item.key,draft)});
        if(!['verified','failed'].includes(item.stage))card.append(source);
        allowed.push('attach');
      }
      if(proof)allowed.push(item.stage==='ready'?'retest':'link');
      if(['verified','failed'].includes(item.stage))allowed.length=0;
      if(!['open','reopened'].includes(item.stage))allowed.push('reopen');
      const controls=node('div','','qTools');
      for(const action of allowed){
        const b=button(actions[action],async()=>{
          if(!enabled())return;
          if(!note.value.trim()||(action==='attach'&&!source.value)){
            notice.textContent='请填写跟进说明，登记资料时还需选择来源。';return;
          }
          busy=true;generation++;
          note.disabled=true;
          if(source)source.disabled=true;
          controls.querySelectorAll('button').forEach(el=>el.disabled=true);
          notice.textContent='核对同版依据并保存中…';
          try{
            const body={head:report.head,version:report.version,key:item.key,action,
              source:action==='attach'?source.value:'',note:note.value};
            const response=await fetch('quality',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
            const result=await response.json();
            if(!response.ok)throw Error(result.error);
            drafts.delete(item.key);
            report=result;busy=false;
            if(modal.matches('.quality[open]')){
              filters.stage='';
              render(actions[action]+'已记录 · 原工程未改动');
            }
          }catch(error){
            note.disabled=false;
            if(source)source.disabled=false;
            notice.textContent='未确认保存，请重新核对。'+error.message;
          }finally{busy=false;}
        },action==='retest'||action==='link'?'primary':'');
        b.dataset.action=action;b.disabled=!enabled();controls.append(b);
      }
      card.append(controls,node('small','只在本页演练跟进。说明和资料不能代替复验，模拟复测不会改变交接记录。'));
      card.scrollTop=0;
    }
    draw();
    list.querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest'});
  }
  async function refresh(scan=false,background=false){
    if(busy)return;
    const request=++generation;
    try{
      if(scan){
        const panel=modal.querySelector('.qPanel');
        panel.dataset.state='checking';
        panel.querySelector('.qStatus').textContent=healthNames.checking;
        panel.querySelectorAll('[data-action]').forEach(el=>el.disabled=true);
        const status=await fetch('refresh');
        if(!status.ok)throw Error();
      }
      const next=await read();
      if(busy||request!==generation)return;
      const panel=modal.querySelector('.qPanel');
      if(background && panel && next.state==='current' && next.head===report.head &&
         report.state==='checking'){
        report=next;
        panel.dataset.state=next.state;
        panel.querySelector('.qStatus').textContent=healthNames[next.state];
        panel.querySelectorAll('[data-action]').forEach(el=>el.disabled=false);
        return;
      }
      report=next;
      if(modal.matches('.quality[open]'))render();
    }catch{
      if(request!==generation)return;
      if(modal.matches('.quality[open]'))show('无法核对档案',node('p','请恢复原始档案、来源和连续的跟进记录，再重新打开。'));
    }
  }
  function open(row){
    if(row){
      Object.assign(filters,{room:row.room,group:'',stage:'',search:row.id});
      active=null;
    }
    show('工程质量与跟进',node('p','读取跟进记录…'));modal.className='quality';refresh();
  }
  entry.onclick=()=>{Object.assign(filters,{search:'',room:'',group:'',stage:''});open()};
  return {open,health,has:row=>report?.items.some(i=>i.instance===row.id)};
}
