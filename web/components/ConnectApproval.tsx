"use client";
import { useEffect, useState } from "react";
import { getJSON, postJSON } from "@/lib/api";
import { getAccount, getPersonaChoice, type Account } from "@/lib/account";
import { PERSONAS } from "@/lib/personas";

type Ask = { client: string; returns_to: string; access: string[] };

const demo = process.env.NEXT_PUBLIC_DEMO_AUTH === "true";

/** The one place a person lets an outside app read their records. Nothing is granted until they press Allow. */
export function ConnectApproval() {
  const [request, setRequest] = useState<string | null>(null);
  const [account, setAccount] = useState<Account | null>(null);
  const [user, setUser] = useState<string>("");
  const [ask, setAsk] = useState<Ask | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("request");
    setRequest(id);
    if (!id) setErr("This link has no connection request. Start from the other app.");
    const saved = demo ? getAccount() : null;
    const chosen = demo ? getPersonaChoice() : null;
    setAccount(saved);
    setUser(PERSONAS.some((p) => p.id === chosen) || chosen === saved?.sub ? chosen! : saved?.sub ?? PERSONAS[0].id);
  }, []);

  useEffect(() => {
    if (!request || !user) return;
    setAsk(null); setErr(null);
    getJSON<Ask>(`v1/me/connections/requests/${encodeURIComponent(request)}`, user).then(setAsk).catch((e) => setErr(String(e.message)));
  }, [request, user]);

  const decide = async (approve: boolean) => {
    setBusy(true); setErr(null);
    try {
      const { redirect_url } = await postJSON<{ redirect_url: string }>(`v1/me/connections/requests/${encodeURIComponent(request!)}`, { approve }, user);
      window.location.assign(redirect_url);
    } catch (e) { setErr(String((e as Error).message)); setBusy(false); }
  };

  return (
    <main className="page" style={{ maxWidth: 640, margin: "0 auto" }}>
      <section className="sheet">
        <h1>Connect an app to Sahay</h1>
        {demo && (
          <p>
            <label>
              Signed in as{" "}
              <select className="cell-input" value={user} onChange={(e) => setUser(e.target.value)}>
                {account && <option value={account.sub}>{account.name}</option>}
                {PERSONAS.map((p) => <option key={p.id} value={p.id}>{p.name} (demo family)</option>)}
              </select>
            </label>
          </p>
        )}
        {err && <div className="err" role="alert">{err}</div>}
        {ask && (
          <>
            <p><strong>{ask.client}</strong> asks to read your records. After you decide you return to <code>{ask.returns_to}</code>.</p>
            <p>It will be able to read:</p>
            <ul>{ask.access.map((label) => <li key={label}>{label}</li>)}</ul>
            <p className="muted">It cannot book, cancel or change anything. The name above is what the app calls itself and is not checked, so allow only an app you started this from. You can remove access in Health, under Connected apps.</p>
            <div className="row">
              <button className="btn primary" disabled={busy} onClick={() => decide(true)}>Allow</button>
              <button className="btn" disabled={busy} onClick={() => decide(false)}>Deny</button>
            </div>
          </>
        )}
      </section>
    </main>
  );
}
