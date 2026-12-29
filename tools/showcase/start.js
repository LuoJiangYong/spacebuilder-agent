const picker = document.getElementById('case');
picker.value = new URLSearchParams(location.search).get('case')==='daylight'?'daylight':'home';
picker.onchange=()=>{
  location.assign(location.pathname+(picker.value==='home'?'':'?case=daylight'));
};
const legacy = /^#(work|compare|panel|results)\/(chair|rug|sofa)\/[012]\/(room|iso|plan)(\/(tour|[012]))?$/.test(location.hash);
const original = location.href;
if(legacy){
  document.body.dataset.demonstration=location.hash;
  history.replaceState(null,'',location.pathname+'?case=daylight');
  picker.value='daylight';
}
try {
  await import('./review.js');
} catch (error) {
  // The normal loading hint ignores pointer events and can sit below the inspector.
  // A failed import leaves no usable editor, so replace the shell and restore the requested link.
  console.error(error);
  if (legacy) history.replaceState(null, '', original);
  const failure = document.createElement('section');
  failure.id = 'loadFailure';
  failure.setAttribute('aria-labelledby', 'failureTitle');
  const title = document.createElement('h1');
  title.id = 'failureTitle';
  title.textContent = '工作台未能加载';
  const note = document.createElement('p');
  note.textContent = '请检查网络后重试。也可以打开日光客厅轻量版，查看试色、面板和成图。';
  const retry = document.createElement('button');
  retry.textContent = '重新载入';
  retry.onclick = () => location.reload();
  const small = document.createElement('a');
  small.href = 'studio/' + (legacy ? location.hash : '');
  small.textContent = '打开轻量演示';
  failure.append(title, note, retry, small);
  document.body.replaceChildren(failure);
  retry.focus();
}
