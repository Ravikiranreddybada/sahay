# ADR-0026: Staff connect Slack, Gmail and Google Calendar over MCP

**Status.** Accepted, 2026-12-25. Built and tested with stand-in servers. Not used with a real Slack or Google account yet.
**Context.** Staff want answers from the tools they work in. Those tools now have official MCP servers. ADR-0025 refuses
"any web address as a connector", and that stays.
**Decision.**
- A fixed list of MCP servers: Slack, Gmail, Google Calendar. The address and the tool list are in code (`connections/apps.py`).
- The owner brings the organisation's own OAuth app. Each staff member signs in alone, so an app shows only what that person can see.
- The apps are for staff only. Their tools are not in the patient chat, and the staff assistant has no patient-record tool.
- Read only by default. The owner can allow sending. Each send shows the exact recipient and text, and runs exactly those values
  after the person says yes.
- Sahay writes its own tool descriptions and argument lists. What an app says about its tools, or returns as text, is data.
- The model is the client's own AI connection. Without one, the assistant does not work.

**Alternatives considered.**

| Option | Used? | Reason |
|---|---|---|
| Any MCP address | no | Cannot be tested, opens private networks, and a server could change its tools after approval |
| One shared bot account for each client | no | Every staff member would see what the bot can see |
| Trust the `readOnlyHint` of a server | no | It is a hint from the other side, not a guarantee |
| Give the patient chat these tools | no | Mixes private records, outside text and a way to send: the usual path of a data leak |

**Consequences.** + Small, testable surface. − A new app needs code and a test. − Slack accepts only internal or Marketplace
apps, and Google may ask for a review of the OAuth app, so each client has a set-up step outside Sahay.
