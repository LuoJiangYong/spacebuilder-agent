import { requestPage as fetch } from './offline.js';
import { space } from './space.js';

const actions = {apply:'保存副本', adopt:'采用', withdraw:'撤回采用', undo:'回到底版'};
async function request(command) {
  const res = await fetch('merge', command ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(command),
  } : {cache:'no-store'});
  const result = await res.json().catch(() => ({}));
  if (!res.ok || !result.head) throw Error(result.error || '无法核对，请恢复原文件后重试。');
  return result;
}

export function mergeBrowser({place,modal,node,button,title,data,exportChoice}) {
  let viewer, pending = false;
  const message = node('p','正在读取单件版本、原生副本和工程问题…','mStatus');
  message.setAttribute('role','status');
  place.append(message);
  function release() {
    viewer?.dispose();
    viewer = null;
  }
  const changed = new MutationObserver(() => {
    if (!place.isConnected || !modal.open) {
      changed.disconnect();
      release();
    }
  });
  changed.observe(modal,{attributes:true,attributeFilter:['open'],childList:true,subtree:true});
  function info(text,warn=false) {
    message.className = 'mStatus'+(warn?' warn':'');
    message.textContent = text;
  }
  async function run(command) {
    if(pending) return;
    pending = true;
    const controls = [...place.querySelectorAll('button,input')].filter(x=>!x.disabled);
    for(const control of controls) control.disabled = true;
    if(command) info(command.action==='apply'?'正在核对来源、另存并独立重开。工程较大，请保持本地服务运行。':'正在核对版本与文件…');
    try {
      const result = await request(command);
      if (!place.isConnected) return;
      if (result.check) return result.check;
      render(result);
    } catch(e) {
      info(e.message,true);
    } finally {
      for(const control of controls) control.disabled = false;
      pending = false;
    }
  }
  function render(state) {
    release();
    const {current,choices,history,adopted,issues,manual,head} = state;
    const test = state.mode==='rehearsal', prefix=test?'演练':'正式';
    const command = (action,extra) => run({head,operation:crypto.randomUUID().replaceAll('-',''),action,...extra});
    const bar = node('div','','vLine');
    bar.append(node('h3',current?'合版副本 · '+current.revision:'从独立方案生成副本'),
      node('span',test?'隔离演练 · 正式采用待确认':adopted?'已正式采用':'未采用','vBadge current'),
      button('刷新合版',()=>run()));
    const cards = node('div','','mCards'), controls = node('div','','vLine');
    place.replaceChildren(bar,cards,controls,message);
    place.dataset.phase = current?'saved':'select';
    const selected = new Set();
    let keep = false, token;
    const save = button('另存所选副本',()=>command('apply',{...selection(),check:token}),'primary');
    const selection = () => ({selected:[...selected],manual:keep});
    const reset = () => {
      token = null;
      save.disabled = true;
      check.disabled = !selected.size;
      info('已选 '+selected.size+' 件。'+(keep?'从另存的手改版接续。':'从原底版另存。')+'演练检查选版和重复实例。');
    };
    const check = button('预检所选',async()=>{
      token = await command('check',selection());
      save.disabled = !token;
      if(token) info('演示选版可组合。原生冲突、支撑与净空未验证。');
    });
    function card(id,summary,detail,onchange) {
      const wrap = node(current?'div':'label','','mChoice'), words=node('div');
      if(!current && !state.readonly) {
        const input=node('input');
        input.type='checkbox';
        input.onchange=()=>{onchange(input.checked);reset();};
        wrap.append(input);
      }
      words.append(node('b',summary),node('p',detail));
      const open=issues?.filter(i=>i.id===id && i.stage!=='verified');
      if(open?.length) words.append(node('small','底版待核 · '+[...new Set(open.map(i=>i.label.replace(' · 原检查记录','')))].join('、')));
      wrap.append(words);
      cards.append(wrap);
    }
    for(const c of choices) {
      if(current && !current.objects.some(i=>i.revision===c.revision)) continue;
      const v=c.values;
      card(c.id,title(c.id)+(c.id===c.source?'':' → '+title(c.source)),
        c.revision+'\nX '+v.x+' / Y '+v.y+' mm · '+v.angle+'° · '+(v.tint==='#ffffff'?'原色':v.tint),
        enabled=>enabled?selected.add(c.revision):selected.delete(c.revision));
    }
    if(manual && (!current || current.manual)) card(manual.id,'保留手改 · '+title(manual.id),
      manual.sha.slice(0,12)+'\nX '+manual.x+' / Y '+manual.y+' mm',enabled=>{keep=enabled;});
    if(!current) {
      if(state.readonly) info('只读交接 · 未找到当前合版。');
      else { controls.append(check,save); reset(); }
    } else {
      const revision=current.revision;
      const action=adopted?'withdraw':'adopt';
      const text=prefix+actions[action];
      const decide=button(text,()=>{
        const confirm=text+' '+revision;
        if(window.prompt('仅登记此副本的决定，独立版保持原样。请输入下方文字\n'+confirm)===confirm)
          command(action,{revision,confirm});
      });
      controls.append(button('查看合版场景',()=>inspect(current),'primary'));
      if(!state.readonly) controls.append(decide);
      if(state.selection && !state.busy) controls.append(exportChoice(state.selection,'导出合版拍摄选择'));
      if(!adopted && !state.readonly) controls.append(button('回到底版',()=>{
        if(window.confirm('保留全部文件和历史，回到合版前的底版？')) command('undo',{revision});
      }));
      info('网页合版演练 · '+current.model.slice(0,12)+' · '+(adopted?prefix+'已采用':'尚未采用'));
    }
    place.append(node('p',(issues?'':'底版问题暂不可核对。')+'旧图、短片和历史检查仍对应原版本。新副本需另核外形、现场条件与拍摄效果。','mNote'));
    if(history.length) {
      const log=node('details');
      log.append(node('summary','操作历史 · '+history.length+' 条'));
      for(const h of history.slice().reverse()) log.append(node('p',h.revision+'　'+
        (['adopt','withdraw'].includes(h.action)?prefix:'')+actions[h.action]+'　'+h.operation.slice(0,8)));
      place.append(log);
    }
    if(state.busy) {
      place.querySelectorAll('button,input').forEach(c=>c.disabled=true);
      info('后台正在处理，完成后会自动刷新。');
      setTimeout(()=>{if(place.isConnected && modal.open) run();},4000);
    }
  }
  async function inspect(current) {
    release();
    place.querySelector('.mView')?.remove();
    const view=node('div','','mView'), nav=node('div','','vLine'), host=node('div','','mSpace');
    view.append(nav,host);
    message.after(view);
    const clone={layout:data.layout,rows:structuredClone(data.rows)};
    const rows=new Map(clone.rows.map(r=>[r.id,r]));
    const originals={};
    const camera={mode:'perspective',objects:true,walls:true,cut:true,level:1.25,solo:false};
    function focus(row) {
      Object.assign(camera,{id:row.id,room:row.room});
      viewer.update(camera,[row],true);
    }
    for(const item of current.objects) {
      const row=rows.get(item.id), source=data.rows.find(r=>r.id===item.source);
      const {placement,bounds}=current.measured[item.id];
      Object.assign(row,{placement,bounds,normalization:source.normalization,fit:source.fit,model:item.sha});
      originals[row.model]=row.model;
      nav.append(button(title(row.id),()=>focus(row)));
    }
    nav.append(button('关闭场景',()=>{release();view.remove();}));
    try {
      const here=viewer=space(host,clone,focus,()=>{},()=>info('三维视图已中断，请重新查看。',true),()=>{});
      focus(rows.get(current.objects[0].id));
      const bad=await here.load((n,total)=>{if(viewer===here) info('正在核对交换模型 '+n+' / '+total);},
        originals,key=>(originals[key]?'merge/model/':'media/')+key);
      if(here!==viewer) return;
      if(bad.length) throw Error();
      focus(rows.get(current.objects[0].id));
      view.dataset.ready='true';
      info('已回载 '+clone.rows.length+' 个实例 · 点选下方物件查看位置和周围环境。');
    } catch {
      if(view.isConnected) {
        release();
        view.remove();
        info('交换模型或位置无法核对，已停止展示。',true);
      }
    }
  }
  run();
}
