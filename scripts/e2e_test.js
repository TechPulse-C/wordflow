/* Minimal Chrome DevTools Protocol e2e test for cet4-wordflow.html (no external deps). */
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');
const os = require('os');
const { pathToFileURL } = require('url');

const ROOT = path.resolve(__dirname, '..');
const HTML = path.join(ROOT, 'cet4-wordflow.html');
const EDGE = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const PORT = 9333;
const PROFILE = path.join(ROOT, 'data', '_edge_profile');
const SHOTS = path.join(ROOT, 'data', '_shots');
fs.mkdirSync(SHOTS, { recursive: true });
try { fs.rmSync(PROFILE, { recursive: true, force: true }); } catch (e) {}

const sleep = ms => new Promise(r => setTimeout(r, ms));
let passed = 0, failed = 0;
function check(name, cond, extra = '') {
  if (cond) { passed++; console.log('  ok  -', name); }
  else { failed++; console.log('  FAIL-', name, extra); }
}

async function main() {
  const args = [
    '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check',
    '--disable-extensions', '--disable-background-networking', '--mute-audio',
    `--remote-debugging-port=${PORT}`, `--user-data-dir=${PROFILE}`,
    '--window-size=1440,1000', 'about:blank'
  ];
  const proc = spawn(EDGE, args, { stdio: 'ignore' });
  let targets = null;
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${PORT}/json/list`);
      targets = await res.json();
      if (targets.some(t => t.type === 'page')) break;
    } catch (e) {}
    await sleep(250);
  }
  if (!targets) throw new Error('Edge debugging port did not start');
  const page = targets.find(t => t.type === 'page');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  let msgId = 0;
  const pending = new Map();
  const exceptions = [];
  const consoleErrors = [];
  const listeners = [];
  ws.onmessage = ev => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id); pending.delete(msg.id);
      if (msg.error) reject(new Error(JSON.stringify(msg.error))); else resolve(msg.result);
    } else if (msg.method === 'Runtime.exceptionThrown') {
      exceptions.push(msg.params.exceptionDetails.exception?.description || msg.params.exceptionDetails.text);
    } else if (msg.method === 'Runtime.consoleAPICalled' && msg.params.type === 'error') {
      consoleErrors.push(msg.params.args.map(a => a.value || a.description).join(' '));
    } else if (msg.method === 'Log.entryAdded' && msg.params.entry.level === 'error') {
      consoleErrors.push('[log] ' + msg.params.entry.text + ' ' + (msg.params.entry.url || ''));
    }
    listeners.forEach(fn => fn(msg));
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++msgId; pending.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params }));
  });
  const evaluate = async (expression) => {
    const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true, userGesture: true });
    if (r.exceptionDetails) throw new Error('eval error: ' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
    return r.result.value;
  };
  const waitFor = async (expr, timeout = 5000) => {
    const t0 = Date.now();
    while (Date.now() - t0 < timeout) {
      if (await evaluate(expr)) return true;
      await sleep(120);
    }
    return false;
  };
  const shot = async (name) => {
    const r = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
    fs.writeFileSync(path.join(SHOTS, name + '.png'), Buffer.from(r.data, 'base64'));
    console.log('  shot-', name);
  };
  const key = async (key, code, vk) => {
    await send('Input.dispatchKeyEvent', { type: 'keyDown', key, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk });
    await send('Input.dispatchKeyEvent', { type: 'keyUp', key, code, windowsVirtualKeyCode: vk, nativeVirtualKeyCode: vk });
    await sleep(140);
  };
  const pressEnter = () => key('Enter', 'Enter', 13);
  const pressEsc = () => key('Escape', 'Escape', 27);
  const pressSpace = () => key(' ', 'Space', 32);

  await send('Runtime.enable'); await send('Page.enable'); await send('Log.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });

  console.log('1. Load & dataset');
  await send('Page.navigate', { url: pathToFileURL(HTML).href });
  await sleep(1700);
  check('title contains 词境', (await evaluate('document.title')).includes('词境'));
  check('dataset has 17,870 words across 7 books', await evaluate('WORDS.length === 17870 && META.books.length === 7'));
  check('all 17,870 have examples & defs', await evaluate('WORDS.every(w=>w.ex && w.def && w.cn !== undefined)'));
  check('405 exam sentences have no translation (UI fallback handles)', (await evaluate('WORDS.filter(w=>!w.cn).length')) === 405);
  check('guide auto-opens on first run', await waitFor('!!document.querySelector(".guide-modal")', 2500));
  await shot('01_guide');

  console.log('2. Guide flow');
  await evaluate('document.querySelector(\'[data-action="guide-next"]\').click()');
  await sleep(250);
  check('guide step 2 shows clickable demo sentence', await evaluate('document.querySelectorAll(".demo-sentence .tok").length >= 6'));
  await shot('02_guide_demo');
  await evaluate('document.querySelector(".demo-sentence .tok").click()');
  await sleep(250);
  check('token popover opens inside guide', await evaluate('!!document.querySelector("#tokenPopover")'));
  await pressEsc();
  check('Esc closes popover but keeps guide', await evaluate('!document.querySelector("#tokenPopover") && !!document.querySelector(".guide-modal")'));
  await evaluate('document.querySelector(\'[data-action="guide-next"]\').click()');
  await sleep(200);
  await evaluate('document.querySelector(\'[data-action="guide-finish"]\').click()');
  await sleep(350);
  check('guide closed and persisted', await evaluate('!document.querySelector(".guide-modal") && JSON.parse(localStorage.getItem("cet4_wordflow_v1")).settings.guideSeen === true'));
  await shot('03_today');

  console.log('3. Today page token hover/click');
  check('today word card & tokens', await evaluate('!!document.querySelector(".wc-word") && document.querySelectorAll(".word-card .example-en .tok").length >= 6'));
  const pop = await evaluate(`(() => { const t = document.querySelector('.word-card .example-en .tok'); t.click(); const p = document.querySelector('#tokenPopover'); if(!p) return null; const r = p.getBoundingClientRect(); return {text:p.innerText.slice(0,120), left:r.left, top:r.top, right:r.right, bottom:r.bottom, vw:innerWidth, vh:innerHeight}; })()`);
  check('popover visible near token within viewport', !!pop && pop.left >= 0 && pop.right <= pop.vw + 1 && pop.top >= 0 && pop.bottom <= pop.vh + 1, JSON.stringify(pop));
  check('popover has definition + badge + phonetic', !!pop && /本词库|四级词|六级词|基础词|拓展词/.test(pop.text), pop && pop.text);
  await sleep(280);
  await shot('04_today_popover');
  await evaluate('document.body.click()');
  check('outside click closes popover', await evaluate('!document.querySelector("#tokenPopover")'));
  check('CSS hover rule exists', await evaluate('Array.from(document.styleSheets).some(ss=>{try{return Array.from(ss.cssRules).some(r=>r.selectorText && r.selectorText.includes(".tok:hover"));}catch(e){return false;}})'));
  // hover visual test: move mouse over a token, check computed style changes
  const rect = await evaluate(`(() => { const t = document.querySelector('.word-card .example-en .tok'); const r = t.getBoundingClientRect(); return {x:r.left+r.width/2,y:r.top+r.height/2}; })()`);
  await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: rect.x, y: rect.y });
  await sleep(220);
  const hoverBg = await evaluate(`getComputedStyle(document.querySelector('.word-card .example-en .tok:hover')).backgroundColor`);
  check('token highlights on hover', hoverBg && hoverBg !== 'rgba(0, 0, 0, 0)', hoverBg);
  await send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 5, y: 5 });

  console.log('4. Library search, drawer, favorite, pagination');
  await evaluate('go("library")'); await sleep(350);
  check('library renders 24 cards', await evaluate('document.querySelectorAll(".lib-card").length') === 24);
  await evaluate(`(() => { const i = document.querySelector('#libSearch'); i.value = 'trend'; i.dispatchEvent(new Event('input', {bubbles:true})); })()`);
  await sleep(200);
  check('search "trend" finds it', await evaluate('document.querySelectorAll(".lib-card").length') === 1 && await evaluate('document.querySelector(".lib-word").textContent') === 'trend');
  await evaluate('document.querySelector(".lib-card").click()'); await sleep(300);
  check('drawer opens with word & clickable sentence', await evaluate('document.querySelector(".drawer-word")?.textContent === "trend" && document.querySelectorAll(".drawer .example-en .tok").length >= 6'));
  await shot('05_library_drawer');
  await evaluate('document.querySelector(".drawer .example-en .tok").click()'); await sleep(220);
  check('popover works inside drawer', await evaluate('!!document.querySelector("#tokenPopover")'));
  await pressEsc(); await sleep(150);
  check('first Esc closes popover, drawer remains', await evaluate('!document.querySelector("#tokenPopover") && !!document.querySelector(".drawer")'));
  await pressEsc(); await sleep(200);
  check('second Esc closes drawer', await evaluate('!document.querySelector(".drawer")'));
  await evaluate(`(() => { const i = document.querySelector('#libSearch'); i.value = '趋势'; i.dispatchEvent(new Event('input', {bubbles:true})); })()`);
  await sleep(200);
  check('Chinese definition search works', await evaluate('document.querySelectorAll(".lib-card").length >= 1 && Array.from(document.querySelectorAll(".lib-def")).some(e=>e.textContent.includes("趋势"))'));
  await evaluate(`(() => { const i = document.querySelector('#libSearch'); i.value = ''; i.dispatchEvent(new Event('input', {bubbles:true})); })()`);
  await sleep(150);
  await evaluate('document.querySelector(\'.lib-card [data-action="fav"]\').click()'); await sleep(220);
  check('favorite from card persists', await evaluate('Object.values(state.progress).filter(p=>p.fav).length === 1'));
  await evaluate('document.querySelector(\'[data-action="lib-filter"][data-f="fav"]\').click()'); await sleep(220);
  check('fav filter shows 1 card', await evaluate('document.querySelectorAll(".lib-card").length') === 1);
  await evaluate('document.querySelector(\'[data-action="lib-filter"][data-f="all"]\').click()'); await sleep(220);
  await evaluate('document.querySelector(\'[data-action="lib-page"][data-p="2"]\').click()'); await sleep(220);
  check('pagination reaches page 2', await evaluate('document.querySelector(".lib-meta").textContent.includes("第 2 /")'));
  await evaluate('go("today")'); await sleep(250);

  console.log('5. Study session (new words) + token lookup + keyboard');
  await evaluate('document.querySelector(\'[data-action="start-new"]\').click()'); await sleep(400);
  check('session overlay opens with new word', await evaluate('!!document.querySelector(".session-overlay") && document.querySelector(".mode-pill").textContent.includes("新词")'));
  check('session shows defs immediately in new mode', await evaluate('!!document.querySelector(".session-defs") && !document.querySelector(".def-locked")'));
  check('session example has clickable tokens', await evaluate('document.querySelectorAll(".session-card .example-en .tok").length >= 5'));
  await shot('06_session_new');
  await evaluate('document.querySelector(".session-card .example-en .tok").click()'); await sleep(220);
  check('token popover above session overlay', await evaluate('!!document.querySelector("#tokenPopover") && getComputedStyle(document.querySelector("#tokenPopover")).zIndex === "400"'));
  await shot('07_session_popover');
  await pressEsc(); await sleep(150);
  check('Esc closes popover, session stays', await evaluate('!document.querySelector("#tokenPopover") && !!document.querySelector(".session-overlay")'));
  await evaluate('document.querySelector(\'.rate-btn[data-r="3"]\').click()'); await sleep(350);
  check('rating advances to next card', await evaluate('session.idx === 1 && document.querySelector(".session-progress-text").textContent.includes("2 /")'));
  check('progress saved for first word', await evaluate('Object.values(state.progress).filter(p=>p.l).length === 1 && peekDaily().new === 1'));
  // favorite via shortcut F
  await key('f', 'KeyF', 70);
  check('F shortcut favorites current word', await evaluate('isFav(session.items[1].word.wl)'));
  await evaluate('document.querySelector(\'[data-action="exit-session"]\').click()'); await sleep(300);
  check('exit session returns to page', await evaluate('!document.querySelector(".session-overlay") && !!document.querySelector(".hero")'));

  console.log('6. Review session (hidden answer + Space reveal)');
  await evaluate(`(() => { const now = Date.now(); state.progress['trend'] = {s:2,d:now-60000,l:now-2*86400000,r:2,w:0,fav:0,first:now-5*86400000}; state.progress['analysis'] = {s:1,d:now-120000,l:now-86400000,r:1,w:1,fav:0,first:now-3*86400000}; save(); go('review'); })()`);
  await sleep(400);
  check('review page lists due rows', await evaluate('document.querySelectorAll(".due-row").length >= 2'));
  await shot('08_review');
  await evaluate('document.querySelector(\'.due-row [data-action="start-review-one"]\').click()'); await sleep(380);
  check('review session hides definition', await evaluate('!!document.querySelector(".def-locked") && !document.querySelector(".session-defs")'));
  check('review sentence masks target word with blank', await evaluate('document.querySelectorAll(".tok-blank").length >= 1'));
  await shot('09_session_review_locked');
  await pressSpace(); await sleep(320);
  check('Space reveals answer & fills blank', await evaluate('!!document.querySelector(".session-defs") && !document.querySelector(".def-locked") && document.querySelectorAll(".tok-blank").length === 0'));
  const before = await evaluate('JSON.stringify(state.progress[document.querySelector(".session-word").textContent.toLowerCase()])');
  await shot('10_session_review_revealed');
  await evaluate('document.querySelector(\'.rate-btn[data-r="4"]\').click()'); await sleep(320);
  const after = await evaluate('JSON.stringify(Object.values(state.progress).find(p=>p.l && p.s>=3) || null)');
  check('review rating updates stage/due', before !== after && after !== 'null');
  check('review session advances to remaining due word', await evaluate('!!session && !session.finished && session.idx === 1 && session.items[1].mode === "review" && !!document.querySelector(".def-locked")'));
  await evaluate('document.querySelector(\'[data-action="exit-session"]\').click()'); await sleep(300);
  check('exit review session returns to review page', await evaluate('!session && !document.querySelector(".session-overlay") && document.querySelectorAll(".due-row").length === 1'));

  console.log('7. Stats page');
  await evaluate('go("stats")'); await sleep(350);
  check('stats page renders tiles/charts', await evaluate('document.querySelectorAll(".stats-top .stat-tile").length === 4 && !!document.querySelector(".donut") && document.querySelectorAll(".day-col").length === 7'));
  check('empty activity bars stay as baseline', await evaluate('Array.from(document.querySelectorAll(".day-bar.is-empty")).every(e => e.offsetHeight <= 6)'));
  check('stats library uses full definitions', await evaluate('!document.querySelector(".mistake-def") || document.querySelector(".mistake-def").textContent.includes("）") === false'));
  await shot('11_stats');

  console.log('8. Quiz flow');
  await evaluate('go("quiz")'); await sleep(300);
  check('quiz setup renders choices', await evaluate('document.querySelectorAll(".choice-card").length === 5'));
  await shot('12_quiz_setup');
  await evaluate('document.querySelector(\'[data-action="quiz-mode"][data-v="mixed"]\').click()'); await sleep(180);
  await evaluate('document.querySelector(\'[data-action="quiz-start"]\').click()'); await sleep(380);
  check('quiz question renders 4 options', await evaluate('ui.quiz && ui.quiz.active && document.querySelectorAll(".quiz-opt").length === 4'));
  await shot('13_quiz_question');
  // answer first question correctly via click, then next via Enter
  for (let qi = 0; qi < 10; qi++) {
    if (qi === 0) {
      await evaluate('document.querySelector(`.quiz-opt[data-i="${ui.quiz.qs[ui.quiz.idx].answer}"]`).click()'); await sleep(260);
      check('correct answer gives feedback + explanation sentence', await evaluate('!!document.querySelector(".quiz-feedback.ok") && document.querySelectorAll(".quiz-feedback .tok").length >= 5'));
      await shot('14_quiz_feedback');
      await pressEnter(); await sleep(260);
      check('Enter moves to next question', await evaluate('ui.quiz.idx === 1 && !ui.quiz.locked'));
    } else {
      const pickWrong = qi === 2 || qi === 5;
      await evaluate(pickWrong ? 'document.querySelector(`.quiz-opt[data-i="${(ui.quiz.qs[ui.quiz.idx].answer+1)%4}"]`).click()' : 'document.querySelector(`.quiz-opt[data-i="${ui.quiz.qs[ui.quiz.idx].answer}"]`).click()');
      await sleep(170);
      await pressEnter(); await sleep(220);
    }
  }
  check('quiz result screen shown', await evaluate('ui.quiz.finished && !!document.querySelector(".quiz-result")'));
  check('wrong answers recorded', await evaluate('ui.quiz.wrong.length') === 2);
  check('quiz stats persisted for today', await evaluate('peekDaily().quiz === 10'));
  await shot('15_quiz_result');
  await evaluate('document.querySelector(\'[data-action="quiz-wrong-retry"]\').click()'); await sleep(300);
  check('wrong-only retry starts 2 questions', await evaluate('ui.quiz && ui.quiz.active && ui.quiz.qs.length === 2'));
  await evaluate('document.querySelector(\'[data-action="quiz-quit"]\').click()'); await sleep(250);
  check('quiz quit returns to setup', await evaluate('!ui.quiz && !!document.querySelector(".quiz-setup-grid")'));

  console.log('9. Settings, export, reset');
  await evaluate('go("settings")'); await sleep(300);
  await shot('16_settings');
  await evaluate(`(() => { const el = document.querySelector('[data-setting="dailyNew"]'); el.value = 30; el.dispatchEvent(new Event('input', {bubbles:true})); })()`);
  check('dailyNew slider updates state', await evaluate('state.settings.dailyNew === 30'));
  await evaluate('document.querySelector(\'[data-action="set-order"][data-v="alpha"]\').click()'); await sleep(180);
  check('order setting switches to alpha', await evaluate('state.settings.order === "alpha"'));
  await evaluate('document.querySelector(\'[data-action="toggle-autospeak"]\').click()'); await sleep(180);
  check('autoSpeak toggles', await evaluate('state.settings.autoSpeak === true'));
  // export: should not throw and should create a download anchor
  await evaluate('exportProgress()');
  check('export runs without exception', true);
  await evaluate('document.querySelector(\'[data-action="reset"]\').click()'); await sleep(120);
  check('reset needs second click confirmation', await evaluate('Object.keys(state.progress).length > 0 && document.querySelector("#resetBtn").dataset.armed === "1"'));
  await evaluate('document.querySelector(\'[data-action="reset"]\').click()'); await sleep(250);
  check('reset clears progress & daily', await evaluate('Object.keys(state.progress).length === 0 && Object.keys(state.daily).length === 0'));
  check('reset keeps settings', await evaluate('state.settings.dailyNew === 30 && state.settings.order === "alpha"'));

  console.log('10. Multi-book switching');
  const counts = await evaluate('Object.fromEntries(BOOK_LIST.map(b => [b.id, BOOK_WORDS[b.id].length]))');
  check('7 books exposed with expected counts', await evaluate('BOOK_LIST.length === 7') && counts.cet4 === 4994 && counts.cet6 === 6036 && counts.ky === 5361 && counts.ielts === 6534 && counts.toefl === 12208 && counts.tem4 === 4340 && counts.tem8 === 12410, JSON.stringify(counts));
  check('every word resolves to at least one book', await evaluate('WORDS.every(w => (WORD_BOOKS.get(w.wl) || []).length > 0)'));
  await evaluate(`(() => { const s = document.querySelector('#sidebar [data-book-select]'); s.value = 'cet6'; s.dispatchEvent(new Event('change', {bubbles:true})); })()`); await sleep(450);
  check('switch to CET6 via sidebar updates active book + storage', await evaluate('activeBookId() === "cet6" && activeBook().name === "六级" && state.settings.book === "cet6" && JSON.parse(localStorage.getItem("cet4_wordflow_v1")).settings.book === "cet6"'));
  check('CET6 shows 6036 words and book meta', await evaluate('activeWords().length === 6036 && document.title.includes("大学英语六级") && document.querySelector(".side-book-meta").textContent.includes("大学英语六级") && document.querySelector(".spc-sub").textContent.includes("6,036")'));
  check('today word belongs to active book', await evaluate('isInActiveBook(todaysWord().wl)'));
  await shot('18_cet6_today');
  await evaluate('go("library")'); await sleep(350);
  check('library switches to CET6 counts', await evaluate('document.querySelector(\'[data-action="lib-filter"][data-f="all"] .c-num\').textContent === "6,036" && document.querySelector(".lib-meta").textContent.includes("6,036")'));
  await evaluate(`(() => { const i = document.querySelector('#libSearch'); i.value = 'environmental'; i.dispatchEvent(new Event('input', {bubbles:true})); })()`); await sleep(250);
  check('CET6-only word searchable in CET6 library', await evaluate('document.querySelectorAll(".lib-card").length === 1 && document.querySelector(".lib-word").textContent === "environmental"'));
  await evaluate('document.querySelector(".lib-card").click()'); await sleep(300);
  await evaluate('document.querySelector(\'.drawer .example-en .tok[data-tok="environmental"]\').click()'); await sleep(260);
  check('drawer token popover shows book membership chips', await evaluate('!!document.querySelector("#tokenPopover") && document.querySelectorAll("#tokenPopover .pop-books i").length >= 1 && /本词库|六级词|四级词/.test(document.querySelector("#tokenPopover").innerText)'));
  await shot('19_cet6_drawer_popover');
  await pressEsc(); await sleep(150); await pressEsc(); await sleep(220);
  const c4only = await evaluate('(() => { const s6 = new Set(BOOK_WORDS.cet6.map(w => w.wl)); const w = BOOK_WORDS.cet4.find(x => !s6.has(x.wl) && x.wl.length >= 8 && !BOOK_WORDS.cet6.some(y => y.wl.includes(x.wl))); return w ? w.wl : ""; })()');
  await evaluate(`(() => { const i = document.querySelector('#libSearch'); i.value = ${JSON.stringify(c4only)}; i.dispatchEvent(new Event('input', {bubbles:true})); })()`); await sleep(250);
  check('CET4-only word is absent from CET6 library', !!c4only && await evaluate('document.querySelectorAll(".lib-card").length === 0'), c4only);
  await evaluate('go("quiz")'); await sleep(300);
  check('quiz setup reflects active book scope count', await evaluate('document.querySelector(\'.choice-card[data-v="all"] em\').textContent.includes("6,036")'));
  await evaluate(`(() => { state.progress['trend'] = {s:2,d:Date.now()-60000,l:Date.now()-86400000,r:2,w:0,fav:0,first:Date.now()}; save(); go('stats'); })()`); await sleep(350);
  check('stats page scopes mastery to active book', await evaluate('Array.from(document.querySelectorAll(".chart-legend")).some(e => e.textContent.includes("6,036") && e.textContent.includes("六级")) && countLearned() === 1'));
  check('progress counts shared across books', await evaluate('WORD_BOOKS.get("trend").includes("cet4") && WORD_BOOKS.get("trend").includes("cet6") && countLearned(BOOK_WORDS.cet4) === 1'));
  await evaluate(`(() => { const s = document.querySelector('#sidebar [data-book-select]'); s.value = 'ky'; s.dispatchEvent(new Event('change', {bubbles:true})); })()`); await sleep(400);
  check('switch to KAOYAN updates active book and counts', await evaluate('activeBookId() === "ky" && activeWords().length === 5361 && state.settings.book === "ky" && document.querySelector("#sidebar [data-book-select]").value === "ky"'));
  await evaluate(`(() => { const s = document.querySelector('#sidebar [data-book-select]'); s.value = 'toefl'; s.dispatchEvent(new Event('change', {bubbles:true})); })()`); await sleep(400);
  check('switch to TOEFL has 12,208 words and keeps learned progress', await evaluate('activeBookId() === "toefl" && activeWords().length === 12208 && countLearned() === 1'));
  check('TOEFL-only word resolves as word in popover (not unknown)', await evaluate('(() => { const w = WORD_MAP.get("ubiquitous") || activeWords()[0]; const r = resolveToken(w.wl); return (r.kind === "word" || r.kind === "form") && !!r.word; })()'));
  await evaluate(`(() => { const s = document.querySelector('#sidebar [data-book-select]'); s.value = 'cet4'; s.dispatchEvent(new Event('change', {bubbles:true})); })()`); await sleep(400);
  check('switch back to CET4 restores 4,994 words', await evaluate('activeBookId() === "cet4" && activeWords().length === 4994 && state.settings.book === "cet4"'));

  console.log('11. Mobile viewport smoke test');
  await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await evaluate('go("today")'); await sleep(350);
  check('mobile bottom nav visible', await evaluate('getComputedStyle(document.querySelector("#mobileNav")).display === "grid" && getComputedStyle(document.querySelector("#sidebar")).display === "none"'));
  check('mobile book picker is visible in top bar', await evaluate('getComputedStyle(document.querySelector(".top-book")).display !== "none" && !!document.querySelector(".top-book [data-book-select]")'));
  await evaluate(`(() => { const s = document.querySelector('.top-book [data-book-select]'); s.value = 'tem8'; s.dispatchEvent(new Event('change', {bubbles:true})); })()`); await sleep(400);
  check('mobile top-bar book switch works', await evaluate('activeBookId() === "tem8" && activeWords().length === 12410'));
  check('no horizontal overflow on mobile', await evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'));
  await shot('20_mobile_today');
  await evaluate('document.querySelector(\'.mobile-nav a[href="#/library"]\').click()'); await sleep(350);
  check('mobile library no horizontal overflow', await evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'));
  await shot('21_mobile_library_tem8');
  await evaluate(`(() => { const s = document.querySelector('.top-book [data-book-select]'); s.value = 'cet4'; s.dispatchEvent(new Event('change', {bubbles:true})); })()`); await sleep(350);

  console.log('12. Console/runtime errors');
  const realErrors = exceptions.concat(consoleErrors.filter(x => !/fonts|ERR_|Failed to load resource|net::/i.test(x)));
  check('no JS exceptions', exceptions.length === 0, exceptions.join(' | '));
  check('no app console errors', realErrors.length === 0, realErrors.join(' | '));

  console.log(`\nRESULT: ${passed} passed, ${failed} failed`);
  console.log('exceptions:', exceptions.length, exceptions.slice(0, 3));
  console.log('consoleErrors:', consoleErrors.slice(0, 4));
  try { ws.close(); } catch (e) {}
  proc.kill();
  process.exit(failed ? 1 : 0);
}
main().catch(err => { console.error('E2E crashed:', err); process.exit(2); });