# Study: Hyro and ReferralStack

Date: 2026-12-24. Method: pages viewed in Chrome, computed styles, CSS keyframes and resource timing.
Hyro was viewed logged out. ReferralStack was viewed logged out, then signed in on the owner's request.
No source code, text or images from either site are used in Sahay.

Labels: **Observed** = seen in the browser. **Inferred** = our reading of it. **Unknown** = not visible to us.

## 1. Hyro (main reference)

### Look (observed)
| Item | Value |
|---|---|
| Type | One humanist sans family. H1 56/59 px at 600, H2 40/50 px at 600, H3 20–32 px |
| Colour | Dark green `rgb(9,59,47)`, pink accent `rgb(254,190,217)`, cream, pale yellow, mint, gold |
| Buttons | 8–10 px radius, with a small coloured square that holds a chevron |
| Cards | 24–32 px radius, large areas of one flat colour |
| Page | About 19,000 px tall |

### Motion (observed)
- Text goes from grey to full colour as it scrolls into view.
- Logo rows move in a loop. Chat bubbles "pop" in and show a typing caret.
- A five-tab problem carousel moves by itself and shows a progress line.
- Scenario cards play a transcript word by word.
- A left column stays fixed while the right column scrolls through a journey joined by dashed lines.

### Home page order (observed)
Hero, logos, testimonials with metrics, problem carousel, agent scenarios, benefits for the system and for staff,
"first contact to finished" journey, engine diagram, trust cards (control, explainability, compliance),
care intelligence dashboard, integrations, outcome numbers, awards, implementation steps.

### Navigation (observed)
Platform, Solutions, Integrations, Customers, Resources, Company. Solutions is a mega-menu with three axes:
agents by job, by care setting, and by specialty.

### Features (observed on public pages)
| Area | What it shows |
|---|---|
| Agents | Routing, answers, providers, appointments, scheduling, prescriptions, referrals, coverage, IT help desk |
| Chat | Five entry points on a host site; full page and side panel; a four-step story from question to booked |
| Demo hub | One featured demo, a filter (all, inbound, outbound), six scenario cards |
| Care intelligence | Volume, routing accuracy, resolution rate, journey flow, sentiment, repeat callers, access gap by specialty |
| Engine | Small model for intent, workflow activation, human in the loop, retrieval with policy layer, evaluations |
| Integrations | Contact centre, models, directory and knowledge, CRM and EHR, agent desktop |

**Unknown:** model names, prompts, internal APIs, measured quality. We make no claim about them.

## 2. ReferralStack (console reference)

### Public site (observed)
Black page, green `rgb(22,177,99)`, H1 67 px at 700, pill buttons, tile-grid hero, feature cards,
comparison table, price tiers, FAQ.

### Signed-in app (observed)
- Four-step setup: Connect, Configure, Create, Integrate. A progress state stays visible.
- Workspace switcher at the top left. The sidebar has named groups that can close.
- Dashboard: four KPI cards, two charts, a recent-activity table, and a date range (custom, 7D, 30D, 6M).
- Every empty table tells the user what to do next.
- **Branding page: the form is on the left and a live preview in a browser frame is on the right.**
- Settings tabs: account, general, email, workspaces, integrations, subscription.

### API shape (observed: paths only, no bodies)
`/api/v1/users/getUserDetails`, `/workspaces/getAllWorkspaces`, `/workspaces/get-preferences`,
`/admin-analytics/{chart-analytics,recent-referrals,top-performing-affiliates,top-performing-links}`, `/flows`,
`/campaigns/get-all-campaigns`.

**Inferred:** workspace is the tenant boundary, preferences are one document per workspace, and each dashboard
panel has its own endpoint.

## 3. What Sahay takes, and what it does not

| Pattern | Sahay version |
|---|---|
| Solutions mega-menu | Agents, and organisation types |
| Demo hub with filter | Six scenarios that open the real assistant with a first message |
| Chat story in steps | A real transcript shape: question, sourced answer, open slots, confirmation, booked |
| Engine diagram | Sahay's real LangGraph nodes, drawn from `agent/graph.py` |
| Care intelligence dashboard | Computed from this visitor's traces, plus a clearly labelled synthetic sample |
| Workspace switcher | Organisation switcher in demo and console |
| Setup stepper | Brand, Agents, Knowledge, Launch |
| Branding with live preview | Same idea; the preview is the real chat header and greeting |
| One preferences document per tenant | `org_settings` table |

**Not taken:** customer logos, testimonials, awards, ROI numbers, certifications, characters, scenes, fonts, copy.
Sahay has no customers, so it shows none.

## 4. How our colours differ

Sahay already had a forest green before this study. To avoid a copy of Hyro, the new site uses near-white paper,
ink text, one deep teal-green for actions, and a different accent for each demo organisation. There is no pink.
See [design system](../11-platform/design-system.md).
