// 动效验证：检查关键动画在跑、鼠标视差生效、点击涟漪出现
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const url = process.argv[2] || 'http://127.0.0.1:8792/';
const outDir = process.argv[3] || '.';
const CDP_PORT = 9334;
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
fs.mkdirSync(outDir, { recursive: true });
const edge = spawn(EDGE, ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', `--remote-debugging-port=${CDP_PORT}`, `--user-data-dir=${path.join(outDir, '_edge_motion_profile')}`, '--window-size=1440,900', 'about:blank'], { stdio: 'ignore' });
let ws, msgId = 0; const pending = new Map(); const jsErrors = [];
async function connect() {
  let target = null;
  for (let i = 0; i < 60 && !target; i++) {
    try { const list = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`)).json(); target = list.find((t) => t.type === 'page'); } catch {}
    if (!target) await sleep(200);
  }
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.addEventListener('open', res); ws.addEventListener('error', rej); });
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) { const { res, rej } = pending.get(m.id); pending.delete(m.id); m.error ? rej(new Error(m.error.message)) : res(m.result); }
    else if (m.method === 'Runtime.exceptionThrown') jsErrors.push(m.params.exceptionDetails.text + ' ' + (m.params.exceptionDetails.exception?.description || ''));
  });
}
const send = (method, params = {}) => new Promise((res, rej) => { const id = ++msgId; pending.set(id, { res, rej }); ws.send(JSON.stringify({ id, method, params })); });
async function evaljs(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error('JS 异常: ' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
  return r.result.value;
}
async function shot(name) { const r = await send('Page.captureScreenshot', { format: 'png' }); fs.writeFileSync(path.join(outDir, name), Buffer.from(r.data, 'base64')); }

async function main() {
  await connect();
  await send('Page.enable'); await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url });
  await sleep(2600);
  const snap = async () => evaljs(`(() => {
    const cs = (sel, pseudo) => getComputedStyle(document.querySelector(sel), pseudo || null);
    const tr = (sel) => cs(sel).transform;
    return {
      w1: tr('.w1'), w2: tr('.w2'), w3: tr('.w3'), w5: tr('.w5'),
      caustic: cs('.c1').transform + ' | op=' + cs('.c1').opacity,
      orb: tr('#main .orb') + ' | radius=' + cs('#main .orb').borderRadius,
      orbRing: cs('#main .orb', '::after').getPropertyValue('--spin') + ' | anim=' + cs('#main .orb', '::after').animationName,
      newChatRing: cs('.new-chat', '::before').getPropertyValue('--spin') + ' | anim=' + cs('.new-chat', '::before').animationName,
      composerSheen: cs('.composer', '::before').backgroundPosition + ' op=' + cs('.composer', '::before').opacity,
      sidebarGlint: cs('.sidebar', '::after').backgroundPosition + ' op=' + cs('.sidebar', '::after').opacity,
      activeRing: cs('.chat-item.active', '::after').getPropertyValue('--spin'),
      draftCount: document.querySelectorAll('#draftMsg').length,
      enterCount: document.querySelectorAll('.enter').length,
    };
  })()`);
  const a = await snap();
  await shot('motion_t0.png');
  await sleep(1500);
  const b = await snap();
  await shot('motion_t1.png');
  // 鼠标视差
  await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 1300, y: 120 });
  await sleep(900);
  const par = await evaljs(`(() => { const bg = document.querySelector('.liquid-bg'); return { mx: bg.style.getPropertyValue('--mx'), my: bg.style.getPropertyValue('--my'), stage: getComputedStyle(document.querySelector('.lb-stage')).transform }; })()`);
  await shot('motion_mouse_right_top.png');
  await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 140, y: 780 });
  await sleep(900);
  const par2 = await evaljs(`(() => { const bg = document.querySelector('.liquid-bg'); return { mx: bg.style.getPropertyValue('--mx'), my: bg.style.getPropertyValue('--my'), stage: getComputedStyle(document.querySelector('.lb-stage')).transform }; })()`);
  await shot('motion_mouse_left_bottom.png');
  // 点击涟漪：在「新建任务」按钮中心派发 pointerdown
  const rect = await evaljs(`(() => { const r = document.querySelector('#newChatBtn').getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; })()`);
  await send('Input.dispatchMouseEvent', { type: 'mousePressed', x: rect.x, y: rect.y, button: 'left', clickCount: 1, pointerType: 'mouse' });
  await sleep(120);
  const ripple = await evaljs(`({ count: document.querySelectorAll('.liquid-ripple').length, rect: (() => { const r = document.querySelector('.liquid-ripple')?.getBoundingClientRect(); return r ? [r.width, r.height] : null; })() })`);
  await shot('motion_ripple.png');
  await send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: rect.x, y: rect.y, button: 'left', clickCount: 1, pointerType: 'mouse' });
  await sleep(900);
  const rippleAfter = await evaljs(`document.querySelectorAll('.liquid-ripple').length`);

  const changed = (k) => a[k] !== b[k];
  console.log('ANIM_CHECK', JSON.stringify({
    w1: changed('w1'), w2: changed('w2'), w3: changed('w3'), w5: changed('w5'), caustic: changed('caustic'), orb: changed('orb'),
    orbRing: changed('orbRing'), newChatRing: changed('newChatRing'), composerSheen: changed('composerSheen'), sidebarGlint: changed('sidebarGlint'), activeRing: changed('activeRing'),
  }));
  console.log('T0', JSON.stringify(a));
  console.log('T1', JSON.stringify(b));
  console.log('PARALLAX', JSON.stringify(par), JSON.stringify(par2));
  console.log('RIPPLE', JSON.stringify(ripple), 'after=', rippleAfter);
  console.log('JS_ERRORS', JSON.stringify(jsErrors));
}
main().catch((e) => { console.error('MOTION_PROBE_FAIL', e.message); process.exitCode = 1; }).finally(async () => { try { ws && ws.close(); } catch {} try { edge.kill(); } catch {} await sleep(300); process.exit(process.exitCode || 0); });