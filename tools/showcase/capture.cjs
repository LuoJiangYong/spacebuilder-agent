// Capture actual controls and paint only the pointer, which Chrome omits from screenshots.
const {chromium} = require(process.argv[2]);
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const output = path.resolve(process.argv[4]);

(async()=>{
  fs.mkdirSync(output);
  const browser=await chromium.launch({executablePath:process.argv[3],headless:true});
  try {
    const page=await browser.newPage({viewport:{width:1152,height:720},reducedMotion:'reduce'});
    const url=pathToFileURL(path.resolve('showcase/index.html')).href;
    await page.goto(url+'#work/sofa/0/iso');
    await page.evaluate(()=>{
      const marker=document.createElement('div');
      marker.id='pointer';
      Object.assign(marker.style,{position:'fixed',pointerEvents:'none',zIndex:100,display:'none',
        filter:'drop-shadow(0px 2px 3px #0006)'});
      marker.innerHTML='<svg width="42" height="42" viewBox="-3 -3 42 42"><path d="M0 0L3 31L11 23L17 34L24 30L17 20L29 19Z" fill="#111" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg>';
      document.body.append(marker);
    });
    let frame=0, x=145,y=390,last;
    async function snap(hold=1,ring=0) {
      await page.evaluate(async ([x,y,ring])=>{
        const marker=document.getElementById('pointer');
        Object.assign(marker.style,{display:'block',left:(x-3)+'px',top:(y-3)+'px'});
        const id='halo';
        document.getElementById(id)?.remove();
        if (ring) {
          const ripple=document.createElement('i');
          ripple.id=id;
          Object.assign(ripple.style,{position:'fixed',pointerEvents:'none',zIndex:99,borderRadius:'50%',
            left:(x-ring)+'px',top:(y-ring)+'px',width:(2*ring)+'px',height:(2*ring)+'px',
            background:'#00878a29',boxShadow:'0 0 0 3px #fff, 0 0 0 5px #006365bd'});
          document.body.append(ripple);
        }
        await Promise.all([...document.images].map(el=>el.decode()));
      },[x,y,ring]);
      const dest=()=>path.join(output,'frame-'+String(frame++).padStart(3,'0')+'.png');
      last=dest();
      await page.screenshot({path:last});
      for(let i=1;i<hold;i++) fs.copyFileSync(last,dest());
    }
    async function move(selector,n,offset=0) {
      const rect=await page.locator(selector).boundingBox();
      const from=[x,y];
      for(let j=1;j<=n;j++) {
        const t=j/n, u=t*t*(3-2*t);
        x=Math.round(from[0]+u*(rect.x+rect.width*.5+offset-from[0]));
        y=Math.round(from[1]+u*(rect.y+rect.height*.5-from[1])-Math.sin(t*Math.PI)*19);
        await page.mouse.move(x,y);
        await snap();
      }
    }
    async function click(selector,n,hold) {
      await move(selector,n);
      await page.mouse.click(x,y);
      await page.waitForTimeout(90);
      await snap(1,15);
      await snap(1,23);
      await snap(hold);
      console.log(frame,page.url().split('#')[1]);
    }
    await snap(7);
    await click('#pin-chair',10,8);
    await click('#color-1',16,14);
    await click('a[data-page="compare"]',14,8);
    await move('.seam svg',11);
    await page.mouse.down();
    for(const shift of [126,-315]) {
      const sx=x;
      for(let i=1;i<=13;i++) {
        x=Math.round(sx+.5*(1-Math.cos(Math.PI*i/13))*shift);
        await page.mouse.move(x,y);
        await snap(i===13?6:1);
      }
    }
    await page.mouse.up();
    await click('#view-room',14,13);
    await click('#next',13,19);
    console.log('Frames',frame);
  } finally { await browser.close(); }
})().catch(error=>{console.error(error);process.exitCode=1});
