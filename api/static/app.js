// MESA proof of concept: one app, three views on the same model.
//   /student     self-check with gentle wording and support links, no scores
//   /counsellor  full screening output plus a history kept only in this browser tab
//   /research    model accuracy and insights from the training outputs
const app = document.getElementById('app');
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const node = html => { const t = document.createElement('template'); t.innerHTML = html.trim(); return t.content.firstElementChild; };
const pct = v => Math.round(v * 100) + '%';
const SCALES = ['depression', 'anxiety', 'stress'];
const cap = s => s[0].toUpperCase() + s.slice(1);
const BAND = {normal: 'Normal', mild: 'Mild', moderate_or_above: 'Moderate or above', moderate: 'Moderate', severe: 'Severe', extremely_severe: 'Extremely severe'};
let C = null, MODEL = null;

function show(el) { app.replaceChildren(el); window.scrollTo(0, 0); }
const supportHtml = () => '<ul class="support">' + C.support.map(s => `<li><b>${esc(s.name)}</b>: ${esc(s.detail)}</li>`).join('') + '</ul>';
const hbar = (label, v, cls = '', fmt = pct) => `<div class="hbar"><span>${esc(label)}</span><div class="track"><div class="fill ${cls}" style="width:${pct(v)}"></div></div><span>${fmt(v)}</span></div>`;

// ---------- shared input: written answer and/or a voice recording ----------
function inputPanel({title, intro, prompt, button, onResult}) {
  let blob = null, recording = false;
  const el = node(`<div class="card">
    <h1>${esc(title)}</h1><p class="muted">${esc(intro)}</p>
    <p class="big" style="max-width:32ch;margin:var(--s5) 0">${esc(prompt)}</p>
    <div class="split">
      <div><h2>Write it</h2><textarea id="t" maxlength="20000" aria-label="${esc(prompt)}" placeholder="Type here (optional)"></textarea></div>
      <div><h2>Or say it</h2>
        <p class="muted">Speak for 30 seconds or more in a quiet place. The recording is analysed and then deleted.</p>
        <div class="actions" style="margin-top:0"><button id="rec">Start recording</button><span class="muted" id="time"></span></div>
        <div class="meter" style="margin-top:var(--s3)"><div id="lvl"></div></div>
        <audio id="play" controls hidden></audio>
        <p class="err" id="micerr"></p>
      </div>
    </div>
    <p class="err" id="err"></p>
    <div class="actions"><button class="primary" id="go">${esc(button)}</button><span class="muted" id="busy"></span></div></div>`);
  show(el);
  const $ = s => el.querySelector(s);
  let t0 = 0, timer = null;
  const meter = () => { if (!el.isConnected) return; $('#lvl').style.width = Math.min(100, MesaRecorder.level() * 100) + '%'; requestAnimationFrame(meter); };
  $('#rec').onclick = async () => {
    $('#micerr').textContent = '';
    if (!recording) {
      try { if (!MesaRecorder.ready) await MesaRecorder.enable(); } catch (e) { $('#micerr').textContent = 'Microphone blocked or unavailable: ' + e.message; return; }
      meter(); await MesaRecorder.start(); recording = true; t0 = Date.now();
      $('#rec').textContent = 'Stop recording'; $('#play').hidden = true;
      timer = setInterval(() => { $('#time').textContent = Math.round((Date.now() - t0) / 1000) + ' s'; }, 250);
    } else {
      clearInterval(timer); recording = false;
      blob = MesaRecorder.stop().blob;
      $('#rec').textContent = 'Record again'; $('#play').src = URL.createObjectURL(blob); $('#play').hidden = false;
    }
  };
  $('#go').onclick = async () => {
    const text = $('#t').value.trim();
    if (recording) { $('#err').textContent = 'Stop the recording first.'; return; }
    if (!text && !blob) { $('#err').textContent = 'Write something, record your voice, or both.'; return; }
    const fd = new FormData();
    if (text) fd.append('text', text);
    if (blob) fd.append('audio', blob, 'answer.wav');
    $('#err').textContent = ''; $('#go').disabled = true; $('#busy').textContent = 'Analysing... the first run can take a minute while the models load.';
    try {
      const r = await fetch('/predict', {method: 'POST', body: fd});
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail || r.statusText);
      onResult(j, {text: !!text, voice: !!blob});
    } catch (e) { $('#err').textContent = e.message; $('#go').disabled = false; $('#busy').textContent = ''; }
  };
}

// ---------- home ----------
function home() {
  show(node(`<div><div class="hero" style="margin-bottom:var(--s5)"><p class="tag">Proof of concept</p><h1 class="mark">MESA</h1>
    <p class="sub">Multimodal Emotion and Stress Assessment</p>
    <p class="tagline">One model, three ways to use it. Pick a view.</p></div>
    <div class="roles">
      <a href="/student"><div class="card"><p class="eyebrow">For students</p><h2>Check in with yourself</h2>
        <p class="muted">Write or speak about how you have been feeling and get a gentle summary with places to find support.</p></div></a>
      <a href="/counsellor"><div class="card"><p class="eyebrow">For counsellors</p><h2>Screening tool</h2>
        <p class="muted">Analyse a student's written and spoken answers. See estimated DASS-21 bands, confidence, and how text and voice each contributed.</p></div></a>
      <a href="/research"><div class="card"><p class="eyebrow">For researchers</p><h2>Model results</h2>
        <p class="muted">Accuracy of the text, voice and combined models, and what each one picks up.</p></div></a>
    </div>
    <p class="muted" style="margin-top:var(--s6)">MESA is a research screening aid. It does not diagnose anyone and it is not a substitute for professional help.</p></div>`));
}

// ---------- student ----------
const GENTLE = {normal: 'Within the usual range', mild: 'Some signs', moderate: 'Signs worth talking about', moderate_or_above: 'Signs worth talking about',
  severe: 'Signs worth talking about', extremely_severe: 'Signs worth talking about'};
const NOUN = {depression: 'Low mood', anxiety: 'Anxiety', stress: 'Stress'};

function student() {
  inputPanel({title: 'Check in with yourself', intro: 'Nothing you write or say is saved. This is not a diagnosis.',
    prompt: C.prompts[0].text, button: 'See my summary', onResult: j => {
      const high = SCALES.some(s => j.results[s].band !== 'normal' && j.results[s].band !== 'mild');
      show(node(`<div class="card narrow"><h1>Your summary</h1>
        <p>${high ? 'Some of what you shared suggests things may be hard for you at the moment. You do not have to deal with it alone. Talking to someone you trust or a counsellor can really help.'
          : 'Thank you for checking in. Here is a gentle summary of what you shared.'}</p>
        <div class="scales">${SCALES.map(s => `<div class="scale"><h3>${NOUN[s]}</h3><span class="pill ${j.results[s].band}">${GENTLE[j.results[s].band]}</span></div>`).join('')}</div>
        <div class="info"><h2>${high ? 'Support you can reach today' : 'If you ever need support'}</h2>${supportHtml()}</div>
        <p class="muted">This is not a diagnosis. The summary comes from an AI research model and can be wrong. If you are worried about how you feel, please talk to a professional.</p>
        <div class="actions"><button class="primary" id="again">Check in again</button></div></div>`));
      document.getElementById('again').onclick = student;
    }});
}

// ---------- counsellor ----------
const HKEY = 'mesa-counsellor-history';
const history = () => { try { return JSON.parse(sessionStorage.getItem(HKEY) || '[]'); } catch (e) { return []; } };

function counsellorResult(entry) {
  const R = entry.results;
  show(node(`<div class="card"><p class="eyebrow">${esc(entry.ref || 'Unlabelled')} · ${esc(new Date(entry.at).toLocaleString('en-GB'))} · ${entry.used.text ? 'text' : ''}${entry.used.text && entry.used.voice ? ' + ' : ''}${entry.used.voice ? 'voice' : ''}</p>
    <h1>Screening result</h1>
    <div class="scales">${SCALES.map(s => {
      const r = R[s];
      return `<div class="scale"><h3>${cap(s)}</h3><p><span class="pill ${r.band}">${BAND[r.band]}</span> <span class="muted">confidence ${pct(r.confidence)}</span></p>
        ${Object.entries(r.probabilities).map(([b, v]) => hbar(BAND[b], v, b === r.band ? '' : 'dim')).join('')}
        <p class="muted" style="margin:var(--s3) 0 0">Weight given to each input</p>
        ${hbar('Text', r.modality_weights.text)}${hbar('Voice', r.modality_weights.speech, 'alt')}</div>`;
    }).join('')}</div>
    <p class="muted">${esc(entry.disclaimer)} Bands estimate DASS-21 severity from language and voice. Confirm with the DASS-21 itself and a clinical conversation.</p>
    <div class="info"><h2>Referral options</h2>${supportHtml()}</div>
    <div class="actions"><button class="primary" id="new">New assessment</button></div></div>`));
  document.getElementById('new').onclick = counsellor;
}

function counsellor() {
  const H = history();
  inputPanel({title: 'Screening tool', intro: 'Ask the student the question below. Type their written answer, record them speaking, or both.',
    prompt: C.prompts[0].text, button: 'Analyse', onResult: (j, used) => {
      const entry = {at: Date.now(), ref: document.getElementById('ref').value.trim(), used, results: j.results, disclaimer: j.disclaimer};
      try { sessionStorage.setItem(HKEY, JSON.stringify([entry, ...history()].slice(0, 50))); } catch (e) {}
      counsellorResult(entry);
    }});
  const card = app.querySelector('.card');
  card.insertBefore(node(`<p><label>Reference (optional, no names or ID numbers)<input type="text" id="ref" maxlength="40" placeholder="e.g. Session 3"></label></p>`), card.querySelector('.big'));
  app.appendChild(node(`<div class="card hist"><h2>Earlier in this session</h2>
    ${H.length ? H.map((e, i) => `<button data-i="${i}">${esc(e.ref || 'Unlabelled')} · ${esc(new Date(e.at).toLocaleTimeString('en-GB'))} · ${SCALES.map(s => BAND[e.results[s].band]).join(' / ')}</button>`).join('')
      + '<div class="actions"><button class="quiet" id="clear">Clear history</button></div>'
      : '<p class="muted">None yet. Results are kept only in this browser tab and disappear when it closes.</p>'}</div>`));
  app.querySelectorAll('.hist [data-i]').forEach(b => b.onclick = () => counsellorResult(H[+b.dataset.i]));
  const clr = document.getElementById('clear'); if (clr) clr.onclick = () => { sessionStorage.removeItem(HKEY); counsellor(); };
}

// ---------- research ----------
async function research() {
  const d = await (await fetch('/api/results')).json();
  if (!d.results) {
    show(node(`<div class="card narrow"><h1>Model results</h1><p>No results yet. Train the model first:</p>
      <div class="script"><code>python -m ml.train --data data/raw</code><br><code>python -m ml.insights --data data/raw</code></div></div>`));
    return;
  }
  const R = d.results, I = d.insights, m = d.meta || {};
  const cond = {text: ['Text', 'alt'], speech: ['Voice', 'dim'], fusion: ['Combined', '']};
  const el = node(`<div>
    <div class="card"><p class="eyebrow">Research view</p><h1>Model results</h1>
      <div class="fields" style="margin-bottom:0">
        <div><p class="muted">Participants</p><p class="stat">${R.n}</p></div>
        <div><p class="muted">Classes</p><p class="stat">${R.collapse3 ? '3' : '5'}</p></div>
        <div><p class="muted">Trained</p><p class="stat" style="font-size:1.1rem">${esc((m.trained_at || '').replace('T', ' '))}</p></div>
        <div><p class="muted">Encoders</p><p style="margin:0">${esc(m.text_model || '?')}<br>${esc(m.speech_model || '?')}</p></div>
      </div>
      <p class="muted" style="margin-top:var(--s4)">Macro F1 from participant-level cross-validation, with 95% bootstrap intervals. Chance level for 3 balanced classes is about 0.33.</p></div>
    <div class="scales">${SCALES.map(s => {
      const r = R.subscales[s];
      return `<div class="card" style="margin:0"><h2>${cap(s)}</h2>
        ${Object.entries(cond).map(([c, [lab, cls]]) => hbar(`${lab} [${r.ci95[c].map(v => v.toFixed(2)).join(', ')}]`, r.metrics[c].macro_f1, cls, v => v.toFixed(2))).join('')}
        <p class="muted" style="margin-top:var(--s3)">Combined vs text ${r.paired.fusion_minus_text.mean >= 0 ? '+' : ''}${r.paired.fusion_minus_text.mean.toFixed(3)} (p = ${r.paired.fusion_minus_text.p_one_sided.toFixed(2)}),
          vs voice ${r.paired.fusion_minus_speech.mean >= 0 ? '+' : ''}${r.paired.fusion_minus_speech.mean.toFixed(3)} (p = ${r.paired.fusion_minus_speech.p_one_sided.toFixed(2)})</p>
        <table class="cm"><tr><th>True \\ predicted</th>${['N', 'Mi', 'Mo+'].map(h => `<th>${h}</th>`).join('')}</tr>
          ${r.confusion_fusion.map((row, i) => `<tr><th>${['Normal', 'Mild', 'Moderate+'][i]}</th>${row.map(v => `<td>${v}</td>`).join('')}</tr>`).join('')}</table></div>`;
    }).join('')}</div>
    ${I ? `<div class="card"><h2>Insights</h2><p class="muted">Exploratory. With a small sample, treat these as leads to discuss, not findings.</p>
      <div class="scales">${SCALES.map(s => {
        const e = I.errors[s], w = I.words[s], g = I.regression[s];
        return `<div class="scale"><h3>${cap(s)}</h3>
          <p class="muted">Leans on <b>${e.leans_on === 'speech' ? 'voice' : 'text'}</b>. Text and voice agree on ${pct(e.text_speech_agree)} of participants; at least one is right for ${pct(e.either_modality_correct)}.</p>
          <p class="muted" style="margin-bottom:var(--s1)">Words linked to higher scores</p><div class="words">${w.elevated.slice(0, 6).map(x => `<span>${esc(x.word)}</span>`).join('')}</div>
          <p class="muted" style="margin:var(--s3) 0 0">Score regression (Spearman rho): text ${g.text.spearman.toFixed(2)}, voice ${g.speech.spearman.toFixed(2)}, combined ${g.fusion.spearman.toFixed(2)}</p></div>`;
      }).join('')}</div></div>` : ''}</div>`);
  show(el);
}

(async () => {
  const path = location.pathname.replace(/\/$/, '') || '/';
  document.querySelectorAll('header nav a').forEach(a => { if (a.getAttribute('href') === path) a.setAttribute('aria-current', 'page'); });
  [C, MODEL] = await Promise.all([fetch('/static/content.json').then(r => r.json()), fetch('/api/model').then(r => r.json())]);
  document.getElementById('demo').hidden = !MODEL.demo;
  if ((path === '/student' || path === '/counsellor') && !MODEL.trained) {
    show(node(`<div class="card narrow"><h1>Model not trained yet</h1><p>Run <code>python -m ml.train --data data/raw</code>, then reload this page.</p></div>`));
    return;
  }
  ({'/student': student, '/counsellor': counsellor, '/research': research}[path] || home)();
})();
