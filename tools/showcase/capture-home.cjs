// Record an isolated, verified synthetic Pages mirror. No user project or live service.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const [modulePath, chrome, site, output] = process.argv.slice(2);
const {chromium} = require(modulePath);
const base = new URL(site);
assert.equal(base.origin, 'http://127.0.0.1:' + base.port);
assert.equal(base.pathname, '/spacebuilder-agent/');
assert(!base.search && !base.hash && !base.username && !base.password);
const folder = path.resolve(output);
const raw = path.join(folder, 'proof');
const locations = {};
const digest = buffer => createHash('sha256').update(buffer).digest('hex');

async function collect(browser) {
  const p = await browser.newPage({
    viewport:{width:1440,height:900}, acceptDownloads:false,
    serviceWorkers:'block', reducedMotion:'reduce', locale:'zh-CN'
  });
  p.setDefaultTimeout(35000);
  const failures = [];
  p.on('pageerror', e => failures.push(e.message));
  p.on('response', r => { if (r.status() >= 400) failures.push(r.status()); });
  await p.route(/^https?:/, r => {
    const req = r.request();
    if (req.url().startsWith(base.href) && req.method() === 'GET') return r.continue();
    failures.push('unexpected request');
    return r.abort();
  });
  const select = s => p.locator(s);
  const click = s => select(s).click();
  const wait = s => select(s).first().waitFor();
  const button = name => p.getByRole('button', {name, exact:true});
  const settle = async () => {
    await p.mouse.move(2,2);
    await p.evaluate(async () => {
      await document.fonts.ready;
      await Promise.all([...document.images].filter(i=>i.offsetWidth).map(i=>i.decode()));
      await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
    });
  };
  async function shot(name, next) {
    if (next) await next.scrollIntoViewIfNeeded();
    await settle();
    if (next) {
      const rect = await next.boundingBox();
      assert(rect && rect.y >= 0 && rect.y+rect.height <= 901);
      locations[name]=[rect.x+rect.width/2,rect.y+rect.height/2].map(Math.round);
    }
    await p.screenshot({path:path.join(raw,name+'.png'), animations:'disabled'});
    console.log(name,locations[name] || '');
  }
  const ready = () => wait('#viewport canvas[data-instances="55"]');
  const go = async hash => {
    await p.goto('about:blank');
    await p.goto(base.href+hash);
    await ready();
  };
  await go('');
  assert.equal(await select('#case').inputValue(),'home');
  await wait('#navigate:enabled');
  await shot('home', select('#guide'));
  await click('#guide');
  await shot('guide', button('试摆餐椅'));
  await button('试摆餐椅').click();
  await wait('#fn-x:enabled');
  assert.equal(await select('#fn-item').inputValue(),'chair-02');
  const values = async (x,angle) => {
    for (const [s,v] of [['x',x],['y',0],['angle',angle]])
      assert.equal(await select('#fn-'+s).inputValue(),String(v));
  };
  await values(0,0);
  await shot('before',select('#fn-x'));
  await select('#fn-x').fill('110');
  await shot('move',select('#fn-angle'));
  await select('#fn-angle').fill('15');
  await select('#fn-angle').blur();
  await values(110,15);
  await shot('after',select('#fn-compare'));
  await click('#fn-compare');
  await shot('compare',button('回到预览'));
  await click('#fn-compare');
  await shot('preview',select('#fn-draft'));
  await click('#fn-draft');
  await wait('#fn-apply:enabled');
  await shot('draft',select('#fn-apply'));
  await click('#fn-apply');
  await wait('#fn-undo:enabled');
  await values(110,15);
  await shot('applied',select('#fn-undo'));
  await click('#fn-undo');
  await wait('#fn-x:enabled');
  await values(0,0);
  await shot('undo',select('#fn-close'));
  await click('#fn-close');
  await shot('selected',select('#reset'));
  await click('#reset');
  await wait('#detail h2');
  assert.equal(await select('#detail h2').first().innerText(),'整屋概览');
  await shot('reset');
  await click('#layers');
  await select('#tags').uncheck();
  await click('#layers');
  await settle();
  // For the social card only, leave the model and camera intact and hide the surrounding toolbar.
  await select('#stage > :not(#viewport)').evaluateAll(nodes=>nodes.forEach(n=>n.style.visibility='hidden'));
  await p.screenshot({path:path.join(raw,'model.png'),clip:{x:274,y:128,width:875,height:721},animations:'disabled'});
  await select('#stage > :not(#viewport)').evaluateAll(nodes=>nodes.forEach(n=>n.style.removeProperty('visibility')));
  await click('#layers');
  await select('#tags').check();
  await click('#layers');

  await go('#compare');
  await wait('#pc-controls');
  for (const [i,name] of [[2,'home-compare'],[4,'home-opening']]) {
    await select('#pc-cases button').nth(i).click();
    await p.waitForFunction(i=>document.querySelectorAll('#pc-cases button')[i].getAttribute('aria-pressed')==='true'
      && document.querySelector('#pc-status').hidden,i);
    await shot(name);
  }
  await click('#pc-close');
  await go('#versions=open');
  await button('查看合版场景').click();
  await wait('.mView[data-ready=true]');
  await select('.mView').getByRole('button',{name:/餐椅.*2/}).first().click();
  await shot('home-merge');
  await p.keyboard.press('Escape');
  await click('#navigate');
  await click('.navigation [data-target=travel]');
  await wait('.showSpace canvas[data-instances="55"]');
  await wait('.shotBar button:enabled');
  for (const [name,place] of [['balcony','南阳台'],['living','客厅'],['dining','餐厅']]) {
    await select('.shotKeys').getByRole('button',{name:place,exact:true}).click();
    await shot(name);
  }
  assert.deepEqual(failures,[]);
  await p.close();
  fs.writeFileSync(path.join(raw,'clicks.json'), JSON.stringify(locations));
}

// The editorial captions and pointer are separate from the workbench. No UI state
// is painted into the captures. The two chair crops use the same pixel rectangle.
async function compose(browser) {
  const layout=await browser.newPage();
  const keys=['home','guide','before','move','after','compare','preview','draft',
    'applied','undo','selected','reset','home-compare','home-opening','home-merge','living','model'];
  for(const key of keys) {
    const src=fs.readFileSync(path.join(raw,key+'.png')).toString('base64');
    await layout.evaluate(async ([key,src])=>{
      window.shots ??= {};
      const im = new Image();
      im.src='data:image/png;base64,'+src;
      await im.decode();
      window.shots[key]=im;
    },[key,src]);
  }
  await layout.evaluate(() => {
    const paper='#f7f6f1', ink='#153339', jade='#006c60';
    const canvas=document.createElement('canvas');
    const g=canvas.getContext('2d');
    function start(w,h,fill=paper){
      canvas.width=w; canvas.height=h;
      g.imageSmoothingQuality='high';
      g.fillStyle=fill; g.fillRect(0,0,w,h);
    }
    function text(s,x,y,size,color=ink,weight=600){
      g.font=weight+' '+size+'px "Segoe UI","Microsoft YaHei",sans-serif';
      g.fillStyle=color;g.fillText(s,x,y);
    }
    function box(x,y,w,h,r,fill){
      g.beginPath();g.roundRect(x,y,w,h,r);g.fillStyle=fill;g.fill();
    }
    const encode=(type='webp',q=.9)=>canvas.toDataURL('image/'+type,q).split(',')[1];
    window.still=key=>{
      if(key==='chair-change'){
        start(1440,632,'#fafaf7');
        for(const [i,name] of ['before','after'].entries()){
          const x=i*724;
          g.drawImage(shots[name],125,178,720,560,x,0,716,557);
          box(x+21,574,43,40,7,i?jade:ink);
          text(i?'B':'A',x+34,603,24,'white',700);
          text(i?'试摆   /   Preview':'原位   /   Original',x+83,604,26);
          text(i?'X +110 mm     15°':'X 0 mm     0°',x+430,605,27,i?jade:ink);
        }
      } else if(key==='social-preview'){
        start(1280,640,'#f6f5f0');
        g.drawImage(shots.model,503,0,777,640);
        g.save();g.translate(57,62);g.scale(1.48,1.48);
        g.fillStyle=jade;
        g.fill(new Path2D('M18 2 34 11 18 20 2 11Z M2 16 16 24 16 34 2 26Z M20 24 34 16 34 26 20 34Z'));
        g.restore();
        text('AGENT SKILL',128,97,23,jade,700);
        g.letterSpacing='-3.5px';
        text('SpaceBuilder',55,255,68,ink,700);
        text('Agent',55,333,82,jade,700);
        g.letterSpacing='0px';
        text('从户型图到可编辑的整屋工程',59,421,27,ink,600);
        text('Editable Blender interiors',59,465,28,'#436060',400);
        box(60,545,44,6,3,'#ce6744');
        text('11 SPACES    /    55 OBJECTS',123,555,18,'#416365',650);
        g.beginPath();g.arc(972,354,20,0,Math.PI*2);g.lineWidth=4;
        g.strokeStyle='#fff';g.stroke();g.lineWidth=2;g.strokeStyle=jade;g.stroke();
        g.beginPath();g.moveTo(988,341);g.lineTo(1090,250);g.lineTo(1141,250);g.stroke();
        box(1139,223,85,53,10,jade);text('02',1164,260,30,'white',700);
        return encode('jpeg',.94);
      } else {
        const crop=key==='home-merge'?[240,45,960,810]:
          key==='home-chair'?[0,0,1440,900]:key==='home-tour'?[29,27,1382,846]:[22,27,1396,846];
        const frame=key==='home-chair'?'home':key==='home-tour'?'living':key;
        start(crop[2],crop[3]);
        g.drawImage(shots[frame],...crop,0,0,crop[2],crop[3]);
      }
      return encode();
    };
    window.frame=([key,tag,x,y,r])=>{
      start(1152,720);
      g.drawImage(shots[key],0,0,1152,720);
      if(tag){
        const [first,second]=tag;
        g.font='600 23px "Segoe UI","Microsoft YaHei",sans-serif';
        const w=Math.max(g.measureText(first).width,g.measureText(second).width)+55;
        box(49,551,w,89,13,'#0c3839f5');
        box(49,569,5,53,2,'#77dfba');
        text(first,73,587,23,'#fff');
        text(second,73,618,20,'#b1e9dc',500);
      }
      if(x!==null){
        g.save();g.translate(Math.round(.8*x),Math.round(.8*y));
        if(r){
          g.beginPath();g.arc(0,0,r,0,Math.PI*2);
          g.fillStyle='#00856a35';g.fill();g.strokeStyle='#fff';g.lineWidth=5;g.stroke();
          g.strokeStyle=jade;g.lineWidth=3;g.stroke();
        }
        const mouse=new Path2D('M0 0 L1 30 L9 23 L15 35 L22 31 L16 20 L29 19 Z');
        g.strokeStyle='white';g.lineWidth=3; g.stroke(mouse);
        g.fillStyle='#12262d';g.fill(mouse);g.restore();
      }
      return encode('png');
    };
  });
  const save=(file,data)=>fs.writeFileSync(path.join(folder,file),Buffer.from(data,'base64'),{flag:'wx'});
  for(const key of ['home-chair','chair-change','home-compare','home-opening','home-merge','home-tour','social-preview']){
    save(key+(key==='social-preview'?'.jpg':'.webp'),await layout.evaluate(k=>window.still(k),key));
  }

  // 180 frames at 12 fps. Only the pointer moves between observed states.
  const cuts=[
    ['home',24,null],
    ['guide',12,null],
    ['before',20,['餐椅 02','Dining chair 02']],
    ['move',13,['沿 X 轴平移','Move   /   +110 mm']],
    ['after',18,['单件旋转','Rotate   /   15°']],
    ['compare',14,['A   当前版','Original']],
    ['preview',19,['B   试摆','+110 mm   /   15°']],
    ['draft',11,['保存草稿','Save draft']],
    ['applied',17,['应用到演示版','Apply to demo']],
    ['undo',14,['撤销上次应用','Undo   /   0 mm   0°']],
    ['selected',10,null],
    ['reset',8,null]
  ];
  assert.equal(cuts.reduce((sum,c)=>sum+c[1],0),180);
  const filter='split[a][b];[a]palettegen=max_colors=220:stats_mode=full[pal];[b][pal]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle';
  const enc=spawn('ffmpeg',['-v','error','-n','-f','image2pipe','-framerate','12',
    '-i','pipe:0','-filter_complex',filter,'-loop','0',path.join(folder,'home-chair.gif')],
    {stdio:['pipe','ignore','inherit'],windowsHide:true});
  const exit=once(enc,'close');
  try {
    let last=[710,500];
    for(const [key,n,tag] of cuts){
      const [x,y]=locations[key]||last;
      let prev,buffer;
      for(let j=0;j<n;j++){
        const t=Math.max(0,Math.min(1,(j-n+11)/7)),ease=t*t*(3-2*t);
        const visible=key!=='reset' && (key!=='home'||j>=10);
        const frame=[key,tag,visible?Math.round(last[0]+ease*(x-last[0])):null,
          Math.round(last[1]+ease*(y-last[1])),j===n-2?14:j===n-1?21:0];
        if(JSON.stringify(frame)!==prev) {
          prev=JSON.stringify(frame);
          buffer=Buffer.from(await layout.evaluate(f=>window.frame(f),frame),'base64');
        }
        if(!enc.stdin.write(buffer))await once(enc.stdin,'drain');
      }
      last=[x,y];
    }
  } finally { enc.stdin.end(); }
  assert.equal((await exit)[0],0);
  await layout.close();
  const gif=fs.statSync(path.join(folder,'home-chair.gif')).size;
  console.log('GIF bytes',gif);
  assert(gif<2*1024**2);
}

async function run() {
  fs.mkdirSync(folder);
  fs.mkdirSync(raw);
  const src = await fetch(base.href+'home.json');
  assert(src.ok && src.url===base.href+'home.json');
  const bytes=Buffer.from(await src.arrayBuffer());
  assert.equal(digest(bytes),'aa67fbc1cab2a8dd05a3d95d87ee6c08fdb01a78a0cfdb7ac7faabd9bef3b66e');
  const book=JSON.parse(bytes);
  assert(!book.recording && book.data.rows.length===55 && book.data.rows.every(r=>r.synthetic));
  fs.writeFileSync(path.join(raw,'source.sha256'),digest(bytes));
  const browser=await chromium.launch({executablePath:chrome,headless:true,
    args:['--disable-background-networking','--enable-unsafe-swiftshader']});
  try {
    await collect(browser);
    await compose(browser);
  } finally { await browser.close(); }
}
run().catch(e=>{console.error(e);process.exitCode=1;});
