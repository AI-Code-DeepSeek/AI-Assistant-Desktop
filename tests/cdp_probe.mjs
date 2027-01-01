// Nova UI 自检脚本：用 Edge 无头 + CDP 打开页面、模拟交互、截图并收集 JS 报错
// 用法：node tests/cdp_probe.mjs <url> <outDir> <scenario>
// scenario: review（总览+设置+工具卡展开+灯箱） | send（发送一条消息并等待完成） | approval | stop
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';

const [, , url, outDir, scenario = 'review'] = process.argv;
if (!url || !outDir) { console.error('usage: node cdp_probe.mjs <url> <outDir> <scenario>'); process.exit(2); }
fs.mkdirSync(outDir, { recursive: true });

const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const CDP_PORT = 9333;
const profile = path.join(outDir, '_edge_cdp_profile');
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const edge = spawn(EDGE, [
  '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
  `--remote-debugging-port=${CDP_PORT}`, `--user-data-dir=${profile}`,
  '--window-size=1440,900', 'about:blank',
], { stdio: 'ignore' });

const consoleErrors = [];
const jsErrors = [];
let ws, msgId = 0;
const pending = new Map();

async function connect() {
  let target = null;
  for (let i = 0; i < 60 && !target; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${CDP_PORT}/json/list`)).json();
      target = list.find((t) => t.type === 'page');
    } catch (e) { /* retry */ }
    if (!target) await sleep(200);
  }
  if (!target) throw new Error('无法连接 Edge CDP');
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.addEventListener('open', res); ws.addEventListener('error', rej); });
  ws.addEventListener('message', (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id && pending.has(m.id)) {
      const { res, rej } = pending.get(m.id);
      pending.delete(m.id);
      m.error ? rej(new Error(m.error.message)) : res(m.result);
    } else if (m.method === 'Runtime.exceptionThrown') {
      jsErrors.push(m.params.exceptionDetails.text + ' ' + (m.params.exceptionDetails.exception?.description || ''));
    } else if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') {
      consoleErrors.push(m.params.args.map((a) => a.value ?? a.description ?? '').join(' '));
    } else if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') {
      consoleErrors.push(m.params.entry.text + ' ' + (m.params.entry.url || ''));
    }
  });
}

const send = (method, params = {}) => new Promise((res, rej) => {
  const id = ++msgId;
  pending.set(id, { res, rej });
  ws.send(JSON.stringify({ id, method, params }));
});

async function evaljs(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw new Error('JS 异常: ' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
  return r.result.value;
}

async function shot(name) {
  const r = await send('Page.captureScreenshot', { format: 'png' });
  const file = path.join(outDir, name);
  fs.writeFileSync(file, Buffer.from(r.data, 'base64'));
  console.log('SHOT', file, fs.statSync(file).size);
}

async function waitFor(expr, timeout = 15000, label = expr) {
  const t0 = Date.now();
  while (Date.now() - t0 < timeout) {
    try { if (await evaljs(expr)) return true; } catch (e) { /* retry */ }
    await sleep(150);
  }
  throw new Error('等待超时: ' + label);
}

const click = (sel) => evaljs(`(() => { const el = document.querySelector(${JSON.stringify(sel)}); if (!el) return false; el.click(); return true; })()`);

async function main() {
  await connect();
  await send('Page.enable');
  await send('Runtime.enable');
  await send('Log.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url });
  await sleep(2200);

  const facts = await evaljs(`(() => ({
    title: document.title,
    onboardHidden: document.querySelector('#onboarding').classList.contains('hidden'),
    mainHidden: document.querySelector('#main').classList.contains('hidden'),
    chatTitle: document.querySelector('#chatTitle').textContent,
    model: document.querySelector('#modelSelect').value,
    msgs: document.querySelectorAll('#messages .msg').length,
    tools: document.querySelectorAll('#messages .tool-card').length,
    imgs: Array.from(document.querySelectorAll('#messages img')).map(i => ({src: i.getAttribute('src'), w: i.naturalWidth, h: i.naturalHeight, done: i.complete})),
    sidebarChats: document.querySelectorAll('#chatList .chat-item').length,
    mainClass: document.querySelector('#main').className,
  }))()`);
  console.log('FACTS', JSON.stringify(facts, null, 1));

  if (scenario === 'onboard') {
    await shot('00_onboarding.png');
    await click('#pfTpls [data-tpl="1"]');
    await sleep(300);
    await shot('00b_onboarding_template.png');
  }

  if (scenario === 'review') {
    await shot('01_main.png');
    // 展开第一个工具卡
    const toggled = await click('#messages .tool-card .tool-head');
    console.log('toggle tool:', toggled);
    await sleep(400);
    await shot('02_tool_expanded.png');
    // 点击截图缩略图开灯箱
    const zoomed = await click('#messages .tool-shot img');
    console.log('zoom image:', zoomed);
    await sleep(500);
    await shot('03_lightbox.png');
    await click('#lightboxClose');
    await sleep(300);
    // 打开设置
    await click('#settingsBtn');
    await sleep(600);
    await shot('04_settings_providers.png');
    await click('#addProviderBtn');
    await sleep(600);
    await shot('05_settings_add_provider.png');
    // 模拟快速填入模板
    await click('#pfTpls [data-tpl="1"]');
    await sleep(300);
    await click('.tab[data-tab="advanced"]');
    await sleep(300);
    await shot('06_settings_advanced.png');
    await click('.tab[data-tab="about"]');
    await sleep(300);
    await shot('07_settings_about.png');
    await click('[data-close-modal]');
    await sleep(300);
    // 切换一个权限开关，再切回来
    const before = await evaljs(`document.querySelector('.switch[data-perm="network"]').checked`);
    await click('.switch[data-perm="network"]');
    await sleep(500);
    const after = await evaljs(`document.querySelector('.switch[data-perm="network"]').checked`);
    console.log('perm toggle network:', before, '->', after);
    await click('.switch[data-perm="network"]');
    await sleep(400);
    await shot('07b_after_perm_toggle.png');
    // 响应式：窄屏抽屉
    await send('Emulation.setDeviceMetricsOverride', { width: 980, height: 760, deviceScaleFactor: 1, mobile: false });
    await sleep(500);
    await shot('08_narrow_980.png');
    await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  }

  if (scenario === 'send') {
    const text = process.env.NOVA_PROBE_TEXT || '帮我跑个命令看看环境是否正常';
    await click('#newChatBtn');
    await sleep(500);
    await shot('10_new_chat_hero.png');
    await evaljs(`(() => { const i = document.querySelector('#input'); i.value = ${JSON.stringify(text)}; i.dispatchEvent(new Event('input', {bubbles:true})); })()`);
    await sleep(200);
    await shot('11_typed.png');
    await click('#sendBtn');
    await sleep(700);
    const mid = await evaljs(`({running: !!document.querySelector('#draftMsg'), runPill: !document.querySelector('#runPill').classList.contains('hidden'), stopBtn: document.querySelector('#sendBtn').classList.contains('stop'), draft: (document.querySelector('#draftText')?.textContent || '').slice(0, 80), status: document.querySelector('#runText').textContent})`);
    console.log('MID', JSON.stringify(mid));
    await shot('12_running.png');
    await waitFor(`!document.querySelector('#runPill') || document.querySelector('#runPill').classList.contains('hidden')`, 20000, '运行结束');
    await sleep(800);
    const done = await evaljs(`({msgs: document.querySelectorAll('#messages .msg').length, tools: document.querySelectorAll('#messages .tool-card').length, lastBubble: Array.from(document.querySelectorAll('#messages .msg.assistant .bubble')).slice(-1)[0]?.textContent.slice(0,120), sidebarChats: document.querySelectorAll('#chatList .chat-item').length, title: document.querySelector('#chatTitle').textContent, statCalls: document.querySelector('#statCalls').textContent, statTools: document.querySelector('#statTools').textContent})`);
    console.log('DONE', JSON.stringify(done));
    await shot('13_done.png');
  }

  if (scenario === 'approval') {
    // 打开标题含「审批」的会话，点允许
    const opened = await evaljs(`(() => { const items = Array.from(document.querySelectorAll('#chatList .chat-item')); const it = items.find(x => /审批|APPROVAL/.test(x.textContent)); if (!it) return false; it.click(); return true; })()`);
    console.log('open approval chat:', opened);
    await waitFor(`document.querySelectorAll('.approval-box').length > 0`, 15000, '审批卡片出现');
    await sleep(400);
    await shot('20_approval_waiting.png');
    await click('.approval-box [data-approve]');
    await sleep(400);
    await shot('21_approval_clicked.png');
    await waitFor(`!document.querySelector('#runPill') || document.querySelector('#runPill').classList.contains('hidden')`, 20000, '审批会话结束');
    await sleep(800);
    const res = await evaljs(`({statuses: Array.from(document.querySelectorAll('#messages .tool-status')).map(e=>e.textContent), hasApprovalBox: !!document.querySelector('.approval-box'), last: Array.from(document.querySelectorAll('#messages .msg.assistant .bubble')).slice(-1)[0]?.textContent.slice(0,80)})`);
    console.log('APPROVAL_DONE', JSON.stringify(res));
    await shot('22_approval_done.png');
  }

  if (scenario === 'shot') {
    // 打开含截图的会话，展开工具卡与灯箱
    const opened = await evaljs(`(() => { const items = Array.from(document.querySelectorAll('#chatList .chat-item')); const it = items.find(x => /截图/.test(x.textContent)); if (!it) return false; it.click(); return true; })()`);
    console.log('open shot chat:', opened);
    await sleep(900);
    await click('#messages .tool-card .tool-head');
    await sleep(400);
    await waitFor(`document.querySelectorAll('.tool-shot img').length > 0`, 12000, '截图缩略图');
    await sleep(500);
    await shot('40_shot_chat.png');
    await click('#messages .tool-shot img');
    await sleep(500);
    await shot('41_shot_lightbox.png');
    await click('#lightboxClose');
    await sleep(300);
    const st = await evaljs(`({imgs: Array.from(document.querySelectorAll('.tool-shot img')).map(i => ({w: i.naturalWidth, h: i.naturalHeight, done: i.complete})), lightboxHidden: document.querySelector('#lightbox').classList.contains('hidden')})`);
    console.log('SHOT_DONE', JSON.stringify(st));
  }

  if (scenario === 'stop') {
    await click('#newChatBtn');
    await sleep(400);
    await evaljs(`(() => { const i = document.querySelector('#input'); i.value = 'SLOW 慢一点回答'; i.dispatchEvent(new Event('input', {bubbles:true})); })()`);
    await click('#sendBtn');
    await sleep(1500);
    const mid = await evaljs(`({running: !!document.querySelector('#draftMsg'), draft: (document.querySelector('#draftText')?.textContent || '').slice(0,60)})`);
    console.log('STOP_MID', JSON.stringify(mid));
    await shot('30_streaming.png');
    await click('#sendBtn');
    await sleep(1200);
    await waitFor(`!document.querySelector('#draftMsg')`, 8000, '草稿消失');
    const after = await evaljs(`({last: Array.from(document.querySelectorAll('#messages .msg.assistant .bubble')).slice(-1)[0]?.textContent.slice(0,80), draft: !!document.querySelector('#draftMsg'), runHidden: document.querySelector('#runPill').classList.contains('hidden')})`);
    console.log('STOP_DONE', JSON.stringify(after));
    await shot('31_stopped.png');
  }

  console.log('JS_ERRORS', JSON.stringify(jsErrors));
  console.log('CONSOLE_ERRORS', JSON.stringify(consoleErrors));
}

main().catch((e) => { console.error('PROBE_FAIL', e.message); process.exitCode = 1; }).finally(async () => {
  try { ws && ws.close(); } catch (e) { /* ignore */ }
  try { edge.kill(); } catch (e) { /* ignore */ }
  await sleep(300);
  process.exit(process.exitCode || 0);
});