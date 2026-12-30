// End-to-end static-site acceptance. Supply Playwright, Chrome, preview directory, and a new evidence directory.
const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const fs = require('node:fs');
const http = require('node:http');
const {chromium} = require(process.argv[2]);
const [chrome,folder,proof] = process.argv.slice(3);
const prefix = '/spacebuilder-agent/';
const base = path.resolve(folder,'spacebuilder-agent');
const checks = [], errors = [], external = [];
const evidence = {checks,errors,external};
const types = {'.html':'text/html; charset=utf-8','.css':'text/css','.js':'text/javascript',
               '.webp':'image/webp','.mp4':'video/mp4'};

const server = http.createServer((req,res)=>{
  const pathname = new URL(req.url,'http://127.0.0.1').pathname;
  const tail = pathname.slice(prefix.length)||'index.html';
  if (!pathname.startsWith(prefix) || !/^(media\/)?[a-z0-9.-]+$/.test(tail) ||
      !types[path.extname(tail)] || !fs.existsSync(path.join(base,tail))) {
    res.writeHead(404).end();
    return;
  }
  const file=path.join(base,tail);
  res.writeHead(200,{'Content-Type':types[path.extname(file)],'Content-Length':fs.statSync(file).size});
  fs.createReadStream(file).pipe(res);
});

async function main() {
  fs.mkdirSync(proof);
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const origin='http://127.0.0.1:'+server.address().port;
  const url=origin+prefix;
  const entry=pathToFileURL(path.resolve(folder,'index.html')).href;
  const launch = await chromium.launch({executablePath:chrome,headless:true,args:['--disable-webgl','--disable-background-networking']});
  evidence.version=launch.version();
  try {
    async function browser(options={}) {
      const p = await launch.newPage({viewport:{width:1440,height:900},...options});
      p.setDefaultTimeout(5000);
      p.on('pageerror',e=>errors.push(e.message));
      p.on('console',msg=>{
        if (['error','warning'].includes(msg.type())) errors.push(msg.text());
      });
      await p.route(/^https?:/,async r=>{
        if (new URL(r.request().url()).origin!==origin) {
          external.push(r.request().url());
          return r.abort();
        }
        return r.continue();
      });
      return p;
    }
    const shot=(p,name)=>p.screenshot({path:path.join(proof,name+'.png'),fullPage:true});
    async function ready(p,selector) {
      await p.waitForSelector(selector);
      await p.evaluate(()=>Promise.all([...document.querySelectorAll('#surface img')].map(el=>el.decode())));
      assert.equal(await p.locator('#failure').isVisible(),false);
    }
    const p=await browser();
    await p.goto(entry);
    const hero = p.locator('picture img');
    await hero.evaluate(el=>el.decode());
    assert.match(await hero.evaluate(el=>el.currentSrc),/home-chair\.gif$/);
    assert.equal(await hero.evaluate(el=>el.naturalWidth),1152);
    const dest=await p.locator('a:has(picture)').getAttribute('href');
    assert.equal(dest,'spacebuilder-agent/index.html');
    assert.ok(await p.locator('a[href="'+dest+'"]:not(:has(picture))').count()>=1);
    await hero.click({position:{x:10,y:12}});
    await ready(p,'#pin-chair');
    assert.equal(p.url(),new URL(dest,entry).href);
    checks.push('local README image edge to offline site');
    await p.goBack();
    await p.emulateMedia({reducedMotion:'reduce'});
    await p.reload();
    assert.match(await hero.evaluate(el=>el.currentSrc),/home-chair\.webp$/);
    await p.locator('a[href="'+dest+'"]:not(:has(picture))').first().click();
    await ready(p,'#pin-chair');
    checks.push('reduced motion poster and text entry');
    await p.goto(entry);
    await p.locator('a[href="README.en.html"]').click();
    await hero.evaluate(el=>el.decode());
    assert.match(await hero.evaluate(el=>el.currentSrc),/home-chair\.webp$/);
    await p.locator('a[href="docs/GALLERY.en.html"]').first().click();
    await p.locator('img[src$="iso-chair-1.webp"]').click();
    await ready(p,'nav [data-page=panel][aria-current=page]');
    checks.push('offline English gallery to reopened render');
    await p.goto(url+'#work/chair/0/iso');
    await ready(p,'#pin-chair');
    assert.match(await p.title(),/SpaceBuilder/);
    assert.equal(await p.evaluate(()=>!!document.createElement('canvas').getContext('webgl2')),false);
    evidence.first=await p.evaluate(()=>({
      bytes:performance.getEntriesByType('resource').reduce((s,r)=>s+r.encodedBodySize,0)+performance.getEntriesByType('navigation')[0].encodedBodySize,
      visible:performance.now(), requests:performance.getEntriesByType('resource').map(r=>r.name.split('/').pop())
    }));
    assert.ok(evidence.first.bytes>0 && evidence.first.bytes<=350*1024);
    assert.ok(!evidence.first.requests.includes('daylight.mp4'));
    assert.equal(await p.evaluate(()=>localStorage.length+sessionStorage.length),0);
    await shot(p,'desktop');
    await p.click('#help');
    await p.waitForSelector('dialog[open]');
    await p.keyboard.press('Escape');
    assert.ok(!await p.locator('dialog').isVisible());
    await p.click('#expand');
    assert.ok(await p.locator('aside').evaluate(a=>a.inert));
    await p.keyboard.press('Escape');
    assert.ok(!await p.locator('aside').evaluate(a=>a.inert));
    checks.push('project subpath, no WebGL, no storage, lazy clip, help, expand, Esc');
    for(const key of ['sofa','rug','chair']) {
      await p.click('#pin-'+key);
      await ready(p,'#select-'+key+'[aria-pressed=true]');
      for (const i of [0,2,1]) {
        await p.click('#color-'+i);
        await ready(p,'#color-'+i+'[aria-pressed=true]');
        for(const view of ['iso','plan','room']) {
          await p.click('#view-'+view);
          const variant = i ? key+'-'+i:'base';
          await ready(p,'#surface img[src="media/'+view+'-'+variant+'.webp"]');
          assert.equal(await p.evaluate(()=>[...document.querySelectorAll('.pin')].every(b=>{
            const r=b.getBoundingClientRect();
            return document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)===b;
          })),true);
        }
      }
      await p.click('#view-iso');
      await p.click('#next');
      await ready(p,'img[src="media/panel-'+key+'-0.webp"]');
      await p.click('#next');
      await ready(p,'img[src="media/panel-'+key+'-1.webp"]');
      if(key==='chair')await shot(p,'panel');
      await p.click('#next');
      await ready(p,'#step-2[aria-pressed=true]');
      await p.click('#next');
      await ready(p,'#wipe');
      const percent = Number(await p.locator('#wipe').inputValue());
      await p.focus('#wipe');
      await p.keyboard.press('ArrowLeft');
      assert.equal(await p.locator('#wipe').inputValue(),String(percent-1));
      const slider=await p.locator('#wipe').boundingBox();
      await p.mouse.move(slider.x+slider.width*.45,slider.y+slider.height*.5);
      await p.mouse.down();
      await p.mouse.move(slider.x+slider.width*.78,slider.y+slider.height*.5,{steps:5});
      await p.mouse.up();
      assert.ok(+await p.locator('#wipe').inputValue()>70);
      await p.click('#cut-0');
      assert.equal(await p.locator('#wipe').inputValue(),'0');
      await p.click('#color-2');
      await ready(p,'#surface img[src="media/iso-'+key+'-2.webp"]');
      if(key==='chair')await shot(p,'compare');
      await p.click('#next');
      await ready(p,'#still-iso');
      await p.click('#still-room');
      await ready(p,'#surface img[src="media/room-'+key+'-2.webp"]');
      await p.click('summary');
      assert.ok(await p.locator('details[open]').count());
      await p.click('nav a[data-page=panel]');
      await p.click('#step-1');
      await ready(p,'#surface img[src="media/panel-'+key+'-2.webp"]');
      await p.click('nav a[data-page=work]');
      await ready(p,'#view-iso');
    }
    checks.push('27 view and material combinations, all nine panel captures, readback, slider, keyboard, results');
    await p.goto(url+'#results/chair/1/room/tour');
    await p.waitForSelector('video');
    await p.evaluate(()=>document.querySelector('video').play());
    await p.waitForFunction(()=>document.querySelector('video').currentTime>.2);
    await shot(p,'tour');
    await p.waitForFunction(()=>document.querySelector('video').ended);
    evidence.duration=await p.locator('video').evaluate(v=>v.duration);
    assert.equal(evidence.duration,4);
    await p.click('#still-room');
    await ready(p,'#surface img[src="media/room-chair-1.webp"]');
    await p.goBack();
    await p.waitForSelector('video');
    await p.goForward();
    await p.reload();
    await ready(p,'#surface img[src="media/room-chair-1.webp"]');
    checks.push('full video, original version, history, reload');
    await p.goto(url+'#../__proto__/9/toString/x');
    await ready(p,'#surface img[src="media/iso-base.webp"]');
    checks.push('invalid deep link fallback');
    const mobile=await browser({isMobile:true,hasTouch:true,reducedMotion:'reduce'});
    for(const [width,height] of [[320,640],[390,844],[768,1024],[1024,768],[1280,720]]) {
      await mobile.setViewportSize({width,height});
      await mobile.goto(url+'#work/chair/0/iso');
      await ready(mobile,'#pin-chair');
      if(width===390)await shot(mobile,'phone');
      for(const button of ['#pin-sofa','#color-2','#view-room','#next','#step-1','#detail','#step-2','#next','#next','#tour']) {
        await mobile.tap(button);
        await mobile.waitForTimeout(70);
        const fit=await mobile.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1 && document.querySelector('aside').scrollWidth<=document.querySelector('aside').clientWidth+1);
        assert.ok(fit,width+' '+button);
        if(button==='#detail' && width===390)await shot(mobile,'phone-panel');
      }
      assert.equal(await mobile.locator('video').count(),1);
    }
    checks.push('touch sequence and horizontal fit at 320, 390, 768, 1024, 1280');
    const simple=await browser({javaScriptEnabled:false});
    await simple.goto(url);
    assert.equal(await simple.locator('#surface img').evaluate(img=>img.naturalWidth),1440);
    assert.equal(await simple.locator('aside a').count(),3);
    checks.push('script-free links and fallback');
    assert.deepEqual(errors,[]);
    assert.deepEqual(external,[]);
    const broken=await browser();
    const failing='**/iso-sofa-1.webp';
    await broken.route(failing,r=>r.abort());
    await broken.goto(url+'#work/sofa/1/iso');
    await broken.waitForSelector('#failure');
    await broken.unroute(failing);
    await broken.click('#retry');
    await ready(broken,'#surface img[src="media/iso-sofa-1.webp"]');
    const film='**/daylight.mp4';
    await broken.route(film,r=>r.abort());
    await broken.goto(url+'#results/rug/2/plan/tour');
    await broken.waitForSelector('#failure');
    await broken.click('#still-plan');
    await ready(broken,'#surface img[src="media/plan-rug-2.webp"]');
    evidence.injectedErrors=errors.splice(0);
    assert.ok(evidence.injectedErrors.every(e=>/net::ERR_FAILED/.test(e)));
    assert.deepEqual(external,[]);
    checks.push('missing photo retry and unavailable video fallback');
  } finally {
    await launch.close();
  }
  fs.writeFileSync(path.join(proof,'verified.json'),JSON.stringify(evidence,null,2));
  console.log(evidence);
}
main().catch(error=>{console.error(error,errors,external);process.exitCode=1}).finally(()=>server.close());
