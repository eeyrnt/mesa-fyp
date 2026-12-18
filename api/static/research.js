// Model page: how MESA works, a terminal that really runs it, its results, and how it compares. Uses helpers from app.js.
// Every score is read from /api/results (aggregates only), so retraining updates the page. A section whose file is
// missing on the server is left out.
const COND = {text: 'Words only', speech: 'Voice only', fusion: 'Combined'};
const f2 = v => v.toFixed(2);
const signed = v => (v >= 0 ? '+' : '') + f2(v);
const CHANCE = {3: 1 / 3, 2: 1 / 2};

// one line of a dot chart: dot = score, faint bar = 95% interval, dashed line = chance
const dotRow = (label, v, ci, cls, chance, extra = '') => `<div class="fr c-${cls} ${extra}" title="${esc(label)}: ${f2(v)}${ci ? `, 95% interval ${f2(ci[0])} to ${f2(ci[1])}` : ''}">
  <span>${esc(label)}</span><div class="ax"><u style="left:${chance * 100}%"></u>${ci ? `<s style="left:${ci[0] * 100}%;width:${(ci[1] - ci[0]) * 100}%"></s>` : ''}<b style="left:${v * 100}%"></b></div><span>${f2(v)}</span></div>`;
const KEYS = `<div class="keys"><span class="c-text"><i></i>Words</span><span class="c-speech"><i></i>Voice</span><span class="c-fusion"><i></i>Combined</span>
  <span><i class="dash"></i>Chance ${tip('chance')}</span><span>Faint bar: 95% interval ${tip('ci')}</span></div>`;
const segCtl = (label, name, opts, on) => `<div class="seg-ctl" role="group" aria-label="${label}">${opts.map(([v, l]) =>
  `<button type="button" data-${name}="${v}" aria-pressed="${v === on}">${l}</button>`).join('')}</div>`;

const bestSingle = r => r.metrics.text.macro_f1 >= r.metrics.speech.macro_f1 ? 'text' : 'speech';
const fusionWins = r => r.metrics.fusion.macro_f1 > r.metrics[bestSingle(r)].macro_f1;
const bonf = p => Math.min(1, p * 6);      // 3 scales x 2 comparisons

// ---------- results: 3 bands or 2 ----------
function resultsHtml(R, bands) {
  return `${KEYS}<div class="forest" aria-hidden="true">${SCALES.map(s => {
    const r = R.subscales[s];
    return `<p class="fgroup">${cap(s)}</p>${Object.entries(COND).map(([c, l]) => dotRow(l, r.metrics[c].macro_f1, r.ci95[c], c, CHANCE[bands])).join('')}`;
  }).join('')}</div>
  <div class="tablewrap"><table><caption class="sr">Macro F1, interval and kappa with ${bands} bands</caption>
    <tr><th scope="col">Scale</th><th scope="col">Input</th><th scope="col">Macro F1 ${tip('f1')}</th><th scope="col">95% interval</th><th scope="col">Kappa ${tip('kappa')}</th><th scope="col">Accuracy</th></tr>
    ${SCALES.map(s => Object.entries(COND).map(([c, l]) => {
      const r = R.subscales[s], m = r.metrics[c], top = Math.max(...Object.keys(COND).map(k => r.metrics[k].macro_f1));
      return `<tr><th scope="row">${cap(s)}</th><td>${l}</td><td>${m.macro_f1 === top ? `<b>${f2(m.macro_f1)}</b> (best)` : f2(m.macro_f1)}</td><td>${r.ci95[c].map(f2).join(' to ')}</td><td>${f2(m.kappa)}</td><td>${pct(m.accuracy)}</td></tr>`;
    }).join('')).join('')}</table></div>
  <p class="muted" style="margin-top:var(--s3)">All rows use the ${R.n} students who gave both text and voice, so the comparison is fair. The text model on all ${R.n_text} students scored
    ${SCALES.map(s => `${f2(R.subscales[s].text_all.macro_f1)} for ${s}`).join(', ')}.</p>`;
}

function multimodalHtml(R, B) {
  const sets = [[3, R], ...(B ? [[2, B]] : [])], all = sets.flatMap(([k, r]) => SCALES.map(s => [k, s, r.subscales[s]]));
  const wins = all.filter(([, , r]) => fusionWins(r));
  const sig = SCALES.flatMap(s => Object.entries(R.subscales[s].paired).filter(([, v]) => v.mean > 0 && bonf(v.p_one_sided) < .05)
    .map(([k, v]) => `${s}, combined over ${k.endsWith('text') ? 'words' : 'voice'} alone (p = ${bonf(v.p_one_sided).toFixed(3)})`));
  return `<p>We expected words and voice together to beat either one alone. <b>Combining came out on top in ${wins.length} of ${all.length} tests</b>${wins.length ? ` (${wins.map(([k, s]) => `${s} with ${k} bands`).join(', ')})` : ''}${wins.length * 2 <= all.length ? ', so overall the idea was not supported at this sample size' : ''}.</p>
    <div class="tablewrap"><table><caption class="sr">Combined model against the best single input</caption>
    <tr><th scope="col">Scale</th><th scope="col">Bands</th><th scope="col">Best single input</th><th scope="col">Combined</th><th scope="col">Difference</th><th scope="col">Did combining help?</th></tr>
    ${all.map(([k, s, r]) => { const b = bestSingle(r), d = r.metrics.fusion.macro_f1 - r.metrics[b].macro_f1;
      return `<tr><th scope="row">${cap(s)}</th><td>${k}</td><td>${COND[b]} ${f2(r.metrics[b].macro_f1)}</td><td>${f2(r.metrics.fusion.macro_f1)}</td><td>${signed(d)}</td><td>${d > 0 ? 'Scored higher' : 'No'}</td></tr>`; }).join('')}</table></div>
    <p style="margin-top:var(--s4)">With three bands, ${sig.length ? `the only statistically significant gain was: ${sig.join('; ')}` : 'no gain was statistically significant'} ${tip('p')}.</p>
    <p><b>Why might that be?</b> Combining only helps when the two inputs make different mistakes and both are better than chance. Where voice is weak, it has little to add. The weight between words and voice was also learned from about 30 people, which makes it unstable.</p>`;
}

function confusionHtml(R, s) {
  const M = R.subscales[s].confusion_fusion, n = M.flat().reduce((a, b) => a + b, 0), L = ['Normal', 'Mild', 'Moderate+'], max = Math.max(...M.flat());
  const off = k => M.reduce((a, row, i) => a + row.reduce((x, v, j) => x + (Math.abs(i - j) === k ? v : 0), 0), 0);
  return `<div class="tablewrap"><table class="cmx"><caption class="sr">${cap(s)}: DASS-21 band against the combined model's band</caption>
    <tr><td></td>${L.map(l => `<th scope="col">MESA: ${l}</th>`).join('')}</tr>
    ${M.map((row, i) => `<tr><th scope="row">DASS-21: ${L[i]}</th>${row.map((v, j) => `<td class="${i === j ? 'hit' : ''}" style="background:rgba(143,107,255,${(.08 + .62 * v / max).toFixed(2)})">${v}</td>`).join('')}</tr>`).join('')}</table></div>
    <p style="margin-top:var(--s3)">Outlined squares are correct. MESA got <b>${off(0)} of ${n}</b> right, was one band out for ${off(1)}, and two bands out for ${off(2)}.</p>`;
}

// ---------- other models ----------
const kind = m => /\+speech$/.test(m) ? 'fusion' : m === 'speech' ? 'speech' : /text/.test(m) ? 'text' : 'none';
const GROUPS = {text: 'Reading words', speech: 'Listening to voice', fusion: 'Both together', none: 'Simple baselines'};
function modelsHtml(D, s, bands) {
  const rows = Object.entries(D.subscales[s]).filter(([k]) => k[0] !== '_').map(([name, m]) => ({name, ...m, g: kind(m.modality)})).sort((a, b) => b.macro_f1 - a.macro_f1);
  const line = r => dotRow(r.name.replace(' (primary)', ' (first MESA)').replace('Primary text model', 'MESA text model'), r.macro_f1, r.ci95, r.g, CHANCE[bands], /\(primary\)$/.test(r.name) ? 'me' : '');
  return `${KEYS}<div class="forest">${Object.entries(GROUPS).map(([g, l]) => { const x = rows.filter(r => r.g === g); return x.length ? `<p class="fgroup">${l}</p>${x.map(line).join('')}` : ''; }).join('')}</div>
    <p class="muted">Best here: <b>${esc(rows[0].name)}</b>, ${f2(rows[0].macro_f1)}. Text rows use ${Math.max(...rows.map(r => r.n))} students and rows with voice use ${Math.min(...rows.map(r => r.n))}.</p>`;
}

function boostHtml(B) {
  const val = (s, k, c) => B.subscales[s][Object.keys(B.subscales[s]).find(x => x.startsWith(k))][c].macro_f1;
  const cells = SCALES.map(s => [s, ['text', 'speech'].map(c => [val(s, 'Baseline', c), val(s, '2.', c)])]), flat = cells.flatMap(x => x[1]);
  return `<h3>Two encoders instead of one</h3>
    <p>Averaging a general encoder with one trained on emotions scored higher in ${flat.filter(([a, b]) => b > a).length} of ${flat.length} cases, so it became the final model. It was chosen after seeing this comparison, so the final scores may be slightly optimistic.</p>
    <div class="tablewrap"><table><caption class="sr">Macro F1 with one encoder and with two</caption><tr><th scope="col">Scale</th><th scope="col">Words only</th><th scope="col">Voice only</th></tr>
    ${cells.map(([s, cs]) => `<tr><th scope="row">${cap(s)}</th>${cs.map(([a, b]) => `<td>${f2(a)} → <b>${f2(b)}</b> <span class="muted">(${signed(b - a)})</span></td>`).join('')}</tr>`).join('')}</table></div>`;
}

// ---------- learning curve ----------
function curveSvg(c, s) {
  const x = n => 34 + (n - 10) / 30 * 246, y = v => 150 - v / .8 * 135;
  const one = (p, name, col) => `<g fill="${col}" stroke="${col}"><polygon stroke="none" opacity=".16" points="${[...p.map(d => [x(d.n), y(Math.min(.8, d.mean + d.sd))]), ...[...p].reverse().map(d => [x(d.n), y(Math.max(0, d.mean - d.sd))])].map(q => q.map(v => v.toFixed(1)).join()).join(' ')}"/>
      <polyline fill="none" stroke-width="2" points="${p.map(d => `${x(d.n).toFixed(1)},${y(d.mean).toFixed(1)}`).join(' ')}"/>
      ${p.map(d => `<circle cx="${x(d.n).toFixed(1)}" cy="${y(d.mean).toFixed(1)}" r="4" stroke="#150c2b" stroke-width="1.5"><title>${name}, ${d.n} students: ${f2(d.mean)}</title></circle>`).join('')}</g>`;
  const ends = p => `${f2(p[0].mean)} to ${f2(p.at(-1).mean)}`;
  return `<div><h3 style="margin:0 0 var(--s2)">${cap(s)}</h3><svg viewBox="0 0 290 182" role="img" aria-label="${cap(s)}: from 10 students to all students, words went from ${ends(c.text)} and voice from ${ends(c.speech)}.">
    ${[0, .2, .4, .6, .8].map(v => `<line x1="34" x2="280" y1="${y(v)}" y2="${y(v)}" stroke="rgba(255,255,255,.1)"/><text x="28" y="${y(v) + 4}" text-anchor="end">${v.toFixed(1)}</text>`).join('')}
    <line x1="34" x2="280" y1="${y(1 / 3)}" y2="${y(1 / 3)}" stroke="rgba(255,255,255,.55)" stroke-dasharray="4 4"/>
    ${[10, 20, 30, 40].map(n => `<text x="${x(n)}" y="166" text-anchor="middle">${n}</text>`).join('')}<text x="157" y="180" text-anchor="middle">students</text>
    ${one(c.speech, 'Voice', '#f0a35e')}${one(c.text, 'Words', '#5fc4d9')}</svg></div>`;
}

// ---------- terminal ----------
const SAMPLE = 'I have been really stressed about my final year project and I am not sleeping well, but my friends help.';
const EXPLAIN = {
  predict: `<h3>What just happened</h3><ol class="plain">
    <li>Your sentence was turned into numbers by two language models that others trained on huge amounts of text.</li>
    <li>MESA's own small models (A and B) each gave three numbers: normal, mild, moderate or above. They add up to 1.</li>
    <li>The two were averaged. The band with the highest number is the result.</li></ol>
    <p>When A and B disagree a lot, be more careful with the answer. This was <b>live</b>: change a few words and run it again.</p>`,
  train: `<h3>What just happened</h3><p>This was a <b>live</b> run of the same training code used for the real model, on students invented a moment ago. Each was hidden in turn while the rest trained the model.</p>
    <p>The table has the same layout as the real results. The scores often look high because the pretend answers are simple, and with so few people they jump around between runs. Run it twice to see. Small groups are also why the real results come with wide intervals.</p>
    <p>Real students' answers are never on this server, so the real training run cannot be repeated here.</p>`,
  results: `<h3>How to read this</h3><p>This is the <b>saved</b> output of the real training run. It was not recomputed just now.</p>
    <ul class="plain"><li><b>Macro F1</b> is the main score. With three bands, guessing gives about 0.33.</li>
    <li><b>[ ]</b> holds the 95% interval. Wide means unsure.</li>
    <li><b>Fusion vs single modality</b> asks whether combining words and voice helped. A Bonferroni p under 0.05 counts as real evidence.</li></ul>`,
};
const HELP = `Commands
  predict <your sentence>   score any text with the trained model (live)
  train                     run the training code on pretend students (live)
  results                   print the saved output of the real training run
  clear                     empty the screen`;

function terminal(el) {
  const out = el.querySelector('.term pre'), form = el.querySelector('.term form'), inp = form.querySelector('input'), stat = el.querySelector('[data-stat]'), exp = el.querySelector('[data-explain]');
  let busy = false;
  const print = (text, cls) => {
    const stick = out.scrollHeight - out.scrollTop - out.clientHeight < 40;
    const s = document.createElement('span'); if (cls) s.className = cls; s.textContent = text; out.append(s);
    if (stick) out.scrollTop = out.scrollHeight;
  };
  async function run(line) {
    line = line.trim();
    if (!line || busy) return;
    const [, word, rest] = line.match(/^(\S+)\s*([\s\S]*)$/), cmd = word.toLowerCase();
    if (cmd === 'clear') { out.replaceChildren(); return; }
    print(`${out.textContent ? '\n' : ''}mesa $ ${line}\n`, 'cmd'); out.scrollTop = out.scrollHeight;
    if (cmd === 'help') return print(HELP + '\n');
    if (!['predict', 'train', 'results'].includes(cmd)) return print(`Unknown command: ${word}\n${HELP}\n`, 'bad');
    const text = rest.replace(/^["']|["']$/g, '').trim();
    if (cmd === 'predict' && !text) return print('Add a sentence after predict.\n', 'bad');
    const ctl = [...el.querySelectorAll('[data-cmd], .term form button')];
    busy = true; ctl.forEach(b => { b.disabled = true; }); stat.textContent = 'Running...'; exp.hidden = true;
    let ok = false;
    try {
      const r = await fetch('/api/run', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({command: cmd, text: text.slice(0, 3000)})});
      if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
      const rd = r.body.getReader(), dec = new TextDecoder();
      for (let c; !(c = await rd.read()).done;) print(dec.decode(c.value, {stream: true}));
      ok = true;
    } catch (e) { print(`Error: ${e.message}\n`, 'bad'); }
    busy = false; ctl.forEach(b => { b.disabled = false; }); stat.textContent = ok ? 'Done' : 'Stopped';
    if (ok) { exp.innerHTML = EXPLAIN[cmd]; exp.hidden = false; }
  }
  form.onsubmit = e => { e.preventDefault(); if (busy) return; const v = inp.value; inp.value = ''; run(v); };
  el.querySelectorAll('[data-cmd]').forEach(b => b.onclick = () => run(b.dataset.cmd));
  print(HELP + '\n');
}

// ---------- the page ----------
async function research() {
  document.body.classList.add('wide');
  const d = await (await fetch('/api/results')).json(), R = d.results, I = d.insights, B = d.binary, L = d.learning_curve;
  if (!R) {
    show(node(`<div class="card narrow"><h1>Inside the MESA model</h1><p>No results yet. Train the model first:</p>
      <div class="script"><code>python -m ml.train --data data/raw</code><br><code>python -m ml.insights --data data/raw</code></div></div>`));
    return;
  }
  const all = [[3, R], ...(B ? [[2, B]] : [])].flatMap(([k, r]) => SCALES.flatMap(s => Object.keys(COND).map(c => ({k, s, c, v: r.subscales[s].metrics[c].macro_f1}))));
  const ranked = k => all.filter(x => x.k === k).sort((a, b) => b.v - a.v), b3 = ranked(3)[0];
  const cmp = {3: d.comparison, 2: d.comparison_binary}, dep2 = B && B.subscales.depression;

  const S = [
    ['overview', 'Overview', `<p class="eyebrow">Inside the model</p><h1>Can short answers show how a student is coping?</h1>
      <p style="max-width:75ch">MESA reads what a student writes and how they sound, then estimates their DASS-21 bands for depression, anxiety and stress. Here is the whole project in about a minute.</p>
      ${MODEL.demo ? '<p class="note">This server runs the demo model, so the scores below come from made-up data.</p>' : ''}
      <div class="kpis"><div><p class="stat">${R.n_text}</p><p>students who wrote answers</p></div><div><p class="stat">${R.n}</p><p>of them also recorded their voice</p></div>
        <div><p class="stat">4</p><p>frozen encoders, 2 for words and 2 for voice ${tip('frozen')}</p></div><div><p class="stat">3</p><p>scales: depression, anxiety, stress</p></div></div>
      <ol class="minute">
        <li><h2>The problem</h2><p>Depression, anxiety and stress are common at university, but many students are never screened. Questionnaires only help if someone takes them and is ready to say how they feel.</p></li>
        <li><h2>The gap</h2><p>Most systems read only text or only voice. They also learn mostly from Western, clinical or social media data, and often cover depression alone. We found no dataset of Malaysian students' writing and speech labelled with the DASS-21.</p></li>
        <li><h2>What we built</h2><p>${R.n_text} students answered questions and filled in the DASS-21, and ${R.n} gave usable recordings. MESA learned from their words and voices, and was always tested on a student it had not seen. <a href="#how">How it works</a></p></li>
        <li><h2>What we found</h2><ul class="plain">
          <li><b>Words carry a useful signal.</b> With three bands, the words model scored ${SCALES.map(s => `${f2(R.subscales[s].text_all.macro_f1)} for ${s}`).join(', ')} ${tip('f1')}. Random guessing gives about 0.33. Stress is the least certain.</li>
          ${B ? `<li><b>Normal or elevated is easier to tell.</b> The best scores were ${SCALES.map(s => { const r = B.subscales[s]; return [s, Math.max(r.text_all.macro_f1, ...Object.values(r.metrics).map(m => m.macro_f1))]; }).sort((a, b) => b[1] - a[1]).slice(0, 2).map(([s, v]) => `${f2(v)} for ${s}`).join(' and ')}. Random guessing gives about 0.50.</li>` : ''}
          <li><b>Words plus voice mostly did not win.</b> ${B && fusionWins(B.subscales.depression) ? 'It scored highest for normal or elevated depression, but that gain could be chance.' : 'More students are needed to know.'} <a href="#multi">See the comparison</a></li></ul></li>
        <li><h2>What it means</h2><p>How students write about their lives can help with early screening, but this group is too small to rely on. MESA can start a conversation. It cannot diagnose anyone. <a href="#limits">See the limits</a></p></li></ol>
      <div class="actions"><a class="btn primary" href="#run">Run the model yourself</a><a class="btn" href="#results">See all results</a></div>`],
    ['how', 'How it works', `<h2>How it works</h2><ol class="flowmap">
        <li><b>Answers</b>Typed text, a voice recording, or both. Speech is also turned into text.</li>
        <li><b>Encoders ${tip('frozen')}</b>Words: DistilBERT and an emotion DistilRoBERTa. Voice: Wav2Vec2 and an emotion Wav2Vec2.</li>
        <li class="hl"><b>MESA heads ${tip('ordinal')}</b>Small models trained on the students in this study. This is the part that learned about DASS-21.</li>
        <li><b>Late fusion ${tip('fusion')}</b>The words estimate and the voice estimate are averaged with a learned weight.</li>
        <li><b>Result</b>Normal, mild, or moderate and above, for each scale.</li></ol>
      <p>The large encoders are left untouched. Only the small heads are trained, because ${R.n_text} people are far too few to train millions of values without memorising them.</p>
      <p>Gemini is not part of this model. It only writes chat replies in the student view's AI mode.</p>`],
    ['run', 'Run it yourself', `<h2>Run it yourself</h2><p>Pick a command or type your own. Nothing you type is saved.</p>
      <div class="cmds"><button type="button" data-cmd="predict ${SAMPLE}"><b>1. Score a sentence</b>Live. Every step, from words to bands.</button>
        <button type="button" data-cmd="train"><b>2. Train a model</b>Live, on pretend students. Can take a minute or more.</button>
        <button type="button" data-cmd="results"><b>3. See the real results</b>Saved output of the real training run.</button></div>
      <div class="term"><div class="term-top"><span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>MESA terminal<span role="status" data-stat>Ready</span></div>
        <pre tabindex="0" role="region" aria-label="Terminal output"></pre>
        <form><label for="cmd">mesa $</label><input type="text" id="cmd" maxlength="3100" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="predict I slept badly and I keep worrying about my exams"><button type="submit">Run</button></form></div>
      <div class="info" data-explain role="status" hidden></div>`],
    ['test', 'How it was tested', `<h2>How it was tested</h2><div class="finds">
        <div><h3>What it is compared to ${tip('dass')}</h3><p>Each student filled in the DASS-21. MESA is right when it lands in the same band.</p></div>
        <div><h3>Never tested on the same person ${tip('loo')}</h3><p>One student is hidden, the model trains on the rest, and the hidden one is the test. Repeated ${R.n_text} times.</p></div>
        <div><h3>A strict score ${tip('f1')}</h3><p>Macro F1 counts each band equally, so a model cannot look good by always saying "normal".</p></div>
        <div><h3>Honest uncertainty ${tip('ci')}</h3><p>Every score has a 95% interval from 1,000 resamples, and p-values are corrected for making six comparisons.</p></div></div>
      <h3>How many students were in each band</h3><div class="tablewrap"><table><caption class="sr">Students in each DASS-21 band</caption><tr><th scope="col">Scale</th><th scope="col">Normal</th><th scope="col">Mild</th><th scope="col">Moderate or above</th></tr>
        ${SCALES.map(s => `<tr><th scope="row">${cap(s)}</th>${R.subscales[s].class_counts_text.map(v => `<td>${v}</td>`).join('')}</tr>`).join('')}</table></div>
      <p class="muted" style="margin-top:var(--s3)">The bands are uneven and some are very small. That limits what any model can learn.</p>`],
    ['results', 'Results', `<h2>Results</h2><p>Further right is better. Three bands is the main task. Two bands asks an easier question: is this student in the normal range or not?</p>
      ${B ? segCtl('Number of bands', 'bands', [['3', '3 bands'], ['2', '2 bands (screen)']], '3') : ''}<div data-results></div>
      <h3>Where it goes wrong (combined, 3 bands)</h3>${segCtl('Scale', 'cms', SCALES.map(s => [s, cap(s)]), 'depression')}<div data-cm></div>`],
    ['multi', 'Words plus voice', `<h2>Is words plus voice better?</h2>${multimodalHtml(R, B)}`],
    cmp[3] && ['models', 'Other models', `<h2>How other models did</h2><p>The same students and the same test, with other published encoders and simple baselines. These rows were run with the first MESA set-up, which used one encoder for each input.</p>
      ${segCtl('Scale', 'mscale', SCALES.map(s => [s, cap(s)]), 'depression')}${cmp[2] ? segCtl('Number of bands', 'mbands', [['3', '3 bands'], ['2', '2 bands']], '3') : ''}<div data-models></div>${d.boost ? boostHtml(d.boost) : ''}`],
    L && ['data', 'Would more data help?', `<h2>Would more students help?</h2><p>For words, probably. We trained the first MESA set-up on smaller groups and watched the score change as students were added. Words generally improve with more students. Voice is less clear.</p>
      <div class="keys" aria-hidden="true"><span class="c-text"><i></i>Words</span><span class="c-speech"><i></i>Voice</span><span><i class="dash"></i>Chance</span><span>Shaded: spread over 30 random groups</span></div>
      <div class="lc">${SCALES.map(s => curveSvg(L.curves[s], s)).join('')}</div><p class="muted" style="margin-top:var(--s3)">Macro F1, three bands.</p>`],
    ['papers', 'Other research', `<h2>Next to other research</h2><p class="note">Do not rank these by score. The people, labels, questions and even the type of F1 differ between studies.</p>
      <div class="tablewrap"><table><caption class="sr">MESA beside earlier studies</caption>
      <tr><th scope="col">Study</th><th scope="col">Who and how many</th><th scope="col">Label</th><th scope="col">Covers</th><th scope="col">Reported score</th></tr>
      <tr><th scope="row">MESA (this project)</th><td>${R.n_text} students at a Malaysian university, ${R.n} with voice</td><td>DASS-21 questionnaire</td><td>Depression, anxiety, stress</td><td>${dep2 ? `Depression, 2 bands, combined: macro F1 ${f2(dep2.metrics.fusion.macro_f1)} (${dep2.ci95.fusion.map(f2).join(' to ')})` : `Best, 3 bands: macro F1 ${f2(b3.v)}`}</td></tr>
      <tr><th scope="row">Chen et al. (2026), C-MIND</th><td>169 adults in a Chinese hospital study: 86 patients, 83 healthy</td><td>Psychiatrist's diagnosis</td><td>Depression</td><td>Best single models: macro F1 0.94 for audio, 0.76 for transcripts</td></tr>
      <tr><th scope="row">Wu et al. (2023)</th><td>DAIC-WOZ interviews, in English</td><td>PHQ-8 questionnaire</td><td>Depression, voice only</td><td>Average F1 0.83 for an ensemble, on the development set</td></tr>
      <tr><th scope="row">Alhanai et al. (2018)</th><td>DAIC-WOZ: 189 interviews with a virtual interviewer</td><td>PHQ-8 questionnaire</td><td>Depression</td><td>Weighted F1 0.77 for words plus audio</td></tr>
      <tr><th scope="row">Shen et al. (2017)</th><td>Twitter users, at large scale</td><td>Users who said they were diagnosed</td><td>Depression</td><td>F1 0.85</td></tr></table></div>
      <h3>Why are the other scores higher?</h3><ul class="plain" style="max-width:80ch">
        <li><b>Clearer groups.</b> C-MIND separates hospital patients from healthy adults. In MESA, a "normal" and a "mild" student can be one answer apart.</li>
        <li><b>More data.</b> C-MIND has more than five times as many people with audio.</li>
        <li><b>Best of many.</b> C-MIND's 0.94 is the highest of many combinations, on a test group of about 34 people.</li></ul>
      <h3>Where the findings agree and differ</h3><ul class="plain" style="max-width:80ch">
        <li>Like Wu et al., we found that averaging several encoders, including ones trained on emotion, helps with depression.</li>
        <li>In C-MIND audio was the strongest input. Here it was mostly words, perhaps because our questions ask about feelings directly.</li>
        <li>Alhanai et al. and C-MIND saw gains from combining inputs. We mostly did not.</li></ul>
      <h3>The gap MESA looks at</h3><div class="finds"><div><h3>Malaysian students</h3><p>None of the datasets we reviewed covers Malaysian students, and most are Western and English-speaking.</p></div>
        <div><h3>Three scales at once</h3><p>The studies above cover depression only. MESA also estimates anxiety and stress.</p></div>
        <div><h3>Everyday students</h3><p>Not patients, and short answers instead of long interviews. Harder, but closer to everyday screening.</p></div></div>`],
    ['limits', 'Limits', `<h2>What to keep in mind</h2><div class="finds">
        <div><h3>Small group</h3><p>${R.n_text} students is enough to explore, not to prove. A different group could give different scores.</p></div>
        <div><h3>Self-reported labels</h3><p>MESA learned to match a questionnaire, not a clinician's judgement.</p></div>
        <div><h3>Can miss harder cases</h3><p>The model tends to place students in the top band too low. A low result is not an all-clear.</p></div>
        <div><h3>English models</h3><p>The encoders learned from English. Malay, Mandarin, Tamil or mixed sentences are not handled well.</p></div>
        <div><h3>Choices made on the same data</h3><p>The final set-up was picked after comparing options on these students, so scores may be slightly high.</p></div>
        <div><h3>Short chats are harder</h3><p>MESA learned from three full answers. One line in a chat gives it much less to read.</p></div></div>
      ${I ? `<h3>Words that went with higher scores</h3><p class="muted">Patterns in this small group only. Using one of these words does not mean anything by itself.</p>
        <div class="finds">${SCALES.map(s => `<div><h3>${cap(s)}</h3><div class="words">${I.words[s].elevated.slice(0, 6).map(x => `<span>${esc(x.word)}</span>`).join('')}</div></div>`).join('')}</div>` : ''}`],
  ].filter(Boolean);

  const el = node(`<div class="rp"><nav class="toc" aria-label="On this page">${S.map(([id, l]) => `<a href="#${id}">${l}</a>`).join('')}</nav>
    <div style="min-width:0">${S.map(([id, , html]) => `<section id="${id}"><div class="card">${html}</div></section>`).join('')}</div></div>`);
  show(el, `Inside the MESA model. ${R.n_text} students. Best three band score ${f2(b3.v)} for ${b3.s}. Sections: ${S.map(x => x[1]).join(', ')}.`);

  const picked = {bands: '3', cms: 'depression', mscale: 'depression', mbands: '3'};
  const draw = () => {
    el.querySelector('[data-results]').innerHTML = resultsHtml(picked.bands === '2' ? B : R, +picked.bands);
    el.querySelector('[data-cm]').innerHTML = confusionHtml(R, picked.cms);
    const m = el.querySelector('[data-models]'); if (m) m.innerHTML = modelsHtml(cmp[picked.mbands], picked.mscale, +picked.mbands);
  };
  Object.keys(picked).forEach(k => { const bs = el.querySelectorAll(`[data-${k}]`); bs.forEach(b => b.onclick = () => {
    picked[k] = b.dataset[k]; bs.forEach(x => x.setAttribute('aria-pressed', x === b)); draw();
  }); });
  draw(); terminal(el);

  const links = [...el.querySelectorAll('.toc a')];
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) links.forEach(a => {
    const on = a.hash === '#' + e.target.id; a.setAttribute('aria-current', on);
    if (on) a.parentElement.scrollLeft = a.offsetLeft - 20;      // phones: the menu is a sideways strip
  }); }), {rootMargin: '-20% 0px -70% 0px'});
  el.querySelectorAll('section').forEach(s => io.observe(s));
  const t = location.hash && document.getElementById(location.hash.slice(1)); if (t) t.scrollIntoView();
}
