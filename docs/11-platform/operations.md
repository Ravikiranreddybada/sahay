# Live operations

For a **live** deployment only (`SAHAY_PLATFORM_LIVE=true`). The public demo has no client data.
Run every command from `backend/` with the live database address in `SAHAY_DATABASE_URL`.

## Before the first client
| Step | Command or place | State |
|---|---|---|
| Hosting that does not sleep, in the region the client's contract asks for | your hosting provider | **not bought** |
| Own database, not the demo's | a new PostgreSQL with the `vector` extension | **not made** |
| Two database roles: the app role (no SUPERUSER, no BYPASSRLS) and a backup role (BYPASSRLS) | PostgreSQL | **not made** |
| Key for saved secrets | `SAHAY_CONNECTION_KEYS`, in the host's secret store, **not** in a database backup | **not made** |
| Tables, then the lock | migrations, then `python -m sahay.store.lock` | tested on a local PostgreSQL 16 |
| Alerts reach a person | load `infra/observability/alerts.yml` in Prometheus | rules written, **never loaded or fired** |
| Legal contract and privacy review | a lawyer | **not done** |

The API does not start when a client table has no lock, or when its role can ignore the lock.

## Add a client
`python -m sahay.tenancy.create_org --name "City Hospital" --kind hospital --city Pune --owner-email … --owner-name …`
It prints one link. Send it to the owner only. It works once.

## Back up and test the restore
1. Back up with the backup role: `pg_dump -Fc "$BACKUP_URL" > sahay.dump`. The app role cannot do this: PostgreSQL stops it, because of the lock.
2. Restore into an empty database: `pg_restore --exit-on-error -d "$COPY_ADMIN_URL" sahay.dump`. Use tools of the same major version as the server.
3. Check it: `python -m sahay.store.restore_check --source … --copy … --app …`. It compares every row of every table and checks the lock.
4. Delete the copy. It holds real client data.

Keep `SAHAY_CONNECTION_KEYS` in a second safe place. Without it the saved keys in a backup cannot be opened, and each client must add them again.
Proven on 2026-12-24 with a local PostgreSQL 16 (`tests/test_live_lock.py`). **Not proven** on a hosted database.

## A client leaves
`python -m sahay.tenancy.remove_org c-… --name "City Hospital"`
It deletes every row of that client in every table: people, patients, chats, traces, documents, usage, access records, connections and keys.
It waits one minute and deletes again, because a running chat can write late. It cannot be undone.
- Give the client its data first, if the contract says so. There is no export command for a whole client.
- Old backups still hold the rows until they expire. Tell the client this date.
- The client should also cancel its keys at its own providers.

## A client's own service fails
Only that client is affected: it has its own breaker and its own call places. Patients see "The hospital record system did not answer", never an old or empty list.
The owner sees the state under Connections and can press Test. `auth` errors mean a wrong or expired key; `unavailable` means the service is down.

## A client is at its limit
Defaults: 120 turns a minute, 20 at once, 2 million tokens and 50 US dollars a day. The Usage page shows them. To change them, edit `limits` in `live_orgs`
(keys `turns_per_min`, `max_inflight`, `daily_tokens`, `daily_cost_usd`). An emergency message never waits for these limits.

## Change the key that seals the secrets
Put the new key first in `SAHAY_CONNECTION_KEYS`, restart, run `python -m sahay.connections.rotate`, remove the old key, restart.
