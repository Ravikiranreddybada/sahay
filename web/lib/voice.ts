// Server voice input (recording) and reading a reply aloud with the device's own voices.

export type Recording = { stop: () => void };

/** Record until stop(); `done` gets the audio. Throws if the microphone is refused. */
export async function record(done: (audio: Blob) => void): Promise<Recording> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const recorder = new MediaRecorder(stream);
  const parts: Blob[] = [];
  recorder.ondataavailable = (e) => parts.push(e.data);
  recorder.onstop = () => {
    stream.getTracks().forEach((t) => t.stop());
    done(new Blob(parts, { type: recorder.mimeType }));
  };
  recorder.start();
  const limit = window.setTimeout(() => recorder.state === "recording" && recorder.stop(), 60_000);
  return { stop: () => { window.clearTimeout(limit); if (recorder.state === "recording") recorder.stop(); } };
}

/** The reply's own script decides the voice; citations are not read out. */
export function speechFor(answer: string): { text: string; lang: string } {
  const text = answer.replace(/\[[^\]]*\]/g, "").replace(/\s+([.,])/g, "$1").replace(/\s{2,}/g, " ").trim();
  const lang = /[ऀ-ॿ]/.test(text) ? "hi-IN" : /[ఀ-౿]/.test(text) ? "te-IN" : /[஀-௿]/.test(text) ? "ta-IN" : "en-IN";
  return { text, lang };
}

export function speak(answer: string, onEnd?: () => void): void {
  const { text, lang } = speechFor(answer);
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = lang;
  if (onEnd) { utterance.onend = onEnd; utterance.onerror = onEnd; }
  window.speechSynthesis.cancel();
  window.speechSynthesis.speak(utterance);
}
