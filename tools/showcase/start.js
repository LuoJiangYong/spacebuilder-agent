const picker = document.getElementById('case');
picker.value = new URLSearchParams(location.search).get('case')==='daylight'?'daylight':'home';
picker.onchange=()=>{
  location.assign(location.pathname+(picker.value==='home'?'':'?case=daylight'));
};
const legacy = /^#(work|compare|panel|results)\/(chair|rug|sofa)\/[012]\/(room|iso|plan)(\/(tour|[012]))?$/.test(location.hash);
if(legacy){
  document.body.dataset.demonstration=location.hash;
  history.replaceState(null,'',location.pathname+'?case=daylight');
  picker.value='daylight';
}
  try{
    await import('./review.js');
  }catch(e){
    console.error(e);
    const banner=document.getElementById('loading');
    const retry=document.createElement('button');
    retry.textContent='重新载入';
    retry.onclick=()=>location.reload();
    const small=document.createElement('a');
    small.href='studio/';
    small.textContent='打开轻量演示';
    banner.replaceChildren('工作台资源未能加载。',retry,small);
  }
