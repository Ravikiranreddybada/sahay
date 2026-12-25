# Agent Graph (LangGraph)

```mermaid
stateDiagram-v2
  [*] --> guard_in
  guard_in --> emergency: red flag
  guard_in --> classify
  guard_in --> finalize: guard refusal or unsupported script
  classify --> handoff: human_agent
  classify --> smalltalk: chitchat
  classify --> plan_tools: intent has tools
  classify --> retrieve: knowledge-only intent
  classify --> finalize: direct reply
  plan_tools --> plan_tools: read tool executed (≤ max_tool_steps)
  plan_tools --> confirm: write tool proposed
  confirm --> retrieve: recorded outcome
  confirm --> finalize: terminal confirmation outcome
  plan_tools --> retrieve: done
  plan_tools --> finalize: terminal planning outcome
  retrieve --> finalize: cache, verified direct reply or abstention
  retrieve --> answer
  answer --> verify
  verify --> answer: failed, retries left (feedback injected)
  verify --> finalize: ok / fallback abstain
  emergency --> finalize
  handoff --> finalize
  smalltalk --> finalize
  finalize --> [*]
```

## Nodes

Each node is one function of `(deps, state)` in `backend/sahay/agent/nodes/`: `guard.py`, `understand.py`, `act.py`, `evidence.py`, `write.py` and
`close.py`. A test can call one node without the graph (`tests/test_nodes_alone.py`). `graph.py` holds only the order of the nodes. Fixed routes are in
`routes.py`, fixed sentences in `texts.py`, and everything about an appointment in `appointments.py`.

| Node | Model? | Reads | Writes | Notes |
|---|---|---|---|---|
| `guard_in` | rules first, then a fast-tier check | raw message | `query` (redacted), `pii_found`, `injection_score`, `read_only`, `triage` + turn reset | The rules take < 2 ms and a match never waits for a model. When `emergency_model_check_enabled` is on, a model check can add an emergency, never remove one. If the check fails, `finalize` adds the helplines. Reads and the intent call run beside the check |
| `emergency` | no | `triage` | `final`, P1 handoff ticket | Never touches the LLM, cache or tools |
| `classify` | fast tier or rules | `query`, last turns, carried `entities` | `intent`, `confidence`, `entities`, `search_query`, `needs_live_data` | Direct requests include named consultation searches, new bookings with a slot ID, order cancellations with an ID, cashless hospital searches with a city, and vaccine reminder lists. |
| `plan_tools` | smart tier or rules | `intent`, `entities`, tools allowed for intent, results so far | `tool_results` or `pending_action` | The allow-list also applies to direct requests. A new booking needs one clear choice: a slot ID, or words that mean exactly one shown time ("the 10:00 one"). It uses the signed-in patient's details. Both channels confirm writes. |
| `confirm` | no | `pending_action` | executes or records decline | `interrupt()` → resumed with `Command(resume={...})`. The card always says what will change. |
| `retrieve` | no | `search_query`, `intent` | `evidence` or `draft` | Direct lookups, scoped medicine lists, visit briefs and confirmed vaccine reminder results render from tool data and pass the grounding check. Reminder receipts identify simulated delivery or a missing WhatsApp template where applicable. Cache use is limited to turns without tool data. |
| `answer` | smart tier | assembled context | `draft` (`AnswerOut`) | Skips the LLM and abstains if there is no evidence and no tool data. Citation fields accept bare references and single references wrapped in brackets. Both must match supplied sources. |
| `verify` | no | `draft`, context | `verify` | Up to `max_verify_retries` regenerations with problem list as feedback |
| `handoff` | no | conversation | ticket id | Context packet for the human agent |
| `smalltalk` | fast tier or rules | Redacted query and injection guard | `draft` | Typed reply carries abstention for out-of-scope refusals. Read-only injection turns use the deterministic refusal instead of small talk. |
| `finalize` | no | everything | `final`, `messages`, `summary`, cache put, metrics | Adds stale-policy warning |

## State discipline
- Conversation-level keys persist via the checkpointer: `messages`, `entities`, `previous_intent`, `summary`.
- Turn-level keys are **reset in `guard_in`** (`TURN_RESET`), so a tool result from a previous turn
  can never be cited in this turn (prevents "context bleed").
- Messages store the **redacted** text only; raw PII never reaches the checkpoint store.

## Time
- `totals.latency_ms` is the engine. `totals.before_ms` is the wait before it: sign-in check, limits, turn lock and a pending question.
- Words are not streamed before `verify`. That is a choice: a draft can still be rejected.

## Bounded loops
- Tool loop: `max_tool_steps` (default 4) + each tool at most once per turn with the same args.
- Verify loop: `max_verify_retries` (default 1).
- Worst case LLM calls per turn: 1 emergency check + 1 classify + 4 plan + 2 answer = 8. The offline golden set uses 1.53 on average.
