# Design system: website, demo and console

Code: `web/app/globals.css` (shared tokens), `web/app/glass.css` (glass layer, menus, search, drill-downs), `web/components/ui/` (shared parts) and `web/components/site/` (sections and styles).

## Direction

Calm and factual, like a good hospital sign. White paper, dark ink, one teal-green for actions. The product is the
picture: real chat turns, real steps and real tables stand where a stock photo would be.

| Do | Do not |
|---|---|
| Show the working assistant | Show invented customers, awards or savings |
| One action colour per view | Purple or blue gradients, neon, glow |
| Label sample data next to the number | Hide "synthetic" in a footer |
| Short, plain sentences | Slogans that no feature supports |
| Give every visible control a real action | A picture of a button |

## Glass (owner decision, 2026-12-25)

| Glass | Solid white |
|---|---|
| Header, menus, select lists, tab markers, side menu, message dock, search, assistant panel | Tables, forms, medical data, confirmations, emergency messages |

- A parent that holds a menu carries its blur on `::before`. If not, the menu inside loses its blur.
- Write only `backdrop-filter`. With the prefixed line too, the build keeps the wrong one.
- Without blur support, and for people who ask for less transparency or more contrast, every glass surface is solid.
- Soft fields (mint, butter, peach, blush) group a section. They never carry a meaning.

## Colour

| Token | Value | Use |
|---|---|---|
| paper | `#fbfcfa` | Page |
| ink | `#13211d` | Text |
| ink soft | `#4a5953` | Second text |
| line | `#dfe6e1` | Borders |
| action | `#0f5c55` | Buttons, links, focus |
| action soft | `#e4efec` | Quiet fills |
| deep | `#10302b` | Closing band and footer |

Each organisation has one accent. It colours that organisation's assistant and nothing else. All eight choices have
at least 4.5:1 contrast with white text.

## Type

Urbanist for headings and text, already the brand face. JetBrains Mono only for identifiers and code. Headings are
600 weight with tight spacing. Text lines stay under about 65 characters.

## Shape

Buttons, tabs and filters are pills. Fields have 14 to 16 px, cards 22 to 28 px, large panels 30 to 40 px. Only a
floating panel has a deep shadow.

## Motion

| Where | What | Time |
|---|---|---|
| Sections | Fade and move 14 px on first view | 500 ms |
| Hero chat | Messages arrive one at a time, then stay | about 5 s, once |
| Engine diagram | The active step moves along the path | 1.4 s each |
| Buttons | Colour on hover, 3 % smaller while pressed | 140 to 160 ms |
| Tab marker | Slides to the chosen tab (`Pill`) | spring, about 300 ms |
| Menus and drill-downs | Open from their button, with their own height | 160 to 240 ms |

Do not use `AnimatePresence` with `popLayout`, or other parts that add a `<style>` tag: the production security policy blocks them.

With reduced motion set, everything is shown at once and nothing moves. Without JavaScript all content is visible.

## Controls

Shared rules: `web/app/controls.css`. `web/e2e/controls.spec.ts` checks every visible control of 24 views.

| State | Rule |
|---|---|
| Size | At least 44 px on phones and touch screens, 24 px with a mouse. A link inside a sentence can be smaller |
| Hover | Each button, switch and disclosure changes |
| Pressed | `scale: .97`, not with reduced motion |
| Focus | A 2.5 px ring |
| Busy | `aria-busy` on the button that started the work: a small spinner, same label |
| Disabled | Lighter, with the "not allowed" pointer |
| Click | Always has a visible effect, a request or a new page. The test clicks each one on a fresh page |

On a phone the message field has its own line, and the voice and send buttons sit under it.

## The assistant (`web/components/assistant/`)

One component serves the demo page, the side panel and a live client's page. It measures its own box, not the screen.

| Part | Rule |
|---|---|
| Start | The greeting, the field and the suggested questions stand in the middle. After the first question the field goes to the bottom |
| Messages | The person has a soft bubble. The assistant writes plain text in a column of 740 px |
| Shape of an answer | `lib/answer.ts` turns dashes, numbers and "Lead: a; b; c" into lists, and writes dates for people. It never changes a word. When a text is not clearly a list, it stays a sentence |
| Safety sentences | They stay outside the list, as their own paragraph |
| Emergency | Solid panel, whole text at once, "Call 112" |
| Choices | Grouped by doctor. The bubble says "Book Dr. Rao, Sun 27 Dec, 10:00"; the server gets the slot id. After the next message the cards cannot be pressed |
| Under an answer | Source (a document opens its passage), copy, rating, then up to three questions that were not asked |
| Scroll | A new question moves near the top, so a long answer is read from its start. A reader who scrolled up is left alone |
| Failure | "Try again" for a question. Never for a confirmation, because that is a write |

## Finding your way

- The open view is in the address (`?view=`), so refresh, Back and a shared link work in the family app and both consoles.
- ⌘K or Ctrl K opens the search of the family app: pages, a new chat, and example questions.
- A row that has more to show opens in place. A source under an answer opens the exact passage.
- A typed health question never goes into the address.

## Accessibility

One `h1` for each page, real landmarks, a skip link, visible focus, 44 px touch targets, and chat replies announced
politely. Colour never carries meaning alone. The browser tests run axe at 390 and 1440 px.
