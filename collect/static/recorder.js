// Shared WAV recorder: mono, native sample rate, 16-bit, with echo cancellation, noise suppression and auto gain OFF.
const MesaRecorder = (() => {
  const WORKLET = "class R extends AudioWorkletProcessor{process(i){const c=i[0]&&i[0][0];if(c)this.port.postMessage(c.slice(0));return true;}}registerProcessor('mesa-rec',R);";
  let stream = null, ctx = null, analyser = null, node = null, chunks = [], total = 0, recording = false, peak = 0, wake = null, hold = false, paused = false;

  async function devices() {
    return (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === 'audioinput');
  }
  function close() {
    if (stream) stream.getTracks().forEach(t => t.stop());
    if (ctx) ctx.close();
    stream = ctx = analyser = node = null;
  }
  async function enable(deviceId) {
    close();
    stream = await navigator.mediaDevices.getUserMedia({audio: {deviceId: deviceId ? {exact: deviceId} : undefined, channelCount: 1,
      echoCancellation: false, noiseSuppression: false, autoGainControl: false, sampleRate: {ideal: 48000}}});
    // Run at the microphone's own rate. A default AudioContext follows the OUTPUT device, so connected
    // Bluetooth headphones (24 kHz) would otherwise force a low recording rate.
    const micRate = stream.getAudioTracks()[0].getSettings().sampleRate || 48000;
    ctx = new AudioContext({sampleRate: micRate}); await ctx.resume();
    const src = ctx.createMediaStreamSource(stream);
    analyser = ctx.createAnalyser(); analyser.fftSize = 1024; src.connect(analyser);
    await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], {type: 'application/javascript'})));
    node = new AudioWorkletNode(ctx, 'mesa-rec');
    // while the read-aloud voice plays, write silence so the synthetic voice never enters the data
    // while paused, nothing is kept (the pause leaves no gap in the file; the interview log records it)
    node.port.onmessage = e => { if (recording && !paused) { chunks.push(hold ? new Float32Array(e.data.length) : e.data); total += e.data.length; } };
    const mute = ctx.createGain(); mute.gain.value = 0;
    src.connect(node); node.connect(mute); mute.connect(ctx.destination);
    const track = stream.getAudioTracks()[0];
    return {rate: ctx.sampleRate, label: track.label || 'Microphone', deviceId: track.getSettings().deviceId};
  }
  // current input level 0..1 (peak of the latest block); also tracks the peak while recording
  function level() {
    if (!analyser) return 0;
    const buf = new Float32Array(analyser.fftSize); analyser.getFloatTimeDomainData(buf);
    let p = 0; for (const v of buf) p = Math.max(p, Math.abs(v));
    if (recording) peak = Math.max(peak, p);
    return p;
  }
  async function start() {
    chunks = []; total = 0; peak = 0; hold = false; paused = false; recording = true;
    try { if (navigator.wakeLock) wake = await navigator.wakeLock.request('screen'); } catch (e) { wake = null; }  // keep the Mac awake
  }
  function stop() {
    recording = false;
    if (wake) { wake.release().catch(() => {}); wake = null; }
    const rate = ctx.sampleRate, n = total, buf = new ArrayBuffer(44 + n * 2), v = new DataView(buf);
    const w = (o, s) => { for (let i = 0; i < s.length; i++) v.setUint8(o + i, s.charCodeAt(i)); };
    w(0, 'RIFF'); v.setUint32(4, 36 + n * 2, true); w(8, 'WAVE'); w(12, 'fmt '); v.setUint32(16, 16, true);
    v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true);
    v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, 'data'); v.setUint32(40, n * 2, true);
    let o = 44;
    for (const c of chunks) for (let i = 0; i < c.length; i++) { const s = Math.max(-1, Math.min(1, c[i])); v.setInt16(o, s < 0 ? s * 0x8000 : s * 0x7FFF, true); o += 2; }
    chunks = [];
    return {blob: new Blob([buf], {type: 'audio/wav'}), rate, seconds: n / rate};
  }
  return {devices, enable, level, start, stop, close, get recording() { return recording; }, get peak() { return peak; }, get ready() { return !!stream; }, set hold(v) { hold = !!v; },
    get paused() { return paused; }, set paused(v) { paused = !!v; }, get seconds() { return ctx ? total / ctx.sampleRate : 0; }};
})();
