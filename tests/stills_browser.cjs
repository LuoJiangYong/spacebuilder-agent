// Exercise the real isolated W5 stills delivery and its older-source readback.
const assert = require('node:assert/strict');
const crypto = require('node:crypto');
const fs = require('node:fs/promises');
const path = require('node:path');
const [runner, entry, output, history] = process.argv.slice(2);
const {chromium} = require(runner);

async function main() {
  const browser = await chromium.launch({headless:true, executablePath:process.env.SB_CHROMIUM||undefined});
  await fs.mkdir(output,{recursive:true});
  const context=await browser.newContext({viewport:{width:1440,height:900},acceptDownloads:true});
  context.setDefaultTimeout(30000);
  const checks=[], diagnostics=[];
  const allowed=new Set([new URL(entry).origin,new URL(history).origin]);
  await context.route('**/*',route=>{
    const url=new URL(route.request().url());
    if(allowed.has(url.origin)||url.protocol==='data:') return route.continue();
    diagnostics.push(['outbound',url.origin]);return route.abort();
  });
  const open=async url=>{
    const tab=await context.newPage();
    tab.on('pageerror',err=>diagnostics.push(['pageerror',err.message]));
    tab.on('console',msg=>{if(['warning','error'].includes(msg.type()))diagnostics.push([msg.type(),msg.text()]);});
    await tab.goto(url,{waitUntil:'domcontentloaded'});return tab;
  };
  const expectText=(page,selector,text)=>page.locator(selector).filter({hasText:text}).first().waitFor({state:'visible'});
  const shot=(page,name)=>page.screenshot({path:path.join(output,name+'.png')});
  const checked=(condition,label)=>{assert.ok(condition,label);checks.push(label);};
  const readPixelSize=page=>page.locator('#image').evaluate(img=>[img.naturalWidth,img.naturalHeight]);
  const card=(page,filename)=>page.locator('section').filter({has:page.locator('a[href="packages/'+filename+'/"]')});
  try {
    const workbench=await open(entry);
    await workbench.getByRole('link',{name:'质量与交付',exact:true}).click();
    await expectText(workbench,'h1','质量与交付');
    const finalCard=card(workbench,'stills-final');
    const diagnosticsCard=card(workbench,'stills-diagnostics');
    const finalText=await finalCard.innerText();
    checked(finalText.includes('1200×900')&&finalText.includes('48 samples'),'W5 reads actual recipe metadata');
    checked(finalText.includes('复渲像素一致')&&finalText.includes('当前交付来源'),'W5 ties reproduced stills to the live version');
    checked(finalText.includes('16 点')&&finalText.includes('64 点'),'W5 lists native support evidence separately');
    checked(finalText.includes('用户采用 · 待确认'),'user acceptance is separate');
    checked((await diagnosticsCard.innerText()).includes('已有样张'),'earlier diagnostics are archived separately');
    await shot(workbench,'workbench');

    const preview=await open(await finalCard.getByRole('link',{name:'打开静帧'}).evaluate(a=>a.href));
    await expectText(preview,'#status','已读取 正式静帧');
    checked((await preview.title()).includes('静帧交付'),'standalone gallery has correct title');
    checked((await readPixelSize(preview)).join('x')==='1200x900','gallery reads actual full raster');
    const runtime=await (await preview.request.get(new URL('manifest.json',preview.url()).href)).json();
    const label=runtime.views.find(view=>view.id==='overview').files.final;
    const [download]=await Promise.all([preview.waitForEvent('download'),preview.getByRole('link',{name:'下载图像'}).click()]);
    const downloaded=path.join(output,'overview-download.png');
    await download.saveAs(downloaded);
    checked(crypto.createHash('sha256').update(await fs.readFile(downloaded)).digest('hex')===label.sha256,
      'the downloaded PNG matches its sealed result');
    await shot(preview,'overview');
    await preview.locator('#role').selectOption('sample');
    await expectText(preview,'#status','已读取 低成本样张');
    checked((await readPixelSize(preview)).join('x')==='420x315','low-cost output resolves separately');
    await preview.locator('#view').selectOption('tight-check');
    await expectText(preview,'#stage','主体超出画幅');
    await expectText(preview,'#status','已读取 构图诊断图');
    checked(await preview.locator('#role option').count()===1,'cropped shot has diagnostic without a final image');
    await shot(preview,'cropped');
    await preview.route('**/images/furniture-final.png',route=>route.fulfill({status:409,body:'controlled drift'}),{times:1});
    await preview.locator('#view').selectOption('furniture');
    await expectText(preview,'#status','实际图像无法读取');
    checked(await preview.locator('#figure').isHidden(),'unreadable still does not display previous image as current');
    await preview.locator('#role').selectOption('sample');
    await expectText(preview,'#status','已读取 低成本样张');
    await preview.locator('#role').selectOption('final');
    await expectText(preview,'#status','已读取 正式静帧');
    await preview.reload({waitUntil:'domcontentloaded'});
    await expectText(preview,'#status','已读取 正式静帧');
    checked(await preview.locator('#view').inputValue()==='furniture','selected still reloads from the same package');
    await preview.setViewportSize({width:420,height:800});
    checked(await preview.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'mobile view has no horizontal overflow');
    await shot(preview,'mobile');

    const stale=await open(history);
    await stale.getByRole('link',{name:'质量与交付',exact:true}).click();
    checked((await card(stale,'stills-final').innerText()).includes('历史来源'),'another actual native revision marks older results historical');
    checked(!diagnostics.some(row=>['outbound','pageerror'].includes(row[0])),'the gallery stays local without page errors');
  } finally {
    await fs.writeFile(path.join(output,'browser.json'),JSON.stringify({checks,diagnostics},null,2)+'\n');
    await browser.close();
  }
  console.log(checks.length+' actual Chromium checks passed');
}

main().catch(error=>{console.error(error);process.exitCode=1;});
