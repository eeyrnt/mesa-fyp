// Single-computer session (/session): setup -> hand over -> demographics, DASS-21, written prompts (survey.js) -> spoken interview -> checklist.
// Remote self-guided session (/take): welcome + info sheet -> e-consent -> the same questionnaire -> self-paced recorded interview -> done.
// Loaded before survey.js; relies on its globals (S, C, show, node, esc, api, go, modal, supportHtml) at call time.
const BUILTIN = /macbook|built-in/i;   // the MacBook's own microphone array
const REMOTE = location.pathname === '/take';
const SESS = {phase: 'ready', who: '', mic: null, qs: [], qIdx: 0, events: [], t0: 0, timer: null, blob: null, qc: null, silentWarned: false};
const sfmt = s => String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(Math.floor(s % 60)).padStart(2, '0');
const snow = () => (performance.now() - SESS.t0) / 1000;
try { SESS.who = localStorage.getItem('mesa-who') || ''; } catch (e) {}

function sQuestions() {
  if (SESS.qs.length) return SESS.qs;
  C.interview.sections.forEach(sec => sec.questions.forEach(q => SESS.qs.push({...q, section: sec.title})));
  return SESS.qs;
}
function sMeter(el) {
  const loop = () => {
    if (!el.isConnected) return;
    const p = MesaRecorder.level();
    el.firstElementChild.style.width = Math.min(100, p * 100) + '%';
    el.classList.toggle('clip', p > 0.98);
    requestAnimationFrame(loop);
  };
  loop();
}
async function sPost(url, body, isBlob) {
  const r = await fetch(url, {method: 'POST', headers: {'Content-Type': isBlob ? 'audio/wav' : 'application/json', ...(S.token ? {'X-Token': S.token} : {})}, body: isBlob ? body : JSON.stringify(body)});
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(m); }
  return r.json();
}

// Mic picker + level meter, shared by the setup screen and the interview "ready" screen.
function micPanel(onReady) {
  const el = node(`<div>
    <label>Microphone <select id="mic"></select></label>
    <div class="row" style="margin:8px 0"><button id="enable">Enable microphone</button><span class="muted" id="rate"></span></div>
    <div class="meter" id="meter"><div></div></div>
    <p class="muted" id="micMsg">Speak to test the level. Aim for the bar to move without turning red.</p></div>`);
  const msg = el.querySelector('#micMsg');
  const fill = async () => {
    const devs = await MesaRecorder.devices();
    el.querySelector('#mic').innerHTML = devs.map(d => `<option value="${esc(d.deviceId)}">${esc(d.label || 'Microphone')}</option>`).join('');
    if (SESS.mic && SESS.mic.deviceId) el.querySelector('#mic').value = SESS.mic.deviceId;
  };
  const enable = async () => {
    try {
      SESS.mic = await MesaRecorder.enable(el.querySelector('#mic').value || undefined);
      if (!REMOTE && !BUILTIN.test(SESS.mic.label)) {          // e.g. AirPods or a monitor mic became the default: prefer the MacBook mics
        const own = (await MesaRecorder.devices()).find(d => BUILTIN.test(d.label));
        if (own && own.deviceId !== SESS.mic.deviceId) SESS.mic = await MesaRecorder.enable(own.deviceId);
      }
    } catch (e) { msg.textContent = 'Microphone blocked or unavailable: ' + e.message; return; }
    await fill();
    el.querySelector('#rate').textContent = SESS.mic.rate + ' Hz';
    msg.textContent = REMOTE ? 'Microphone ready: ' + SESS.mic.label + '. Say a few words and watch the bar move.'
      : SESS.mic.rate < 44100 ? 'Warning: sample rate is below 44.1 kHz, which does not meet the protocol.'
      : !BUILTIN.test(SESS.mic.label) ? 'Warning: this is not the MacBook microphone (' + SESS.mic.label + '). Choose the MacBook Pro Microphone for every participant.'
      : 'Microphone ready: ' + SESS.mic.label + '. Speak to test the level.';
    msg.className = msg.textContent.startsWith('Warning') ? 'err' : 'muted';
    sMeter(el.querySelector('#meter'));
    onReady();
  };
  el.querySelector('#enable').onclick = enable;
  el.querySelector('#mic').onchange = enable;
  if (MesaRecorder.ready && SESS.mic) {            // already enabled earlier in this page load
    fill().then(() => { el.querySelector('#rate').textContent = SESS.mic.rate + ' Hz'; msg.textContent = 'Microphone ready: ' + SESS.mic.label; sMeter(el.querySelector('#meter')); onReady(); });
  }
  return el;
}

// ---------- 1. researcher setup ----------
function sStart() {
  const el = node(`<div class="card">
    <h1>MESA session (researcher setup)</h1>
    <div class="split">
      <div>
        <p class="muted">Whole session on this computer: written questions, then the recorded interview. Nothing is sent over the network.</p>
        <ul>
          <li>Signed paper consent form collected and filed separately</li>
          <li>Quiet, private room; charger plugged in; notifications off (Do Not Disturb)</li>
          <li>Use the same microphone for every participant</li>
        </ul>
        <p><label>Your name (used in the opening script)<input type="text" id="who" maxlength="60"></label></p>
      </div>
      <div>
        <div id="micbox"></div>
        <label class="r"><input id="consent" type="checkbox"> The participant has signed the consent form and I have collected it.</label>
        <div class="err" id="err"></div>
        <button class="primary" id="go" disabled>Start session</button>
      </div>
    </div></div>`);
  show(el);
  const who = el.querySelector('#who'), go_ = el.querySelector('#go');
  who.value = SESS.who;
  const check = () => { go_.disabled = !(MesaRecorder.ready && el.querySelector('#consent').checked && who.value.trim()); };
  el.querySelector('#micbox').appendChild(micPanel(check));
  who.oninput = check; el.querySelector('#consent').onchange = check;
  go_.onclick = async () => {
    SESS.who = who.value.trim();
    try { localStorage.setItem('mesa-who', SESS.who); } catch (e) {}
    try {
      const r = await api('/api/start_local', 'POST', {consent_collected: true});
      Object.assign(S, {code: r.code, token: r.token, step: 'intro'});
      render();
    } catch (e) { el.querySelector('#err').textContent = e.message; }
  };
}

// ---------- 2. hand the laptop to the participant ----------
function sIntro() {
  const el = node(`<div class="welcome">${heroHtml()}<div class="card">
    <p>This session has three parts: some background questions and 21 short statements, three written prompts, and then a spoken interview that is audio recorded.</p>
    <div class="info"><h2>${esc(C.info.title)}</h2>${infoHtml()}</div>
    <label class="r"><input id="ack" type="checkbox"> ${esc(C.info.ack)}</label>
    <button class="primary" id="b" disabled>Begin</button></div></div>`);
  show(el);
  const ack = el.querySelector('#ack'), b = el.querySelector('#b');
  ack.onchange = () => { b.disabled = !ack.checked; };
  b.onclick = () => { S.dassIdx = 0; go('demographics'); };
}

// ---------- 3. spoken interview ----------
function sInterview() {
  if (REMOTE) return ({q: tQuestion, closing: tClosing}[SESS.phase] || tReady)();
  if (SESS.phase === 'recording') return sQuestion();   // a re-render during recording keeps going
  ({ready: sReady, review: sReview, checklist: sChecklist}[SESS.phase] || sReady)();
}

function sReady() {
  SESS.phase = 'ready';
  if (REMOTE) return tReady();
  const I = C.interview;
  const el = node(`<div class="card"><h1>Spoken interview</h1>
    <div class="split">
      <div>
        <p class="muted">Researcher: read the opening aloud, then press Start recording. The recording starts with the first question.</p>
        <div class="script">${esc(I.opening.replace('[Researcher Name]', SESS.who || '[Researcher Name]'))}</div>
        <details><summary class="muted">Notes for the researcher</summary><ul>${I.notes.map(n => `<li>${esc(n)}</li>`).join('')}</ul></details>
      </div>
      <div>
        <div id="micbox"></div>
        <div class="err" id="err"></div>
        <button class="primary" id="start" disabled>Start recording</button>
      </div>
    </div></div>`);
  show(el);
  const btn = el.querySelector('#start');
  el.querySelector('#micbox').appendChild(micPanel(() => { btn.disabled = false; }));
  btn.onclick = async () => {
    btn.disabled = true;
    await MesaRecorder.start();
    SESS.phase = 'recording'; SESS.qIdx = 0; SESS.t0 = performance.now(); SESS.silentWarned = false;
    SESS.events = [{t: 0, event: 'start'}, {t: 0, event: sQuestions()[0].id}];
    SESS.timer = setInterval(sTick, 250);
    sQuestion();
  };
}

function sTick() {
  const t = document.getElementById('timer'), w = document.getElementById('warn');
  if (t) t.textContent = sfmt(snow());
  if (!SESS.silentWarned && snow() > 4 && MesaRecorder.peak < 0.002) {
    SESS.silentWarned = true;
    if (w) w.textContent = REMOTE ? 'No sound detected. Check that your microphone is on and not muted.' : 'No sound detected. Researcher: check the microphone.';
  }
}
function sMove(d) {
  if (SESS.phase !== 'recording') return;
  const n = Math.max(0, Math.min(sQuestions().length, SESS.qIdx + d)); if (n === SESS.qIdx) return;
  SESS.qIdx = n;
  SESS.events.push({t: +snow().toFixed(2), event: n >= sQuestions().length ? 'closing' : sQuestions()[n].id});
  sQuestion();
}

function sQuestion() {
  const qs = sQuestions(), i = SESS.qIdx, closing = i >= qs.length;
  const head = `<div class="progress"><div style="width:${(Math.min(i, qs.length) / qs.length) * 100}%"></div></div>`;
  const foot = `<div class="meter" id="meter" style="margin-top:14px"><div></div></div>
    <p class="muted"><span id="timer">${sfmt(snow())}</span> recording <span class="err" id="warn"></span></p>`;
  const el = closing
    ? node(`<div class="card">${head}<p class="muted">Interview complete</p>
        ${REMOTE ? qHead(`<div class="script">${esc(C.interview.remote_closing)}</div>`, C.interview.remote_closing)
          : `<p class="muted">Researcher: press Stop and save first, then read the closing script aloud. It stays on the next screen.</p><div class="script">${esc(C.interview.closing)}</div>`}
        <div class="actions"><button id="prev">Previous</button><button class="primary" id="stop">Stop and save</button></div>${foot}</div>`)
    : node(`<div class="card">${head}<p class="eyebrow">${esc(qs[i].section)} · Question ${i + 1} of ${qs.length}</p>
        ${qHead(`<p class="big">${esc(qs[i].text)}</p>`, qs[i].text)}
        <p class="muted">You can skip any question by pressing Next.</p>
        <div class="actions"><button id="prev" ${i === 0 ? 'disabled' : ''}>Previous</button><button class="primary" id="next">Next</button></div>${foot}</div>`);
  show(el);
  sMeter(el.querySelector('#meter'));
  el.querySelector('#prev').onclick = () => sMove(-1);
  if (closing) el.querySelector('#stop').onclick = sStop; else el.querySelector('#next').onclick = () => sMove(1);
}

async function sStop() {
  clearInterval(SESS.timer);
  SESS.events.push({t: +snow().toFixed(2), event: 'stop'});
  const r = MesaRecorder.stop();
  SESS.blob = r.blob; SESS.phase = 'review'; SESS.qc = null;
  show(node('<div class="card"><p>Saving the recording...</p></div>'));
  await sUpload();
}
async function sUpload() {
  const code = S.code;
  try {
    SESS.qc = await sPost(`/api/audio/${code}?device=${encodeURIComponent(SESS.mic ? SESS.mic.label : '')}`, SESS.blob, true);
    await sPost(`/api/interview_log/${code}`, SESS.events);
    SESS.uploadError = null;
  } catch (e) { SESS.uploadError = e.message; }
  sReview();
}

function sReview() {
  SESS.phase = 'review';
  const qc = SESS.qc;
  let body;
  if (SESS.uploadError) {
    const url = URL.createObjectURL(SESS.blob);
    body = `<p class="err"><b>Saving failed:</b> ${esc(SESS.uploadError)}</p>
      <p><a href="${url}" download="${esc(S.code)}_backup.wav">Download a backup WAV</a> and move it into the participant folder, then delete the backup.</p>
      <div class="row"><button class="primary" id="retry">Try saving again</button></div>`;
  } else {
    const bits = `${qc.seconds}s at ${qc.rate} Hz, clipping ${(qc.clip_frac * 100).toFixed(2)}%, silence ${(qc.silence_frac * 100).toFixed(0)}%`;
    body = qc.ok
      ? `<p class="ok"><b>Recording saved. Audio quality OK.</b>${REMOTE ? '' : ' ' + esc(bits) + '.'}</p><div class="actions"><button class="primary" id="cont">Continue</button></div>`
      : REMOTE
      ? `<p class="err"><b>The recording may not be clear enough.</b> It may have been too loud, too quiet or noisy.</p>
         <p class="muted">You can record the interview again in a quieter place, a little further from the microphone, or keep this recording. A new recording replaces this one.</p>
         <div class="actions"><button class="primary" id="redo">Record the interview again</button><button id="cont">Keep this recording</button></div>`
      : `<p class="err"><b>Audio quality problem:</b> ${esc(qc.reason)}. ${esc(bits)}.</p>
         <p class="muted">Researcher: you can keep this recording or repeat the interview. A new recording replaces this one.</p>
         <div class="actions"><button class="primary" id="redo">Record the interview again</button><button id="cont">Keep this recording</button></div>`;
  }
  const closing = REMOTE ? '' : `<p class="muted" style="margin-top:var(--s5)">Researcher: read the closing script aloud now (the recording has stopped).</p><div class="script">${esc(C.interview.closing)}</div>`;
  const el = node(`<div class="card"><h1>Interview recorded</h1>${closing}${body}</div>`);
  show(el);
  const on = (id, f) => { const b = el.querySelector('#' + id); if (b) b.onclick = f; };
  on('retry', sUpload); on('cont', () => { if (REMOTE) return go('done'); SESS.phase = 'checklist'; render(); });
  on('redo', () => { SESS.phase = 'ready'; render(); });
}

// ---------- 4. researcher checklist ----------
function sChecklist() {
  const el = node(`<div class="card"><h1>After the interview (researcher)</h1>
    <div class="checks">${C.checklist.map(c => `<label class="r"><input type="checkbox" data-id="${esc(c.id)}"> ${esc(c.label)}</label>`).join('')}</div>
    <label>Interviewer notes (no names or identifying details)<textarea id="notes" style="min-height:80px"></textarea></label>
    <div class="err" id="err"></div>
    <button class="primary" id="save">Save and finish</button></div>`);
  show(el);
  el.querySelector('#save').onclick = async () => {
    const body = {notes: el.querySelector('#notes').value};
    el.querySelectorAll('input[type=checkbox]').forEach(c => body[c.dataset.id] = c.checked);
    try { await sPost(`/api/checklist/${S.code}`, body); go('done'); }
    catch (e) { el.querySelector('#err').textContent = e.message; }
  };
}

// ---------- 5. done ----------
function sDone() {
  const code = S.code;
  show(node(`<div class="card"><h1>Session complete</h1><p>Participant code:</p><div class="code">${esc(code)}</div>
    <p class="muted">Hand over the debriefing sheet. If the session brought up difficult feelings, support is available:</p>${supportHtml()}
    <button class="primary" id="next">Start next participant</button></div>`));
  document.getElementById('next').onclick = () => { clearDraft(); location.reload(); };
  S.dass = {}; S.text = {}; S.demo = {};
}

// Called by survey.js when the participant stops and deletes their answers mid-session.
function sCancel() {
  clearInterval(SESS.timer);
  if (MesaRecorder.recording) MesaRecorder.stop();
  SESS.phase = 'ready'; SESS.blob = null; SESS.clips = {};
}

// Read-aloud during recording: mute the input and log the span so analysis can see it.
function sSpeaking(on) {
  if (!MesaRecorder.recording) return;
  MesaRecorder.hold = on;
  SESS.events.push({t: +snow().toFixed(2), event: on ? 'narration_start' : 'narration_end'});
}

// ---------- remote, self-guided (/take) ----------
const infoSheetHtml = () => `<div class="info"><h2>Participant Information Sheet</h2>
  <p class="muted">Please read the information sheet before you continue. You can also listen to it or keep a copy.</p>
  <div class="actions" style="margin-top:0">${listenBtn(C.info_sheet.listen.join(' '), 'Listen to the information sheet')}
    <a class="btn" href="${C.info_sheet.pdf}" target="_blank" rel="noopener">Open the PDF</a>
    <a class="btn" href="${C.info_sheet.pdf}" download="MESA Participant Information Sheet.pdf">Download a copy</a></div>
  <iframe class="pdf" src="${C.info_sheet.pdf}#view=FitH" title="Participant Information Sheet (PDF)"></iframe></div>`;

function tWelcome() {
  const el = node(`<div class="welcome">${heroHtml()}<div class="card">
    <h1>Welcome</h1>
    <p>This study takes about 25 to 35 minutes on your own device: a consent form, some background questions and 21 short statements,
      three written prompts, and a short spoken interview that is audio recorded. Use Chrome on a computer if you can, in a quiet, private place.</p>
    ${autoToggleHtml()}
    ${infoSheetHtml()}
    <div class="info"><h2>${esc(C.info.support_title)}</h2>${supportHtml()}</div>
    <p><label>Study access code (from the researcher)<input id="pin" type="password" inputmode="numeric" autocomplete="off" value="${esc(S.pin || '')}"></label></p>
    <div class="err" id="err"></div>
    <div class="actions"><button class="primary" id="go">Continue to the consent form</button></div></div></div>`);
  show(el);
  el.querySelector('#go').onclick = () => {
    S.pin = el.querySelector('#pin').value.trim();
    if (!S.pin) { el.querySelector('#err').textContent = 'Please enter the access code from the researcher.'; return; }
    go('consent');
  };
}

function tConsent() {
  const K = C.consent, today = new Date().toLocaleDateString('en-GB', {day: 'numeric', month: 'long', year: 'numeric'});
  const el = node(`<div class="card narrow">
    <p class="eyebrow">Consent</p>
    ${qHead(`<h1>${esc(K.title)}</h1>`, K.title + '. ' + K.lead + ' ' + K.declarations.join(' '))}
    <p class="muted">${esc(K.study)}. <a href="${K.pdf}" target="_blank" rel="noopener">Read the full consent form (PDF)</a>.</p>
    <p>${esc(K.lead)}</p>
    <fieldset class="declarations"><legend class="sr">Consent statements</legend>
      ${K.declarations.map((d, i) => `<label class="r"><input type="checkbox" data-i="${i}"> <span>${esc(d)}</span></label>`).join('')}</fieldset>
    <div class="fields">
      <label>Your full name (this is your signature)<input type="text" id="name" maxlength="120" autocomplete="name"></label>
      <label>Date<input type="text" value="${esc(today)}" readonly></label>
    </div>
    <p style="margin-bottom:var(--s1)"><b>Draw your signature</b> (with your mouse, trackpad or finger)</p>
    <canvas class="sig" id="sig" width="600" height="180" aria-label="Signature drawing area (required)"></canvas>
    <div class="actions" style="margin-top:var(--s2)"><button type="button" id="clear">Clear drawing</button></div>
    <p class="muted">${esc(K.sign_note)}</p>
    <div class="err" id="err"></div>
    <div class="actions"><button id="back">Back</button><button class="primary" id="go">I agree, start the study</button></div></div>`);
  show(el);
  const cv = el.querySelector('#sig'), g = cv.getContext('2d');
  let drawing = false, drawn = false;
  g.lineWidth = 3; g.lineCap = 'round'; g.strokeStyle = '#fff';
  const at = e => { const r = cv.getBoundingClientRect(); return [(e.clientX - r.left) * cv.width / r.width, (e.clientY - r.top) * cv.height / r.height]; };
  cv.onpointerdown = e => { drawing = drawn = true; cv.setPointerCapture(e.pointerId); g.beginPath(); g.moveTo(...at(e)); };
  cv.onpointermove = e => { if (drawing) { g.lineTo(...at(e)); g.stroke(); } };
  cv.onpointerup = cv.onpointercancel = () => { drawing = false; };
  el.querySelector('#clear').onclick = () => { g.clearRect(0, 0, cv.width, cv.height); drawn = false; };
  el.querySelector('#back').onclick = () => go('start');
  el.querySelector('#go').onclick = async () => {
    const err = el.querySelector('#err'), agreed = [...el.querySelectorAll('.declarations input')].map(c => c.checked);
    const name = el.querySelector('#name').value.trim();
    if (!agreed.every(Boolean)) { err.textContent = 'Please tick every statement to take part. If you do not agree with one, you do not have to take part.'; return; }
    if (!name) { err.textContent = 'Please type your full name as your signature.'; el.querySelector('#name').focus(); return; }
    if (!drawn) { err.textContent = 'Please draw your signature in the box.'; cv.scrollIntoView({block: 'center'}); return; }
    try {
      const r = await api('/api/start', 'POST', {pin: S.pin, consent: {name, agreed, signature: cv.toDataURL('image/png')}});
      Object.assign(S, {code: r.code, token: r.token, pin: null, dassIdx: 0});
      go('demographics');
    } catch (e) { err.textContent = /PIN/.test(e.message) ? 'That access code is not right. Go back and check it.' : e.message; }
  };
}

// ---------- remote mic check: rate, device type and a short voice test, with fixes for each problem ----------
const MIC_TIPS = {
  blocked: ['Click the lock or settings icon next to the web address and set Microphone to Allow, then reload this page.',
    'On a Mac, also open System Settings > Privacy & Security > Microphone and allow your browser.'],
  rate: ['If you use Bluetooth headphones or AirPods, disconnect them, or choose your computer\'s built-in microphone in the list above. Bluetooth microphones switch to a low-quality mode.',
    'Windows: Settings > System > Sound > your microphone > Properties, and set the format to 48000 Hz.',
    'Mac: open Audio MIDI Setup, select your microphone and set the format to 48,000 Hz.', 'Then choose your microphone again in the list above.'],
  bt: ['Bluetooth microphones record at lower quality. Use your computer\'s built-in microphone or a wired one if you can.'],
  quiet: ['Move closer to the microphone.', 'Turn up the input volume. Mac: System Settings > Sound > Input. Windows: Settings > System > Sound > Input volume.',
    'Check the microphone is not muted (some laptops have a mute key or switch).'],
  loud: ['Move a little further from the microphone.', 'Turn down the input volume in your sound settings.'],
  noisy: ['Find a quieter place and close the door.', 'Turn off fans, air-conditioning, TV or music if you can.'],
  browser: ['This works best in Google Chrome or Microsoft Edge on a computer.'],
};
const BLUETOOTH = /bluetooth|airpods|hands-?free|headset|buds|bt /i;
const SAMPLE_LINE = 'Today I woke up, had something to eat, checked my messages and got ready for the day.';

// Voice test: 1.5 s of quiet (noise floor), then 5 s reading a sentence. Levels are sampled from the live meter.
function micTest(onStage) {
  return new Promise(resolve => {
    const quiet = [], speech = [], t0 = performance.now();
    const loop = () => {
      const t = (performance.now() - t0) / 1000, p = MesaRecorder.level();
      if (t < 1.5) quiet.push(p); else if (t < 6.5) speech.push(p);
      onStage(t < 1.5 ? 'quiet' : 'speak', Math.max(0, Math.ceil(6.5 - t)));
      if (t < 6.5) return requestAnimationFrame(loop);
      const q = (a, f) => { const s = [...a].sort((x, y) => x - y); return s[Math.min(s.length - 1, Math.floor(f * s.length))] || 0; };
      resolve({noise: +q(quiet, .5).toFixed(4), speech: +q(speech, .9).toFixed(4), clip: +(speech.filter(v => v > .98).length / (speech.length || 1)).toFixed(3)});
    };
    loop();
  });
}
function micVerdict(r) {
  if (r.speech < 0.04) return ['bad', 'Too quiet', 'We could barely hear you.', 'quiet'];
  if (r.clip > 0.03) return ['bad', 'Too loud', 'Your voice is distorting.', 'loud'];
  if (r.speech < r.noise * 2) return ['bad', 'Too noisy', 'Background noise is almost as loud as your voice.', 'noisy'];
  if (r.noise > 0.05 || r.speech < r.noise * 4) return ['warn', 'A bit noisy', 'It works, but a quieter place would help.', 'noisy'];
  return ['ok', 'Sounds good', 'Your voice comes through clearly.', null];
}

function tReady() {
  SESS.phase = 'ready';
  const chrome = /Chrome|Edg\//.test(navigator.userAgent) && !/Mobi/.test(navigator.userAgent);
  const el = node(`<div class="card"><p class="eyebrow">Last part</p>
    ${qHead('<h1>Spoken interview</h1>', 'Spoken interview. ' + C.interview.remote_opening)}
    <p>${esc(C.interview.remote_opening)}</p>
    <div class="info"><h2>Microphone check</h2>
      <p class="muted">This takes about 20 seconds and makes sure your answers record clearly.</p>
      <div id="micbox"></div>
      <ul class="checks-list" id="checks"></ul>
      <div class="actions"><button id="test" disabled>Test my voice</button></div>
      <div id="testbox" class="script" hidden></div>
    </div>
    <div class="err" id="err"></div>
    <div class="actions"><button class="primary" id="go" disabled>Continue to the interview</button><button class="quiet" id="anyway" hidden>Continue anyway</button></div></div>`);
  show(el);
  const $ = s => el.querySelector(s), state = {browser: chrome ? 'ok' : 'warn', test: null};
  const row = (status, title, detail, tips) => `<li class="chk ${status}"><span class="ico" aria-hidden="true">${{ok: '✓', warn: '!', bad: '✕', wait: '•'}[status]}</span>
    <div><b>${esc(title)}</b>${detail ? ` <span class="muted">${esc(detail)}</span>` : ''}${tips ? `<ul>${MIC_TIPS[tips].map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : ''}</div></li>`;
  const draw = () => {
    const m = SESS.mic, rateOk = m && m.rate >= 44100, bt = m && BLUETOOTH.test(m.label);
    const v = state.test && micVerdict(state.test);
    $('#checks').innerHTML = [
      row(state.browser, chrome ? 'Browser supported' : 'Browser may not be supported', '', chrome ? null : 'browser'),
      m ? row('ok', 'Microphone allowed', m.label) : row(state.blocked ? 'bad' : 'wait', state.blocked ? 'Microphone blocked' : 'Allow the microphone', state.blocked ? '' : 'Press Enable microphone above.', state.blocked ? 'blocked' : null),
      m ? row(rateOk ? 'ok' : 'bad', rateOk ? 'Recording quality OK' : 'Recording quality too low', `${(m.rate / 1000).toFixed(1)} kHz${rateOk ? '' : ' (needs 44.1 kHz or more)'}`, rateOk ? null : 'rate') : '',
      m && bt ? row('warn', 'Bluetooth microphone', '', 'bt') : '',
      m ? row(v ? v[0] : 'wait', v ? 'Voice test: ' + v[1] : 'Voice test', v ? v[2] : 'Press Test my voice.', v ? v[3] : null) : '',
    ].join('');
    const pass = m && rateOk && v && v[0] !== 'bad';
    $('#go').disabled = !pass;
    $('#anyway').hidden = !(m && state.test && !pass);   // after one full check, never trap a participant
  };
  const box = micPanel(() => { state.blocked = false; $('#test').disabled = false; draw(); });
  const enableBtn = box.querySelector('#enable'), origEnable = enableBtn.onclick;
  enableBtn.onclick = async () => { await origEnable(); if (!SESS.mic || !MesaRecorder.ready) { state.blocked = true; draw(); } };
  $('#micbox').appendChild(box);
  draw();
  $('#test').onclick = async () => {
    $('#test').disabled = true; $('#testbox').hidden = false;
    state.test = await micTest((stage, left) => {
      $('#testbox').innerHTML = stage === 'quiet' ? '<b>Stay quiet for a moment...</b>'
        : `<b>Now read this aloud (${left} s):</b><br>"${esc(SAMPLE_LINE)}"`;
    });
    $('#testbox').hidden = true; $('#test').disabled = false; $('#test').textContent = 'Test again';
    draw();
  };
  const begin = forced => {
    SESS.micCheck = {rate: SESS.mic.rate, label: SESS.mic.label, browser: state.browser, ...state.test, verdict: micVerdict(state.test)[1], forced};
    SESS.t0 = performance.now(); SESS.qIdx = 0; SESS.clips = {};
    SESS.events = [{t: 0, event: 'mic_check', ...SESS.micCheck}];
    SESS.phase = 'q'; tQuestion();
  };
  $('#go').onclick = () => begin(false);
  $('#anyway').onclick = () => begin(true);
}

// ---------- remote interview: one recording per question, with start / pause / resume / stop ----------
function tQuestion() {
  SESS.phase = 'q';
  const qs = sQuestions(), i = SESS.qIdx, q = qs[i], last = i === qs.length - 1;
  const el = node(`<div class="card">
    <div class="progress"><div style="width:${(i / qs.length) * 100}%"></div></div>
    <p class="eyebrow">${esc(q.section)} · Question ${i + 1} of ${qs.length}</p>
    ${qHead(`<p class="big">${esc(q.text)}</p>`, q.text)}
    <div class="recbox">
      <div class="recstate" id="state" role="status"></div>
      <div class="actions" id="ctrl" style="margin-top:var(--s3)"></div>
      <div class="meter" id="meter" style="margin-top:var(--s3)"><div></div></div>
      <div id="saved"></div>
    </div>
    <p class="muted">Press Start when you are ready to answer, Pause if you need a moment, and Stop when you have finished. Your answer is saved as soon as you stop. To skip a question, press Next without recording.</p>
    <p class="err" id="err" role="alert"></p>
    <div class="actions"><button id="prev" ${i === 0 ? 'disabled' : ''}>Previous</button><button class="primary" id="next">${last ? 'Finish interview' : 'Next question'}</button></div></div>`);
  show(el);
  sMeter(el.querySelector('#meter'));
  const $ = s => el.querySelector(s), log = event => SESS.events.push({t: +snow().toFixed(2), q: q.id, event});
  let mode = SESS.clips[q.id] ? 'done' : 'idle', timer = null, silentWarned = false;

  const draw = () => {
    const c = SESS.clips[q.id], secs = MesaRecorder.recording ? MesaRecorder.seconds : c ? c.seconds : 0;
    $('#state').className = 'recstate ' + mode;
    $('#state').innerHTML = {
      idle: 'Not recorded yet',
      rec: `<span class="dot" aria-hidden="true"></span> Recording ${sfmt(secs)}`,
      paused: `Paused at ${sfmt(secs)}`,
      saving: 'Saving your answer...',
      done: c && c.error ? `<span class="err">Not saved: ${esc(c.error)}</span>` : c && c.qc && !c.qc.ok
        ? `Saved (${sfmt(secs)}). <span class="err">It may not be very clear: it could be too quiet, too loud or noisy. You can record it again.</span>`
        : `<span class="ok">✓ Answer saved (${sfmt(secs)})</span>`,
    }[mode];
    const B = (id, label, primary) => `<button id="${id}"${primary ? ' class="primary"' : ''}>${label}</button>`;
    $('#ctrl').innerHTML = {
      idle: B('start', '● Start recording', true),
      rec: B('pause', '❚❚ Pause') + B('stop', '■ Stop', true),
      paused: B('resume', '▶ Resume', true) + B('stop', '■ Stop'),
      saving: '',
      done: (c && c.error ? B('retry', 'Try saving again', true) : '') + B('redo', '↻ Record again'),
    }[mode];
    $('#saved').innerHTML = mode === 'done' && c && c.url ? `<audio controls src="${c.url}" style="width:100%;margin-top:var(--s3)"></audio>` : '';
    const on = (id, f) => { const b = el.querySelector('#' + id); if (b) b.onclick = f; };
    on('start', start); on('redo', () => { if (confirm('Record this answer again? The new recording replaces the saved one.')) start(); });
    on('pause', () => { MesaRecorder.paused = true; mode = 'paused'; log('pause'); draw(); });
    on('resume', () => { MesaRecorder.paused = false; mode = 'rec'; log('resume'); draw(); });
    on('stop', stop); on('retry', () => upload(SESS.clips[q.id]));
    $('#next').disabled = $('#prev').disabled = mode === 'saving';
    if (i === 0) $('#prev').disabled = true;
  };
  async function start() {
    $('#err').textContent = '';
    await MesaRecorder.start(); mode = 'rec'; silentWarned = false; log('start');
    timer = setInterval(() => {
      if (!el.isConnected) return clearInterval(timer);
      if (mode === 'rec' && !silentWarned && MesaRecorder.seconds > 4 && MesaRecorder.peak < 0.002) {
        silentWarned = true; $('#err').textContent = 'No sound detected. Check that your microphone is on and not muted.';
      }
      if (mode === 'rec' || mode === 'paused') $('#state').innerHTML = (mode === 'rec' ? '<span class="dot" aria-hidden="true"></span> Recording ' : 'Paused at ') + sfmt(MesaRecorder.seconds);
    }, 250);
    draw();
  }
  async function stop() {
    clearInterval(timer);
    const r = MesaRecorder.stop(); log('stop');
    const old = SESS.clips[q.id]; if (old && old.url) URL.revokeObjectURL(old.url);
    const c = SESS.clips[q.id] = {blob: r.blob, seconds: r.seconds, url: URL.createObjectURL(r.blob)};
    await upload(c);
  }
  async function upload(c) {
    mode = 'saving'; draw();
    try { c.qc = await sPost(`/api/audio/${S.code}?q=${encodeURIComponent(q.id)}&device=${encodeURIComponent(SESS.mic ? SESS.mic.label : '')}`, c.blob, true); c.error = null; }
    catch (e) { c.error = e.message; }
    if (el.isConnected) { mode = 'done'; draw(); }
  }
  const move = async d => {
    if (mode === 'rec' || mode === 'paused') await stop();
    const c = SESS.clips[q.id];
    if (c && c.error) { $('#err').textContent = 'This answer has not been saved yet. Press Try saving again, or record it again.'; return; }
    if (!c) log('skip');
    if (d > 0 && last) { SESS.phase = 'closing'; return tClosing(); }
    SESS.qIdx = i + d; tQuestion();
  };
  $('#prev').onclick = () => move(-1);
  $('#next').onclick = () => move(1);
  draw();
}

function tClosing() {
  const el = node(`<div class="card narrow"><div class="progress"><div style="width:100%"></div></div>
    <p class="eyebrow">Interview complete</p>
    ${qHead(`<div class="script">${esc(C.interview.remote_closing)}</div>`, C.interview.remote_closing)}
    <p class="err" id="err" role="alert"></p>
    <div class="actions"><button id="prev">Back to the last question</button><button class="primary" id="finish">Finish</button></div></div>`);
  show(el);
  el.querySelector('#prev').onclick = () => { SESS.phase = 'q'; SESS.qIdx = sQuestions().length - 1; tQuestion(); };
  el.querySelector('#finish').onclick = async () => {
    try { await sPost(`/api/interview_log/${S.code}`, [...SESS.events, {t: +snow().toFixed(2), event: 'finish'}]); go('done'); }
    catch (e) { el.querySelector('#err').textContent = 'Could not save: ' + e.message + '. Check your connection and press Finish again.'; }
  };
}

function tDone() {
  show(node(`<div class="card narrow"><h1>Thank you</h1>
    <p>You have finished. Your answers and recording have been saved under this participant code:</p>
    <div class="code">${esc(S.code)}</div>
    <p class="muted">Keep this code. If you later want to withdraw before data analysis begins, email the researcher at 22101877@imail.sunway.edu.my with your code and everything will be deleted.</p>
    <p class="muted">If the study brought up difficult feelings, support is available:</p>${supportHtml()}</div>`));
  S.dass = {}; S.text = {}; S.demo = {}; clearDraft();
}

window.MESA_HOOKS = REMOTE
  ? {start: tWelcome, consent: tConsent, interview: sInterview, done: tDone, cancel: sCancel, speaking: sSpeaking}
  : {start: sStart, intro: sIntro, interview: sInterview, done: sDone, cancel: sCancel, speaking: sSpeaking};

document.addEventListener('keydown', e => {
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) return;
  if (e.key === 'ArrowRight') sMove(1);
  if (e.key === 'ArrowLeft') sMove(-1);
});
document.addEventListener('visibilitychange', () => {
  if (SESS.phase === 'recording') SESS.events.push({t: +snow().toFixed(2), event: document.hidden ? 'tab_hidden' : 'tab_visible'});
});
window.addEventListener('beforeunload', e => { if (MesaRecorder.recording) { e.preventDefault(); e.returnValue = ''; } });
