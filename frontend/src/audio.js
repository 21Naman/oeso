// Browsers record webm/opus; Gnani's speech API takes WAV/MP3/OGG/FLAC. Convert to 16 kHz mono WAV on-device.
export async function recordClip(maxMs = 25000) {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
  const rec = new MediaRecorder(stream)
  const chunks = []
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data)
  const done = new Promise((res) => (rec.onstop = () => res(new Blob(chunks, { type: rec.mimeType }))))
  rec.start()
  const timer = setTimeout(() => rec.state !== 'inactive' && rec.stop(), maxMs)
  return {
    stop: async () => {
      clearTimeout(timer)
      if (rec.state !== 'inactive') rec.stop()
      stream.getTracks().forEach((t) => t.stop())
      return toWav(await done)
    },
  }
}

async function toWav(blob) {
  const ctx = new (window.AudioContext || window.webkitAudioContext)()
  const buf = await ctx.decodeAudioData(await blob.arrayBuffer())
  await ctx.close()
  const rate = 16000
  const off = new OfflineAudioContext(1, Math.ceil(buf.duration * rate), rate)
  const src = off.createBufferSource()
  src.buffer = buf
  src.connect(off.destination)
  src.start()
  const pcm = (await off.startRendering()).getChannelData(0)
  const out = new DataView(new ArrayBuffer(44 + pcm.length * 2))
  const w = (o, s) => [...s].forEach((c, i) => out.setUint8(o + i, c.charCodeAt(0)))
  w(0, 'RIFF'); out.setUint32(4, 36 + pcm.length * 2, true); w(8, 'WAVEfmt ')
  out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true)
  out.setUint32(24, rate, true); out.setUint32(28, rate * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true)
  w(36, 'data'); out.setUint32(40, pcm.length * 2, true)
  pcm.forEach((s, i) => out.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 0x7fff, true))
  return new Blob([out], { type: 'audio/wav' })
}

let current
export async function speak(text, lang, fetchAudio) {
  try { current?.pause() } catch {}
  const blob = await fetchAudio(text, lang)
  if (blob) {
    current = new Audio(URL.createObjectURL(blob))
    return current.play().catch(() => {})
  }
  if ('speechSynthesis' in window) {
    speechSynthesis.cancel()
    const u = new SpeechSynthesisUtterance(text)
    u.lang = { kn: 'kn-IN', hi: 'hi-IN', en: 'en-IN' }[lang] || 'en-IN'
    speechSynthesis.speak(u)
  }
}
