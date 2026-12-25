# Showcase: the live-client side with a made-up hospital

The public demo keeps the live-client features off. This shows them on your own computer, free.

```bash
./scripts/showcase.sh
```

It opens a start page. The page lists the three people, the outside world and one step for each feature. Stop it with `Ctrl+C`.
Each start makes the data again. Ports 8031 and 3031 are used; set `API_PORT` and `WEB_PORT` to change them.

## What is real and what is not

| Part | In the showcase |
|---|---|
| Sahay API, web app, roles, consent, sealed secrets, queue, signed webhooks | The real product code |
| Hospital records (FHIR R4), medicine source, Slack, Gmail, Google Calendar, Google and Slack sign-in, e-mail provider, webhook receiver | Stand-ins inside the API process |
| AI model for staff | A stand-in that follows fixed words. It is not a language model |
| Patient answers | Sahay's offline engine |
| People, records, messages | Made up |

No real Slack, Google, e-mail or hospital account was used. Do not say that one was.

## Say it like this

> "This is what a hospital sees after it connects its own systems. The Sahay code is the real one. The hospital, Slack and Google
> are stand-ins that speak the same protocols: FHIR, OAuth, MCP and signed webhooks. The data is made up, because I have no real patients.
> With a real hospital, the addresses and keys change, and each connection must then be tested against the real service."

## Order for a five-minute show

1. Patient: ask about medicines. Then ask for a refill and confirm it.
2. Outside world: the signed webhook and the nurse's e-mail arrive in seconds.
3. Nurse: sign in to Slack, ask about ward 3, prepare a message, press "Yes, do it". Outside world shows it only now.
4. Owner: connections, then a report with the warfarin and aspirin interaction.
5. Hospital website: ask about visiting hours, then write "I have severe chest pain".

## How it stays safe

- `loadtest/showcase_app.py` refuses to start unless the mode is `dev`, no database or Redis address is set, and the address is this computer.
- The Docker image does not hold the folder. A served web build has no showcase buttons.
- `tests/test_showcase.py` starts it and does the main steps through the API.

Each step was used in Chrome on 2026-12-25, on one computer.
