# Design system: website, demo and console

Code: `web/app/globals.css` (shared tokens) and `web/components/site/` (sections and styles).

## Direction

Calm and factual, like a good hospital sign. White paper, dark ink, one teal-green for actions. The product is the
picture: real chat turns, real steps and real tables stand where a stock photo would be.

| Do | Do not |
|---|---|
| Show the working assistant | Show invented customers, awards or savings |
| One action colour per view | Purple or blue gradients, glow, glass |
| Label sample data next to the number | Hide "synthetic" in a footer |
| Short, plain sentences | Slogans that no feature supports |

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

Radius 8 px for controls, 14 px for cards, 20 px for large panels. Borders carry the structure. Only a floating
panel has a shadow.

## Motion

| Where | What | Time |
|---|---|---|
| Sections | Fade and move 14 px on first view | 500 ms |
| Hero chat | Messages arrive one at a time, then stay | about 5 s, once |
| Engine diagram | The active step moves along the path | 1.4 s each |
| Buttons | Colour only | 140 ms |

With reduced motion set, everything is shown at once and nothing moves. Without JavaScript all content is visible.

## Accessibility

One `h1` for each page, real landmarks, a skip link, visible focus, 44 px touch targets, and chat replies announced
politely. Colour never carries meaning alone. The browser tests run axe at 390 and 1440 px.
