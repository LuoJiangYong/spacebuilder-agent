import { recording } from './offline.js';
import { requestPage as fetch } from './offline.js';
// Same scene renderer and instance IDs, with immutable geometry from the selected revision.
export function exampleView(data) {
  const view = data.example, models = {}, changes = new Map();
  const baseline = data.revision + '.base';
  let base = location.hash === '#base';
  try {
    base ||= JSON.parse(decodeURIComponent(location.hash.slice(1))).revision === baseline;
  } catch {}
  if (location.hash === '#base') history.replaceState(null, '', location.pathname);
  if (base) data.revision = baseline;
  const original = new Map(structuredClone(data.rows).map(row => [row.id,row]));
  for (const item of view.objects) {
    const row = data.rows.find(r => r.id === item.id), source = original.get(item.source);
    if (base) continue;
    const {placement, bounds} = view.measured[item.id];
    Object.assign(row, {placement, bounds, fit:source.fit, normalization:source.normalization, model:item.sha});
    models[item.sha] = item.sha;
    changes.set(item.id, item);
  }
  const title = base ? '底版对照' : '示例合版';
  function mount({button, node, show, modal, names, byID, select}) {
    const entry = document.getElementById('quality');
    document.querySelector('#project + .tag').textContent = title + ' · 只读';
    entry.textContent = '底版质量';
    const showcase = () => location.assign(recording.gallery+'/');
    const label = id => names.get(byID.get(id)) || id;
    function locate(id) {
      modal.close();
      select(byID.get(id));
    }
    function section(heading) {
      const el = node('section');
      el.append(node('h3',heading));
      return el;
    }
    async function edits() {
      const list = node('div', '正在核对工作文件，请稍候…');
      show('工作副本', node('p','显示相对初始示例的原生参数差异。浏览视图与拍摄成果仍对应初始版本。'), list);
      try {
        const response = await fetch('example-edits', {cache:'no-store'});
        const items = await response.json();
        list.replaceChildren();
        if (!items.length) list.textContent = '尚无副本。请在本地启动菜单选择另存编辑。';
        for (const item of items) {
          const box = section(item.name);
          box.classList.add('exampleEdit');
          const ok = item.state === 'checked';
          box.append(node('p', ok ? '已核对 · '+item.sha.slice(0,12)+' · '+item.changes.length+' 项差异'
            : item.state === 'draft' ? '待保存或核对' : '文件变化或记录不符，请保留现场'));
          if (ok) for (const change of item.changes) {
            const fmt = v => JSON.stringify(v, (_,v) => typeof v === 'number' ? +v.toFixed(5) : v);
            const field = ({sb_diameter:'直径（相对单位）', sb_height:'总高（相对单位）',
              'SpaceBuilder · 单件色调/Color2':'单件贴图色调（线性 RGBA）',
              '位置':'局部位置（XYZ）','旋转':'欧拉角（弧度）'})[change.field] || change.field;
            const line = node('details');
            line.append(node('summary',change.target.split('/').slice(1).join('/')+' · '+field),
              node('small',change.field+'　'+JSON.stringify(change.before)+' → '+JSON.stringify(change.after)));
            box.append(line, node('p',fmt(change.before)+' → '+fmt(change.after)));
          }
          list.append(box);
        }
      } catch {list.textContent = '无法核对工作副本，关闭后重试。';}
    }
    function open() {
      const changed = section('合版中的变更 · '+view.objects.length+' 件'),
        historyList = node('details');
      historyList.append(node('summary','独立方案记录 · '+view.cases.length+' 组对照'));
      const transform = v => v ? ['偏移 ('+v.x+', '+v.y+') mm', v.angle != null && '转动 '+v.angle+'°',
        v.tint && '色调 '+v.tint].filter(Boolean).join('　') : '';
      for (const item of view.cases) historyList.append(node('p',item.a+' → '+item.b+'　'+label(item.id)+' · '+item.revision+'　'+transform(item.values)));
      for (const item of view.objects) {
        const summary = item.id !== item.source ? '替换为 '+label(item.source)
          : item.id === view.manual?.id ? '手改另存' : '单件调整';
        const values = item.id === view.manual?.id ? view.manual : view.choices.find(c => c.id === item.id)?.values;
        changed.append(button(label(item.id)+'　'+summary+' ↗',()=>locate(item.id),'issue'),node('p',transform(values)));
      }
      show('本地示例 · '+title,
        node('p','合版 '+view.selection.revision+' · '+(view.adoption==='pending'?'待确认':view.adoption)+
          '。质量、校准、素材与独立方案沿用底版记录。'),
        button(base?'查看示例合版':'切换到底版对照',()=>{
          history.replaceState(null,'',location.pathname+(base?'?view=merged':''));
          location.reload();
        },'primary'), changed, historyList,
        node('div','可回看独立工作副本已核过的参数差异。此处不能修改原生工程。','notice'),
        button('查看工作副本与参数差异',edits,'active'),button('打开合版图集与漫游 ↗',showcase));
    }
    const scene = button(title+'与手改',open,'primary'), media = button('图集与漫游 ↗',showcase);
    scene.id='exampleScene';
    media.id='exampleShow';
    entry.before(scene, media);
  }
  return {mount, changes, models, resource:key => view.models[key] || 'media/'+key};
}
