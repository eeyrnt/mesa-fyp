// MESA usability survey (SUS): the web version of usability/sus_student_kit.md and sus_counsellor_kit.md.
// Its own site (survey/server.py): /survey/student and /survey/counsellor; /survey is the researcher's page (links, prep, results).
// Online (Cloud Run "mesa-survey") it asks for the access code; on the researcher's laptop it does not.
// The server saves each person to sus_responses.csv (S01.., C01..) and one JSON with tasks and comments.
const APP_URL = 'https://mesa-231562568592.us-central1.run.app';
const app = document.getElementById('app');
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const node = html => { const t = document.createElement('template'); t.innerHTML = html.trim(); return t.content.firstElementChild; };

const SUS = [
  'I think that I would like to use this system frequently.',
  'I found the system unnecessarily complex.',
  'I thought the system was easy to use.',
  'I think that I would need the support of a technical person to be able to use this system.',
  'I found the various functions in this system were well integrated.',
  'I thought there was too much inconsistency in this system.',
  'I would imagine that most people would learn to use this system very quickly.',
  'I found the system very cumbersome to use.',
  'I felt very confident using the system.',
  'I needed to learn a lot of things before I could get going with this system.'];

const KIT = {
  student: {
    title: 'Student session', path: '/student',
    blurb: 'About 15 minutes. The participant plays a made-up student, Aina, in the student view.',
    prep: 'About 2 minutes before, open the student view and run one guided check-in yourself, so the participant does not wait for the models to load.',
    info: "This is a test of the app's design, not of you. You will use a demonstration version with made-up answers, so please don't type anything about yourself. It takes about 15 minutes, you can stop at any time, and only your questionnaire answers are kept, under a code, without your name.",
    card: `<p>You are <b>Aina</b>, a second-year student. Use these answers when the app asks:</p><ul>
      <li>How is today going: <b>Okay</b></li>
      <li>Feelings over the past two weeks: "Busy with assignments and a bit tired, but managing."</li>
      <li>Biggest source of stress: "My final-year project deadline next month."</li>
      <li>A recent difficult situation: "I missed a group meeting and felt guilty, so I messaged them to apologise."</li>
      <li>DASS-21: answer as you imagine Aina would (mostly 0 and 1, a few 2s on stress).</li></ul>`,
    tasks: [
      'From the home page, start a guided check-in as a student and answer as Aina.',
      "Before the summary, change Aina's last answer.",
      'Find where the app suggests places to get support.',
      'Make the text larger and turn on read-aloud.',
      'Take the DASS-21 (answer as you think Aina would) and compare it with what MESA picked up.',
      'Start the breathing exercise, then stop it partway.'],
    about: [['year', 'Year of study', ['Foundation', 'Year 1', 'Year 2', 'Year 3', 'Year 4 or above', 'Postgraduate']],
            ['used_app', 'Used a mental health app before?', ['Yes', 'No']]],
    extra: [],
    open: [['liked', 'What did you like most?'], ['confusing', 'What was confusing or should change?']],
  },
  counsellor: {
    title: 'Counsellor session', path: '/counsellor',
    blurb: 'About 20 minutes. The participant analyses two made-up cases in the counsellor view.',
    prep: 'About 2 minutes before, open the counsellor view and run one analysis yourself, so the models are loaded. Check ethics cover with Dr. Teoh first: counsellors are staff, outside the approved student sample.',
    info: "This is a test of the app's design, not of you. MESA is a research proof of concept that estimates DASS-21 severity bands from what a student writes and how they sound. You will use a demonstration version with two made-up cases, so please don't enter anything about a real student. It takes about 20 minutes, you can stop at any time, and only your questionnaire answers are kept, under a code, without your name.",
    card: `<p><b>Case A</b> (reference "Case A"), written answer:</p>
      <p>"Busy with assignments and a bit tired, but managing. My final-year project is due next month, so I've been sleeping later than usual, but I still see my friends on weekends."</p>
      <p><b>Case B</b> (reference "Case B"), to be read aloud into the microphone:</p>
      <p>"Honestly it's been a rough few weeks. I can't really focus in class, I keep worrying about failing, and most nights I lie awake thinking about everything I haven't done. I've stopped going out because I just feel tired all the time."</p>`,
    tasks: [
      'From the home page, open the counsellor screening tool.',
      "Analyse Case A's written answer, using 'Case A' as the reference.",
      "Start a new assessment. Read Case B aloud as a voice recording (no typing), using 'Case B' as the reference, and analyse it.",
      'For Case B, find the estimated band for stress and how strongly the model leans towards it.',
      'Find how much the words and the voice tone each counted.',
      'Find what the app heard in the recording.',
      'Find the referral options you could give the student.',
      "Go back to Case A's result without analysing it again, then clear the history."],
    about: [['role', 'Role', ['Counsellor', 'Trainee counsellor', 'Psychologist', 'Other staff']],
            ['years', 'Years in counselling', ['Under 1', '1 to 3', '4 to 10', 'Over 10']],
            ['used_tool', 'Used a screening tool or app before?', ['Yes', 'No']]],
    extra: ['I understood what the estimated bands meant.',
            'I could tell how certain the model was about each result.',
            'Seeing how much the words and the voice each counted helped me judge the result.',
            'A result like this would be a useful starting point for a conversation with a student.'],
    open: [['liked', 'What did you like most?'], ['confusing', 'What was confusing or should change?'],
           ['trust', 'What would you need to see before you trusted a result like this?'],
           ['fit', 'Where, if anywhere, would a tool like this fit in your work (for example intake, follow-up, outreach)?']],
  },
};

const GROUP = location.pathname.split('/')[2] || '';          // 'student', 'counsellor', or '' for the researcher page
const KEY = 'mesa-sus-' + (GROUP || 'researcher'), PIN_KEY = 'mesa-sus-pin', RPIN_KEY = 'mesa-sus-results-pin';
const fresh = () => ({step: 'intro', tasks: KIT[GROUP] ? KIT[GROUP].tasks.map(() => ({done: null, note: ''})) : [], sus: [], extra: [], about: {}, comments: {}, code: null});
let S = fresh(), NEEDS_PIN = false;
try { Object.assign(S, JSON.parse(sessionStorage.getItem(KEY) || '{}')); } catch (e) {}
const save = () => { try { sessionStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} };
const pin = () => { try { return sessionStorage.getItem(PIN_KEY) || ''; } catch (e) { return ''; } };
const rpin = () => { try { return sessionStorage.getItem(RPIN_KEY) || ''; } catch (e) { return ''; } };
const K = () => KIT[GROUP];

function show(el) { app.replaceChildren(el); window.scrollTo(0, 0); save(); const h = el.querySelector('h1'); if (h) { h.tabIndex = -1; h.focus({preventScroll: true}); } }
function go(step) { S.step = step; render(); }
async function api(path, body) {
  const r = await fetch(path, {method: body ? 'POST' : 'GET', headers: {'Content-Type': 'application/json', ...(pin() ? {'X-Pin': pin()} : {})}, body: body && JSON.stringify(body)});
  let j = {}; try { j = await r.json(); } catch (e) {}
  if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Something went wrong, please try again');
  return j;
}
const pinField = () => NEEDS_PIN ? `<label class="field"><span>Access code (from the researcher)</span><input type="text" id="pin" inputmode="numeric" autocomplete="off" value="${esc(pin())}"></label>` : '';
async function checkPin(el) {
  if (!NEEDS_PIN) return true;
  try { sessionStorage.setItem(PIN_KEY, el.querySelector('#pin').value.trim()); } catch (e) {}
  try { await api('/api/sus/access'); return true; } catch (e) { el.querySelector('#err').textContent = e.message === 'Wrong PIN' ? 'That access code is not right.' : e.message; return false; }
}

// ---------- researcher page (/survey) ----------
async function researcher() {
  const el = node(`<div><div class="card stack"><h1>Usability survey</h1>
    <p class="muted">Two separate surveys. Send each person the link for their group, or open it on your laptop. Each one walks through the information, the tasks and the questionnaire.</p>
    <div class="roles">${Object.entries(KIT).map(([g, k]) => `<div class="role"><h2>${k.title.replace('session', 'survey')}</h2>
      <p class="muted">${esc(k.blurb)}</p>
      <p class="muted">${esc(k.prep)}</p>
      <div class="foot"><div class="link"><input type="text" readonly value="${location.origin}/survey/${g}" aria-label="${k.title} link"><button type="button" data-copy="${location.origin}/survey/${g}">Copy</button><a class="btn" href="/survey/${g}">Open</a></div></div></div>`).join('')}</div>
    <p class="muted">Run the surveys on the demonstration model: <code>PUB_MODELS=models_demo PUB_RESULTS=results_demo ./deploy.sh</code> before, <code>./deploy.sh</code> after. The app shows a "Demo model" banner.</p></div>
    <div class="card stack" id="sum"><h2>Results so far</h2>${NEEDS_PIN && !rpin() ? `<div class="fields"><label class="field"><span>Results code</span><input type="password" id="rpin" inputmode="numeric" autocomplete="off"></label></div>
      <p class="err" id="err" role="alert"></p><div class="actions"><button class="primary" id="see">Show results</button></div>` : '<p class="muted">Loading...</p>'}</div></div>`);
  el.querySelectorAll('[data-copy]').forEach(b => b.onclick = async () => { try { await navigator.clipboard.writeText(b.dataset.copy); b.textContent = 'Copied'; } catch (e) { b.previousElementSibling.select(); } });
  show(el);
  const see = el.querySelector('#see');
  if (see) { see.onclick = () => { try { sessionStorage.setItem(RPIN_KEY, el.querySelector('#rpin').value.trim()); } catch (e) {} researcher(); }; return; }
  try {
    const res = await fetch('/api/sus/summary', {headers: rpin() ? {'X-Pin': rpin()} : {}});
    if (!res.ok) {                                        // wrong or missing results code: forget it and ask again
      try { sessionStorage.removeItem(RPIN_KEY); } catch (e) {}
      if (res.status === 403 || res.status === 429) { await researcher(); const err = app.querySelector('#err');
        if (err) err.textContent = res.status === 403 ? 'That results code is not right.' : 'Too many wrong codes. Wait a minute.'; return; }
      throw new Error('Could not load the results');
    }
    const r = await res.json(), G = r.groups, name = {student: 'Students', counsellor: 'Counsellors'};
    el.querySelector('#sum').innerHTML = `<h2>Results so far</h2>` + (Object.keys(G).length ? `<div class="stats">${Object.entries(G).map(([g, s]) => `<div class="stat">
        <p class="eyebrow">${name[g]} (n=${s.n})</p><p class="v">${s.mean.toFixed(1)}</p>
        <p class="muted">SUS mean, ${esc(s.adjective)}. 95% CI ${s.ci95[0].toFixed(1)} to ${s.ci95[1].toFixed(1)}.</p>
        ${Object.entries(s.extra).map(([e, v]) => `<p class="muted">${e.toUpperCase()}: ${v} / 5</p>`).join('')}</div>`).join('')}</div>
        <p class="muted">Above 68 is above the published average (Sauro, 2011).</p>`
      : '<p class="muted">No responses yet.</p>');
  } catch (e) { el.querySelector('#sum').innerHTML = `<h2>Results so far</h2><p class="err">${esc(e.message)}</p>`; }
}

// ---------- survey (/survey/student, /survey/counsellor) ----------
function intro() {
  const el = node(`<div class="card stack"><p class="eyebrow">${K().title.replace('session', 'survey')}</p><h1>Help us test MESA</h1>
    <p class="big" style="max-width:none;font-size:1.25rem">${esc(K().info)}</p>
    ${NEEDS_PIN ? `<div class="fields">${pinField()}</div>` : ''}
    <label class="r"><input type="checkbox" id="ok"> I agree to take part</label>
    <p class="err" id="err" role="alert"></p>
    <div class="actions"><button class="primary" id="next" disabled>Start</button></div></div>`);
  el.querySelector('#ok').onchange = e => { el.querySelector('#next').disabled = !e.target.checked; };
  el.querySelector('#next').onclick = async () => { if (await checkPin(el)) go('tasks'); };
  show(el);
}

function tasks() {
  const k = K();
  const el = node(`<div class="card stack"><p class="eyebrow">Part 1 of 2</p><h1>Try the app</h1>
    <p class="muted">Open MESA in a new tab and try each task below, in order. The ${GROUP === 'student' ? 'answers' : 'cases'} are made up: use these, not anything about a real person.</p>
    <div class="persona">${k.card}</div>
    <div><a class="btn" href="${APP_URL}${k.path}" target="_blank" rel="noopener">Open MESA in a new tab</a></div>
    <div class="rows section">${k.tasks.map((t, i) => `<div class="task"><span class="n">${i + 1}</span><p>${esc(t)}</p>
      <div class="ctl"><span class="muted">Managed it without help?</span><span class="seg" role="group" aria-label="Task ${i + 1}: managed it without help?">
        <button type="button" data-i="${i}" data-v="yes" aria-pressed="${S.tasks[i].done === 'yes'}">Yes</button>
        <button type="button" data-i="${i}" data-v="no" aria-pressed="${S.tasks[i].done === 'no'}">No</button></span>
        <input type="text" data-note="${i}" maxlength="500" placeholder="Anything that got in the way? (optional)" aria-label="Task ${i + 1} notes" value="${esc(S.tasks[i].note)}"></div></div>`).join('')}</div>
    <div class="actions"><button class="quiet" id="back">Back</button><button class="primary" id="next">Continue to the questions</button></div></div>`);
  el.querySelectorAll('[data-v]').forEach(b => b.onclick = () => {
    S.tasks[+b.dataset.i].done = b.dataset.v; save();
    b.parentElement.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b));
  });
  el.querySelectorAll('[data-note]').forEach(i => i.oninput = () => { S.tasks[+i.dataset.note].note = i.value; save(); });
  el.querySelector('#back').onclick = () => go('intro');
  el.querySelector('#next').onclick = () => go('form');
  show(el);
}

const likert = (name, n, text, val) => `<div class="q" role="radiogroup" aria-labelledby="l-${name}" data-q="${name}"><span class="n">${n}</span><p class="t" id="l-${name}">${esc(text)}</p>
  <div class="scale"><div class="likert">${[1, 2, 3, 4, 5].map(v => `<label><input type="radio" name="${name}" value="${v}"${val === v ? ' checked' : ''}>${v}</label>`).join('')}</div>
  <div class="ends" aria-hidden="true"><span>Strongly disagree</span><span>Strongly agree</span></div></div></div>`;

function form() {
  const k = K();
  const el = node(`<form class="card stack" novalidate><p class="eyebrow">Part 2 of 2</p><h1>Your views on MESA</h1>
    <p class="muted">Answer with your first reaction. There are no right or wrong answers.</p>
    <div class="fields">${k.about.map(([id, label, opts]) => `<label class="field"><span>${esc(label)}</span><select data-about="${id}"><option value="">Choose</option>
      ${opts.map(o => `<option${S.about[id] === o ? ' selected' : ''}>${esc(o)}</option>`).join('')}</select></label>`).join('')}</div>
    <h2>Rate each statement</h2>
    <div class="rows">${SUS.map((t, i) => likert('q' + (i + 1), i + 1, t, S.sus[i])).join('')}</div>
    ${k.extra.length ? `<h2>About the results</h2><div class="rows">${k.extra.map((t, i) => likert('e' + (i + 1), 'E' + (i + 1), t, S.extra[i])).join('')}</div>` : ''}
    <h2>In your own words (optional)</h2>
    ${k.open.map(([id, q]) => `<label class="field"><span>${esc(q)}</span><textarea class="short" data-open="${id}" maxlength="3000">${esc(S.comments[id])}</textarea></label>`).join('')}
    <p class="err" id="err" role="alert"></p>
    <div class="actions"><button type="button" class="quiet" id="back">Back</button><button class="primary" id="send">Submit</button></div></form>`);
  el.onchange = el.oninput = e => {
    const t = e.target;
    if (t.type === 'radio') { (t.name[0] === 'q' ? S.sus : S.extra)[+t.name.slice(1) - 1] = +t.value; t.closest('.q').classList.remove('missing'); }
    if (t.dataset.about) S.about[t.dataset.about] = t.value;
    if (t.dataset.open) S.comments[t.dataset.open] = t.value;
    save();
  };
  el.querySelector('#back').onclick = () => go('tasks');
  el.onsubmit = async e => {
    e.preventDefault();
    const miss = SUS.map((_, i) => i).filter(i => !S.sus[i]);
    el.querySelectorAll('.q').forEach(q => q.classList.toggle('missing', /^q\d+$/.test(q.dataset.q) && miss.includes(+q.dataset.q.slice(1) - 1)));
    if (miss.length) {
      el.querySelector('#err').textContent = `Please rate statement${miss.length > 1 ? 's' : ''} ${miss.map(i => i + 1).join(', ')}.`;
      el.querySelector('.missing').scrollIntoView({behavior: 'smooth', block: 'center'}); return;
    }
    const btn = el.querySelector('#send'); btn.disabled = true; el.querySelector('#err').textContent = '';
    try {
      const j = await api('/api/sus', {group: GROUP, sus: S.sus, extra: k.extra.map((_, i) => S.extra[i] || null), about: S.about,
        tasks: S.tasks.map((t, i) => ({task: 'T' + (i + 1), ...t})), comments: S.comments});
      S.code = j.code; go('done');
    } catch (err) { el.querySelector('#err').textContent = err.message; btn.disabled = false; }
  };
  show(el);
}

function done() {
  const el = node(`<div class="card stack"><h1>Thank you</h1><p class="big" style="max-width:none;font-size:1.25rem">Your answers are saved under the code <b>${esc(S.code)}</b>, without your name. You can close this page.</p>
    <div class="actions"><button class="quiet" id="again">Start a new response</button></div></div>`);
  el.querySelector('#again').onclick = () => { S = fresh(); render(); };
  show(el);
}

function render() {
  if (!GROUP) return researcher();
  document.title = 'MESA ' + K().title.replace('session', 'survey');
  ({intro, tasks, form, done}[S.step] || intro)();
}
api('/api/sus/access').then(j => { NEEDS_PIN = j.needs_pin; }).catch(() => { NEEDS_PIN = true; }).finally(render);
