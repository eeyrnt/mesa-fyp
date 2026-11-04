const KEY = 'mesa-survey';
const S = {code: null, token: null, step: 'start', demo: {}, dass: {}, dassIdx: 0, text: {}, promptIdx: 0};
let C = null;
const app = document.getElementById('app');

const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const node = html => { const t = document.createElement('template'); t.innerHTML = html.trim(); return t.content.firstElementChild; };
function persist() { try { sessionStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} }
function restore() { try { Object.assign(S, JSON.parse(sessionStorage.getItem(KEY) || '{}')); } catch (e) {} }
function clearDraft() { try { sessionStorage.removeItem(KEY); } catch (e) {} }
function show(el) {
  speechSynthesis.cancel(); app.replaceChildren(el); window.scrollTo(0, 0);
  document.getElementById('bar').hidden = !S.code || ['done', 'gone'].includes(S.step); persist();
  // screen readers: announce the new screen by moving focus to its heading or question
  const h = el.querySelector('.big, h1'); if (h) { h.tabIndex = -1; h.focus({preventScroll: true}); }
  if (AUTO) setTimeout(() => { const b = el.querySelector('button.say'); if (b && b.isConnected) speak(b.dataset.say, b); }, 350);
}
function go(step) { S.step = step; render(); }

async function api(path, method, body) {
  const r = await fetch(path, {method, headers: {'Content-Type': 'application/json', ...(S.token ? {'X-Token': S.token} : {})}, body: body === undefined ? undefined : JSON.stringify(body)});
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(typeof m === 'string' ? m : 'Something went wrong'); }
  return r.json();
}
const heroHtml = () => `<div class="hero"><p class="tag">University AI research project</p><h1 class="mark">MESA</h1>
  <p class="sub">Multimodal Emotion and Stress Assessment</p><p class="tagline">Understanding emotion through voice and language</p></div>`;
const infoHtml = () => `<p>${esc(C.info.intro)}</p><div class="points">`
  + C.info.points.map(p => `<div><h3>${esc(p.title)}</h3><p class="muted">${esc(p.text)}</p></div>`).join('')
  + `<div><h3>${esc(C.info.support_title)}</h3>${supportHtml()}</div></div>`;
// Read aloud with the browser's own voice. session.js mutes the recording while it speaks (MESA_HOOKS.speaking).
// AUTO (read-aloud mode, for blind or low-vision participants) reads each new screen and its answer choices automatically.
let AUTO = false;
try { AUTO = localStorage.getItem('mesa-autoread') === '1'; } catch (e) {}
function setAuto(on) {
  AUTO = on; try { localStorage.setItem('mesa-autoread', on ? '1' : '0'); } catch (e) {}
  document.querySelectorAll('[data-auto]').forEach(b => { b.setAttribute('aria-pressed', on); b.querySelector('.state').textContent = on ? 'On' : 'Off'; });
  if (!on) speechSynthesis.cancel();
  else { const b = app.querySelector('button.say'); if (b) speak(b.dataset.say, b); }
}
const autoToggleHtml = () => `<div class="toggle-row"><button type="button" data-auto aria-pressed="${AUTO}">Read everything aloud: <span class="state">${AUTO ? 'On' : 'Off'}</span></button>
  <span class="muted">For blind or low-vision participants. Each screen and its choices are read out. Use Tab to move and Space or Enter to choose.</span></div>`;
const listenBtn = (text, label) => `<button type="button" class="say wide" data-say="${esc(text)}">${'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/></svg>'} ${esc(label)}</button>`;
document.addEventListener('click', e => { const b = e.target.closest('[data-auto]'); if (b) setAuto(!AUTO); });
const SPEAKER = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H3v6h3l5 4z"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M18.5 5.5a9 9 0 0 1 0 13"/></svg>';
const sayBtn = text => `<button type="button" class="say" data-say="${esc(text)}" aria-label="Read aloud" title="Read aloud">${SPEAKER}</button>`;
const qHead = (html, text) => `<div class="q-head"><div>${html}</div>${sayBtn(text)}</div>`;
function speak(text, btn) {
  const was = btn.classList.contains('on');
  speechSynthesis.cancel();
  if (was) return;                                   // second press stops it
  const vs = speechSynthesis.getVoices(), voice = vs.find(v => v.lang === 'en-GB') || vs.find(v => v.lang.startsWith('en')) || null;
  // Chrome cuts off long utterances, so queue it sentence by sentence
  const parts = text.match(/[^.!?:]+[.!?:]*\s*/g) || [text];
  const hook = on => { btn.classList.toggle('on', on); (window.MESA_HOOKS || {}).speaking?.(on); };
  parts.forEach((t, i) => {
    const u = new SpeechSynthesisUtterance(t);
    u.voice = voice; u.lang = voice ? voice.lang : 'en-GB'; u.rate = 0.95;
    if (i === 0) u.onstart = () => hook(true);
    u.onerror = () => hook(false);
    if (i === parts.length - 1) u.onend = () => hook(false);
    speechSynthesis.speak(u);
  });
}
document.addEventListener('click', e => { const b = e.target.closest('button.say'); if (b) speak(b.dataset.say, b); });
const supportHtml = () => '<ul class="support">' + C.support.map(s => `<li><b>${esc(s.name)}</b>: ${esc(s.detail)}</li>`).join('') + '</ul>';

function render() {
  const H = window.MESA_HOOKS || {};   // set by session.js on the single-computer /session page
  ({start: H.start || rStart, intro: H.intro, consent: H.consent, demographics: rDemo, dass: rDass, prompts: rPrompts, interview: H.interview,
    done: H.done || rDone, gone: rGone}[S.step] || H.start || rStart)();
}

function rStart() {
  const el = node(`<div class="welcome">${heroHtml()}<div class="card">
    <p>This is the written part of the study. It takes about 15 minutes: a few background questions, 21 short statements, and three written prompts.</p>
    <div class="info"><h2>${esc(C.info.title)}</h2>${infoHtml()}</div>
    <p><label>PIN from the researcher<input id="pin" type="password" inputmode="numeric" autocomplete="off"></label></p>
    <label class="r"><input id="consent" type="checkbox"> I have read the information sheet and signed the consent form, and the researcher has collected it.</label>
    <label class="r"><input id="ack" type="checkbox"> ${esc(C.info.ack)}</label>
    <div class="err" id="err"></div>
    <button class="primary" id="go">Start</button></div></div>`);
  show(el);
  el.querySelector('#go').onclick = async () => {
    const err = el.querySelector('#err'); err.textContent = '';
    if (!el.querySelector('#consent').checked) { err.textContent = 'Please confirm the consent form first.'; return; }
    if (!el.querySelector('#ack').checked) { err.textContent = 'Please confirm that you have read the information above.'; return; }
    try {
      const r = await api('/api/start', 'POST', {pin: el.querySelector('#pin').value, consent_collected: true});
      Object.assign(S, {code: r.code, token: r.token, step: 'demographics'});
      render();
    } catch (e) { err.textContent = e.message; }
  };
}

function rDemo() {
  const form = node(`<div class="card"><h1>About you</h1><p class="muted">Every question is optional. Leave any blank to skip it.</p><div id="fields" class="fields"></div>
    <div class="err" id="err"></div><div class="actions"><button class="primary" id="next">Continue</button></div></div>`);
  const box = form.querySelector('#fields');
  C.demographics.forEach(q => {
    const v = S.demo[q.id];
    let h = `<fieldset><legend>${qHead(esc(q.label), q.label + (q.options ? '. ' + q.options.join(', ') : ''))}</legend>`;
    if (q.type === 'wheel') h += `<div data-wheel="${q.id}"></div><p class="muted">Scroll to choose. Leave it alone to skip.</p>`;
    else if (q.type === 'number') h += `<input type="number" min="16" max="99" data-id="${q.id}" value="${v ?? ''}">`;
    else if (q.type === 'text') h += `<input type="text" maxlength="100" data-id="${q.id}" value="${esc(v ?? '')}">`;
    else {
      q.options.forEach(o => h += `<label class="r"><input type="radio" name="${q.id}" value="${esc(o)}" ${v === o ? 'checked' : ''}> ${esc(o)}</label>`);
      if (q.other) h += `<label class="r"><input type="radio" name="${q.id}" value="__other"> Other: <input type="text" maxlength="60" data-other="${q.id}" style="width:60%"></label>`;
    }
    box.appendChild(node(h + '</fieldset>'));
  });
  const wheels = {};
  C.demographics.filter(q => q.type === 'wheel').forEach(q => {
    const items = [];
    for (let n = q.min; n <= q.max; n++) items.push({value: n, text: String(n)});
    items.push({value: '41+', text: q.over});
    const at = items.findIndex(i => i.value === S.demo[q.id]);
    wheels[q.id] = createWheel(q.label, items, at >= 0 ? at : items.findIndex(i => i.value === q.start), at >= 0);
    form.querySelector(`[data-wheel="${q.id}"]`).appendChild(wheels[q.id].el);
  });
  show(form);
  Object.values(wheels).forEach(w => w.init());
  form.querySelector('#next').onclick = async () => {
    const out = {};
    C.demographics.forEach(q => {
      if (q.type === 'wheel') { out[q.id] = wheels[q.id].value; }
      else if (q.type === 'number') { const x = form.querySelector(`[data-id="${q.id}"]`).value; out[q.id] = x === '' ? null : parseInt(x, 10); }
      else if (q.type === 'text') { out[q.id] = form.querySelector(`[data-id="${q.id}"]`).value.trim() || null; }
      else {
        const r = form.querySelector(`input[name="${q.id}"]:checked`);
        if (!r) out[q.id] = null;
        else if (r.value === '__other') out[q.id] = 'Other: ' + (form.querySelector(`[data-other="${q.id}"]`).value.trim() || '');
        else out[q.id] = r.value;
      }
    });
    S.demo = out;
    try { await api(`/api/save/${S.code}/demographics`, 'POST', out); S.dassIdx = 0; go('dass'); }
    catch (e) { form.querySelector('#err').textContent = e.message; }
  };
}

function rDass() {
  const i = S.dassIdx, n = C.dass_items.length, cur = S.dass[i + 1];
  const el = node(`<div class="card">
    <div class="progress"><div style="width:${(i / n) * 100}%"></div></div>
    <div class="split">
      <div class="lead">
        <p class="eyebrow">Statement ${i + 1} of ${n}</p>
        ${i === 0 ? `<p class="muted">${esc(C.dass_intro)}</p>` : ''}
        ${qHead(`<p class="big">${esc(C.dass_items[i])}</p>`, (i === 0 ? C.dass_intro + ' ' : '') + C.dass_items[i]
          + (AUTO ? '. ' + C.dass_scale.map(o => `${o.v}: ${o.label}.`).join(' ') + ' Press 0, 1, 2 or 3 to answer.' : ''))}
      </div>
      <div class="answers">
        <div>${C.dass_scale.map(o => `<button class="opt${cur === o.v ? ' sel' : ''}" data-v="${o.v}"><b>${o.v}</b> ${esc(o.label)}</button>`).join('')}</div>
        <div class="actions"><button id="back" ${i === 0 ? 'disabled' : ''}>Back</button><button id="skip">Skip this one</button></div>
        <div class="err" id="err"></div>
      </div>
    </div></div>`);
  show(el);
  const answer = async v => {
    S.dass[i + 1] = v;
    if (i + 1 < n) { S.dassIdx = i + 1; return render(); }
    const full = {}; for (let k = 1; k <= n; k++) full[String(k)] = (S.dass[k] === undefined ? null : S.dass[k]);
    try { await api(`/api/save/${S.code}/dass`, 'POST', full); S.promptIdx = 0; go('prompts'); }
    catch (e) { el.querySelector('#err').textContent = e.message; }
  };
  el.querySelectorAll('.opt').forEach(b => b.onclick = () => answer(parseInt(b.dataset.v, 10)));
  el.querySelector('#skip').onclick = () => answer(null);
  el.querySelector('#back').onclick = () => { S.dassIdx = i - 1; render(); };
}

function rPrompts() {
  const i = S.promptIdx, p = C.prompts[i], last = i === C.prompts.length - 1;
  const el = node(`<div class="card">
    <div class="progress"><div style="width:${(i / C.prompts.length) * 100}%"></div></div>
    <div class="split">
      <div class="lead">
        <p class="eyebrow">Written prompt ${i + 1} of ${C.prompts.length}</p>
        ${qHead(`<p class="big">${esc(p.text)}</p>`, p.text)}
        <p class="muted" style="margin-top:var(--s4)">Write freely and honestly. There is no minimum or maximum length. You may leave it blank.</p>
      </div>
      <div class="answers">
        <textarea id="t" maxlength="20000" aria-label="${esc(p.text)}"></textarea>
        <div class="actions"><button id="back" ${i === 0 ? 'disabled' : ''}>Back</button><button class="primary" id="next">${last ? 'Finish' : 'Next'}</button></div>
        <div class="err" id="err"></div>
      </div>
    </div></div>`);
  show(el);
  const ta = el.querySelector('#t'); ta.value = S.text[p.id] || ''; ta.focus();
  el.querySelector('#back').onclick = () => { S.text[p.id] = ta.value; S.promptIdx = i - 1; render(); };
  el.querySelector('#next').onclick = async () => {
    S.text[p.id] = ta.value;
    if (!last) { S.promptIdx = i + 1; return render(); }
    const out = {}; C.prompts.forEach(q => out[q.id] = S.text[q.id] || '');
    try { await api(`/api/save/${S.code}/text`, 'POST', out); go(window.MESA_HOOKS ? 'interview' : 'done'); }
    catch (e) { el.querySelector('#err').textContent = e.message; }
  };
}

function rDone() {
  const code = S.code;
  show(node(`<div class="card"><h1>Thank you</h1><p>You have finished the written part. Please tell the researcher your code:</p>
    <div class="code">${esc(code)}</div>
    <p class="muted">If anything in this questionnaire brought up difficult feelings, support is available:</p>${supportHtml()}</div>`));
  S.dass = {}; S.text = {}; S.demo = {}; clearDraft();
}

function rGone() {
  show(node(`<div class="card"><h1>Your answers have been deleted</h1><p>Nothing you entered has been kept. Thank you for considering the study.</p>
    <p class="muted">If you would like to talk to someone, support is available:</p>${supportHtml()}</div>`));
  clearDraft();
}

function modal(html) {
  const root = document.getElementById('modal-root');
  const m = node(`<div class="modal"><div class="card">${html}</div></div>`);
  root.replaceChildren(m);
  return {el: m, close: () => root.replaceChildren()};
}

document.getElementById('btn-break').onclick = () => {
  const alone = typeof REMOTE !== 'undefined' && REMOTE;
  const m = modal(`<h2>Take your time</h2><p>Nothing is lost. ${alone ? 'Continue whenever you are ready.' : 'Tell the researcher if you would like to pause or talk.'} Support is also available:</p>${supportHtml()}<button class="primary" id="resume">Continue</button>`);
  m.el.querySelector('#resume').onclick = m.close;
};
document.getElementById('btn-withdraw').onclick = () => {
  const m = modal(`<h2>Stop and delete?</h2><p>This will permanently delete everything you have entered so far and end your participation. This cannot be undone.</p>
    <div class="row"><button class="danger" id="yes">Yes, delete my answers</button><button id="no">No, go back</button></div><div class="err" id="err"></div>`);
  m.el.querySelector('#no').onclick = m.close;
  m.el.querySelector('#yes').onclick = async () => {
    try { await api(`/api/participant/${S.code}`, 'DELETE'); if (window.MESA_HOOKS) MESA_HOOKS.cancel(); m.close(); S.step = 'gone'; render(); }
    catch (e) { m.el.querySelector('#err').textContent = e.message; }
  };
};

(async () => {
  C = await (await fetch('/static/content.json')).json();
  document.querySelectorAll('[data-auto]').forEach(b => { b.setAttribute('aria-pressed', AUTO); b.querySelector('.state').textContent = AUTO ? 'On' : 'Off'; });
  restore();
  render();
})();

// DASS-21: number keys 0 to 3 answer the current statement
document.addEventListener('keydown', e => {
  if (S.step !== 'dass' || ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) return;
  const b = app.querySelector(`.opt[data-v="${e.key}"]`); if (b) b.click();
});
