# ADR-0028: Website chat, webhooks and staff alerts

Status: accepted, 2026-12-25. Live clients only. Used in a real browser with stand-in services only.

## Problem

A client could not put the assistant on its own website. Its systems and its staff heard about a new request only when a
person opened the workspace.

## Decision

1. **Website chat.** Everybody can use it, so it knows nobody. It answers from the client's approved documents only. It has
   no tool, no record and no memory, and it keeps no question. The fixed emergency rules run before every limit and also when
   the chat is off. The same draft check as in the main chat runs on each answer.
2. **Where the chat may stand.** `frame-ancestors` is `'none'` for every page. For `/widget/<key>` it is the list of https
   addresses that the client saved. If that list cannot be read, the page opens nowhere. The key in the page is public; it is
   not a password. This rule stops browsers only, so the limits below also protect the client's model bill.
3. **Limits of the chat.** For each address (IP), for each client (rate and at the same time, a
   quarter of the patient limits and counted apart), and questions for each day. The daily AI limit in tokens and cost is
   shared with the patients' chat.
4. **Events.** A job finds new care requests, refill requests and work reports, and writes each one down once. The chat does
   not wait for it. An event has an id, a kind, a time and "urgent". It has no name, no medicine and no text.
5. **Webhooks.** At most three https addresses. They go through the same outbound guard as every client address (public
   address only, no redirect). Each message is signed in the [Standard Webhooks](https://www.standardwebhooks.com/) format.
   The secret is shown once and is sealed in the vault. Eight tries, with a longer wait each time. A message can arrive
   twice, with the same id, so the receiver must ignore an id that it knows.
6. **Staff alerts.** Each staff member chooses: nothing, emergencies, or every request. The e-mail says that something waits,
   not who or what. It is off when the server cannot send e-mail.

## Limits to know

- An alert is not an emergency service. It can be late by the time of the job (20 seconds in the worker, one minute or more
  in a single small server) and by the time of the e-mail.
- A visitor's question goes to the client's own AI provider, like a question in the main chat.
- The chat gives no hand-off: it does not know the visitor, so nobody could reply.

## Also fixed here

The check for sources did not know the ids of a client's own documents (`doc-…`). An invented source in the text of an answer
was not found, and the person saw the raw mark. One pattern now covers both kinds of id.
