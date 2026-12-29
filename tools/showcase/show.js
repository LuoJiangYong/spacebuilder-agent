import {scene, recording, exampleOnly} from './offline.js';
import {space} from './space.js';
const $ = id=>document.getElementById(id);

// Never touch the captured feedback or the workbench's native editing protocol.
const proposals=new Map();
export function feedbackDraft(dialog,item,view,reset){
  let area=dialog.querySelector('.feedbackDemo');
  if(!area){
    area=document.createElement('section');
    area.className='feedbackDemo';
    dialog.querySelector('#pv-diff').after(area);
  }
  const key=item.revision;
  area.innerHTML='<label>演练建议色调 <input type="color"></label><button>记住颜色和视角</button><button>回看建议</button><button>撤回建议</button><small role="status"></small>';
  const input=area.querySelector('input'), [save,replay,undo]=area.querySelectorAll('button');
  const status=area.querySelector('small');
  function update(text){
    replay.disabled=undo.disabled=!proposals.has(key);
    status.textContent=text;
  }
  input.value=proposals.get(key)?.color||item.tint;
  input.oninput=()=>{view.tint(input.value);update('正在试色 · '+input.value);};
  save.onclick=()=>{
    view.tint(input.value);
    proposals.set(key,{color:input.value,camera:view.view()});
    update('本页已记住建议，原记录不变。');
  };
  replay.onclick=()=>{
    const value=proposals.get(key);
    input.value=value.color;
    view.tint(value.color);
    view.restore(value.camera);
    update('回看建议 · '+value.color);
  };
  undo.onclick=()=>{
    proposals.delete(key);
    reset();input.value=item.tint;view.restore(item.view);
    update('已恢复原记录。');
  };
  update(proposals.has(key)?'本版有一条演练建议。':'仅保存在当前页面。');
}

export function mountPages({data, node, button, show, modal, select, sync, byID, state, compare}){
  const full=scene==='home';
  const title=exampleOnly?'示例合版':data.label;
  $('case').title='切换案例 · 切换或刷新会重置演练';
  $('case').value=scene;
  document.title=title+' · SpaceBuilder';
  $('project').hidden=true;
  $('scope').textContent=recording?'本地快照 · 操作仅本页':'合成演练 · 刷新重置';
  $('guide').onclick=guide;
  $('native').onclick=()=>recording?nativePanel(0):studio('panel');
  $('movie').onclick=()=>studio('tour');
  $('studio').onclick=()=>studio('work');
  $('shots').hidden=$('travel').hidden=!full || !!recording;
  $('shots').onclick=()=>camera(false);
  $('travel').onclick=()=>camera(true);
  if(recording){
    $('case').options[0].textContent=exampleOnly?title+' · '+recording.label:recording.label+' · 整屋';
    $('studio').hidden=true;
    $('exampleLink').hidden=false;
    if(exampleOnly) $('exampleLink').textContent='返回完整底版';
    $('exampleLink').onclick=()=>location.assign(location.pathname+(exampleOnly?'':'?view=merged'));
  }
  const stop=()=>modal.open && modal.close();
  if(document.body.dataset.demonstration) studio('work');
  function studio(mode,view='iso'){
    const item=({'SF-01':'sofa','RG-01':'rug'})[state().id]||'chair';
    const suffix={panel:'panel/'+item+'/1/iso/0',work:'work/'+item+'/0/'+view,
      results:'results/'+item+'/0/'+view,tour:'results/chair/0/room/tour'}[mode];
    const frame=node('iframe');
    frame.src='studio/index.html'+(document.body.dataset.demonstration||'#'+suffix);
    delete document.body.dataset.demonstration;
    frame.title='日光客厅 · 原生面板实拍与图影';
    show('日光客厅 · 试色、面板与成图',frame);
    modal.className='screening';
    // The navigation dialog queues its own close event before reusing this modal.
    function dismiss(){
      if(modal.open && frame.isConnected) return;
      frame.remove();
      modal.removeEventListener('close',dismiss);
    }
    modal.addEventListener('close',dismiss);
  }
  document.addEventListener('click',event=>{
    if(recording) return;
    const a=event.target.closest?.('a');
    const href=a?.getAttribute('href');
    if(href?.startsWith('stills/') || href==='walkthrough/'){
      event.preventDefault();
      studio(href==='walkthrough/'?'tour':'results',href.split('=')[1]||'iso');
    }
  });
  function locate(key){
    stop();
    select(byID.get(key));
  }
  function launch(key,focus){
    if(focus) locate(focus);
    stop();
    $(key).click();
  }
  function guide(){
    const list=node('div','','steps');
    const intro=node('p',recording?'本机工程快照。资料、检查与成果来自各自的工作版本。网页操作只作演练，原件和采用状态保持不变。':full?'按整屋工作步骤练习。户型、家具、检查数据均为合成示例。':'在同一间客厅里选物件、试摆，再看真实 Blender 面板和渲染结果。');
    const notes=node('p','这里只保存本页的演练状态。刷新或切换案例可重置。浏览器会记住查看位置。','notice');
    function step(label,detail,actions){
      const line=node('section'), group=node('div');
      line.append(node('h3',label),node('p',detail));
      for(const [name,action] of actions) group.append(button(name,action));
      line.append(group);
      list.append(line);
    }
    const go=(key,focus)=>()=>launch(key,focus);
    if(exampleOnly){
      step('合版与原生修改','查看单件替换、不同餐椅的调整及另存工作副本。',[
        ['合版与手改',go('exampleScene')],['Blender 面板',go('native')],['图影成果',go('exampleShow')]]);
      step('回到完整底版','质量、校准、方案比较和调整以底版为准。',[['返回完整底版',go('exampleLink')]]);
      show('操作导览 · '+title,intro,list,notes);
      modal.className='guide';
      return;
    }
    step('01　建档与定位','核对已登记的空间和资料，选择问题后回到平面或三维查看。',[
      ['交接核对',go('handoff')],['质量跟进',go('quality')],['查看平面',()=>{stop();$('reset').click();document.querySelector('[data-mode="plan"]').click();}]]);
    if(full){
      step('02　检查摆放与修复','对照门洞净宽和柜体，检查支撑面。查看餐车修复前后，或切到洗衣池补证。',[
        ['空间校准',go('calibrate')],['素材库',go('inventory')],['复验餐车',go('recheck',recording?.cart||'cart-01')]]);
      step('03　调整与替换','只动第二把餐椅，或给茶几换模型。另试等宽洞口，查看墙段和挂件余量。',[
        ['试摆餐椅',go('furniture',recording?.chair||'chair-02')],['替换茶几',go('furniture',recording?.coffee||'CT-01')],['开口联动',go('opening')]]);
    }else{
      step('02　挑选与试摆','单件查看、试移、旋转、调整贴图色调。保存草稿，应用后再撤销。',[
        ['休闲椅',go('furniture','CH-01')],['沙发',go('furniture','SF-01')],['成图试色',go('studio')]]);
    }
    step(full?'04　选版与手改接续':'03　对照与选版',full?
      '同机位比较修复、试摆、改色和开口。在工程版本里查看合版，回到底版后可重新勾选并保留手改。':
      '同一机位切换改色、摆位与光照。单件预览可以回看反馈机位。',[
      ['方案比较',go('compare')],['预览与反馈',go('preview')],['工程版本',go('versions')]]);
    if(recording){
      step('05　原生操作与手改','在原生面板实拍中查看参数差异，进入合版定位变更物件。',[
        ['Blender 面板',go('native')],['合版与手改',go('exampleLink')]]);
      step('06　选拍、漫游与交接','从合版图库切换机位、样张与正式图，从短片定位回同版机位。历史试色版单独回看。',[
        ['合版效果图',go('visual')],['跨空间漫游',go('tour')],['原版图库',go('stills')],['原版短片',go('walkthrough')]]);
    }else{
    if(full) step('05　看整屋成果','在同一个三维场景里切机位，拖动进度查看从阳台经客厅到餐厅的路径。',[
      ['整屋机位',go('shots')],['跨空间漫游',go('travel')]]);
    step(full?'06　对照日光客厅实拍':'04　原生操作与交付','跟着「空间构建」面板操作看改色与重开，查看同一单间的渲染图和短片。',[
      ['Blender 面板',go('native')],['效果图',()=>studio('results','room')],['播放短片',go('movie')]]);
    }
    show('操作导览 · '+title,intro,list,notes);
    modal.className='guide';
  }

  function nativePanel(index){
    const tabs=node('div','','shotKeys'), photo=node('img'), detail=node('div','','panelNotes');
    const selected=recording.panels[index];
    recording.panels.forEach(({title},i)=>{
      const b=button(title,()=>nativePanel(i));
      b.setAttribute('aria-pressed',i===index);
      tabs.append(b);
    });
    const frame=node('div','','nativeFrame');
    frame.append(photo);
    photo.src='media/'+selected.file;
    photo.alt=selected.title+' · 空间构建侧栏';
    photo.onerror=()=>frame.replaceChildren(node('p','缺少原生实拍。'),button('重新读取',()=>nativePanel(index)));
    const zoom=button('放大侧栏',()=>{
      const crop=frame.classList.toggle('crop');
      zoom.textContent=crop?'查看全图':'放大侧栏';
      frame.scrollLeft=frame.scrollWidth*.60;
    });
    tabs.append(zoom);
    detail.append(node('h2',selected.title),node('p','另存副本 · 保存重开后的参数差异'));
    for(const {label,before,after} of selected.fields){
      const line=node('section');
      line.append(node('h3',label),node('p',before),node('b','→ '+after));
      detail.append(line);
    }
    detail.append(node('p','截图和差异来自同一工作副本。修改未写回合版，图影仍对应原版本。','notice'));
    if(selected.id && byID.has(selected.id))detail.append(button('在'+(exampleOnly?'合版':'底版')+'中定位',()=>locate(selected.id),'primary'));
    detail.append(button(exampleOnly?'查看全部修改':'进入合版与手改',()=>launch(exampleOnly?'exampleScene':'exampleLink')));
    show('Blender · 空间构建面板实拍',tabs,frame,detail);
    modal.className='screening nativePanel';
  }
  function camera(touring){
    const host=node('div','','showSpace');
    const bar=node('div','','shotBar');
    const status=node('p','正在加载同一底版的空间…','notice');
    const stills=[
      ['南阳台',[1.27,-2.22,1.49,-1.16,-3.28,.64,1]],
      ['客厅',[1.79,-1.91,1.51,-.4,.65,.93,1]],
      ['餐厅',[2.13,-1.49,1.61,3.98,.39,.96,1]],
      ['书房',[-2.63,-1.52,1.62,-4,1,.84,1]],
      ['主卧',[-1.48,2.38,1.54,-3.26,4.83,.7,1]],
      ['厨房',[5.94,-1.07,1.63,7.72,1.11,.91,1]]
    ];
    const route=[[.84,-3.34,1.54,-1.4,-2.8,.8,1],[.92,-2.59,1.54,-.5,.55,1,1],
      stills[1][1],[1.86,-.78,1.51,-.35,.72,.91,1],[1.98,-.49,1.51,.14,1.37,1,1],
      [2.10,-.37,1.54,3.65,1.61,1,1],[2.26,-.27,1.52,4.54,.52,.95,1],
      [2.51,-.21,1.52,4.40,.24,.82,1]];
    const caption=node('strong');
    const slider=node('input');
    slider.type='range'; slider.min=0; slider.max=1000; slider.value=0;
    slider.setAttribute('aria-label','漫游进度');
    let player, playing=false, frame, last, closed=false, current=1;
    const play=button('播放',toggle,'primary');
    const segment=node('div','','shotKeys');
    const v={mode:'perspective',objects:true,walls:true,level:2.58,cut:false};
    function pause(){
      cancelAnimationFrame(frame);playing=false;play.textContent='播放';
    }
    function shot(i){
      current=i;
      player?.update(v,data.rows,false,stills[i][1]);
      caption.textContent=stills[i][0];
      [...segment.children].forEach((b,j)=>b.setAttribute('aria-pressed',i===j));
    }
    function seek(value){
      slider.value=value;
      const p=value/1000*(route.length-1), index=Math.min(route.length-2,Math.floor(p));
      const point=route[index].map((v,k)=>v+(route[index+1][k]-v)*(p-index));
      player?.update(v,data.rows,false,point);
      caption.textContent=(p<1.2?'南阳台':p<4.5?'客厅':'餐厅')+' · '+(value/100).toFixed(1)+' / 10 秒';
    }
    function tick(t){
      if(!playing || closed)return;
      const time=Math.max(0,Math.min(1000,(t-last)/10));
      seek(time);
      if(time>=1000) pause();
      else frame=requestAnimationFrame(tick);
    }
    function toggle(){
      if(playing) return pause();
      playing=true;play.textContent='暂停';
      last=performance.now()-(slider.valueAsNumber===1000?0:slider.valueAsNumber*10);
      frame=requestAnimationFrame(tick);
    }
    slider.oninput=()=>{pause();seek(slider.valueAsNumber);};
    if(touring){
      bar.append(play,caption,slider);
      ['南阳台','客厅','餐厅'].forEach((label,i)=>segment.append(button(label,()=>{pause();seek([0,286,1000][i]);})));
    }else{
      stills.forEach(([label],i)=>segment.append(button(label,()=>shot(i))));
      bar.append(caption,button('复位机位',()=>shot(current)));
    }
    host.onpointerdown=pause;
    show(touring?'跨空间漫游 · 实时预览':'整屋机位 · 实时预览',segment,host,bar,status);
    modal.className='screening shots';
    function dismiss(){
      if(modal.open && host.isConnected) return;
      closed=true;pause();player?.dispose();
      modal.removeEventListener('close',dismiss);
    }
    modal.addEventListener('close',dismiss);
    const fail=()=>{
      pause();
      status.replaceChildren('当前三维资源不可用。',button('查看日光客厅成图',()=>studio('results','room')));
    };
    play.disabled=true;
    try{
      player=space(host,data,()=>{},()=>{},fail,()=>{});
      touring?seek(0):shot(1);
      player.load((n,total)=>{status.textContent='加载模型 '+n+' / '+total;}).then(bad=>{
        if(closed)return;
        if(bad.length)return fail();
        status.textContent='合成底版 · 可以拖动环视。浏览器机位只作预览，未进行原生渲染和路线净空检查。';
        play.disabled=false;
      }).catch(fail);
    }catch{fail();}
  }
}
