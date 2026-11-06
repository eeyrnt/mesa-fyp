// MESA proof of concept: one app, three views on the same model.
//   /student     chat-style check-in with gentle wording and support links, no scores
//   /counsellor  full screening output plus a history kept only in this browser tab
//   /research    model accuracy, single modality vs multimodal, and insights
// Accessibility settings (larger text, high contrast, read aloud, visual alerts, reduce motion) live in localStorage.
const app = document.getElementById('app');
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const node = html => { const t = document.createElement('template'); t.innerHTML = html.trim(); return t.content.firstElementChild; };
const pct = v => Math.round(v * 100) + '%';
const SCALES = ['depression', 'anxiety', 'stress'];
const cap = s => s[0].toUpperCase() + s.slice(1);
const BAND = {normal: 'Normal', mild: 'Mild', moderate_or_above: 'Moderate or above', moderate: 'Moderate', severe: 'Severe', extremely_severe: 'Extremely severe'};
const SPEAKER = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M11 5 6 9H2v6h4l5 4V5z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14"/></svg>';
const MIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5"/></svg>';
let C = null, MODEL = null;

// ---------- accessibility ----------
const AKEY = 'mesa-a11y';
const A = (() => { try { return JSON.parse(localStorage.getItem(AKEY)) || {}; } catch (e) { return {}; } })();
const AOPTS = [
  ['large', 'Larger text', 'Bigger text and buttons across the site.'],
  ['contrast', 'High contrast', 'Black background, white text and yellow highlights.'],
  ['read', 'Read aloud', 'Reads each screen and every Mesa message out loud using your browser voice.'],
  ['visual', 'Visual alerts', 'Highlights new messages and shows a large recording banner, so nothing depends on sound.'],
  ['calm', 'Reduce motion', 'Turns off animations and the typing delay in the chat.'],
];
const PRESETS = {vision: {large: 1, contrast: 1, read: 1, visual: 0, calm: 1}, hearing: {large: 0, contrast: 0, read: 0, visual: 1, calm: 0},
  off: {large: 0, contrast: 0, read: 0, visual: 0, calm: 0}};
function applyA11y() {
  AOPTS.forEach(([k]) => document.documentElement.classList.toggle('a11y-' + k, !!A[k]));
  try { localStorage.setItem(AKEY, JSON.stringify(A)); } catch (e) {}
  if (!A.read && 'speechSynthesis' in window) speechSynthesis.cancel();
}
function speak(text, force) {
  if (!('speechSynthesis' in window) || (!A.read && !force) || !text) return;
  if (force) speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text); u.lang = 'en-GB'; u.rate = .95; speechSynthesis.speak(u);
}
const hush = () => { if ('speechSynthesis' in window) speechSynthesis.cancel(); };
const sayBtn = (text, label = 'Read aloud') => { const b = node(`<button type="button" class="say" aria-label="${esc(label)}">${SPEAKER}</button>`); b.onclick = () => speak(text, true); return b; };

function a11yPanel(opener) {
  const m = node(`<div class="modal" role="dialog" aria-modal="true" aria-labelledby="a11y-h"><div class="card">
    <h2 id="a11y-h">Accessibility</h2>
    <p class="muted">Pick a preset, or turn options on and off. Saved on this device only.</p>
    <div class="actions" style="margin-top:0"><button data-p="vision">Vision support</button><button data-p="hearing">Hearing support</button><button data-p="off" class="quiet">Reset</button></div>
    <div class="declarations">${AOPTS.map(([k, l, d]) => `<label class="r"><input type="checkbox" data-k="${k}"${A[k] ? ' checked' : ''}><span><b>${l}</b><br><span class="muted">${d}</span></span></label>`).join('')}</div>
    <p class="muted">Everything Mesa says is always shown as text, and voice answers are optional: you can type everything.</p>
    <div class="actions"><button class="primary" id="a11y-done">Done</button></div></div></div>`);
  const close = () => { m.remove(); document.removeEventListener('keydown', key); opener.focus(); };
  const sync = () => m.querySelectorAll('[data-k]').forEach(c => { c.checked = !!A[c.dataset.k]; });
  const key = e => {
    if (e.key === 'Escape') return close();
    if (e.key !== 'Tab') return;
    const f = [...m.querySelectorAll('button,input')], first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  m.querySelectorAll('[data-p]').forEach(b => b.onclick = () => {
    Object.assign(A, PRESETS[b.dataset.p]); applyA11y(); sync();
    if (b.dataset.p === 'vision') speak('Vision support is on. Text is larger, contrast is high, and Mesa will read each screen aloud.', true);
  });
  m.querySelectorAll('[data-k]').forEach(c => c.onchange = () => { A[c.dataset.k] = c.checked ? 1 : 0; applyA11y(); if (c.dataset.k === 'read' && c.checked) speak('Read aloud is on.', true); });
  m.querySelector('#a11y-done').onclick = close;
  m.onclick = e => { if (e.target === m) close(); };
  document.addEventListener('keydown', key);
  document.body.append(m); m.querySelector('button').focus();
}

// show a view; with read aloud on, it reads `say` (default: the heading and the first line)
function show(el, say) {
  hush(); app.replaceChildren(el); window.scrollTo(0, 0);
  const h = el.querySelector('h1');
  if (h) { h.tabIndex = -1; h.focus({preventScroll: true}); }
  if (say !== false) speak(say || [h, el.querySelector('.big, p')].filter(Boolean).map(x => x.textContent).join('. '));
}
const supportHtml = () => '<ul class="support">' + C.support.map(s => `<li><b>${esc(s.name)}</b>: ${esc(s.detail)}</li>`).join('') + '</ul>';
const hbar = (label, v, cls = '', fmt = pct) => `<div class="hbar"><span>${esc(label)}</span><div class="track"><div class="fill ${cls}" style="width:${pct(v)}"></div></div><span>${fmt(v)}</span></div>`;

// joins WAV clips from the recorder (same rate, 16-bit, 44-byte header) into one file for the model
async function joinWav(blobs) {
  if (blobs.length === 1) return blobs[0];
  const bufs = await Promise.all(blobs.map(b => b.arrayBuffer()));
  const n = bufs.reduce((a, b) => a + b.byteLength - 44, 0), out = new Uint8Array(44 + n), v = new DataView(out.buffer);
  out.set(new Uint8Array(bufs[0], 0, 44)); v.setUint32(4, 36 + n, true); v.setUint32(40, n, true);
  let o = 44; bufs.forEach(b => { out.set(new Uint8Array(b, 44), o); o += b.byteLength - 44; });
  return new Blob([out], {type: 'audio/wav'});
}

async function predict(text, audio) {
  const fd = new FormData();
  if (text) fd.append('text', text);
  if (audio) fd.append('audio', audio, 'answer.wav');
  const r = await fetch('/predict', {method: 'POST', body: fd});
  const j = await r.json();
  if (!r.ok) throw new Error(j.detail || r.statusText);
  return j;
}

// ---------- counsellor input: written answer and/or a voice recording ----------
function inputPanel({title, intro, prompt, button, onResult}) {
  let blob = null, recording = false;
  const el = node(`<div class="card">
    <h1>${esc(title)}</h1><p class="muted">${esc(intro)}</p>
    <p class="big" style="max-width:32ch;margin:var(--s5) 0">${esc(prompt)}</p>
    <div class="split">
      <div><h2>Write it</h2><textarea id="t" maxlength="20000" aria-label="${esc(prompt)}" placeholder="Type here (optional)"></textarea></div>
      <div><h2>Or say it</h2>
        <p class="muted">Speak for 30 seconds or more in a quiet place. The recording is analysed and then deleted.</p>
        <div class="recbar" id="recbar" role="status" hidden><span class="dot" aria-hidden="true"></span> Recording <span id="time">0 s</span></div>
        <div class="actions" style="margin-top:0"><button id="rec">Start recording</button></div>
        <div class="meter" style="margin-top:var(--s3)"><div id="lvl"></div></div>
        <audio id="play" controls hidden></audio>
        <p class="err" id="micerr" role="alert"></p>
      </div>
    </div>
    <p class="err" id="err" role="alert"></p>
    <div class="actions"><button class="primary" id="go">${esc(button)}</button><span class="muted" id="busy" role="status"></span></div></div>`);
  show(el);
  const $ = s => el.querySelector(s);
  let t0 = 0, timer = null;
  const meter = () => { if (!el.isConnected) return; $('#lvl').style.width = Math.min(100, MesaRecorder.level() * 100) + '%'; requestAnimationFrame(meter); };
  $('#rec').onclick = async () => {
    $('#micerr').textContent = '';
    if (!recording) {
      try { if (!MesaRecorder.ready) await MesaRecorder.enable(); } catch (e) { $('#micerr').textContent = 'Microphone blocked or unavailable: ' + e.message; return; }
      hush(); meter(); await MesaRecorder.start(); recording = true; t0 = Date.now();
      $('#rec').textContent = 'Stop recording'; $('#play').hidden = true; $('#recbar').hidden = false;
      timer = setInterval(() => { $('#time').textContent = Math.round((Date.now() - t0) / 1000) + ' s'; }, 250);
    } else {
      clearInterval(timer); recording = false; $('#recbar').hidden = true;
      blob = MesaRecorder.stop().blob;
      $('#rec').textContent = 'Record again'; $('#play').src = URL.createObjectURL(blob); $('#play').hidden = false;
    }
  };
  $('#go').onclick = async () => {
    const text = $('#t').value.trim();
    if (recording) { $('#err').textContent = 'Stop the recording first.'; return; }
    if (!text && !blob) { $('#err').textContent = 'Write something, record your voice, or both.'; return; }
    $('#err').textContent = ''; $('#go').disabled = true; $('#busy').textContent = 'Analysing... the first run can take a minute while the models load.';
    try { onResult(await predict(text, blob), {text: !!text, voice: !!blob}); }
    catch (e) { $('#err').textContent = e.message; $('#go').disabled = false; $('#busy').textContent = ''; }
  };
}

// ---------- home ----------
function home() {
  show(node(`<div><div class="hero" style="margin-bottom:var(--s5)"><p class="tag">Proof of concept</p><h1 class="mark">MESA</h1>
    <p class="sub">Multimodal Emotion and Stress Assessment</p>
    <p class="tagline">One model, three ways to use it. Pick a view.</p></div>
    <div class="roles">
      <a href="/student"><div class="card"><p class="eyebrow">For students</p><h2>Check in with Mesa</h2>
        <p class="muted">Chat with Mesa by typing or sending voice messages, and get a gentle summary with places to find support.</p></div></a>
      <a href="/counsellor"><div class="card"><p class="eyebrow">For counsellors</p><h2>Screening tool</h2>
        <p class="muted">Analyse a student's written and spoken answers. See estimated DASS-21 bands, confidence, and how text and voice each contributed.</p></div></a>
      <a href="/research"><div class="card"><p class="eyebrow">For researchers</p><h2>Model results</h2>
        <p class="muted">Text only vs voice only vs combined: does using both make the model more accurate?</p></div></a>
    </div>
    <p class="muted" style="margin-top:var(--s6)">MESA is a research screening aid. It does not diagnose anyone and it is not a substitute for professional help.
      Need larger text, read aloud or visual alerts? Use <b>Accessibility</b> at the top of the page.</p></div>`),
    'MESA, Multimodal Emotion and Stress Assessment. Three views: Student check in, Counsellor screening tool, and Research model results. Use the links at the top of the page.');
}

// ---------- student: chat-style check-in ----------
const GENTLE = {normal: 'Within the usual range', mild: 'Some signs', moderate: 'Signs worth talking about', moderate_or_above: 'Signs worth talking about',
  severe: 'Signs worth talking about', extremely_severe: 'Signs worth talking about'};
const NOUN = {depression: 'Low mood', anxiety: 'Anxiety', stress: 'Stress'};
const CRISIS = /suicid|kill (my ?self|me)|end (my life|it all)|self[- ]?harm|hurt(ing)? my ?self|want(ed)? to die|(don'?t|do not) want to (live|be here)|no reason to live/i;
const REFLECT = [
  [/exam|assignment|deadline|quiz|study|studies|class|lecture|grade|gpa|cgpa|fyp|project|semester/i, 'Uni workload can pile up fast, especially when deadlines bunch together.'],
  [/sleep|tired|exhaust|insomnia|awake|drained/i, 'Being tired makes everything feel heavier. Sleep matters more than people think.'],
  [/family|parent|mum|mom|dad|sibling|brother|sister|home/i, 'Things at home can weigh on you in a way that is hard to switch off.'],
  [/friend|lonely|alone|isolat|relationship|partner|break ?up/i, 'Feeling disconnected from people is hard. Thank you for saying it.'],
  [/money|financ|rent|loan|ptptn|job|part[- ]time|internship/i, 'Money and work worries add a lot of pressure on top of studying.'],
  [/happy|good|great|calm|relaxed|better|excited|grateful/i, 'It is good to hear some of it has been going well.'],
];
const ACK = ['Thanks for sharing that.', 'I appreciate you telling me.', 'That makes sense.', 'Got it, thank you.'];
const MOODS = [['😄', 'Great'], ['🙂', 'Okay'], ['😐', 'Meh'], ['😔', 'Low'], ['😣', 'Rough']];
const MOOD_REPLY = {Great: 'Love that. Let us keep the good energy going.', Okay: 'Okay is a perfectly fine place to be.', Meh: 'Fair enough. Some days are just meh.',
  Low: 'Sorry it is a low day. We will take it slowly.', Rough: 'That sounds tough. I am glad you are checking in.'};
const STEPS = ['Let us start with the big picture.', 'Thanks. Next one.', 'Last one, then I will put together your summary.'];
const TIPS = {stress: 'Pick just one small task to finish today and let the rest wait until tomorrow.',
  anxiety: 'Slow breathing can settle your body: breathe in for 4, out for 6, for about a minute.',
  depression: 'Small things count: a short walk outside, some sunlight, or a message to a friend.'};

const TONE_LABEL = {steady: 'steady and light', gentle: 'extra gentle', careful: 'calm and careful'};

// Two modes. Guided: scripted questions. AI: Gemini writes each reply (server /chat) and MESA's latest result,
// computed from everything the student has typed and said so far, sets the tone. Both end in the same summary.
function student() {
  const texts = [], clips = [], convo = [];
  let step = -1, recording = false, t0 = 0, timer = null, crisisShown = false, ack = 0, ai = false;
  const el = node(`<div class="chat">
    <div class="chat-head"><span class="avatar" aria-hidden="true">M</span>
      <div><h1>Check in with Mesa</h1><p class="muted">Nothing you write or say is saved. Mesa is a research tool, not a diagnosis.</p></div></div>
    <div class="log" id="log" role="log" aria-live="polite" aria-label="Conversation with Mesa"></div>
    <form class="composer" id="comp" hidden>
      <div class="recbar" id="recbar" role="status" hidden><span class="dot" aria-hidden="true"></span> Recording <span id="time">0 s</span>. Press the mic again to send.
        <div class="meter"><div id="lvl"></div></div></div>
      <div class="row-in">
        <label class="sr" for="msg">Your message</label>
        <textarea id="msg" rows="1" maxlength="5000" placeholder="Type a message, or press the mic to talk"></textarea>
        <button type="button" class="say" id="mic" aria-label="Record a voice message">${MIC}</button>
        <button class="primary" id="send" type="submit">Send</button>
      </div>
      <div class="row-sub"><span class="muted">Enter to send, Shift+Enter for a new line.</span><button type="button" class="quiet" id="skip">Skip this one</button></div>
    </form>
    <p class="err" id="err" role="alert"></p></div>`);
  show(el, false);
  const $ = s => el.querySelector(s), log = $('#log'), comp = $('#comp'), msg = $('#msg'), mic = $('#mic');
  const wait = ms => new Promise(r => setTimeout(r, A.calm ? 60 : ms));
  const scroll = () => (log.lastElementChild || log).scrollIntoView({block: 'end', behavior: A.calm ? 'auto' : 'smooth'});
  const typing = () => { const t = node('<div class="msg bot typing" aria-hidden="true"><span></span><span></span><span></span></div>'); log.append(t); scroll(); return t; };

  async function bot(html, cls = '', delay = 400 + Math.min(900, html.length * 10)) {
    const t = typing();
    await wait(delay);
    const m = node(`<div class="msg bot ${cls}"><div class="body">${html}</div></div>`);
    t.replaceWith(m);
    const text = m.textContent.trim();
    m.append(sayBtn(text, 'Read this message aloud')); speak(text); scroll();
    return m;
  }
  function me(html) { log.append(node(`<div class="msg me">${html}</div>`)); scroll(); }
  function chips(options, onPick) {
    const c = node(`<div class="chips" role="group" aria-label="Choose a reply">${options.map(([label], i) => `<button type="button" data-i="${i}">${esc(label)}</button>`).join('')}</div>`);
    c.querySelectorAll('button').forEach(b => b.onclick = () => { c.remove(); onPick(options[+b.dataset.i]); });
    log.append(c); scroll(); c.querySelector('button').focus({preventScroll: true});
  }
  const openInput = () => {
    const skip = $('#skip'), turns = texts.length + clips.length;
    skip.textContent = ai ? 'See my summary' : 'Skip this one'; skip.hidden = ai && turns < 2;
    comp.hidden = false; msg.value = ''; msg.style.height = ''; msg.focus({preventScroll: true}); scroll();
  };

  async function aiStart() {
    const q = 'So, how have you been feeling over the past couple of weeks?';
    await bot(q); convo.push({role: 'model', text: q}); openInput();
  }

  async function aiReply(text, clip) {
    convo.push({role: 'user', text: text || `[Voice message, ${Math.round(clip.seconds)} seconds]`});
    const t = typing();
    let signal = null;
    try { signal = (await predict(texts.join('\n\n'), clips.length ? await joinWav(clips) : null)).results; } catch (e) {}
    try {
      const r = await fetch('/chat', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({messages: convo.slice(-40), signal})});
      const j = await r.json();
      if (!r.ok) throw new Error(j.detail || r.statusText);
      t.remove(); convo.push({role: 'model', text: j.reply});
      const m = await bot(esc(j.reply).replace(/\n/g, '<br>'), j.crisis ? 'alert' : '', 0);
      m.querySelector('.body').append(node(`<p class="tone">Mesa adjusted its tone: ${TONE_LABEL[j.tone] || j.tone}</p>`));
    } catch (e) {
      t.remove(); ai = false;
      await bot('AI chat is not available right now, so let us carry on with a guided check-in instead.');
      return next();
    }
    openInput();
  }

  async function next() {
    step++;
    if (step < C.prompts.length) { await bot(`${STEPS[step] || 'Next one.'} <b>${esc(C.prompts[step].text)}</b>`); openInput(); return; }
    if (!texts.length && !clips.length) {
      await bot('I need at least one answer, typed or spoken, to put a summary together. Want to try again?');
      return chips([['Start over']], student);
    }
    finish();
  }

  async function answer({text, clip}) {
    comp.hidden = true; $('#err').textContent = '';
    if (text) { me(esc(text).replace(/\n/g, '<br>')); texts.push(text); }
    if (clip) {
      clips.push(clip.blob);
      me(`<span class="voice">${MIC} Voice message, ${Math.round(clip.seconds)} s</span><audio controls src="${URL.createObjectURL(clip.blob)}"></audio>`);
    }
    if (text && CRISIS.test(text) && !crisisShown) {
      crisisShown = true;
      const m = await bot(`<b>Thank you for telling me. Your safety matters most right now.</b> Please reach out to someone today:
        <ul class="support"><li><b>Befrienders Malaysia</b>: 03-7627 2929 (24 hours)</li><li><b>Emergency services</b>: 999 if you are in immediate danger</li></ul>
        If you are on campus, Sunway Student Life Counselling is at counselling@sunway.edu.my. You can keep chatting with me too.`, 'alert');
      if (ai) { convo.push({role: 'user', text}, {role: 'model', text: m.textContent.trim()}); return openInput(); }
    } else if (ai) {
      return aiReply(text, clip);
    } else if (clip) {
      await bot(clip.seconds < 8 ? 'Thanks, I got your voice message. If you can, a longer one helps me understand more.' : 'Thanks, I got your voice message.');
    } else {
      const hit = REFLECT.find(([re]) => re.test(text));
      await bot(hit ? hit[1] : ACK[ack++ % ACK.length]);
    }
    next();
  }

  async function finish() {
    await bot('Thank you for sharing all of that. Give me a moment while I look over it.');
    const t = typing();
    let j;
    try { j = await predict(texts.join('\n\n'), clips.length ? await joinWav(clips) : null); }
    catch (e) { t.remove(); await bot('Sorry, something went wrong on my side: ' + esc(e.message)); return chips([['Try again']], finish); }
    t.remove();
    const R = j.results, high = SCALES.some(s => R[s].band !== 'normal' && R[s].band !== 'mild');
    await bot(high ? 'Some of what you shared suggests things may be hard for you at the moment. You do not have to deal with it alone, and talking to someone can really help.'
      : 'Thanks for checking in. From what you shared, things look mostly within the usual range.');
    await bot(`<p class="eyebrow" style="margin-bottom:var(--s2)">Your summary</p><div class="mini">${SCALES.map(s =>
      `<div><span>${NOUN[s]}</span><span class="pill ${R[s].band}">${GENTLE[R[s].band]}</span></div>`).join('')}</div>`, 'result');
    const tips = SCALES.filter(s => R[s].band !== 'normal').map(s => TIPS[s]);
    await bot(tips.length ? 'A few small things that might help:<ul>' + tips.map(x => `<li>${esc(x)}</li>`).join('') + '</ul>'
      : 'Keep doing what is working for you, and check in again whenever you like.');
    await bot(`<b>${high ? 'Support you can reach today' : 'If you ever need support'}</b>${supportHtml()}`);
    await bot('Remember: this summary comes from an AI research model and can be wrong. If you are worried about how you feel, please talk to a professional.');
    chips([['Check in again']], student);
  }

  comp.onsubmit = e => {
    e.preventDefault();
    if (recording) return stopRec();
    const text = msg.value.trim();
    if (!text) { $('#err').textContent = 'Type a message, or press the mic to send a voice message.'; return; }
    answer({text});
  };
  msg.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); comp.requestSubmit(); } };
  msg.oninput = () => { msg.style.height = 'auto'; msg.style.height = Math.min(msg.scrollHeight, window.innerHeight * .3) + 'px'; };
  $('#skip').onclick = async () => {
    if (recording) { MesaRecorder.stop(); resetRec(); }
    comp.hidden = true;
    if (ai) { me('See my summary'); return finish(); }
    me('Skip'); await bot('No problem.'); next();
  };
  const meter = () => { if (!recording) return; $('#lvl').style.width = Math.min(100, MesaRecorder.level() * 100) + '%'; requestAnimationFrame(meter); };
  function resetRec() { clearInterval(timer); recording = false; $('#recbar').hidden = true; mic.classList.remove('on'); mic.setAttribute('aria-label', 'Record a voice message'); }
  function stopRec() { const r = MesaRecorder.stop(); resetRec(); answer({clip: r}); }
  mic.onclick = async () => {
    $('#err').textContent = '';
    if (recording) return stopRec();
    try { if (!MesaRecorder.ready) await MesaRecorder.enable(); }
    catch (e) { $('#err').textContent = 'Microphone blocked or unavailable (' + e.message + '). You can type instead.'; return; }
    hush(); await MesaRecorder.start(); recording = true; t0 = Date.now();
    $('#recbar').hidden = false; mic.classList.add('on'); mic.setAttribute('aria-label', 'Stop and send voice message'); meter();
    timer = setInterval(() => { $('#time').textContent = Math.round((Date.now() - t0) / 1000) + ' s'; }, 250);
  };

  (async () => {
    await bot('Hi, I am Mesa 👋 I am here to help you check in with how you have been feeling.');
    await bot('It takes about three minutes. Type or send voice messages, whichever feels easier. Nothing is saved.');
    if (!MODEL.ai_chat) return mood();
    await bot('You can chat freely with AI Mesa, or do a quick guided check-in. In AI chat, what you type is sent to Google Gemini to write my replies. MESA does not keep it, but please leave out names and personal details.');
    chips([['💬 Chat with AI Mesa', 'ai'], ['🧭 Guided check-in', 'guided']], ([label, mode]) => { me(esc(label)); ai = mode === 'ai'; mood(); });
  })();
  async function mood() {
    await bot('First things first: how is today going?');
    chips(MOODS.map(([e, l]) => [`${e} ${l}`, l]), async ([label, l]) => { me(esc(label)); await bot(MOOD_REPLY[l]); ai ? aiStart() : next(); });
  }
}

// ---------- counsellor ----------
const HKEY = 'mesa-counsellor-history';
const history = () => { try { return JSON.parse(sessionStorage.getItem(HKEY) || '[]'); } catch (e) { return []; } };

function counsellorResult(entry) {
  const R = entry.results;
  show(node(`<div class="card" aria-live="polite"><p class="eyebrow">${esc(entry.ref || 'Unlabelled')} · ${esc(new Date(entry.at).toLocaleString('en-GB'))} · ${entry.used.text ? 'text' : ''}${entry.used.text && entry.used.voice ? ' + ' : ''}${entry.used.voice ? 'voice' : ''}</p>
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
    <div class="actions"><button class="primary" id="new">New assessment</button></div></div>`),
    'Screening result. ' + SCALES.map(s => `${cap(s)}: ${BAND[R[s].band]}, confidence ${pct(R[s].confidence)}`).join('. ') + '.');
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
const COND = {text: ['Text only', 'alt'], speech: ['Voice only', 'dim'], fusion: ['Combined', '']};

// H1: combined (multimodal) beats both single-modality models on macro F1
function verdict(r) {
  const f = r.metrics.fusion.macro_f1, t = r.metrics.text.macro_f1, v = r.metrics.speech.macro_f1, best = Math.max(t, v);
  const p = Math.max(r.paired.fusion_minus_text.p_one_sided, r.paired.fusion_minus_speech.p_one_sided);
  if (f > best && p < .05) return ['ok', 'Supported', 'Combined beats both single models (p < .05).'];
  if (f > best) return ['mild', 'Trend only', `Combined scores highest, but the gain is not significant (p = ${p.toFixed(2)}).`];
  return ['moderate', 'Not supported', `${t >= v ? 'Text' : 'Voice'} alone scores as high or higher.`];
}

function modalityCard(R) {
  const groups = [...SCALES.map(s => [cap(s), c => R.subscales[s].metrics[c].macro_f1]),
    ['Average', c => SCALES.reduce((a, s) => a + R.subscales[s].metrics[c].macro_f1, 0) / SCALES.length]];
  const avg = groups[3][1];
  const rows = SCALES.map(s => {
    const r = R.subscales[s], m = c => r.metrics[c].macro_f1, best = Math.max(m('text'), m('speech')), [cls, label, why] = verdict(r);
    const top = Math.max(m('text'), m('speech'), m('fusion'));
    return `<tr><th scope="row">${cap(s)}</th>${Object.keys(COND).map(c => `<td${m(c) === top ? ' class="best"' : ''}>${m(c).toFixed(2)}</td>`).join('')}
      <td>${m('fusion') - best >= 0 ? '+' : ''}${(m('fusion') - best).toFixed(2)}</td><td><span class="pill ${cls}">${label}</span><br><span class="muted">${esc(why)}</span></td></tr>`;
  }).join('');
  return `<div class="card"><p class="eyebrow">Hypothesis</p><h2>Is multimodal more accurate than a single modality?</h2>
    <p class="muted">We expected the combined model (text and voice together) to beat both single-modality models. Higher macro F1 is better; the dashed line is chance (0.33).</p>
    ${MODEL.demo ? '<p class="note">These numbers come from the synthetic demo data, so they say nothing about the hypothesis yet. Retrain on the real participant data to test it.</p>' : ''}
    <div class="legend" aria-hidden="true">${Object.values(COND).map(([l, c]) => `<span><i class="fill ${c}"></i>${l}</span>`).join('')}</div>
    <div class="gchart" aria-hidden="true">${groups.map(([name, f]) => `<div class="grp"><div class="cols"><div class="chance"></div>
      ${Object.entries(COND).map(([c, [, cls]]) => `<div class="col fill ${cls}" style="height:${(f(c) * 100).toFixed(1)}%"><span>${f(c).toFixed(2)}</span></div>`).join('')}
      </div><p>${name}</p></div>`).join('')}</div>
    <p>On average, combined scores <b>${avg('fusion').toFixed(2)}</b>, text only <b>${avg('text').toFixed(2)}</b> and voice only <b>${avg('speech').toFixed(2)}</b>.</p>
    <div class="tablewrap"><table class="cmp"><caption class="sr">Macro F1 by subscale and input</caption>
      <tr><th scope="col">Subscale</th>${Object.values(COND).map(([l]) => `<th scope="col">${l}</th>`).join('')}<th scope="col">Combined vs best single</th><th scope="col">Hypothesis</th></tr>
      ${rows}</table></div></div>`;
}

async function research() {
  const d = await (await fetch('/api/results')).json();
  if (!d.results) {
    show(node(`<div class="card narrow"><h1>Model results</h1><p>No results yet. Train the model first:</p>
      <div class="script"><code>python -m ml.train --data data/raw</code><br><code>python -m ml.insights --data data/raw</code></div></div>`));
    return;
  }
  const R = d.results, I = d.insights, m = d.meta || {};
  const el = node(`<div>
    <div class="card"><p class="eyebrow">Research view</p><h1>Model results</h1>
      <div class="fields" style="margin-bottom:0">
        <div><p class="muted">Participants</p><p class="stat">${R.n}</p></div>
        <div><p class="muted">Classes</p><p class="stat">${R.collapse3 ? '3' : '5'}</p></div>
        <div><p class="muted">Trained</p><p class="stat" style="font-size:1.1rem">${esc((m.trained_at || '').replace('T', ' '))}</p></div>
        <div><p class="muted">Encoders</p><p style="margin:0">${esc(m.text_model || '?')}<br>${esc(m.speech_model || '?')}</p></div>
      </div>
      <p class="muted" style="margin-top:var(--s4)">Macro F1 from participant-level cross-validation, with 95% bootstrap intervals. Chance level for 3 balanced classes is about 0.33.</p></div>
    ${modalityCard(R)}
    <div class="scales">${SCALES.map(s => {
      const r = R.subscales[s];
      return `<div class="card" style="margin:0"><h2>${cap(s)}</h2>
        ${Object.entries(COND).map(([c, [lab, cls]]) => hbar(`${lab} [${r.ci95[c].map(v => v.toFixed(2)).join(', ')}]`, r.metrics[c].macro_f1, cls, v => v.toFixed(2))).join('')}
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
  const sub = SCALES.map(s => { const r = R.subscales[s]; return `${cap(s)}: text ${r.metrics.text.macro_f1.toFixed(2)}, voice ${r.metrics.speech.macro_f1.toFixed(2)}, combined ${r.metrics.fusion.macro_f1.toFixed(2)}, ${verdict(r)[1]}`; });
  show(el, `Model results. ${R.n} participants. Single modality versus multimodal, macro F1. ${sub.join('. ')}.${MODEL.demo ? ' These are demo numbers from synthetic data.' : ''}`);
}

(async () => {
  applyA11y();
  document.getElementById('a11y').onclick = e => a11yPanel(e.currentTarget);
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
