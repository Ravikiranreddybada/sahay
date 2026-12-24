# Organisation API

Base path: `/v1`. The website calls it through `/api/v1`.

| Method and path | Who | Result |
|---|---|---|
| `GET /orgs` | anyone | The four demo organisations and the allowed colours |
| `POST /auth/dev-login` | demo only | A session for a persona inside an organisation |
| `GET /org` | any organisation session | Profile, greeting, agents |
| `GET /org/doctors` | any organisation session | Doctors, fees and slot times |
| `POST /org/settings` | console | Change accent, greeting or agents |
| `DELETE /org/settings` | console | Back to the start values |
| `GET /org/knowledge` | console | Documents and index version |
| `GET /org/knowledge/search?q=` | console | Top five passages with keyword and vector rank |
| `GET /org/queue` | console | Refill and care requests |
| `GET /org/analytics?days=&source=live\|sample` | console | Dashboard numbers |
| `POST /chat`, `POST /chat/stream` | patient session | One turn; the stream sends each graph step |
| `POST /chat/confirm`, `/chat/confirm/stream` | patient session | Answer to a confirmation |
| `GET /chat/sources?id=<document#section>` | patient session | The exact passage behind a citation, with its version and review date. Only documents of the own organisation |

## Example

```bash
API=https://sahay-api-ki2z.onrender.com/v1
TOKEN=$(curl -s $API/auth/dev-login -H 'content-type: application/json' \
  -d '{"persona":"U1001","org":"sunrise"}' | jq -r .token)
curl -s $API/chat -H "authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"message":"What are the visiting hours?","thread_id":"t1"}' | jq '{status,answer,citations}'
```

The public demo asks for acceptance of the notice first (`status: "consent_required"`); see `/me/disclaimer`.

## Errors

| Code | Meaning |
|---|---|
| 401 | No session, or it ended |
| 403 | A patient session tried to open the console |
| 404 | The session has no organisation |
| 422 | A value is not allowed, for example an unknown agent |
| 429 | Too many requests |
