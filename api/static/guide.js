// Explanations shared by every view: the (i) tips, "How it works" and the writing guide. Loaded before app.js.

// ---------- (i) tips: hover, keyboard focus or tap. Escape closes. ----------
const TIPS = {
  badge: ['Research model', '<p>Trained on answers from a small group of real students (40 wrote answers, 31 of them also recorded their voice).</p><p>It gives a screening estimate. It is not a diagnosis and it can be wrong.</p>'],
  badgeDemo: ['Demo model', '<p>Trained on made-up data to show that the system works. Its results mean nothing about you.</p>'],
  student: ['Student check-in', '<p>Chat by typing or by voice. After three answers MESA estimates low mood, anxiety and stress in gentle words.</p><p>You can then take the DASS-21 questionnaire and compare the two.</p>'],
  counsellor: ['Counsellor tool', '<p>The same model, with the full output: severity bands, how strongly the model leans, and how much came from words and from voice.</p>'],
  model: ['Model page', '<p>How MESA was built and tested, with charts. You can also run the model yourself in a terminal.</p>'],
  ai: ['AI chat', '<p>Google Gemini writes the replies, so the chat can follow what you say. The MESA model reads your answers separately and makes the results.</p><p>What you type is sent to Google. Voice recordings are not.</p>'],
  guided: ['Guided check-in', '<p>Three fixed questions with short, pre-written replies. It is not connected to Gemini, and there is no AI in the conversation.</p><p>Mesa looks for words like "exam" or "tired" and picks a matching reply. It does not understand meaning, so a reply may not always fit. This does not affect your results.</p><p>The MESA model still reads your answers and makes the results.</p>'],
  summary: ['What makes this summary?', '<p>The MESA model on this server reads <b>all your answers together</b> and estimates three things: low mood, anxiety and stress.</p><p>Gemini never makes these results. Both chat modes use the same model.</p>'],
  three: ['Why three answers?', '<p>MESA learned from students who answered three questions each. One short message is too little to go on, so replies like "ok" are not counted. Mesa will ask you to describe a bit more.</p><p>If you skip a question in the guided check-in you still get a summary, but it is a rougher guess.</p>'],
  bands: ['What the labels mean', '<p><b>Within the usual range</b>: the DASS-21 "normal" band.</p><p><b>Some signs</b>: the "mild" band.</p><p><b>Signs worth talking about</b>: "moderate" or higher.</p>'],
  dass: ['DASS-21', '<p>A published questionnaire with 21 statements about the past week (Lovibond & Lovibond, 1995). It scores depression, anxiety and stress.</p><p>Your score is added up in your browser with the published cut-offs. No AI is involved.</p>'],
  tone: ['Why the tone changes', '<p>MESA reads your answers after each message. If it sees signs of strain, it asks Gemini to reply more gently. Gemini is told which tone to use and which areas seem harder, never your results.</p>'],
  mic: ['Voice messages', '<p>The server turns your voice into text, and MESA also looks at how it sounds. The recording is deleted straight after. It is not sent to Gemini.</p>'],
  words: ['How long should it be?', '<p>Aim for 25 words or more for each answer, or about 30 seconds of speech. That is close to what students in the study wrote.</p>'],
  lean: ['Model leaning', '<p>How far the model favours this band over the others: high, medium or low. It is not the chance that the student has a condition.</p>'],
  probs: ['Model probabilities', '<p>How the model splits its estimate across the three bands. With so few students in training these are not calibrated: 60% does not mean right 6 times in 10.</p>'],
  weights: ['Words and voice tone', '<p>How much each input counted. The weight was tuned during training for each scale. If only one input was given, it counts for 100%.</p>'],
  cbands: ['Severity bands', '<p>Estimated DASS-21 bands: normal, mild, and moderate or above. The top three DASS bands are joined because few students were in them.</p>'],
  f1: ['Macro F1', '<p>A score from 0 to 1 that treats every band as equally important. 1 is perfect.</p><p>Plain accuracy can look good by always guessing the most common band. Macro F1 punishes that.</p>'],
  chance: ['The dashed line', '<p>Roughly what random guessing would score: 0.33 with three bands, 0.50 with two.</p>'],
  ci: ['The faint bar', '<p>The 95% confidence interval: the range the score could plausibly fall in with a different group of students this size. Wide bars mean we are less sure.</p><p>If the bar crosses the dashed line, the result could be luck.</p>'],
  kappa: ['Kappa', '<p>Agreement with the DASS-21 after removing lucky guesses. 0 is chance and 1 is perfect. 0.21 to 0.40 is often called fair, and 0.41 to 0.60 moderate.</p>'],
  p: ['p-value', '<p>How easily a difference this big could appear by chance. Under 0.05 is the usual bar. Six comparisons were made, so each p is multiplied by 6 (Bonferroni) to keep it honest.</p>'],
  loo: ['Leave one out', '<p>Hide one student, train on everyone else, then test on the hidden one. Repeat for each student. The model is never tested on someone it learned from.</p>'],
  frozen: ['Frozen encoder', '<p>A large model that others already trained on huge amounts of text or speech. MESA uses it as it is, because 40 students are far too few to retrain it.</p>'],
  ordinal: ['Ordinal head', '<p>Two small yes or no models: "mild or above?" and "moderate or above?". Together they give three bands in the right order.</p>'],
  fusion: ['Late fusion', '<p>The text model and the voice model each make their own estimate. The final answer is a weighted average of the two.</p>'],
};
const tip = key => `<button type="button" class="i" data-tip="${key}" aria-label="About: ${TIPS[key][0]}" aria-expanded="false">i</button>`;

(() => {
  const pop = document.createElement('div');
  pop.id = 'tip'; pop.setAttribute('role', 'tooltip'); pop.hidden = true;
  let cur = null, pinned = false, timer = null;
  const close = () => { if (!cur) return; cur.setAttribute('aria-expanded', 'false'); cur.removeAttribute('aria-describedby'); cur = null; pinned = false; pop.hidden = true; };
  function open(b) {
    clearTimeout(timer);
    if (cur === b) return;
    close(); cur = b;
    const [t, html] = TIPS[b.dataset.tip];
    pop.innerHTML = `<b class="t">${t}</b>${html}`;
    (b.closest('dialog') || document.body).append(pop);      // inside an open dialog, or it would sit behind it
    pop.hidden = false; b.setAttribute('aria-expanded', 'true'); b.setAttribute('aria-describedby', 'tip');
    const r = b.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    pop.style.left = Math.max(12, Math.min(innerWidth - w - 12, r.left + r.width / 2 - w / 2)) + 'px';
    pop.style.top = (r.bottom + 10 + h < innerHeight ? r.bottom + 10 : Math.max(12, r.top - h - 10)) + 'px';
  }
  const btn = e => e.target.closest && e.target.closest('[data-tip]');
  const later = () => { clearTimeout(timer); timer = setTimeout(() => { if (!pinned) close(); }, 180); };
  document.addEventListener('pointerover', e => {
    if (e.pointerType === 'touch') return;
    const b = btn(e);
    if (b) { if (cur !== b) pinned = false; open(b); } else if (pop.contains(e.target)) clearTimeout(timer); else if (cur) later();
  });
  document.addEventListener('focusin', e => { const b = btn(e); if (b && b.matches(':focus-visible')) open(b); });
  document.addEventListener('focusout', e => { if (btn(e)) later(); });
  document.addEventListener('click', e => {
    const b = btn(e);
    if (!b) { if (cur && !pop.contains(e.target)) close(); return; }
    e.preventDefault();
    if (cur === b && pinned) close(); else { open(b); pinned = true; }
  });
  // capture: Escape closes the tip first, and only then a dialog behind it
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && cur) { e.preventDefault(); e.stopPropagation(); close(); } }, true);
  addEventListener('scroll', e => { if (cur && !pop.contains(e.target)) close(); }, true);
  addEventListener('resize', close);
})();

// native dialog: focus trap, Escape and return of focus come with it
function openDialog(title, html, onOpen) {
  const d = node(`<dialog aria-labelledby="dlg-h"><div class="x"><h2 id="dlg-h">${title}</h2><button type="button" data-close>Close</button></div><div class="in">${html}</div></dialog>`);
  document.body.append(d);
  d.querySelector('[data-close]').onclick = () => d.close();
  d.onclick = e => { if (e.target === d) d.close(); };
  d.onclose = () => { hush(); d.remove(); };
  d.showModal();
  if (onOpen) onOpen(d);
}

// ---------- how it works ----------
const FLOW = `<ol class="flowmap">
  <li><b>1. You</b>Type or send a voice message.</li>
  <li><b>2. The chat replies</b>AI chat: Gemini writes the reply. Guided: a fixed script does.</li>
  <li class="hl"><b>3. MESA reads it</b>The project's own model reads your words and, if you spoke, how you sounded.</li>
  <li><b>4. Your summary</b>After three answers, the summary panel fills in.</li>
  <li><b>5. DASS-21 (optional)</b>Answer 21 statements, then see both results side by side.</li></ol>`;

function howItWorks() {
  openDialog('How Mesa works', `
    <p>Two separate parts work side by side: one <b>talks</b> to you, and one <b>estimates</b> how you are doing.</p>${FLOW}
    <h3>AI chat or guided?</h3>
    <div class="tablewrap"><table><caption class="sr">AI chat and guided check-in compared</caption>
      <tr><td></td><th scope="col">AI chat</th><th scope="col">Guided check-in</th></tr>
      <tr><th scope="row">Who you are chatting with</th><td>Google Gemini, playing "Mesa"</td><td>A fixed script. No AI in the conversation.</td></tr>
      <tr><th scope="row">Who writes the questions</th><td>Gemini, as you go</td><td>The project: the same three questions used in the study</td></tr>
      <tr><th scope="row">How replies are made</th><td>Gemini writes a new reply to each message</td><td>Picked from a list written in advance</td></tr>
      <tr><th scope="row">Connected to Gemini?</th><td><b>Yes.</b> What you type is sent to Google.</td><td><b>No.</b></td></tr>
      <tr><th scope="row">Who makes the results</th><td>The MESA model</td><td>The same MESA model</td></tr>
      <tr><th scope="row">Voice messages</th><td>MESA only. Gemini is just told that you sent one.</td><td>MESA only</td></tr>
      <tr><th scope="row">If you mention harming yourself</th><td colspan="2">A fixed word check, not AI, shows support contacts straight away. It can miss things, so please reach out if you need to.</td></tr></table></div>
    <h3>How guided replies are picked</h3>
    <p>Every guided reply was written in advance. After you type an answer, these checks run in order:</p>
    <ol class="plain" style="list-style:decimal">
      <li><b>Safety first.</b> Words about harming yourself bring up support contacts straight away.</li>
      <li><b>Is there enough to read?</b> If your answer is very short, Mesa asks you to describe a bit more.</li>
      <li><b>Does it mention a common topic?</b> Mesa looks for words about loneliness, uni work, tiredness, family, money, things that help you cope, or good moments. "I have three deadlines this week and I cannot keep up" gets "Uni workload can pile up fast, especially when deadlines bunch together."</li>
      <li><b>No match?</b> You get a simple thank you, then the next question.</li></ol>
    <p>If you send a voice message, Mesa thanks you and checks what you said for safety words, but does not match topics.</p>
    <p>This only matches words. It does not understand meaning, so an answer about exams going well may still get a reply about workload. <b>The replies do not affect your results.</b> The MESA model reads your full answers separately.</p>
    <h3>How the two parts connect in AI chat</h3>
    <p>After each message MESA passes Gemini a tone to use (light, gentle or careful) and the areas that seem harder. Gemini does not get your results, and it is told never to diagnose.</p>
    <h3>What happens to your answers</h3>
    <p>This site does not save them. Recordings are deleted as soon as they are analysed. In AI chat your typed messages go to Google to write the reply, so leave out names and personal details.</p>`);
}

// ---------- writing guide, with an invented student scored live by the real model ----------
const EXAMPLE = [
  'The past two weeks have been quite heavy. I wake up tired even after eight hours, and I have been putting off replying to my friends because it feels like effort.',
  'My final year project is the biggest worry. The deadline is in three weeks and my results are not working, so I keep thinking about it at night and I cannot focus in class.',
  'On Monday my supervisor asked for an update and my heart was racing before the meeting. Afterwards I went for a walk and called my sister, which helped a bit.'];

function writingGuide() {
  openDialog('How to get a better summary', `
    <div class="two"><div><h3 style="margin-top:0">How much to share</h3><ul class="plain">
        <li><b>Typing:</b> 3 to 5 sentences for each answer, about 25 words or more.</li>
        <li><b>Voice:</b> about 30 seconds or more, somewhere quiet.</li>
        <li><b>In English.</b> MESA's language models learned from English, so other languages are not understood well.</li></ul></div>
      <div><h3 style="margin-top:0">What to write about</h3><ul class="plain">
        <li>How you have felt over the past two weeks, and how often.</li>
        <li>What is causing it, and how it affects sleep, study or friends.</li>
        <li>One real moment: what happened and how you reacted.</li>
        <li>Good things count too. Use your own words. There are no right answers.</li></ul></div></div>
    <div class="two"><div class="ex poor"><b>Too little to go on</b><q>Im ok. Bit stressed.</q><p class="muted" style="margin:0">4 words. MESA has almost nothing to read, so it is close to guessing.</p></div>
      <div class="ex good"><b>Much easier to read</b><q>${EXAMPLE[1]}</q><p class="muted" style="margin:0">${EXAMPLE[1].split(/\s+/).length} words. It says what is wrong, how often, and what it affects.</p></div></div>
    <p class="muted" style="margin-top:var(--s4)">Why this length? Students in the study typically wrote about 70 words over their three answers, so that is what MESA learned to read. We have not tested whether writing more makes it more accurate.</p>
    <h3>Watch an example</h3>
    <p>Aina is an invented student. Her answers are made up, but the summary comes from the real model, live.</p>
    <div class="actions" style="margin:0"><button type="button" class="primary" data-play>Play the example</button></div>
    <div class="demo-run" data-stage hidden><div class="said" aria-live="polite"></div><div class="ex" data-panel aria-live="polite"></div></div>`, d => {
    d.querySelector('[data-play]').onclick = async e => {
      const b = e.currentTarget, stage = d.querySelector('[data-stage]'), said = stage.querySelector('.said'), panel = stage.querySelector('[data-panel]');
      const pause = ms => new Promise(r => setTimeout(r, A.calm ? 400 : ms));
      b.disabled = true; stage.hidden = false; said.replaceChildren();
      const job = predict(EXAMPLE.join('\n\n')).catch(() => null);     // starts now, so a cold model loads while the answers play
      for (let i = 0; i < 3 && d.open; i++) {
        panel.innerHTML = progressHtml(i);
        said.append(node(`<div class="msg bot"><div class="body"><b>${esc(C.prompts[i].text)}</b></div></div>`)); said.lastElementChild.scrollIntoView({block: 'nearest'}); await pause(900);
        said.append(node(`<div class="msg me">${esc(EXAMPLE[i])}</div>`)); said.lastElementChild.scrollIntoView({block: 'nearest'});
        panel.innerHTML = progressHtml(i + 1); await pause(1900);
      }
      panel.innerHTML = COMPUTING;
      const [j] = await Promise.all([job, pause(1200)]);
      panel.innerHTML = j ? `<p class="eyebrow">Aina's summary</p>${gentleHtml(j.results)}<p class="muted small" style="margin:var(--s3) 0 0">Next, Aina could take the DASS-21 to check this. Where the two differ, the DASS-21 is the one to trust.</p>`
        : '<p class="err">The model did not answer. Please try again in a minute.</p>';
      b.disabled = false; b.textContent = 'Play again';
    };
  });
}
