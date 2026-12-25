'use strict';
const el = id => document.getElementById(id);
const policies = [['phase-aware',3000,'按阶段回收 · 3 s'], ['reject',3000,'满载拒绝 · 3 s'], ['reject',60,'满载拒绝 · 60 ms']];
let planned, row, position;
const group = (p,limit) => timingData.filter(r => r.policy===p && r.body_ms===limit && r.planned_ms===planned);

function showEvent(n) {
  position = Math.max(1, Math.min(n, row.events.length));
  const log = el('log');
  log.replaceChildren();
  for (const [line, us, tid, detail] of row.events.slice(0,position)) {
    const text = document.createElement('div');
    text.textContent = '#'+String(line).padEnd(4)+String(us).padStart(7)+' μs  '+tid+'  '+detail;
    log.append(text);
  }
  const end = position === row.events.length;
  el('prev').disabled = position===1;
  el('next').disabled = el('all').disabled = end;
  el('step').textContent = position+' / '+row.events.length;
  el('verdict').textContent = end ? '旧请求'+(row.slow_ok?'成功':'失败')+'，新请求'+(row.new_ok?'成功':'失败') : '';
}
function chooseTrial() {
  row = timingData.find(x => x.trial===Number(el('trial').value));
  const stem = 'trial-'+String(row.trial).padStart(3,'0');
  el('source').textContent = stem+'.csv　行号 / 时间 / 任务 / 事件';
  el('clock').textContent = stem+'.json　旧端补发 '+row.slow_ms+' ms，新端连接 '+row.new_ms+' ms。';
  showEvent(1);
}
function selectGroup(preferred) {
  const [p,limit] = policies[Number(el('policy').value)];
  const rows = group(p,limit);
  el('trial').replaceChildren(...rows.map(r => new Option('第 '+r.block+' 轮 · #'+r.trial,r.trial)));
  el('trial').value = String(preferred || rows[0].trial);
  chooseTrial();
}
function chooseTime(ms, preferred) {
  planned = ms;
  for (const b of el('times').children) b.setAttribute('aria-pressed', String(Number(b.value)===ms));
  el('summary').textContent = '计划连接时刻 '+ms+' ms　/　每种策略 10 次';
  el('counts').replaceChildren();
  for (const [p,limit,name] of policies) {
    const rows = group(p,limit);
    const tr = el('counts').insertRow();
    tr.insertCell().textContent = name;
    for (const metric of [r=>r.slow_ok, r=>r.new_ok, r=>r.new_ok && r.slow_ok]) {
      const n = rows.filter(metric).length;
      const cell = tr.insertCell();
      cell.textContent = n+' / '+rows.length;
      const bar = document.createElement('span');
      const fill = document.createElement('i');
      fill.style.width = 100*n/rows.length+'%';
      bar.append(fill);
      cell.append(bar);
    }
  }
  selectGroup(preferred);
}
function example(id) {
  const r = timingData.find(x=>x.trial===id);
  el('policy').value = String(policies.findIndex(([p,m])=>p===r.policy && m===r.body_ms));
  chooseTime(r.planned_ms,id);
  showEvent(row.events.length);
}
for (const ms of [150,340,350,360,550]) {
  const b = document.createElement('button');
  b.value = ms;
  b.textContent = ms+' ms';
  b.onclick = () => chooseTime(ms);
  el('times').append(b);
}
policies.forEach((p,i)=>el('policy').add(new Option(p[2],i)));
el('policy').onchange = () => selectGroup();
el('trial').onchange = chooseTrial;
el('prev').onclick = () => showEvent(position-1);
el('next').onclick = () => showEvent(position+1);
el('all').onclick = () => showEvent(row.events.length);
for (const b of document.querySelectorAll('[data-id]')) b.onclick = () => example(Number(b.dataset.id));
example(29);
