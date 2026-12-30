// Chrome acceptance against an already-built loopback preview. No external URLs, writes or downloads.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const [lib,chrome,input,proof,part='all']=process.argv.slice(2);
const {chromium}=require(lib);
const base=new URL(input);
assert.equal(base.hostname,'127.0.0.1');
assert.equal(base.protocol,'http:');
const results={passed:[],errors:[],blocked:[]};
const done=s=>{console.log(s); results.passed.push(s)};
async function run(){
  fs.mkdirSync(proof,{recursive:true});
  const browser=await chromium.launch({executablePath:chrome,headless:true,args:[
    '--disable-background-networking','--enable-unsafe-swiftshader',...(part==='fallback'?['--disable-webgl']:[])]});
  const p=await browser.newPage({viewport:['mobile','recovery'].includes(part)?{width:390,height:844}:{width:1440,height:900},
    acceptDownloads:false,reducedMotion:part==='readme'?'no-preference':'reduce'});
  const readme=new URL('../',base);
  const landing=new Set(['','index.html','README.en.html','docs/GALLERY.html','docs/GALLERY.en.html',
    'docs/INSTALL.html','docs/INSTALL.en.html',...['home-chair.gif','home-chair.webp','chair-change.webp',
      'home-compare.webp','home-opening.webp','home-merge.webp','home-tour.webp','daylight.webp'].map(n=>'docs/media/'+n)].map(name=>new URL(name,readme).href));
  let interrupt='', expectedFailure=false;
  p.setDefaultTimeout(30000);
  await p.route(/^https?:/,r=>{
    const url=r.request().url();
    if((!url.startsWith(base.href) && !(part==='readme' && landing.has(url))) || !['GET','HEAD'].includes(r.request().method())){
      results.blocked.push(new URL(r.request().url()).pathname);
      return r.abort();
    }
    if(interrupt && url===new URL(interrupt,base).href){
      interrupt='';
      expectedFailure=true;
      return r.abort('failed');
    }
    return r.continue();
  });
  p.on('pageerror',err=>results.errors.push(err.message));
  p.on('response',r=>{if(r.status()>=400) results.errors.push(r.status()+' '+new URL(r.url()).pathname)});
  p.on('console',m=>{
    if(expectedFailure && m.type()==='error' && /net::ERR_FAILED|TypeError: Failed to fetch/.test(m.text()))return;
    if(['warning','error'].includes(m.type()) && !/stall|WebGL.*context|[Rr]eadPixels|Error creating WebGL/i.test(m.text())) results.errors.push(m.text().slice(0,140));
  });
  const $=s=>p.locator(s);
  const visible=s=>$(s).first().waitFor({state:'visible'});
  const click=s=>$(s).click();
  const say=(prefix,label)=>$(prefix).getByRole('button',{name:label,exact:true}).click();
  const close=async()=>{await p.keyboard.press('Escape');await p.waitForFunction(()=>!document.querySelector('dialog[open]'))};
  const photo=name=>p.screenshot({path:path.join(proof,name+'.png')});
  async function ready(n=55){
    await visible('#viewport canvas[data-instances="'+n+'"]');
    assert.equal(await $('#loading').textContent(),'');
    assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
    assert.equal(await p.evaluate(()=>document.querySelector('header').scrollWidth<=window.innerWidth),true);
  }
  async function visit(id){
    await click('#navigate');
    await click('.navigation [data-target="'+id+'"]');
  }
  try{
    if(part==='recovery'){
      const panel='#panel/chair/1/iso/0';
      for(const file of ['home.json','daylight.json','review.js']){
        // Changing only a fragment in an open workbench would skip module loading.
        await p.goto('about:blank');
        interrupt=file;
        const hash=file==='home.json'?'':panel;
        await p.goto(base.href+hash);
        await visible('#loadFailure');
        assert.equal(interrupt,'');
        assert.equal(new URL(p.url()).hash,hash);
        assert.equal(await $('#loadFailure button:focus').count(),1);
        expectedFailure=false;
        if(file==='review.js'){
          await click('#loadFailure a');
          await visible('nav [data-page=panel][aria-current=page]');
        }else{
          if(file==='home.json')await click('#loadFailure button');
          else await p.keyboard.press('Enter');
          await ready(hash?8:55);
          if(hash)await p.frameLocator('.screening iframe').locator('nav [data-page=panel][aria-current=page]').waitFor();
        }
        done('recovered '+file);
      }
      return;
    }
    if(part==='readme'){
      assert.equal(base.pathname,'/spacebuilder-agent/');
      const checkPage=async (lang,count)=>{
        await p.evaluate(async ([lang,n])=>{
          if(document.documentElement.lang!==lang || document.images.length!==n)
            throw Error('Unexpected page language or image count');
          await Promise.all(Array.from(document.images,i=>i.decode()));
          if(document.documentElement.scrollWidth>window.innerWidth)throw Error('Page overflow');
        },[lang,count]);
      };
      for(const [lang,ext] of [['zh-CN',''],['en','.en']]){
        const url=new URL(ext?'README.en.html':'',readme).href;
        for(const [motion,image] of [['no-preference','gif'],['reduce','webp']]){
          await p.emulateMedia({reducedMotion:motion,colorScheme:motion==='reduce'?'dark':'light'});
          await p.goto(url);
          await checkPage(lang,4);
          assert((await $('picture img').evaluate(i=>i.currentSrc)).endsWith('home-chair.'+image));
          await click('picture img');await ready();
          assert.equal(await $('#case').inputValue(),'home');
          done(lang+' README '+image+' to whole workbench');
        }
        await p.goto(url);
        await $('a[href$="GALLERY'+ext+'.html"]').first().click();
        await checkPage(lang,11);
        assert.equal(await $('h3').count(),12);
        await click('img[src$="iso-chair-1.webp"]');
        await p.frameLocator('.screening iframe').locator('#surface img[src$="iso-chair-1.webp"]').waitFor();
        assert.equal(await $('#case').inputValue(),'daylight');
        done(lang+' gallery to reopened render');
        await p.goto(url);
        await $('a[href$="INSTALL'+ext+'.html"]').first().click();
        await checkPage(lang,0);
        done(lang+' installation');
      }
      for(const [hash,selector] of [['#still-subject=chair-02','#detail .issue'],['#compare','#pc-controls'],
        ['#preview','#pv-list'],['#versions=open','[data-phase=saved]']]){
        await p.goto(readme.href);
        await $('a[href$="'+hash+'"]').first().click();
        await ready();
        await visible(selector);
        if(hash.includes('chair'))assert.match(await $('#detail').innerText(),/chair-02|餐椅/);
        done('README '+hash);
      }
      await p.setViewportSize({width:390,height:844});
      await p.goto(readme.href);
      await click('a[href="README.en.html"]');
      await checkPage('en',4);
      await $('a[href="docs/GALLERY.en.html"]').first().click();
      await checkPage('en',11);
      await click('a[href="GALLERY.html"]');
      await checkPage('zh-CN',11);
      await $('a[href="../index.html"]').first().click();
      await checkPage('zh-CN',4);
      await click('details summary');
      await checkPage('zh-CN',4);
      done('390px language, gallery, return and workflow');
      await p.setViewportSize({width:1440,height:900});
      await $('a[href*="#panel/"]').first().click();
      await p.frameLocator('.screening iframe').locator('nav [data-page=panel][aria-current=page]').waitFor();
      assert.equal(await $('#case').inputValue(),'daylight');
      done('README native panel deep link');
      await p.goto(readme.href);
      await click('a[href$="?case=daylight"]');await ready(8);
      assert.equal(await $('#case').inputValue(),'daylight');
      done('README daylight workbench');
      await p.goto(readme.href);
      await $('a[href$="/studio/index.html"]').first().click();
      await visible('nav [data-page=work][aria-current=page]');
      done('README lightweight view');
      return;
    }
    await p.goto(base.href);
    if(part==='fallback'){
      await visible('#plan');
      await visit('quality'); await visible('.qList [data-key]:first-of-type');await close();
      await visit('native'); await visible('.screening'); await photo('fallback');
      done('2D and panel fallback'); return;
    }
    await ready();
    const real=await $('#exampleLink').evaluate(b=>!b.hidden);
    const has=(name)=>part==='all'||part===name;
    if(has('main')||part==='mobile'){
      await photo('whole');
      await click('#navigate');
      const actions=await $('.navigation button[data-target]:visible').evaluateAll(items=>items.map(i=>i.dataset.target));
      for(const key of ['guide','native','handoff','quality','inventory','calibrate','versions','compare','preview',
        'opening','furniture','recheck','walkthrough','stills','prefs','history','resume',...(real?['tour','visual','exampleLink']:['shots','travel'])])
        assert(actions.includes(key),key);
      await photo('nav');await close();
      done('navigation '+actions.length);
      await click('#guide');await visible('.guide .steps');await close();
      await visit('native');
      if(real){
        for(const button of await $('.nativePanel .shotKeys button').all()){
          await button.click();
          await p.waitForFunction(()=>document.querySelector('.nativeFrame img')?.naturalWidth>0);
        }
        await photo('panel');
      }else await visible('.screening iframe');
      await close();
      await click('[data-mode=plan]');await click('#layers');
      await click('#measurements');await visible('#plan [data-measurements]');await click('#layers');
      for(const mode of ['top','perspective','iso']) await click('[data-mode='+mode+']');
      await click('#reset');done('views and measurements');
      await visit('handoff');await visible('.handoff[data-state=current]');await close();
      await visit('quality');await visible('.qList button');
      await $('.qList button').first().click();
      if(part!=='mobile'){
        await $('.qCard textarea').fill('仅作网页操作测试');
        await $('.qCard button[data-action]').first().click();
        await p.waitForFunction(()=>document.querySelector('.qNotice')?.textContent.includes('已记录'));
      }
      await close();done('handoff and quality');
      await visit('calibrate');
      for(const id of ['seat','base','contacts','opening']) await click('[data-calibration='+id+']');
      await close();
      await visit('inventory');await visible('.lib-detail h2');
      await say('.lib-detail','暂缓');await say('.lib-detail','撤回');
      await close();done('calibration and reversible inventory note');
      await visit('recheck');await click('#rc-locate');
      await visible('#comparison [aria-pressed=true]');await say('#comparison','修复候选');
      await visible('#comparison:not([data-busy]) [aria-pressed=true]');
      await say('#comparison','退出对照');await click('#reset');
      done('repair and restore');
      await visit('history');await close();await visit('resume');await close();
      await visit('prefs');await close();done('history, resume and settings');
      await $('#case').selectOption('daylight');
      await ready(8);await photo('day');
      await visit('native');
      const inner=p.frameLocator('.screening iframe');
      await inner.locator('nav [data-page=work]').click();
      await inner.locator('nav [data-page=results]').click();
      await inner.locator('nav [data-page=panel]').click();
      await click('.screening form button');
      await $('#case').selectOption('home');await ready();
      done('case switch, native panel and return');
    }
    if(has('edit')){
      await click('#guide');await say('.steps','试摆餐椅');await visible('#fn-x:enabled');
      await $('#fn-x').fill('110');await $('#fn-angle').fill('15');
      await click('#fn-compare');await click('#fn-compare');await click('#fn-draft');
      await click('#fn-apply');await visible('#fn-undo:enabled');await photo('furniture');
      await click('#fn-undo');await visible('#fn-x:enabled');
      assert.equal(await $('#fn-x').inputValue(),'0');await click('#fn-close');done('chair draft, apply, undo');
      await click('#guide');await say('.steps','替换茶几');await visible('#fn-asset:enabled');
      const opts=await $('#fn-asset option').allTextContents();
      assert(opts.length>1);
      await $('#fn-asset').selectOption({index:1});
      await visible('#fn-draft:enabled');await photo('swap');
      await click('#fn-draft');await click('#fn-apply');await visible('#fn-undo:enabled');
      assert.equal(await $('#fn-asset option:checked').innerText(),opts[1]);
      await click('#fn-undo');await visible('#fn-x:enabled');await click('#fn-close');done('model swap roundtrip');
      await visit('opening'); await visible('#op-x:enabled');
      const x=Number(await $('#op-x').inputValue());
      const next=x+(x<Number(await $('#op-x').getAttribute('max'))?1:-1);
      await $('#op-x').fill(String(next));await click('#op-model');await visible('#op-space canvas[data-instances="55"]');
      await click('#op-compare');await click('#op-compare');await click('#op-draft');await click('#op-apply');
      await click('#op-undo');await visible('#op-x:enabled');assert.equal(Number(await $('#op-x').inputValue()),x);
      await click('#op-close');done('opening 2D, 3D, apply and rollback');
    }
    if(has('versions')){
      await visit('versions');await visible('[data-phase=saved]');
      await say('.vMerge','查看合版场景');
      await visible('.mView[data-ready=true]');await photo('merged');await say('.mView','关闭场景');
      p.on('dialog',dialog=>dialog.accept());
      await say('.vMerge','回到底版');
      await visible('[data-phase=select]'); await $('.mChoice input').first().check();
      await say('.vMerge','预检所选');await say('.vMerge','另存所选副本');await visible('[data-phase=saved]');
      await say('.vMerge','查看合版场景');await visible('.mView[data-ready=true]');
      await close();done('recorded merge and simulated combination');
      await visit('preview');await visible('#pv-list:enabled');
      await click('#pv-before');await click('#pv-current');await click('#pv-angle');
      await say('.feedbackDemo','记住颜色和视角');await say('.feedbackDemo','回看建议');await say('.feedbackDemo','撤回建议');
      await $('#pv-list').selectOption({index:real?1:0});await visible('#pv-home:enabled');await click('#pv-close');
      done('feedback angle and previous colour');
      if(real){
        await click('#exampleLink');await ready();await visit('exampleScene');
        await say('#dialogBody','查看工作副本与参数差异');
        await visible('.exampleEdit');assert.equal(await $('.exampleEdit details').count(),4);
        await close();await click('#exampleLink');await ready();done('independent example, four native changes, baseline');
      }
    }
    if(has('pairs')){
      await visit('compare');await visible('#pc-controls');
      const total=await $('#pc-cases button').count();
      assert.equal(total,5);
      for(let i=0;i<total;i++){
        await $('#pc-cases button').nth(i).click();
        await p.waitForFunction(i=>document.querySelectorAll('#pc-cases button')[i].getAttribute('aria-pressed')==='true' &&
          document.querySelector('#pc-status').hidden,i);
        await click('#pc-side [value=b]');await click('#pc-side [value=split]');
        await click('#pc-light [value=warm]');
        if(i===1)await photo('pair');
        done('loaded pair '+i);
      }
      await click('#pc-close');
    }
    if(has('media')){
      if(real){
        for(const name of ['visual','stills']){
          await p.goto(base.href);await visit(name);
          await visible('#image');
          const shots=await $('#view option').count();
          assert(shots>=2);
          for(let i=0;i<shots;i++){
            await $('#view').selectOption({index:i});
            await p.waitForFunction(()=>document.querySelector('#image')?.naturalWidth>0 || document.querySelector('#figure').hidden);
          }
          await photo(name);done('gallery '+name+' '+shots);
        }
        for(const name of ['tour','walkthrough']){
          await p.goto(base.href);await visit(name);
          await visible('video');await p.waitForFunction(()=>document.querySelector('video').readyState>=1);
          await p.evaluate(async()=>{const v=document.querySelector('video');v.muted=true;await v.play();});
          await p.waitForFunction(()=>document.querySelector('video')?.currentTime>.25);
          await photo(name);done('movie '+name);
        }
      }else{
        await visit('shots');await visible('.showSpace canvas[data-instances="55"]');
        assert.equal(await $('.shotKeys button').count(),6);await close();
        await visit('travel');await say('.shotBar','播放');
        await p.waitForFunction(()=>document.querySelector('.shotBar input').valueAsNumber>15);
        await say('.shotBar','暂停');await say('.shotKeys','餐厅');await close();done('six shots and route playback');
      }
    }
  }catch(e){
    console.log(await p.evaluate(()=>[document.querySelector('dialog[open]')?.innerText.slice(-300),document.querySelector('#loading')?.textContent,document.querySelector('#status')?.textContent]));
    await photo('error').catch(()=>{});
    throw e;
  }finally{
    fs.writeFileSync(path.join(proof,'report.json'),JSON.stringify(results,null,2));
    console.log('Errors:',results.errors.slice(0,4),'Blocked:',results.blocked.slice(0,3));
    await browser.close();
    assert.deepEqual(results.errors,[]);assert.deepEqual(results.blocked,[]);
  }
}
run().catch(e=>{console.error(e);process.exitCode=1});
