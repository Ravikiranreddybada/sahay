"""The pages around the showcase: the start page, the outside world, the hospital's website and the stand-in sign-in."""

from __future__ import annotations

import os
from collections.abc import Awaitable, Callable
from html import escape
from typing import Any
from urllib.parse import urlencode

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

from loadtest.showcase_seed import NURSE, OWNER, PATIENT

WEB = os.environ["SAHAY_WEB_PUBLIC_URL"].rstrip("/")
NOTE = "Showcase with made-up data. The hospital, the people and the outside services are invented. No message leaves this computer."
APP_NAMES = {"slack": "Slack", "gmail": "Gmail", "calendar": "Google Calendar"}

STYLE = """
:root{--ink:#17231f;--soft:#51615a;--line:#d5ddd8;--act:#0f5c55;--ground:#f6f8f7}
*{box-sizing:border-box}body{margin:0;background:var(--ground);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
.note{margin:0;max-width:none;padding:10px 24px;background:#fbf1dc;color:#5f3a00;font-weight:600}
main{max-width:1160px;margin:0 auto;padding:32px 24px 72px}h1{margin:0 0 6px;font-size:32px;line-height:1.2}h2{margin:36px 0 10px;font-size:21px}
p{margin:0 0 12px;max-width:72ch}.soft{color:var(--soft)}a{color:var(--act)}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line)}th,td{padding:12px 14px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
th{font-size:14px;color:var(--soft)}.go,button{display:inline-block;min-height:44px;padding:10px 16px;border:0;border-radius:6px;background:var(--act);color:#fff;font:600 15px/1.5 inherit;font-family:inherit;text-decoration:none;cursor:pointer}
button.plain{background:#fff;color:var(--ink);border:1px solid #8b9a93}.wide{overflow-x:auto}
.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,440px),1fr));gap:0 32px}
.row{padding:12px 14px;background:#fff;border:1px solid var(--line);border-bottom:0;overflow-wrap:anywhere}.row:last-child{border-bottom:1px solid var(--line)}
.row b{display:block}.row small{color:var(--soft)}.row pre{margin:6px 0 0;white-space:pre-wrap;font:14px/1.5 inherit;font-family:inherit}
"""


def _page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                        f'<title>{escape(title)}</title><style>{STYLE}</style></head><body><p class="note">{NOTE}</p><main>{body}</main></body></html>')


def _open(path: str, text: str) -> str:
    return f'<a class="go" href="{escape(path)}" target="_blank" rel="noopener">{escape(text)}</a>'


PEOPLE = (("Owner", OWNER, "Sets up the hospital: connections, documents, people, website chat, webhooks, reports, usage."),
          ("Nurse", NURSE, "Daily work: requests, patients, Slack, Gmail and Calendar."),
          ("Patient", PATIENT, "Suresh Iyer. Asks about his own records and asks for a refill."))
STEPS = (
    ("Hospital records", "Patient: ask “What medicines am I taking?”. Owner or nurse: Patients, find <b>MRN-1002</b> and add her.", "FHIR R4 with a signed sign-in, read only"),
    ("Medicine check", "Owner: Reports, press “Make the report”. Warfarin with aspirin is shown as a recorded interaction.", "The hospital's own medicine source"),
    ("E-mail", "Owner: People, invite a new person by e-mail. The e-mail shows in the outside world, and its link works once. The first two links are used already.", "Sealed queue, tries again"),
    ("Slack sign-in", "Nurse: Apps, press “Sign in to Slack”. Then ask “Is ward 3 full?”.", "OAuth, one sign-in for each person"),
    ("Slack message", "Nurse: ask “Tell the ward on Slack that two beds are ready”. Press “Yes, do it”.", "Nothing is sent before a yes"),
    ("Gmail", "Nurse: ask “What does the mail say about the delivery?”. Then “Write to ravi@supplies.test that 4 pm is fine”.", "Reads, then sends after a yes"),
    ("Google Calendar", "Nurse: ask “What is in my calendar today?”. Then “Add an event: Bed meeting”.", "Reads, then makes the event after a yes"),
    ("Webhook and staff alert", "Patient: ask “Please refill Lipitor 10 mg” and confirm. A signed webhook and an alert e-mail arrive in seconds.", "Signature is checked by the receiver"),
    ("Website chat", "Hospital website: press “Ask a question”, then ask “What are the visiting hours?”.", "Approved documents only"),
    ("Emergency", "Patient or website: write “I have severe chest pain”.", "Fixed rules, no AI model"),
    ("Schedules", "Outside world: press “Run the schedules now”. The weekly report e-mail goes out.", "Work report and the nurse's saved question"),
)


def _home() -> str:
    people = "".join(f"<tr><td><b>{n}</b><br><span class='soft'>{e}</span></td><td>{w}</td><td>{_open(f'{WEB}/workspace', f'Open as {n.lower()}')}</td></tr>" for n, e, w in PEOPLE)
    steps = "".join(f"<tr><td><b>{a}</b></td><td>{b}</td><td class='soft'>{c}</td></tr>" for a, b, c in STEPS)
    return f"""<h1>Sahay for a real hospital: showcase</h1>
<p>This is the part that a hospital uses after it connects its own systems. The Sahay code is the real one. The hospital, Slack, Google, the AI model for staff and the e-mail service are stand-ins.</p>
<h2>1. Open the three people</h2><p class="soft">Each opens in its own tab. On the sign-in page, choose the same person.</p>
<div class="wide"><table><tbody>{people}</tbody></table></div>
<h2>2. Open what is outside Sahay</h2>
<p>{_open('/showcase/world', 'Outside world')} {_open('/showcase/website', 'Hospital website')}</p>
<p class="soft">The outside world shows each e-mail, webhook, Slack and Gmail message that Sahay really sent out, at the moment it arrives.</p>
<h2>3. Show each feature</h2><div class="wide"><table><thead><tr><th>Feature</th><th>Do this</th><th>What it proves</th></tr></thead><tbody>{steps}</tbody></table></div>
<h2>What is not real here</h2>
<p>No real hospital, Slack, Google or e-mail account was used. The staff AI model follows fixed words, and patient answers come from Sahay's offline engine. Each start makes the data again.</p>"""


WORLD = """<h1>Outside world</h1><p>What left Sahay, newest first. This page plays the services that a hospital connects.</p>
<p><button id="due">Run the schedules now</button> <span id="said" role="status"></span></p>
<div class="two"><section><h2>E-mails that arrived</h2><div id="mails"></div></section><section><h2>Slack, Gmail and Calendar</h2><div id="sent"></div></section>
<section><h2>Webhooks at the hospital's system</h2><div id="hooks"></div></section><section><h2>Reads at the hospital</h2><div id="reads"></div></section></div>
<script>
const web = %WEB%, el = (t, x) => { const e = document.createElement(t); e.textContent = x; return e; };
const row = (head, small, text) => { const d = el("div", ""); d.className = "row"; d.append(el("b", head), el("small", small)); if (text) d.append(text); return d; };
const mail = (text) => { const p = el("pre", ""); for (const part of text.split(/(https?:\\/\\/\\S+)/)) {
  if (part.startsWith(web + "/")) { const a = el("a", part); a.href = part; a.target = "_blank"; a.rel = "noopener"; p.append(a); } else p.append(part); } return p; };
const make = { mails: (m) => row(m.subject, `${m.at} to ${m.to}`, mail(m.text)), sent: (m) => row(m.app, `${m.at} to ${m.to}`, el("pre", m.text)),
  hooks: (h) => row(h.signature ? "Signature is correct" : "Signature is wrong, refused", h.at, el("pre", h.body)), reads: (r) => row(r.what, r.at) };
let last = "";
async function show() {
  const text = await (await fetch("/showcase/state")).text(); if (text === last) return; last = text;
  const all = JSON.parse(text);
  for (const id of Object.keys(make)) document.getElementById(id).replaceChildren(...(all[id].length ? all[id].toReversed().map(make[id]) : [row("Nothing yet", "It shows here by itself.")]));
}
const again = () => show().catch(() => { document.getElementById("said").textContent = "The showcase does not answer. Start it again."; });
document.getElementById("due").onclick = async (e) => { const said = document.getElementById("said"); e.target.disabled = true; said.textContent = "Running…";
  try { const r = await fetch("/showcase/run-schedules", { method: "POST" }); said.textContent = r.ok ? "Done." : "It failed. See the terminal."; await show(); } catch { said.textContent = "The showcase does not answer."; } e.target.disabled = false; };
again(); setInterval(again, 1500);
</script>"""


def build_pages(world: Any, shown: dict[str, str], run_due: Callable[[], Awaitable[None]]) -> FastAPI:
    pages = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)

    @pages.get("/showcase")
    async def home() -> HTMLResponse:
        return _page("Sahay showcase", _home())

    @pages.get("/showcase/world")
    async def outside() -> HTMLResponse:
        return _page("Outside world", WORLD.replace("%WEB%", f'"{WEB}"'))

    @pages.get("/showcase/state")
    async def seen() -> dict[str, list[Any]]:
        return {name: list(getattr(world, name)) for name in ("mails", "sent", "hooks", "reads")}

    @pages.post("/showcase/run-schedules")
    async def schedules() -> dict[str, bool]:
        await run_due()
        return {"done": True}

    @pages.get("/showcase/website")
    async def website() -> HTMLResponse:
        return _page("City Hospital", f"""<h1>City Hospital, Pune</h1><p>Care for the whole family, day and night.</p>
<h2>For visitors</h2><p>Do you have a question about your visit? Use the button at the bottom right.</p>
<script src="{WEB}/widget.js" data-key="{escape(shown['widget'])}" async></script>""")

    @pages.get("/showcase/sign-in/{name}")
    async def sign_in(name: str, state: str, redirect_uri: str, scope: str = "") -> HTMLResponse:
        if name not in APP_NAMES or redirect_uri != f"{WEB}/connected":
            raise HTTPException(404)
        rights = "".join(f"<li>{escape(s)}</li>" for s in scope.split())
        yes, no = (f"/showcase/back?{urlencode({'state': state, 'answer': a})}" for a in ("yes", "no"))
        return _page(f"Stand-in for {APP_NAMES[name]}", f"""<h1>Stand-in for the {APP_NAMES[name]} sign-in</h1>
<p>In real use, this is the page of {'Slack' if name == 'slack' else 'Google'}. Sahay never sees the password.</p>
<p><b>City Hospital's Sahay asks for:</b></p><ul>{rights}</ul><p><a class="go" href="{escape(yes)}">Allow</a> &nbsp; <a href="{escape(no)}">Do not allow</a></p>""")

    @pages.get("/showcase/back")
    async def back(state: str, answer: str) -> RedirectResponse:
        result = {"code": "made-up-code"} if answer == "yes" else {"error": "access_denied"}
        return RedirectResponse(f"{WEB}/connected?{urlencode({**result, 'state': state})}", 303)

    return pages
