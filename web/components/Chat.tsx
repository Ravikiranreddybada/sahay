"use client";
import { useEffect, useEffectEvent, useRef, useState } from "react";
import { Answer } from "./Answer";
import { useReveal } from "@/lib/reveal";
import { CareRequests } from "./CareRequests";
import { Disclaimer, useDisclaimer } from "./Disclaimer";
import { CareMark, Check, Copy, Cross, Menu, Mic, More, Panel, Plane, Plus, Stop, ThumbDown, ThumbUp, Volume } from "./Icons";
import { Sources } from "./Sources";
import { Stamp } from "./Stamp";
import { Pill } from "./ui/Motion";
import { useDismiss } from "./ui/useDismiss";
import { getJSON, postJSON, streamChat, streamConfirm, postForm, type TurnResult } from "@/lib/api";
import { record, speak, speechFor, type Recording } from "@/lib/voice";
import { startersFor, suggestionsFor } from "@/lib/suggestions";
import { initials as initialsOf, persona } from "@/lib/personas";
import { canConfirm } from "@/lib/confirm";
import { handleTabKey } from "@/lib/tabKeys";
import { localizedExample, type Locale, type Messages } from "@/lib/i18n";

/** Starters are written the way people type; show them with a capital first letter. */
const sentence = (q: string) => {
  const s = q.charAt(0).toUpperCase() + q.slice(1);
  return /^(how|what|when|where|which|who|is|can|are|do|does)\b/i.test(s) && !/[?.!]$/.test(s) ? `${s}?` : s;
};

type Progress = "reading" | "lookingUp" | "writing" | "checking";
/** The step that starts when the named graph step has finished (backend/sahay/agent/graph.py). */
const NEXT_STEP: Record<string, Progress> = {
  guard_in: "reading", classify: "lookingUp", plan_tools: "lookingUp", confirm: "lookingUp",
  retrieve: "writing", answer: "checking", verify: "checking",
};

type Msg = { role: "user"; text: string } | { role: "history"; text: string } | { role: "bot"; result: TurnResult; resolved?: boolean };
type SavedChat = { thread: string; unfinished: boolean };
type ThreadHistory = { messages: { role: "user" | "assistant"; content: string }[] };
const MESSAGE_LIMIT = 2000;

function updateChatPointer(user: string, chat?: SavedChat) {
  try {
    if (chat) window.sessionStorage.setItem(`sahay.chat:${user}`, JSON.stringify(chat));
    else window.sessionStorage.removeItem(`sahay.chat:${user}`);
  } catch {
    // Chat still works in browsers that disallow storage.
  }
}

export function forgetChat(user: string) {
  updateChatPointer(user);
}

function readChatPointer(user: string): SavedChat | null {
  try {
    const saved = JSON.parse(window.sessionStorage.getItem(`sahay.chat:${user}`) ?? "null");
    return typeof saved?.thread === "string" && /^t-[a-f0-9]{32}$/.test(saved.thread) ? saved : null;
  } catch {
    return null;
  }
}

// Browser speech-to-text (Web Speech API). Audio stays in the browser's engine; only the text is sent.
type SpeechRec = { lang: string; interimResults: boolean; onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void; onend: () => void; onerror: (e: { error: string }) => void; start: () => void; stop: () => void };
function speechCtor(): (new () => SpeechRec) | null {
  if (typeof window === "undefined") return null;
  const w = window as unknown as { SpeechRecognition?: new () => SpeechRec; webkitSpeechRecognition?: new () => SpeechRec };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

const newThread = () => `t-${window.crypto.randomUUID().replaceAll("-", "")}`;

/** A question picked outside the chat, for example in the search. A new id sends it. */
export type Ask = { id: number; text: string };

export function Chat({ user, demo, locale, copy, onMenu, onHealth, navOpen, ask }: { user: string; demo: boolean; locale: Locale; copy: Messages; onMenu: (trigger: HTMLButtonElement) => void; onHealth: () => void; navOpen: boolean; ask?: Ask | null }) {
  const [thread, setThread] = useState("");
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState<Progress>("reading");
  const reveal = useReveal();
  const onStep = (node: string) => { const next = NEXT_STEP[node]; if (next) setProgress(next); };
  const disclaimer = useDisclaimer(user);
  const [heldMessage, setHeldMessage] = useState<{ text: string; retried: boolean } | null>(null);
  const noticeAccepted = !!disclaimer.notice && (!disclaimer.notice.required || disclaimer.notice.accepted);
  const [restoring, setRestoring] = useState(false);
  const [interrupted, setInterrupted] = useState(false);
  const sending = useRef(false);
  const [focus, setFocus] = useState<TurnResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [marginOpen, setMarginOpenRaw] = useState(false);
  // The drawer animates only once someone has used it, so a window resize past the
  // breakpoint does not slide it across the screen.
  const [marginUsed, setMarginUsed] = useState(false);
  const sourceTrigger = useRef<HTMLButtonElement>(null);
  const closeSourcesButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!marginOpen) return;
    closeSourcesButton.current?.focus();
    const desktop = window.matchMedia("(min-width: 1241px)");
    const resize = (event: MediaQueryListEvent) => { if (event.matches) setMarginOpenRaw(false); };
    desktop.addEventListener("change", resize);
    return () => desktop.removeEventListener("change", resize);
  }, [marginOpen]);
  function openSources(trigger: HTMLButtonElement) {
    if (!window.matchMedia("(max-width: 1240px)").matches) return;
    sourceTrigger.current = trigger;
    setMarginUsed(true);
    setMarginOpenRaw(true);
  }
  function closeSources() {
    setMarginOpenRaw(false);
    requestAnimationFrame(() => sourceTrigger.current?.focus());
  }
  const [group, setGroup] = useState(0);
  const end = useRef<HTMLDivElement>(null);
  const rec = useRef<SpeechRec | null>(null);
  const [listening, setListening] = useState(false);
  const [lang, setLang] = useState<"en-IN" | "hi-IN">("en-IN");
  const [canSpeak, setCanSpeak] = useState(false);
  const [rated, setRated] = useState<Record<string, number>>({});
  const [serverVoice, setServerVoice] = useState(false);
  const [canRead, setCanRead] = useState(false);
  const [reading, setReading] = useState<string | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const [picked, setPicked] = useState<{ id: string } | null>(null);
  const moreMenu = useRef<HTMLDetailsElement>(null);
  useDismiss(moreMenu);
  const recording = useRef<Recording | null>(null);
  useEffect(() => { setCanSpeak(!!speechCtor()); setCanRead("speechSynthesis" in window); }, []);
  useEffect(() => {
    getJSON<{ server: boolean }>("v1/media/voice", user)
      .then((v) => { setServerVoice(v.server && "MediaRecorder" in window); if (v.server && "MediaRecorder" in window) setCanSpeak(true); })
      .catch(() => setServerVoice(false));
  }, [user]);

  // Only the thread ID and recovery marker live in the browser. The API
  // resolves the authenticated account before returning its redacted history.
  useEffect(() => {
    const saved = readChatPointer(user);
    if (!saved) {
      setThread(newThread());
      return;
    }
    let disposed = false;
    setRestoring(true);
    setInterrupted(saved.unfinished);
    setThread(saved.thread);
    getJSON<ThreadHistory>(`v1/threads/${saved.thread}`, user)
      .then(({ messages }) => {
        if (!disposed) setMsgs(messages.map(({ role, content }) => ({
          role: role === "assistant" ? "history" : "user", text: content,
        })));
      })
      .catch(() => { if (!disposed) setInterrupted(true); })
      .finally(() => { if (!disposed) setRestoring(false); });
    return () => { disposed = true; };
  }, [user]);

  const composerBusy = busy || restoring || !thread;
  const tooLong = Array.from(input.trim()).length > MESSAGE_LIMIT;

  /** The server writes down the recording; the person reads it and presses send. */
  async function toggleServerMic() {
    if (listening) { recording.current?.stop(); return; }
    setError(null);
    try {
      recording.current = await record((audio) => {
        setListening(false);
        const form = new FormData();
        form.append("file", audio, "speech.webm");
        form.append("language", lang.slice(0, 2));
        postForm<{ text: string }>("v1/media/transcriptions", form, user)
          .then((r) => setInput(r.text))
          .catch((e) => setError(String(e.message)));
      });
      setListening(true);
    } catch {
      setError(copy.chat.microphonePermission);
    }
  }

  function toggleMic() {
    if (serverVoice) { void toggleServerMic(); return; }
    const Ctor = speechCtor();
    if (!Ctor) return;
    if (listening) { rec.current?.stop(); return; }
    setError(null);
    const r = new Ctor();
    r.lang = lang;
    r.interimResults = true;
    r.onresult = (e) => setInput(Array.from(e.results).map((x) => x[0].transcript).join(" "));
    r.onend = () => setListening(false);
    r.onerror = ({ error }) => {
      setListening(false);
      if (error === "aborted") return;
      setError(error === "not-allowed" || error === "service-not-allowed"
        ? copy.chat.microphonePermission
        : copy.chat.voiceUnavailable);
    };
    rec.current = r;
    try {
      r.start();
      setListening(true);
    } catch {
      setError(copy.chat.voiceUnavailable);
    }
  }

  // Keep an active conversation in view, but do not push a fresh welcome screen
  // past its opening context on first render.
  useEffect(() => {
    if (msgs.length || busy) end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [msgs.length, busy, reveal.draft]);
  function newSheet() {
    reveal.clear();
    forgetChat(user);
    setThread(newThread());
    setInterrupted(false);
    setMsgs([]);
    setHeldMessage(null);
    setFocus(null);
    setError(null);
  }

  async function send(text: string, retry = false) {
    text = text.trim();
    if (!text || composerBusy || sending.current) return;
    if (Array.from(text).length > MESSAGE_LIMIT) {
      setError(copy.chat.messageTooLong);
      return;
    }
    sending.current = true;
    setInterrupted(false);
    updateChatPointer(user, { thread, unfinished: true });
    setError(null);
    setHeldMessage(null);
    if (retry) {
      setMsgs((m) => m.slice(0, -1)); // Replace the rejected answer and keep the original question.
    } else {
      setInput("");
      setMsgs((m) => [...m, { role: "user", text }]);
    }
    reveal.clear();
    setProgress("reading");
    setBusy(true);
    try {
      const res = await streamChat(user, { thread_id: thread, message: text }, onStep, reveal.start);
      setMsgs((m) => [...m.map((x) => (x.role === "bot" ? { ...x, resolved: true } : x)), { role: "bot", result: res }]);
      if (res.status === "consent_required") {
        await disclaimer.refresh();
        setHeldMessage({ text, retried: retry });
      }
      updateChatPointer(user, { thread, unfinished: res.status === "needs_confirmation" });
      setFocus(res.status === "consent_required" ? null : res);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  const resumeHeldMessage = useEffectEvent((text: string) => { void send(text, true); });
  useEffect(() => {
    if (heldMessage && !heldMessage.retried && noticeAccepted && !composerBusy) {
      resumeHeldMessage(heldMessage.text);
    }
  }, [heldMessage, noticeAccepted, composerBusy]);

  async function decide(approved: boolean) {
    if (composerBusy || sending.current) return;
    sending.current = true;
    setError(null);
    reveal.clear();
    setProgress("reading");
    setBusy(true);
    try {
      const res = await streamConfirm(user, { thread_id: thread, approved }, onStep);
      setMsgs((m) => [...m.map((x) => (x.role === "bot" ? { ...x, resolved: true } : x)), { role: "user", text: approved ? copy.chat.confirmYes : copy.chat.confirmNo }, { role: "bot", result: res }]);
      reveal.start(res.answer ?? "", res.intent === "emergency"); // with the "Yes" above it, not before it
      updateChatPointer(user, { thread, unfinished: false });
      setFocus(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  async function rate(trace_id: string, rating: number) {
    const before = rated[trace_id];
    if (before === rating) return;
    setRated((r) => ({ ...r, [trace_id]: rating }));
    try {
      await postJSON("v1/feedback", { trace_id, rating }, user);
    } catch {
      // Do not show a rating that the server does not have.
      setRated(({ [trace_id]: _, ...rest }) => (before === undefined ? rest : { ...rest, [trace_id]: before }));
      setError(copy.chat.rateFailed);
    }
  }

  async function copyAnswer(result: TurnResult) {
    try {
      await navigator.clipboard.writeText(speechFor(result.answer ?? "").text);
      setCopied(result.trace_id);
      window.setTimeout(() => setCopied((now) => (now === result.trace_id ? null : now)), 2000);
    } catch {
      setError(copy.chat.copyFailed);
    }
  }

  function readAloud(result: TurnResult) {
    if (reading === result.trace_id) {
      window.speechSynthesis.cancel();
      setReading(null);
      return;
    }
    setReading(result.trace_id);
    speak(result.answer ?? "", () => setReading((now) => (now === result.trace_id ? null : now)));
  }
  useEffect(() => () => { if ("speechSynthesis" in window) window.speechSynthesis.cancel(); }, []);

  const sendPicked = useEffectEvent((text: string) => { void send(text); });
  const askId = ask?.id, askText = ask?.text;
  useEffect(() => { if (askId && askText) sendPicked(askText); }, [askId, askText]);

  const lastBot = msgs.reduce((acc, m, i) => (m.role === "bot" ? i : acc), -1);
  const lastAnswer = msgs[lastBot];
  const noticeInReply = lastAnswer?.role === "bot" && lastAnswer.result.status === "consent_required" && !lastAnswer.resolved;
  const noticeView = <Disclaimer state={disclaimer} label={copy.chat.acceptNotice} reloadLabel={copy.chat.reloadNotice} />;
  const me = demo ? persona(user) : null;
  const suggestions = suggestionsFor(user);
  const STARTERS = startersFor(user);

  const initials = me ? initialsOf(me.name) : copy.chat.you.slice(0, 1);
  const closeMenu = (el: Element) => { const d = el.closest("details"); if (d) (d as HTMLDetailsElement).open = false; };

  const composer = (
    <form className="composer" onSubmit={(e) => { e.preventDefault(); send(input); }}>
      <input value={input} onChange={(e) => setInput(e.target.value)} placeholder={copy.chat.messagePlaceholder} aria-invalid={tooLong || undefined} aria-describedby={tooLong ? "sahay-message-limit" : undefined} aria-label={copy.chat.message} />
      {canSpeak && (
        <>
          <div className="lang" role="radiogroup" aria-label="Voice language">
            <button type="button" role="radio" aria-checked={lang === "en-IN"} onClick={() => setLang("en-IN")}>EN</button>
            <button type="button" role="radio" aria-checked={lang === "hi-IN"} onClick={() => setLang("hi-IN")} lang="hi">हिं</button>
          </div>
          <button type="button" className={`icon-btn mic${listening ? " on" : ""}`} onClick={toggleMic} aria-pressed={listening} aria-label={listening ? "Stop voice input" : "Speak your message"}>{listening ? <Stop size={18} /> : <Mic size={19} />}</button>
          <span className="composer-rule" aria-hidden />
        </>
      )}
      <button className="icon-btn send" disabled={composerBusy || tooLong || !input.trim()} aria-label={copy.chat.send}><Plane size={20} /></button>
    </form>
  );

  return (
    <div className="chat">
      <section className="pad" aria-label="Chat" inert={marginOpen}>
        <header className="pad-top">
          <div className="pad-nav">
            <button type="button" className="round nav-menu" onClick={(event) => onMenu(event.currentTarget)} aria-label={copy.chat.menu} aria-controls="sahay-sidebar" aria-expanded={navOpen}><Menu size={19} /></button>
            <div className="pad-head">
              <span className="pad-mark"><CareMark size={20} /></span>
              <span className="pad-title">Sahay care</span>
              <span className="pad-thread">{me ? [me.name, me.place].filter(Boolean).join(" · ") : ""}</span>
            </div>
            {(msgs.length > 0 || interrupted) && <button type="button" className="btn new-chat" onClick={newSheet} disabled={composerBusy}><Plus size={16} />{copy.chat.newChat}</button>}
            <button type="button" className="round margin-toggle" onClick={(event) => openSources(event.currentTarget)} aria-label={copy.chat.details} aria-controls="answer-sources" aria-expanded={marginOpen}><Panel size={18} /></button>
            {demo && suggestions.length > 0 && <details className="menu" ref={moreMenu}>
              <summary className="round" aria-label={copy.chat.more}><More size={20} /></summary>
              <div className="menu-pop">
                {suggestions.map((g) => (
                  <div key={g.group}>
                    <h3 className="label">{localizedExample(g.group, copy)}</h3>
                    {g.items.map((x) => (
                      <button key={x.q} className="menu-item" disabled={composerBusy} onClick={(e) => { closeMenu(e.currentTarget); send(x.q); }}>
                        <span>{localizedExample(x.label, copy)}</span>{locale === "en" && <span className="muted">{x.q}</span>}
                      </button>
                    ))}
                  </div>
                ))}
              </div>
            </details>}
          </div>
        </header>

        <div className="entries" aria-live="polite" aria-busy={reveal.typing}>
          {!noticeInReply && noticeView}
          {msgs.length === 0 && !restoring && (
            <div className="blank">
              <div className="greet">
                <span className="greet-mark" aria-hidden><CareMark size={30} /></span>
                <h2>{copy.chat.welcome}</h2>
                <p>{copy.chat.welcomeEmphasis}</p>
              </div>
              <p className="help">{copy.chat.helpPrompt}</p>
              {STARTERS.length > 0 && <>
                <div className="cats" role="tablist" aria-label={copy.chat.examples} onKeyDown={(event) => handleTabKey(event, setGroup)}>
                  {STARTERS.map((g, i) => (
                    <button key={g.short} role="tab" className="cat" aria-selected={group === i} tabIndex={group === i ? 0 : -1} onClick={() => setGroup(i)}>{group === i && <Pill id="starter-group" className="pill-on deep" />}{localizedExample(g.short, copy)}</button>
                  ))}
                </div>
                <ul className="starters" data-tone={STARTERS[group]?.tone}>
                  {(STARTERS[group] ?? STARTERS[0]).items.map((x) => {
                    const Pic = (STARTERS[group] ?? STARTERS[0]).pic;
                    return (
                      <li key={x.q}><button onClick={() => send(x.q)} disabled={composerBusy}>
                        <span className="sg-pic" aria-hidden><Pic size={20} /></span>
                        <span className="sg-q">{locale === "en" ? sentence(x.q) : localizedExample(x.label, copy)}</span>
                      </button></li>
                    );
                  })}
                </ul>
                {locale !== "en" && <p className="blank-note">{copy.chat.exampleEnglish}</p>}
                {locale === "en" && me?.note && <p className="blank-note">{me.note}</p>}
                {!demo && <p className="blank-note">{copy.chat.noRecordsYet} <button type="button" className="link" onClick={onHealth}>{copy.chat.openHealth}</button></p>}
              </>}
            </div>
          )}
          {msgs.length > 0 && <p className="day" aria-hidden>{copy.chat.today}</p>}
          {msgs.map((m, i) =>
            m.role === "user" ? (
              <div key={i} className="entry entry-q">
                <span className="who-line">{copy.chat.you}<span className="you-avatar" aria-hidden>{initials}</span></span>
                <p className="ballpoint">{m.text}</p>
              </div>
            ) : m.role === "history" ? (
              <article key={i} className="entry entry-a past">
                <span className="who-line"><CareMark size={16} />Sahay care</span>
                <div className="entry-body"><Answer text={m.text} copy={copy} /></div>
              </article>
            ) : (
              <article key={i} className={`entry entry-a${i !== lastBot ? " past" : ""}${focus?.trace_id === m.result.trace_id ? " focused" : ""}`} onClick={() => setFocus(m.result)}>
                <span className="who-line"><CareMark size={16} title="Sahay" />Sahay care</span>
                <div className="entry-body">
                  {m.result.intent === "emergency" && (
                    <div className="alarm-band" role="alert"><b>{copy.chat.emergency}</b> {copy.chat.callEmergency}</div>
                  )}
                  <Answer text={i === lastBot && !busy ? reveal.view(m.result.answer ?? "") : m.result.answer ?? ""} copy={copy} onCite={(trigger, id) => { setFocus(m.result); setPicked({ id }); openSources(trigger); }} />
                  {i === lastBot && noticeInReply && noticeView}
                  {i === lastBot && noticeInReply && heldMessage?.retried && noticeAccepted && (
                    <button className="btn" onClick={(e) => { e.stopPropagation(); void send(heldMessage.text, true); }}>
                      {copy.chat.retryMessage}
                    </button>
                  )}
                  {canConfirm(m.result) && !m.resolved && (
                    <div className="sign">
                      <span className="label">{copy.chat.confirmationNeeded}</span>
                      <p>{m.result.pending_action.summary}</p>
                      <div className="row">
                        <button className="btn primary" disabled={composerBusy} onClick={(e) => { e.stopPropagation(); decide(true); }}>{copy.chat.confirmYes}</button>
                        <button className="btn" disabled={composerBusy} onClick={(e) => { e.stopPropagation(); decide(false); }}>{copy.chat.confirmNo}</button>
                      </div>
                    </div>
                  )}
                  {m.result.status !== "consent_required" && <div className="entry-foot">
                    {m.result.handoff_ticket && m.result.intent !== "emergency" && (
                      <Stamp tone="ink" land={i === lastBot}>{copy.chat.requestRecorded}</Stamp>
                    )}
                    <span className="notes">
                      {!!m.result.stale_sources?.length && <span className="warn">{copy.chat.stale}</span>}
                    </span>
                    <span className="rate">
                      <button className="icon-btn" onClick={(e) => { e.stopPropagation(); void copyAnswer(m.result); }} aria-label={copied === m.result.trace_id ? copy.chat.copied : copy.chat.copyText} title={copy.chat.copyText}>{copied === m.result.trace_id ? <Check size={16} /> : <Copy size={16} />}</button>
                      {canRead && <button className="icon-btn" aria-pressed={reading === m.result.trace_id} onClick={(e) => { e.stopPropagation(); readAloud(m.result); }} aria-label={reading === m.result.trace_id ? copy.chat.stopReading : copy.chat.readAloud} title={copy.chat.readAloud}>{reading === m.result.trace_id ? <Stop size={16} /> : <Volume size={16} />}</button>}
                      <button className="icon-btn" aria-pressed={rated[m.result.trace_id] === 1} onClick={(e) => { e.stopPropagation(); rate(m.result.trace_id, 1); }} aria-label={copy.chat.helpful}><ThumbUp size={16} /></button>
                      <button className="icon-btn" aria-pressed={rated[m.result.trace_id] === -1} onClick={(e) => { e.stopPropagation(); rate(m.result.trace_id, -1); }} aria-label={copy.chat.notHelpful}><ThumbDown size={16} /></button>
                    </span>
                  </div>}
                </div>
              </article>
            ),
          )}
          {busy && (
            <div className="entry entry-a writing">
              <span className="who-line"><CareMark size={16} />Sahay care</span>
              {reveal.draft
                ? <div className="entry-body" aria-hidden><Answer text={reveal.draft} copy={copy} /></div>
                : <p className="writing-line">{copy.chat[progress]}</p>}
            </div>
          )}
          {restoring && <p className="writing-line" role="status">{copy.chat.restoring}</p>}
          {interrupted && !restoring && <p className="err" role="status">{copy.chat.interrupted}</p>}
          {error && <div className="err" role="alert">{error}</div>}
          <CareRequests user={user} changed={msgs.length} />
          <div ref={end} />
        </div>

        <div className="dock">
          {composer}
          {tooLong && <p className="err" id="sahay-message-limit" role="status">{copy.chat.messageTooLong}</p>}
          <p className="pad-foot">{copy.chat.callEmergency}</p>
        </div>
      </section>

      <aside id="answer-sources" className={`margin${marginOpen ? " open" : ""}${marginUsed ? " animate" : ""}`} aria-label={copy.chat.details} onKeyDown={(event) => { if (marginOpen && event.key === "Escape") closeSources(); }}>
        <div className="margin-head">
          <h3 className="label">{copy.chat.details}</h3>
          <button ref={closeSourcesButton} className="icon-btn margin-close" onClick={closeSources} aria-label={copy.chat.close}><Cross size={16} /></button>
        </div>
        <Sources key={focus?.trace_id ?? "none"} result={focus} picked={picked} user={user} copy={copy} onHealth={() => { closeSources(); onHealth(); }} />
      </aside>
      {marginOpen && <button className="scrim" tabIndex={-1} aria-hidden="true" onClick={closeSources} />}
    </div>
  );
}
