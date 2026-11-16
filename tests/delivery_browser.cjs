// Browser acceptance for the workspace produced by delivery_acceptance.py.
const assert = require('node:assert/strict');
const fs = require('node:fs/promises');
const path = require('node:path');

const [playwright, entry, output, appliedFeedback] = process.argv.slice(2);
const {chromium} = require(playwright);

async function main() {
  await fs.mkdir(output, {recursive: true});
  const browser = await chromium.launch({
    headless: true,
    executablePath: process.env.SB_CHROMIUM || undefined,
    args: ['--enable-webgl', '--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
  });
  const checks = [];
  const diagnostics = [];
  const timings = {};
  const origin = new URL(entry).origin;
  const context = await browser.newContext({viewport: {width: 1440, height: 930}, acceptDownloads: true});
  context.setDefaultTimeout(310000);
  const check = (condition, label) => {
    assert.ok(condition, label);
    checks.push(label);
  };
  const listen = page => {
    page.on('console', message => {
      if (['warning','error'].includes(message.type())) diagnostics.push([message.type(), message.text().slice(0,500)]);
    });
    page.on('pageerror', error => diagnostics.push(['pageerror', error.message]));
  };
  await context.route('**/*', async route => {
    const url = new URL(route.request().url());
    if (url.origin === origin || ['data:', 'blob:'].includes(url.protocol)) await route.continue();
    else {
      diagnostics.push(['blocked outbound', url.origin]);
      await route.abort();
    }
  });
  const open = async url => {
    const tab = await context.newPage();
    listen(tab);
    await tab.goto(url, {waitUntil:'domcontentloaded'});
    return tab;
  };
  const text = (page, selector, expected) =>
    page.locator(selector).filter({hasText: expected}).first().waitFor({state:'visible'});
  const waitScene = page => text(page, '#status', '已读取');
  const shot = (page, name) => page.screenshot({path:path.join(output,name+'.png'),timeout:90000});
  const download = async (page, control, filename) => {
    const [file] = await Promise.all([page.waitForEvent('download'), page.locator(control).click()]);
    const target = path.join(output, filename);
    await file.saveAs(target);
    return target;
  };
  let workbench, native, editor, atlas, hall;
  try {
    workbench = await open(entry);
    check((await workbench.title()).includes('工作台'), 'workbench opens at the bound task');
    await workbench.getByRole('link',{name:'质量与交付',exact:true}).click();
    await text(workbench, 'h1', '质量与交付');
    check((await workbench.title()).includes('质量与交付'), 'private W5 is reachable from workbench');
    const comparison = 'a[href="packages/comparison/"]';
    const packageURL = name => new URL('packages/'+name+'/',workbench.url()).href;
    await text(workbench, 'p', '6.750 → 8.175');
    await text(workbench, 'p', '历史审稿 · 当前源待复核');
    await text(workbench, 'dd', '8/8 机位资料齐全');
    check(await workbench.locator(comparison).isVisible(), 'W5 reads real quality history and the current bundle');
    await shot(workbench,'w5-archive');

    native = await open(await workbench.locator(comparison).evaluate(link=>link.href));
    await waitScene(native);
    check((await native.title()).includes('空间交付预览'), 'native deployment page opens');
    const modelState = () => native.evaluate(()=>{
      const viewer=window.spacebuilderDelivery;
      return {revision:viewer.data.revision, camera:viewer.view(), orthographic:viewer.camera.isOrthographicCamera,
        table:viewer.groups.get('trial-console-01').position.toArray(),
        lamp:viewer.groups.get('trial-lamp-01').position.toArray(),
        visible:viewer.groups.get('trial-console-01').visible};
    });
    await native.waitForFunction(()=>Boolean(window.spacebuilderDelivery));
    const current=await modelState();
    const entries=await native.locator('#scheme option').evaluateAll(options=>options.map(option=>option.value));
    check(entries.length===2&&entries[0]===current.revision,'two actual variants read from native exports');
    await native.locator('#view').selectOption('iso');
    check((await modelState()).orthographic,'axis view uses an orthographic camera');
    await native.locator('#instances-layer').uncheck();
    check(!(await modelState()).visible,'furnishings layer hides the actual instance');
    await native.locator('#instances-layer').check();
    await native.locator('#walls-layer').uncheck();
    const visibleWalls=()=>native.evaluate(()=>{
      const viewer=window.spacebuilderDelivery;
      let count=0;
      viewer.model.traverse(object=>{
        if(viewer.data.layers[object.userData.spacebuilder_id]==='wall'&&object.visible)count++;
      });
      return count;
    });
    check(await visibleWalls()===0,'wall visibility changes use real element IDs');
    await native.locator('#walls-layer').check();
    check(await visibleWalls()===4,'wall IDs are restored');
    await native.locator('#cut').check();
    const clipped=await native.evaluate(()=>{
      const viewer=window.spacebuilderDelivery;
      let count=0;
      viewer.model.traverse(object=>{
        if(object.isMesh&&object.material?.clippingPlanes?.length)count++;
      });
      return count;
    });
    check(clipped===4,'display cut clips four wall materials');
    await native.locator('#finish').selectOption('white');
    await native.locator('#lighting').selectOption('evening');
    check(await native.evaluate(()=>window.spacebuilderDelivery.sun.intensity)===1.1,'live lighting preset responds');
    await shot(native,'native-axonometric');
    await native.locator('#cut').uncheck();
    await native.locator('#finish').selectOption('pbr');
    await native.locator('#lighting').selectOption('day');
    await native.locator('#view').selectOption('top');
    const beforeSwitch=await modelState();
    await native.locator('#scheme').selectOption(entries[1]);
    await native.waitForFunction(rev=>window.spacebuilderDelivery.data.revision===rev,entries[1]);
    const alternate=await modelState();
    check(alternate.revision===entries[1]&&Math.abs(current.table[0]-alternate.table[0]-.12)<1e-5,
      'switch replaces furniture with the independently checked position');
    check(Math.abs(current.lamp[0]-alternate.lamp[0]-.12)<1e-5,'the real dependent lamp follows in GLB');
    const vectorMatch=(left,right)=>left.every((value,i)=>Math.abs(value-right[i])<1e-9);
    check(vectorMatch(alternate.camera.eye,beforeSwitch.camera.eye)
      && vectorMatch(alternate.camera.target,beforeSwitch.camera.target)
      && ['zoom','span','near','far'].every(key=>alternate.camera[key]===beforeSwitch.camera[key]),
      'switch preserves eye, target, zoom and clipping');
    await native.reload({waitUntil:'domcontentloaded'});
    await native.waitForFunction(()=>Boolean(window.spacebuilderDelivery));
    check((await modelState()).revision===entries[1]&&await native.locator('#view').inputValue()==='top',
      'reopen restores the chosen source and top view');
    const otherAsset = '**/scenes/'+entries[0]+'.glb';
    await native.route(otherAsset,route=>route.fulfill({status:503,body:'controlled missing asset'}),{times:1});
    await native.locator('#scheme').selectOption(entries[0]);
    await text(native,'#status','方案读取失败');
    check((await modelState()).revision===entries[1],'failed replacement retains previous scene');
    await native.locator('#scheme').selectOption(entries[0]);
    await native.waitForFunction(rev=>window.spacebuilderDelivery.data.revision===rev,entries[0]);
    await native.locator('#view').selectOption('plan');
    check(await native.getByRole('img',{name:'C1 房间平面，单位米'}).isVisible(),'real C1 boundary renders as plan');
    await native.locator('#room').selectOption('room-a');
    check(await native.locator('#plan polygon.active').count()===1,'room selection highlights the bound plan polygon');
    await shot(native,'native-plan');
    await native.locator('#view').selectOption('tour');
    await text(native,'#station','1/2');
    await native.locator('#canvas').press('ArrowRight');
    await text(native,'#station','2/2');
    check(await native.locator('#next').isDisabled(),'tour follows approved positions and stops at endpoint');
    await native.locator('#view').selectOption('perspective');
    await native.getByRole('button',{name:/暖白织物台灯/}).click();
    await native.locator('#feedback-panel summary').click();
    await native.locator('#feedback-colour').fill('#846bc2');
    const feedback=await download(native,'#feedback','preview-feedback.json');
    const proposal=JSON.parse(await fs.readFile(appliedFeedback||feedback,'utf8'));
    check(proposal.base_revision===entries[0]&&proposal.operations[0].instance_id==='trial-lamp-01',
      'downloaded feedback is bound to the exact editable instance and successful source');
    const captured=await download(native,'#capture','native-view-download.png');
    check((await fs.stat(captured)).size>1000,'actual canvas screenshot downloads');
    await native.waitForFunction(()=>!!document.getElementById('resources').dataset.frameMs);
    timings.native=await native.locator('#resources').evaluate(el=>({...el.dataset}));
    await native.close();

    editor=await open(new URL('../edit/',workbench.url()).href);
    await editor.locator('#preview-link').waitFor({state:'visible'});
    if(!appliedFeedback){
      await editor.locator('#feedback-file').setInputFiles(feedback);
      await text(editor,'#status','反馈已保存为草稿');
      await editor.getByRole('button',{name:'预检所选变更'}).click();
      await text(editor,'#status','真实原生预检完成');
      await text(editor,'#diff','颜色');
      await shot(editor,'native-feedback-diff');
      await editor.getByRole('button',{name:'应用已预检的所选变更'}).click();
      await text(editor,'#status','已应用并回载真实新源');
    }
    const confirmed=await editor.evaluate(()=>window.spacebuilderViewer.data);
    const lamp=confirmed.instances.find(row=>row.instance_id==='trial-lamp-01');
    const command=proposal.operations[0];
    check(confirmed.revision!==entries[0]&&lamp.instance_revision.includes('.edit-'),
      'applying feedback yields a new native instance revision');
    check(lamp.colours.find(value=>value.key===command.material_key).rgba.every
      ((value,i)=>Math.abs(value-command.rgba[i])<1e-6),'actual saved and reopened colour matches feedback');
    await editor.locator('#feedback-file').setInputFiles(appliedFeedback||feedback);
    await text(editor,'#status','反馈源版本已过期');
    check((await editor.locator('#change-list').innerText()).includes('没有待应用修改'),'old feedback retains the successful version and draft');
    await editor.close();

    await workbench.reload({waitUntil:'domcontentloaded'});
    const card=workbench.locator('section').filter({has:workbench.locator(comparison)});
    if(!await workbench.locator('a[href^="packages/model-"]').count()){
      const response=workbench.waitForResponse(response=>response.url().endsWith('/deliveries/publish'));
      await card.getByRole('button',{name:'构建当前版预览'}).click();
      assert.equal((await response).status(),303);
    }
    await workbench.locator('a[href^="packages/model-"]').waitFor();
    const latestURL=await workbench.locator('a[href^="packages/model-"]').evaluate(a=>a.href);
    native=await open(latestURL);
    await waitScene(native);
    check((await modelState()).revision===confirmed.revision,'W5 package opens the actual applied GLB');
    await shot(native,'native-applied');
    await native.close();

    atlas=await open(packageURL('atlas-starry-night'));
    await waitScene(atlas);
    check((await atlas.title()).includes('Atlas 成果浏览'),'independent Atlas page opens');
    check(await atlas.locator('#cameras details').count()===8,'8 registered camera records are visible');
    await atlas.locator('#cameras summary').first().click();
    await atlas.waitForFunction(()=>document.querySelector('#cameras img').naturalWidth>0);
    check(await atlas.getByRole('link',{name:'线性深度 EXR'}).first().isVisible(),'relative RGBD sidecars are available');
    await atlas.locator('#mode').selectOption('spz');
    await text(atlas,'#status','已读取 SPZ 空间');
    await atlas.waitForTimeout(1500);
    await shot(atlas,'atlas-spz');
    check((await atlas.locator('#status').innerText()).includes('2,000,000'),'real 2M SPZ is decoded and shown');
    await atlas.locator('#mode').selectOption('glb');
    await text(atlas,'#status','已读取 GLB 网格');
    await shot(atlas,'atlas-glb');
    await atlas.locator('#mode').selectOption('video');
    await atlas.locator('video').evaluate(async video=>{video.muted=true;await video.play();});
    await atlas.waitForFunction(()=>document.querySelector('video').currentTime>.18);
    const duration=await atlas.locator('video').evaluate(video=>{video.pause();return video.duration;});
    check(Math.abs(duration-38.083333)<.06,'browser decodes and plays the actual archived MP4');
    await shot(atlas,'atlas-video');
    await atlas.reload({waitUntil:'domcontentloaded'});
    await text(atlas,'#status','已打开归档 MP4');
    check(await atlas.locator('#mode').inputValue()==='video','Atlas mode restores on reopen');
    await atlas.close();

    await workbench.getByText('导入已有 Atlas 文件',{exact:true}).click();
    await workbench.getByText('配置可选的 Atlas 命令行',{exact:true}).click();
    await text(workbench,'p','worldlabs auth login');
    check(await workbench.getByRole('link',{name:'Atlas 官方安装说明'}).isVisible(),'optional setup guidance is available');
    await workbench.locator('input[name="entry"]:visible').fill('atlas-imported');
    await workbench.locator('input[name="title"]').fill('广州马场 · 本地导入验收');
    await workbench.locator('input[name="version"]').fill('Hermes SPZ only');
    await workbench.locator('input[name="spz"]').fill('incoming/hall.spz');
    await workbench.getByRole('button',{name:'导入为本地交付包'}).click();
    await workbench.locator('a[href="packages/atlas-imported/"]').waitFor();
    check(await workbench.getByText('广州马场 · 本地导入验收',{exact:true}).isVisible(),'real workbench form imports an existing user file');
    hall=await open(packageURL('atlas-imported'));
    await text(hall,'#status','已读取 SPZ 空间');
    await text(hall,'#artifacts','GLB 网格 · 未提供');
    check(await hall.locator('#mode option').count()===1,'SPZ-only delivery works with missing GLB and credentials absent from package');
    await hall.waitForTimeout(1500);
    await shot(hall,'atlas-spz-only');
    await hall.close();
    const mobile=await context.newPage({viewport:{width:420,height:800}});
    await mobile.setViewportSize({width:420,height:800});
    await mobile.goto(latestURL,{waitUntil:'domcontentloaded'});
    await waitScene(mobile);
    check(await mobile.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'narrow layout fits 420 px');
    await shot(mobile,'native-narrow');
    check(!diagnostics.some(row=>row[0]==='pageerror'||row[0]==='blocked outbound'),'no page exceptions or outbound requests');
  } finally {
    await fs.writeFile(path.join(output,'browser.json'),JSON.stringify({checks,diagnostics,timings},null,2)+'\n');
    await browser.close();
  }
  console.log(`${checks.length} actual Chromium checks passed`);
}

main().catch(error=>{console.error(error);process.exitCode=1;});
