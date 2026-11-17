// Run the actual isolated W6, with disposable package copies for decisions and drift.
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const crypto = require('node:crypto');
const fs = require('node:fs/promises');
const path = require('node:path');
const readline = require('node:readline');
const [runner, configuration] = process.argv.slice(2);
const {chromium} = require(runner);

async function main() {
  const c = JSON.parse(await fs.readFile(configuration, 'utf8'));
  await fs.mkdir(c.output, {recursive:true});
  const browser = await chromium.launch({headless:true, executablePath:process.env.SB_CHROMIUM || undefined});
  const context = await browser.newContext({viewport:{width:1440,height:900}, acceptDownloads:true});
  const allowed = new Set(), servers = new Set(), checks = [], diagnostics = [];
  const checked = (condition, label) => {assert.ok(condition,label); checks.push(label);};
  await context.route('**/*', route => {
    const url = new URL(route.request().url());
    if (allowed.has(url.origin) || url.protocol === 'data:') return route.continue();
    diagnostics.push(['outbound',url.origin]); return route.abort();
  });

  async function service(script, ...args) {
    const child = spawn(c.python, ['-X','utf8','-u',path.join(c.scripts,script), 'serve', ...args],
      {cwd:c.output, windowsHide:true});
    let errors = '';
    child.stderr.on('data', bytes => {errors += bytes.toString();});
    const stdout = readline.createInterface({input:child.stdout, crlfDelay:Infinity});
    const closed = new Promise(resolve => child.once('close', resolve));
    const app = {stop:async () => {child.kill(); await closed; servers.delete(app);}};
    servers.add(app);
    const output = await new Promise((resolve,reject) => {
      const deadline = setTimeout(() => reject(Error('Server did not start: '+errors)), 20000);
      const finish = handler => value => {clearTimeout(deadline); handler(value);};
      stdout.once('line', finish(resolve));
      child.once('error', finish(reject));
      child.once('close', finish(() => reject(Error('Server exited: '+errors))));
    });
    app.url = output.startsWith('{') ? JSON.parse(output).url : output;
    allowed.add(new URL(app.url).origin);
    return app;
  }

  async function page(url) {
    const tab = await context.newPage();
    tab.on('pageerror', err => diagnostics.push(['pageerror',err.message]));
    await tab.goto(url,{waitUntil:'domcontentloaded'});
    return tab;
  }

  const shot = (tab,name) => tab.screenshot({path:path.join(c.output,name+'.png')});
  const movieReady = tab => tab.getByRole('status').filter({hasText:'已读取实际视频'}).waitFor();
  const movieError = tab => tab.getByRole('status').filter({hasText:'实际视频无法读取'}).waitFor();
  const serveW6 = store => service('workbench.py', c.snapshot, '--project-root',c.project,
    '--edit-store',store,'--blender',c.blender,'--delivery-root',c.deliveries);
  async function workbench(app) {
    const tab = await page(app.url);
    await tab.getByRole('link',{name:'质量与交付',exact:true}).click();
    return [tab,tab.locator('section').filter({has:tab.getByRole('link',{name:'打开原生漫游'})})];
  }
  async function movieURL(card) {
    return card.getByRole('link',{name:'打开原生漫游'}).evaluate(a => a.href);
  }
  const digest = bytes => crypto.createHash('sha256').update(bytes).digest('hex');
  let playback;
  try {
    const first = await serveW6(c.store);
    const [w6,card] = await workbench(first);
    const brief = await card.innerText();
    checked(brief.includes('当前交付来源')&&brief.includes('文件摘要一致'),'W6 reads the current signed artifact');
    checked(brief.includes('640×480')&&brief.includes('144 帧')&&brief.includes('6.000 秒')&&brief.includes('24 fps'),
      'W6 reads actual media dimensions, timing and frame count');
    checked(brief.includes('0.351 米')&&brief.includes('独立重开与全片解码')&&brief.includes('1、72、144'),
      'W6 reads measured route and independent native recheck');
    checked(brief.includes('2 次失败尝试')&&brief.includes('复用 6 个已核验帧段'),'W6 shows actual failure recovery');
    checked(brief.includes('用户采用 · 待确认'),'technical evidence does not adopt the video');
    await shot(w6,'w6');

    const view = await page(await movieURL(card));
    await movieReady(view);
    checked(await view.locator('#samples img').count()===3,'player has first, midpoint and last samples');
    const mediaUrl = new URL('walkthrough.mp4',view.url()).href;
    const range = await view.request.get(mediaUrl,{headers:{Range:'bytes=0-31'}});
    checked(range.status()===206 && (await range.body()).length===32
      && range.headers()['content-range'].startsWith('bytes 0-31/'),'the real media supports byte-range seeking');
    checked((await view.request.get(mediaUrl,{headers:{Range:'bytes=99999999999-'}})).status()===416,'out-of-range request is rejected');
    const facts = await (await view.request.get(new URL('manifest.json',view.url()).href)).json();
    const evidence = await (await view.request.get(new URL('evidence.json',view.url()).href)).json();
    checked(evidence.frames.length===144&&evidence.rechecked_frames.join(',')==='1,72,144','the sealed evidence is readable from W6');
    const [download] = await Promise.all([view.waitForEvent('download'), view.getByRole('link',{name:'下载 MP4'}).click()]);
    const downloaded = path.join(c.output,'downloaded.mp4');
    await download.saveAs(downloaded);
    checked(digest(await fs.readFile(downloaded))===facts.media.sha256,'downloaded MP4 matches the delivery hash');
    await shot(view,'player');

    playback = await view.locator('video').evaluate(async video => {
      const frames = [];
      let handle;
      const track = (_,frame) => {
        frames.push(frame.mediaTime);
        handle = video.requestVideoFrameCallback(track);
      };
      const end = new Promise((resolve,reject) => {
        const timeout = setTimeout(() => reject(Error('Playback did not reach the end')),15000);
        video.addEventListener('ended', () => {clearTimeout(timeout); resolve();}, {once:true});
      });
      handle = video.requestVideoFrameCallback(track);
      await video.play();
      await end;
      video.cancelVideoFrameCallback(handle);
      const q = video.getVideoPlaybackQuality();
      return {frames, end:video.currentTime, duration:video.duration,
        total:q.totalVideoFrames, dropped:q.droppedVideoFrames, ended:video.ended};
    });
    checked(playback.ended&&playback.end===6&&playback.total===144&&playback.dropped===0,
      'Chromium played from start to end without dropping frames');
    const seek = await view.locator('video').evaluate(async video => {
      const moved = new Promise(resolve => video.addEventListener('seeked',resolve,{once:true}));
      video.currentTime = 3.2;
      await moved;
      return [video.currentTime, video.videoWidth,video.videoHeight];
    });
    checked(Math.abs(seek[0]-3.2)<.001&&seek[1]===640&&seek[2]===480,'seek decodes the actual motion after playback');
    await shot(view,'seek');
    await view.setViewportSize({width:420,height:800});
    checked(await view.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'player fits a narrow viewport');
    await shot(view,'mobile');

    await card.getByText('用户采用 · 待确认',{exact:true}).click();
    await card.getByRole('combobox',{name:'决定'}).selectOption('review');
    await card.getByRole('textbox',{name:'采用或复核说明'}).fill('隔离测试接续');
    await card.getByRole('button',{name:'保存用户决定'}).click();
    await card.getByText('用户采用 · 需复核',{exact:true}).waitFor();
    await first.stop();
    const reopened = await serveW6(c.store);
    const [fresh, latest] = await workbench(reopened);
    checked((await latest.innerText()).includes('用户采用 · 需复核'),'disposable test decision persists across real W6 restart');
    await movieReady(await page(await movieURL(latest)));
    checked((await fresh.title()).includes('质量与交付'),'fresh W6 reopens the sealed media');
    await reopened.stop();

    const earlier = await serveW6(c.earlierStore);
    const [earlierPage,oldCard] = await workbench(earlier);
    checked((await oldCard.innerText()).includes('历史来源'),'another actual native revision is historical');
    await movieReady(await page(await movieURL(oldCard)));
    await shot(earlierPage,'historical');
    await earlier.stop();

    const standalone = await service('preview_delivery.py',c.relocated);
    const relocated = await page(standalone.url);
    await movieReady(relocated);
    checked(await relocated.locator('video').isVisible(),'a relocated package opens with its own local player');
    const file = path.join(c.relocated,'walkthrough.mp4');
    const media = await fs.readFile(file);
    const corrupted = Buffer.from(media);
    corrupted[corrupted.length-32] ^= 1;
    try {
      await fs.unlink(file);
      await relocated.getByRole('button',{name:'重新读取'}).click();
      await movieError(relocated);
      checked(await relocated.getByRole('link',{name:'下载 MP4'}).isHidden(),'missing media cannot be played or downloaded');
      await fs.writeFile(file,corrupted);
      await relocated.getByRole('button',{name:'重新读取'}).click();
      await movieError(relocated);
      checked((await relocated.request.get(new URL('walkthrough.mp4',relocated.url()).href)).status()===409,
        'a real damaged media file is rejected by its seal');
    } finally {
      await fs.writeFile(file,media);
    }
    await relocated.getByRole('button',{name:'重新读取'}).click();
    await movieReady(relocated);
    checked(await relocated.getByRole('link',{name:'下载 MP4'}).isVisible(),'a verified restore is playable again');
    checked(!diagnostics.length,'all playback is local and no browser page error occurred');
  } finally {
    await fs.writeFile(path.join(c.output,'browser.json'),JSON.stringify({checks,playback,diagnostics},null,2)+'\n');
    await browser.close();
    for (const app of servers) await app.stop();
  }
  console.log(checks.length+' actual Chromium checks passed');
}

main().catch(error=>{console.error(error); process.exitCode=1;});
