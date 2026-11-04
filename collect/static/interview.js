const $ = id => document.getElementById(id);
let C = null, stream = null, ctx = null, analyser = null, node = null;
let recording = false, chunks = [], total = 0, t0 = 0, qIdx = 0, events = [], timerId = null, recPeak = 0, silentWarned = false;
let QS = [];

const WORKLET = "class R extends AudioWorkletProcessor{process(i){const c=i[0]&&i[0][0];if(c)this.port.postMessage(c.slice(0));return true;}}registerProcessor('mesa-rec',R);";
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

async function jfetch(url, method, body) {
  const r = await fetch(url, {method, headers: body instanceof Blob ? {'Content-Type': 'audio/wav'} : {'Content-Type': 'application/json'}, body: body instanceof Blob ? body : (body === undefined ? undefined : JSON.stringify(body))});
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(m); }
  return r.json();
}

function buildScript() {
  const I = C.interview;
  $('notes').innerHTML = I.notes.map(n => `<li>${esc(n)}</li>`).join('');
  $('closing').textContent = I.closing;
  QS = [];
  const box = $('questions'); box.innerHTML = '';
  I.sections.forEach(s => {
    const h = document.createElement('div');
    h.innerHTML = `<p><b>${esc(s.title)}</b> <span class="muted">(${esc(s.minutes)} min)</span><br><span class="muted">${esc(s.purpose)}</span></p>`;
    box.appendChild(h);
    s.questions.forEach(q => {
      QS.push(q);
      const d = document.createElement('div'); d.className = 'q'; d.id = 'q-' + q.id;
      d.innerHTML = `<span class="id">${esc(q.id)}</span>${esc(q.text)}<br><span class="muted">${esc(q.purpose)}</span>`;
      box.appendChild(d);
    });
  });
  $('checklist').innerHTML = C.checklist.map(c => `<label class="r"><input type="checkbox" data-id="${c.id}"> ${esc(c.label)}</label>`).join('');
  setOpening();
}
function setOpening() { $('opening').textContent = C.interview.opening.replace('[Researcher Name]', $('who').value.trim() || '[Researcher Name]'); }

async function refresh(keep) {
  const j = await jfetch('/api/status');
  const sel = $('code'), prev = keep || sel.value;
  sel.innerHTML = '<option value="">Select participant...</option>' + j.participants.map(p =>
    `<option value="${p.code}">${p.code} | survey ${p.sections.length === 3 ? 'done' : 'incomplete'} | ${p.audio ? 'audio saved' : 'no audio'}</option>`).join('');
  if (prev) sel.value = prev;
  const complete = j.participants.filter(p => p.sections.length === 3 && p.audio && p.audio_qc && p.audio_qc.ok).length;
  $('status').textContent = `Data folder: ${j.data_dir} | ${j.participants.length} participants | ${complete} fully complete (survey and good audio)`;
  $('table').innerHTML = '<tr><th>Code</th><th>Survey</th><th>Audio</th><th>Checklist</th></tr>' + j.participants.map(p =>
    `<tr><td>${p.code}</td><td>${p.sections.length}/3</td><td>${p.audio ? (p.audio_qc && p.audio_qc.ok ? 'ok' : 'check') : '-'}</td><td>${p.checklist_done ? 'yes' : '-'}</td></tr>`).join('');
  updateButtons();
}
function updateButtons() {
  const has = !!$('code').value;
  $('start').disabled = !(has && stream && !recording);
  $('stop').disabled = !recording;
  $('withdraw').disabled = !has || recording;
  $('prev').disabled = !recording || qIdx <= 0;
  $('next').disabled = !recording;
}

async function enableMic() {
  stopStream();
  const id = $('mic').value || undefined;
  try {
    stream = await navigator.mediaDevices.getUserMedia({audio: {deviceId: id ? {exact: id} : undefined, channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: false}});
  } catch (e) { $('micMsg').textContent = 'Microphone blocked or unavailable: ' + e.message; return; }
  const devs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'audioinput');
  const cur = stream.getAudioTracks()[0].getSettings().deviceId;
  $('mic').innerHTML = devs.map(d => `<option value="${d.deviceId}">${esc(d.label || 'Microphone')}</option>`).join('');
  if (cur) $('mic').value = cur;
  ctx = new AudioContext(); await ctx.resume();
  const src = ctx.createMediaStreamSource(stream);
  analyser = ctx.createAnalyser(); analyser.fftSize = 1024; src.connect(analyser);
  await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], {type: 'application/javascript'})));
  node = new AudioWorkletNode(ctx, 'mesa-rec');
  node.port.onmessage = e => { if (recording) { chunks.push(e.data); total += e.data.length; } };
  const mute = ctx.createGain(); mute.gain.value = 0;
  src.connect(node); node.connect(mute); mute.connect(ctx.destination);
  $('rate').textContent = ctx.sampleRate + ' Hz';
  $('micMsg').textContent = ctx.sampleRate < 44100 ? 'Warning: sample rate is below 44.1 kHz, which does not meet the protocol.' : 'Microphone ready. Speak to test the level.';
  meterLoop(); updateButtons();
}
function stopStream() { if (stream) stream.getTracks().forEach(t => t.stop()); if (ctx) ctx.close(); stream = ctx = analyser = node = null; }

function meterLoop() {
  if (!analyser) return;
  const buf = new Float32Array(analyser.fftSize); analyser.getFloatTimeDomainData(buf);
  let p = 0; for (const v of buf) p = Math.max(p, Math.abs(v));
  if (recording) recPeak = Math.max(recPeak, p);
  $('meter').firstElementChild.style.width = Math.min(100, p * 100) + '%';
  $('meter').classList.toggle('clip', p > 0.98);
  requestAnimationFrame(meterLoop);
}

const fmt = s => String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(Math.floor(s % 60)).padStart(2, '0');
const now = () => (performance.now() - t0) / 1000;

function showQ() {
  document.querySelectorAll('.q').forEach(e => e.classList.remove('cur'));
  if (qIdx >= QS.length) { $('current').textContent = 'Interview complete. Press Stop and save, then read the closing script aloud.'; return updateButtons(); }
  const q = QS[qIdx]; $('current').textContent = q.id + ': ' + q.text;
  const el = $('q-' + q.id); el.classList.add('cur'); el.scrollIntoView({block: 'center', behavior: 'smooth'});
  updateButtons();
}
function move(d) {
  if (!recording) return;
  const n = Math.max(0, Math.min(QS.length, qIdx + d)); if (n === qIdx) return;
  qIdx = n; events.push({t: +now().toFixed(2), event: qIdx >= QS.length ? 'closing' : QS[qIdx].id}); showQ();
}

function startRec() {
  if (!$('code').value || !stream) return;
  chunks = []; total = 0; recPeak = 0; silentWarned = false; qIdx = 0; t0 = performance.now();
  events = [{t: 0, event: 'start'}, {t: 0, event: QS[0].id}]; recording = true;
  $('qc').innerHTML = ''; $('recMsg').textContent = 'Recording...'; $('code').disabled = true;
  timerId = setInterval(() => {
    $('timer').textContent = fmt(now());
    if (!silentWarned && now() > 4 && recPeak < 0.002) { silentWarned = true; $('recMsg').textContent = 'No sound detected. Check the microphone.'; }
  }, 250);
  showQ();
}

function encodeWav(rate) {
  const buf = new ArrayBuffer(44 + total * 2), v = new DataView(buf);
  const w = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
  w(0, 'RIFF'); v.setUint32(4, 36 + total * 2, true); w(8, 'WAVE'); w(12, 'fmt '); v.setUint32(16, 16, true);
  v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true);
  v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, 'data'); v.setUint32(40, total * 2, true);
  let o = 44;
  for (const c of chunks) for (let i = 0; i < c.length; i++) { const s = Math.max(-1, Math.min(1, c[i])); v.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7FFF, true); o += 2; }
  return new Blob([buf], {type: 'audio/wav'});
}

async function stopRec() {
  if (!recording) return;
  recording = false; clearInterval(timerId); events.push({t: +now().toFixed(2), event: 'stop'});
  const code = $('code').value, blob = encodeWav(ctx.sampleRate);
  $('recMsg').textContent = 'Saving...'; $('stop').disabled = true;
  try {
    const qc = await jfetch('/api/audio/' + code, 'POST', blob);
    await jfetch('/api/interview_log/' + code, 'POST', events);
    const bits = [`${qc.seconds}s at ${qc.rate} Hz`, `clipping ${(qc.clip_frac * 100).toFixed(2)}%`, `silence ${(qc.silence_frac * 100).toFixed(0)}%`];
    $('qc').innerHTML = qc.ok ? `<p class="ok"><b>Audio quality OK.</b> ${bits.join(', ')}.</p>`
      : `<p class="err"><b>Audio quality problem:</b> ${esc(qc.reason)}. ${bits.join(', ')}. Consider repeating the recording.</p>`;
    $('recMsg').textContent = 'Saved under ' + code + '.';
  } catch (e) {
    const url = URL.createObjectURL(blob);
    $('qc').innerHTML = `<p class="err"><b>Saving failed:</b> ${esc(e.message)}. <a href="${url}" download="${code}_backup.wav">Download a backup WAV</a> and move it into the participant folder, then delete the backup.</p>`;
  }
  $('code').disabled = false; $('timer').textContent = '00:00';
  await refresh(code);
}

async function saveChecklist() {
  const code = $('code').value; if (!code) return;
  const body = {notes: $('notesTxt').value};
  document.querySelectorAll('#checklist input').forEach(c => body[c.dataset.id] = c.checked);
  try { await jfetch('/api/checklist/' + code, 'POST', body); $('checkMsg').textContent = 'Saved.'; await refresh(code); }
  catch (e) { $('checkMsg').textContent = e.message; }
}

function withdraw() {
  const code = $('code').value; if (!code) return;
  const root = $('modal-root');
  root.innerHTML = `<div class="modal"><div class="card"><h2>Delete ${esc(code)}?</h2><p>This permanently deletes all of this participant's data from the data folder. Afterwards, empty the OneDrive recycle bin so it is fully removed.</p>
    <div class="row"><button class="danger" id="yes">Delete</button><button id="no">Cancel</button></div><p class="err" id="err"></p></div></div>`;
  $('no').onclick = () => root.innerHTML = '';
  $('yes').onclick = async () => {
    try { await jfetch('/api/participant/' + code, 'DELETE'); root.innerHTML = ''; await refresh(''); }
    catch (e) { $('err').textContent = e.message; }
  };
}

$('enable').onclick = enableMic;
$('start').onclick = startRec; $('stop').onclick = stopRec;
$('next').onclick = () => move(1); $('prev').onclick = () => move(-1);
$('who').oninput = setOpening; $('code').onchange = updateButtons;
$('saveCheck').onclick = saveChecklist; $('withdraw').onclick = withdraw;
document.addEventListener('keydown', e => {
  if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement.tagName)) return;
  if (e.key === 'ArrowRight') move(1); if (e.key === 'ArrowLeft') move(-1);
});
window.addEventListener('beforeunload', e => { if (recording) { e.preventDefault(); e.returnValue = ''; } });
try { $('who').value = localStorage.getItem('mesa-who') || ''; $('who').addEventListener('change', () => localStorage.setItem('mesa-who', $('who').value)); } catch (e) {}

(async () => {
  C = await (await fetch('/static/content.json')).json();
  buildScript(); setOpening(); await refresh('');
})();
