# Agents

An agent here is a named group of tools and rules. The LangGraph engine picks one path for each turn. There is no
swarm of models that talk to each other: one graph is cheaper, faster and easier to test.

| Agent | Tools | Changes data? | Can be switched off? |
|---|---|---|---|
| Safety | none: fixed rules, no model | no | **no** |
| Knowledge | document search | no | **no** |
| Hand-off | records a care request | yes | **no** |
| Doctor finder | `search_doctor_slots`, `get_consultation_preview` | no | yes |
| Appointment | the two above, `book_consultation`, `list_appointments`, `cancel_appointment`, `reschedule_appointment` | yes, after a yes | yes |
| Report | `get_lab_report_status`, `search_lab_tests`, `get_lab_trends` | no | yes |
| Medicine | `get_medication_list`, `check_medication_safety`, `get_visit_brief`, `request_refill` | refill request, after a yes | yes |
| Billing and insurance | `get_claim_status`, `list_claims`, `find_network_hospitals` | no | yes |
| Care journey | vaccination and surgery tools | reminder, after a yes | yes |
| Pharmacy order | `get_order_status`, `list_recent_orders`, `cancel_order` | yes, after a yes | yes |

Source of truth: `backend/sahay/tenancy/catalog.py`.

## One turn

`guard_in → classify → plan_tools → (confirm) → retrieve → answer → verify → finalize`

- **guard_in** hides personal data, scores injection and checks for an emergency. An emergency ends the turn here
  with fixed text. No model runs.
- **classify** finds the intent.
- **plan_tools** calls read tools. A change goes to **confirm**, which stops the graph until the person says yes.
- **retrieve** searches this organisation's documents.
- **verify** compares the draft with the tool data and the documents. A bad draft is written again once, or the
  assistant says it does not know.

## Rules that no organisation can change

1. Emergencies never wait for a model.
2. A write needs a clear yes and runs once, even if the request is repeated.
3. The patient comes from the session, never from the message.
4. Medicine safety comes from a table, not from the model.
5. A refill request is a request. A pharmacist must review it.
6. The assistant does not diagnose, prescribe or change a dose.

If an agent is off, the assistant says that the organisation does not offer it and that nothing was looked up.
