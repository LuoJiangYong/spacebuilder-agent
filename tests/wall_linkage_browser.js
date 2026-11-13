// Playwright CLI run-code. Open the URL printed by wall_browser_server.py first.
async (page) => {
  const checks = [];
  const check = (ok, label) => {
    if (!ok) throw Error(label);
    checks.push(label);
  };
  const button = name => page.getByRole('button', {name, exact: true});
  const status = text => page.getByRole('status').filter({hasText: text}).waitFor({timeout: 90000});
  const state = async () => (await page.request.post(new URL('api/state', page.url()).href, {data: {}})).json();
  const stage = async (wall, role, value) => {
    await page.locator('#wall').selectOption(wall);
    await page.locator('#control').selectOption(role);
    await page.getByLabel('目标值（m）', {exact: true}).fill(String(value));
    await button('加入草稿').click();
  };
  const entry = page.getByRole('link', {name: '直墙联动', exact: true});
  await entry.waitFor();
  await entry.click();
  await status('已读取当前模型与 C1');
  const start = await state();
  check(start.number === 0 && Math.abs(start.room.geometry.clear.x - 4) < 1e-7, 'bound task opens initial room');
  check(await page.getByRole('img', {name: /房间内边界/}).isVisible(), 'room schematic is visible');
  check(await page.locator('#original').textContent() === '4.1', 'original numeric value and metres are visible');

  await stage('south-wall', 'end', 4.6);
  await stage('south-wall', 'line', .05);
  await stage('east-wall', 'thickness', .24);
  await stage('south-wall', 'height', 3);
  await stage('west-wall', 'height', 3.1);
  await button('保存草稿').click();
  await status('草稿已保存');
  await page.reload();
  await status('已读取当前模型与 C1');
  const all = await state();
  check(all.draft.operations.length === 5, 'reload restores five saved operations');
  await page.getByRole('checkbox', {name: /西墙 · 高度/}).uncheck();
  await button('预检所选').click();
  await status('所选差异已预检');
  const diff = await page.locator('#result-body').innerText();
  check(diff.includes('4.48 × 1.85') && diff.includes('门洞') && diff.includes('窗洞') && diff.includes('楼板'),
    'preview shows linked walls, openings, slab and clear dimensions');
  check(diff.includes('south-support') && diff.includes('f5-panel-01') && diff.includes('wall-contact') && diff.includes('待确认'),
    'preview traces C2/C3, support and prior checks');
  await page.getByRole('checkbox', {name: /西墙 · 高度/}).check();
  check(await button('应用所选到新副本').isDisabled(), 'changed selection invalidates preview');
  await page.getByRole('checkbox', {name: /西墙 · 高度/}).uncheck();
  await button('预检所选').click();
  await status('所选差异已预检');
  await button('应用所选到新副本').click();
  // The development verifier runs the actual Blender executable against an absent path on the first reopen.
  await status('Native operation failed');
  const failed = await state();
  check(failed.revision === all.revision && failed.draft.digest === all.draft.digest, 'real failed whole group preserves source and draft');
  check(await button('恢复原操作').isVisible(), 'same operation can be recovered from the page');
  await button('恢复原操作').click();
  await status('已应用并回读实际新副本');
  const after = await state();
  check(after.number === 1 && after.applied.selected.length === 4, 'one new version with four selected changes');
  check(after.draft.operations.length === 1 && after.draft.operations[0].element_id === 'west-wall',
    'unselected operation remains in saved draft');
  check(after.walls.find(w => w.element_id === 'west-wall').controls.height.value === 2.8, 'unselected height remains original');
  check(after.verification.corners.length === 4 && after.verification.openings.length === 2 && after.verification.wall_floor.length === 4,
    'browser reads actual reopened installation evidence');
  check(await page.locator('#model-sha').textContent() === after.model_sha256 &&
    (await page.locator('#model-path').textContent()).endsWith('room.blend'), 'page binds actual model filename and hash');
  const operation = after.operations.find(o => o.status === 'applied');
  const replay = await page.request.post(new URL('api/apply', page.url()).href, {
    data: {request: operation.request, preview_digest: operation.preview_digest},
  });
  check(replay.ok() && (await replay.json()).replayed && (await state()).number === 1, 'identical operation replays without a second version');
  await page.screenshot({path: 'browser-applied.png', fullPage: true});
  await page.setViewportSize({width: 390, height: 844});
  await page.emulateMedia({forcedColors: 'active'});
  check(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), '390px high-contrast layout has no whole-page overflow');
  await page.screenshot({path: 'browser-mobile.png', fullPage: true});
  return {passed: checks.length, checks, revision: after.revision, model: after.model};
}
