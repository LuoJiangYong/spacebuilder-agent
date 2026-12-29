import { requestPage as fetch } from './offline.js';
// All buttons refer to explicit case indexes and instance IDs, never display names or recency.
const namesOfState={current:'已载入',checking:'核对中',blocked:'无法核对',history:'历史记录'};
const shapes={passed:'通过',failed:'失败',not_checked:'未检查',native:'原生单列'};
const supports={gap:'有间隙',overlap:'有重叠',missing:'缺依据',touch:'接触采样通过'};
const stages={reproduced:'复渲一致',sampled:'样张',cropped:'裁切检查',blocked:'受阻'};

import { mergeBrowser } from './merge.js';
export function versionBrowser({catalog,modal,show,node,button,compare,select,byID,names,data}) {
  const entry=document.getElementById('versions');
  let request=0, active, panel, status, waiting=false, last;
  const title=id=>names.get(byID.get(id)) || '等宽开口';
  const locate=id=>{ modal.close(); select(byID.get(id)); };
  const badge=state=>node('span',namesOfState[state],'vBadge '+state);
  function link(text,href) {
    const a=node('a',text);
    a.href=href;
    return a;
  }
  if(catalog.handoff) {
    const check=button('交接核对',inspect);
    check.id='handoff';
    entry.before(check);
  }
  async function inspect() {
    const sheet=node('section','','handoff'), lead=node('div','','vBase');
    const result=node('div','正在核对原件、归档与接收包。首次读取可能需要几分钟。');
    result.setAttribute('role','status');
    lead.append(result);
    sheet.append(lead);
    show('只读交接核对',sheet);
    modal.className='versions';
    function row(name,detail,more) {
      const line=node('section','','hStep');
      line.append(node('h3',name),node('p',detail));
      if(more)line.append(more);
      sheet.append(line);
    }
    try {
      const response=await fetch('handoff',{cache:'no-store'});
      const report=await response.json();
      if(!sheet.isConnected)return;
      if(!response.ok || !report.facts)throw Error();
      const {intake,quality,versions,merge,delivery}=report.facts;
      const closed=report.state==='current';
      sheet.dataset.state=report.state;
      result.textContent=closed?'案例快照 · 交接记录':'请复核'+report.stage+' · '+report.error;
      if(!closed)result.className='warn';
      if(intake) {
        const scale={assumed:'尺度暂估',known:'尺度有依据'}[intake.scale]||'尺度未知';
        row('资料建档',intake.project+' · '+intake.count+' 份关联档案 · '+scale+' · 现场待核');
      }
      if(quality)row('整屋和质量',quality.batches+' 批 · '+quality.rooms+' 个空间 · '+quality.instances+
        ' 个实例 · '+quality.files+' 份来源。跟进 '+quality.events+' 次，'+quality.findings+
        ' 个问题中 '+quality.verified+' 个复测通过。',button('查看质量',()=>document.getElementById('quality').click()));
      if(versions)row('版本与成果',versions.cases+' 组对照 · '+versions.galleries+' 组独立选拍'+
        (versions.original_movie?' · 含历史短片':''),button('查看版本',()=>open()));
      if(merge)row('演进副本',merge.selection.revision+' · '+merge.changes+' 件调整'+
        (merge.manual?' · 含手工修改':'')+(merge.adoption==='adopted'?' · 已登记采用':' · 采用待确认'));
      if(delivery && closed) {
        const route='capture-'+delivery.capture+'/';
        const links=node('div','','hLinks');
        links.append(link('查看成图',route),link('播放漫游',route+'tour/'));
        row('接收文件',delivery.views+' 张成图 · '+delivery.frames+' 帧短片 · 已载入图影组合与独立短片包',links);
      }
      if(intake?.missing?.length) {
        const notes=node('section','','hNotes');
        notes.append(node('h3','仍需确认'));
        for(const note of intake.missing)notes.append(node('p',note));
        sheet.append(notes);
      }
      sheet.append(node('p','演练只在本页生效。制作决定和现场条件请分别确认。','hFoot'));
    } catch {
      result.textContent='无法读取交接清单。请检查本机服务、清单与目录，再重试。';
      sheet.dataset.state='blocked';
    }
    lead.append(button('重新核对',inspect));
  }
  function exportChoice(choice,text) {
    const save=button(text,()=>{
      const url=URL.createObjectURL(new Blob([JSON.stringify(choice,null,2)+'\n'],{type:'application/json'}));
      const a=link('',url);
      a.download='selection-'+choice.kind+'-'+choice.model.slice(0,12)+'.json';
      a.click();
      setTimeout(()=>URL.revokeObjectURL(url),30000);
    },'vExport');
    save.title='仅保存拍摄选择 · '+choice.revision+' · 不启动渲染或采用';
    save.dataset.source=choice.kind;
    return save;
  }
  function render(report) {
    last=report;
    const {objects,cases,stills,walkthrough}=report;
    const base=node('div','','vBase');
    const intro=node('div');
    const hasMerge = catalog.merge || catalog.visual?.length || report.captures.some(g=>g.selection?.kind==='merge');
    intro.append(node('h2',active?title(active):'整屋底版 · '+Object.keys(objects).length+' 个实例'),
      node('p','底版 '+report.base.slice(0,12)+(hasMerge?'　历史方案与成果按原版回查':'　独立候选 · 未合版 · 采用待确认')));
    base.append(intro,badge(report.state),button('重新核对',()=>open(active)));
    if(report.selection) base.append(exportChoice(report.selection,'导出底版选择'));
    if (active) base.append(button('全部版本',()=>browse()),button('定位底版',()=>locate(active)));
    const grid=node('div','','vGrid'), branches=node('div'), results=node('div');
    grid.append(branches,results);
    branches.append(node('h3','版本与修改历史'));
    results.append(node('h3','拍摄成果'));
    const keys=new Set(active?[active]:[...cases.map(c=>c.id),...Object.keys(objects).filter(k=>objects[k].recheck)]);
    for(const id of keys) {
      const obj=objects[id], block=node('section'), fix=obj?.recheck;
      const head=node('div','','vLine');
      head.append(node('b',title(id)));
      if(obj && !active) head.append(button('查看物件',()=>browse(id)));
      block.append(head);
      if (obj) block.append(node('p','原外形'+(shapes[obj.shape]||'待核')+'　支撑'+(supports[obj.support]||'待核')));
      if (active) block.append(node('code',id));
      if (fix) {
        const details=node('details'), mode=fix.mode==='repair'?'局部修复':'沿用原件 · 补充视角证据';
        details.append(node('summary',mode+' · '+(fix.meets?'复核满足本次要求':'待复核')),node('p',fix.reason+' '+fix.limit));
        details.open=!!active;
        block.append(details);
      }
      const related=cases.filter(c=>c.id===id);
      for(const c of related) {
        const i=cases.indexOf(c), row=node('div','','vLine');
        const action=button(c.a+' / '+c.b,()=>{modal.close();compare.open(i);});
        action.dataset.pair=i;
        action.disabled=['checking','blocked'].includes(c.state);
        const info=node('div');
        info.append(action);
        if(c.revision && c.a==='底版') info.append(node('code',c.revision));
        row.append(info);
        if(c.selection) row.append(exportChoice(c.selection,'选'+c.b+'拍摄'));
        row.append(badge(c.state));
        if(c.values && c.a==='底版') {
          const v=c.values;
          const caption=c.previous ? '沿用试摆 · '+c.previous.tint+' → '+v.tint :
            'X '+v.x+' / Y '+v.y+' mm · '+v.angle+'° · '+v.tint;
          block.append(node('p',caption,'vChange'));
        }
        block.append(row);
        if(c.state==='history' && c.current) block.append(node('p','当前存储 '+c.current+(c.draft?' · 有草稿':'')));
      }
      if(related.some(c=>c.previous)) block.append(button('独立预览与反馈视角',()=>{
        modal.close();
        document.getElementById('preview').click();
      },'vPreview'));
      if(!related.length && !fix) block.append(node('p','目录未登记此实例的独立修改。'));
      branches.append(block);
    }
    const color=cases.find(c=>c.previous);
    let extraCount=0;
    for(const group of report.captures) {
      if(!group.views) {
        results.append(node('p','独立拍摄 · '+namesOfState[group.state],group.state==='blocked'?'warn':''));
        continue;
      }
      const frames=group.views.filter(v=>!active || group.selection.id===active || v.subjects.includes(active));
      if(!frames.length) continue;
      extraCount+=frames.length;
      const section=node('section','','vSource vCapture');
      section.append(node('b',group.origin+' · '+group.selection.revision),node('p','独立选拍 · 采用待确认'));
      if(group.selection.kind==='merge' && group.state==='current')
        section.append(exportChoice(group.selection,'导出合版拍摄选择'));
      if(group.tour?.state==='blocked') section.append(node('p','跨空间漫游关联或媒体无法核对，请检查交付记录。','warn'));
      else if(group.tour?.views?.some(id=>frames.some(v=>v.id===id)))
        section.append(link('跨空间漫游 · '+namesOfState[group.tour.state]+' ↗',group.route+'/tour/'));
      for(const view of frames) {
        const line=node('div','','vLine');
        const decision={pass:'审稿通过',revise:'退修',pending:'待审'}[view.decision];
        const label=view.label+' · '+(decision || stages[view.status] || '诊断');
        line.append(view.state==='blocked'?node('span',label):link(label+' ↗',group.route+'/#view='+encodeURIComponent(view.id)),
          badge(view.state));
        section.append(line);
        for(const id of view.subjects) if(objects[id])
          section.append(button(view.names ? view.names[id]+' · 查底版登记' :
            title(id)+' · 外形'+(shapes[objects[id].shape]||'待核'),()=>browse(id),'vObject'));
      }
      results.append(section);
    }
    if(stills?.revision) {
      const source=node('section','','vSource');
      source.append(node('b',(color?.test?'测试试色':'拍摄记录')+' · '+stills.revision),
        node('p','整屋拍摄使用此版本。下方按机位列出登记主体。'));
      if (color && active!==color.id) source.append(button('查看来源 · '+title(color.id),()=>browse(color.id)));
      results.append(source);
    }
    const views=stills?.views?.filter(v=>!active || color?.id===active || v.subjects.includes(active))||[];
    if (!views.length && (!extraCount || stills?.state==='blocked')) results.append(node('p',stills?.state==='blocked'?'图库来源无法核对，请恢复所选文件。':
      report.state==='checking'?'等待底版与拍摄记录核对。':'未登记相关拍摄机位。'));
    for(const view of views) {
      const box=node('section'), row=node('div','','vLine');
      row.append(node('b',view.label),badge(view.state));
      box.append(row,node('p',stages[view.status]||'诊断记录'));
      for(const id of view.subjects) {
        const obj=objects[id];
        if(obj) box.append(button(title(id)+' · 外形'+(shapes[obj.shape]||'待核'),()=>browse(id),'vObject'));
      }
      if(view.state!=='blocked') box.append(link(view.status==='reproduced'?'查看成图 ↗':'查看机位 ↗',
        'stills/#view='+encodeURIComponent(view.id)));
      if(walkthrough?.view===view.id) box.append(link('漫游短片 · '+namesOfState[walkthrough.state]+' ↗','walkthrough/'));
      results.append(box);
    }
    if(walkthrough?.state==='blocked') results.append(node('p','短片与静帧的关联或文件无法核对。','warn'));
    const tip=node('p','选版仅下载选择文件，不启动拍摄或采用。修改请另开独立工程。外形、安装与现场条件另核。');
    if(report.state==='blocked' || cases.some(c=>c.state==='blocked')) {
      tip.textContent='部分来源无法核对。恢复原文件后重查，底版变化请先在整屋底栏重新核对。';
      tip.className='warn';
    }
    panel.replaceChildren(base,grid,tip);
    if(catalog.merge) {
      const place=node('section','','vMerge');
      base.after(place);
      if(report.state==='current') mergeBrowser({place,modal,node,button,title,data,exportChoice});
      else place.textContent='核对底版后可查看单件候选与合版记录。';
    }
    panel.dataset.state=report.state;
  }
  function browse(id) {
    active=id;
    render(last);
    modal.scrollTop=0;
    if(waiting) panel.prepend(status);
  }
  async function open(id) {
    const ticket=++request;
    active=id;
    panel=node('div','','vPanel');
    status=node('p','正在核对独立版本与交付记录…');
    status.setAttribute('role','status');
    panel.append(status);
    show('工程版本与成果',panel);
    modal.className='versions';
    history.replaceState(null,'','#versions='+encodeURIComponent(catalog.signature)+'&capture='+encodeURIComponent(id || 'base'));
    waiting=false;
    try {
      const response=await fetch('versions',{cache:'no-store'});
      const report=await response.json();
      if(ticket!==request || !panel.isConnected) return;
      if(!response.ok || report.signature!==catalog.signature) throw Error();
      render(report);
      const pending=item=>item?.state==='checking';
      waiting=pending(report) || report.cases.some(pending) || pending(report.stills) ||
        pending(report.walkthrough) || report.stills?.views?.some(pending) ||
        report.captures.some(group=>pending(group) || pending(group.tour) || group.views?.some(pending));
      if(waiting) panel.prepend(status);
    } catch {
      if(ticket===request) panel.replaceChildren(node('p','版本目录不可用，原选择已保留。'),button('重试',()=>open(id)));
    }
  }
  entry.hidden=false;
  entry.onclick=()=>open();
  return {open,health(s) {
    if(!modal.open || !panel?.isConnected) return;
    if(waiting && !s.pending) open(active);
    else if(waiting && s.completed!=null) status.textContent='底版核对 '+s.completed+' 份已读';
    else if(Object.keys(s.failed).length && panel.dataset.state==='current') open(active);
  }};
}
