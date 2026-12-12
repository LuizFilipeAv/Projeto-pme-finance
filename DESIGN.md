# DESIGN.md — the ledger

## World
A modern accountant's ledger: warm paper, dark ink, hairline rules, tabular figures. One accent:
**ipê yellow**, the flowering tree the fictitious company is named after, used sparingly for the
thing that matters on a screen (the "with tools" series, the active nav item, the primary action).
Calm and exact, never "fintech neon". Light by default (daytime office work); dark mode follows the
system and keeps the same hierarchy.

## Color tokens (CSS custom properties on `:root`, dark under `prefers-color-scheme: dark`)
| Token | Light | Dark | Use |
|---|---|---|---|
| `--paper` | `#F5F1E8` | `#15140F` | page background |
| `--surface` | `#FBF9F4` | `#1E1C17` | panels, tables, code |
| `--ink` | `#1D1C1A` | `#EEE9DD` | primary text, axes |
| `--ink-2` | `#55514A` | `#B9B2A3` | secondary text, labels (≥ 4.5:1 on paper) |
| `--rule` | `#DDD6C8` | `#36322A` | hairlines, borders, gridlines |
| `--ipe` | `#D99A0F` | `#E8B33A` | accent fills: "with tools" series, active marks |
| `--ipe-ink` | `#7A4F00` | `#F0C35C` | accent text and links (≥ 4.5:1) |
| `--positive` | `#1F6B4A` | `#5DBB8C` | gains, correct, grounded |
| `--negative` | `#B23A26` | `#EF7D63` | losses, wrong, invented figures |
| `--info` | `#2E5A88` | `#7FA9D9` | second model series (Gemini), neutral highlights |
| `--focus` | `#2E5A88` | `#7FA9D9` | focus ring (2px solid, 2px offset) |

Never encode meaning by color alone: pair it with a sign, label or icon. Text selection uses
`--ipe` at 35% with `--ink` text. Custom scrollbars use `--rule` / `--ink-2`.

## Type
- **Display / headings:** Fraunces (variable, opsz on), weights 500–600. Self-hosted via
  `@fontsource-variable/fraunces`.
- **Body / UI / numbers:** Public Sans, 400/500/600, `font-variant-numeric: tabular-nums` on every
  table, chart label and figure. Self-hosted via `@fontsource/public-sans`.
- **Code / JSON only:** JetBrains Mono 400 via `@fontsource/jetbrains-mono`. Never as decoration.
- Scale (rem): 0.875 · 1 · 1.125 · 1.375 · 1.75 · 2.5 · 3.5. Body 1rem/1.6, measure 65–75ch.
  Headings line-height 1.15, tracking −0.01em; more space above a heading than below.

## Space, shape, depth
- 4px base, steps 4 · 8 · 12 · 16 · 24 · 32 · 48 · 64 · 96.
- Max content width 1200px, side gutter 16px (mobile) / 32px (≥ 768px).
- Radius 6px on controls and panels, 999px only for small status pills.
- Depth by hairline borders (`1px solid var(--rule)`) and surface tone, not shadows. One soft shadow
  allowed for the sticky top bar when scrolled: `0 1px 0 var(--rule), 0 8px 24px -16px rgb(0 0 0 / 0.25)`.

## Components
- **Top bar:** wordmark `pme-finance-mcp` (Fraunces 600) left; nav (Overview, Dashboard, Evals, Tools)
  right; GitHub link icon. Active item: `--ink` text with a 2px `--ipe` underline. Collapses to a
  menu button below 640px.
- **Figure row:** the dashboard's key figures sit in one row separated by vertical hairlines, label
  above in `--ink-2` 0.875rem, value in Public Sans 600 1.375rem tabular. Not cards, not a hero metric.
- **Tables:** full-width, hairline row separators, numbers right-aligned and tabular, negative values
  in `--negative` with a real minus sign (U+2212), sticky header, row hover in `--surface`.
- **Charts:** Recharts. Horizontal hairline gridlines only, no chart border, direct labels where
  possible, legend only when there are ≥ 3 series. Series: with tools `--ipe`, baseline `--ink-2`,
  Gemini `--info`, positive/negative for result bars. Tooltips use the data's `brl` strings.
- **Code blocks:** `--surface` panel, JetBrains Mono 0.875rem, copy button with "Copied" state.
- **Pills:** severity high `--negative`, medium `--ipe-ink`, low `--ink-2`; text plus icon.
- **Empty state:** one sentence of what is missing, one of how to get it, and the command in a code
  block. No illustration.
- **Icons:** lucide-react, 1.5px stroke, 16/20px.

## Motion
Archetype: corporate. Calm, exact, no overshoot. Only `transform` and `opacity` move; layout never
shifts. Every value comes from a token in `web/src/styles/tokens.css`; none is written inline.

| Token | Value | Use |
|---|---|---|
| `--ease-out` | `cubic-bezier(0.16, 1, 0.3, 1)` | entrances and bar draw (signature curve) |
| `--ease-standard` | `cubic-bezier(0.2, 0, 0, 1)` | hover, focus colour, press |
| `--dur-fast` | 120ms | hover, press, colour |
| `--dur-base` | 200ms | route fade, block entrance, state change |
| `--dur-slow` | 320ms | reserved for larger changes; unused today |
| `--dur-draw` | 700ms | chart draw, once per page view |
| `--stagger` | 40ms | step between blocks |
| `--enter-distance` | 8px | rise of an entering block |

Where it happens:
- **Route change:** the page frame fades in over `--dur-base` (`.route-frame`, keyed on the path).
- **First load of a screen:** direct children of Overview, Dashboard, Evals and Tools rise 8px and
  fade in with a 40ms step (five steps, later blocks share the last delay). Total stays under 400ms.
  A block that mounts later, such as data replacing a loading or error state, uses the same entrance.
- **Charts:** Dashboard charts mount when scrolled into view and draw once (`--dur-draw`, ease-out).
  A year switch swaps the data without redrawing. Overview bars slide in from the left inside their
  clipped track. Figures and labels are final from the first frame: nothing counts up.
- **Trace detail:** opening or switching a trace fades and rises the detail panel over `--dur-base`.
- **Micro-interactions:** links, buttons, table rows, filters and the top bar shadow change over
  `--dur-fast`. Buttons scale to 0.98 while pressed. The mobile menu rises in on open.
- **Focus:** the focus ring appears at once, never transitioned.

Never: loops, parallax, bounce, scroll-triggered replays, animated counters, animation of width,
height or position properties.

`prefers-reduced-motion: reduce`: no entrance, draw, rise or press scale; changes are instant.
Charts render their final state. The only change left on hover and focus is colour.

## Bans (from the impeccable craft floor, plus ours)
No gradient text, glassmorphism, eyebrow/kicker labels above headings, section numbers, nested cards,
same-size icon-card grids, emoji as icons, side-stripe callouts, sparklines as decoration, monospace as
costume, placeholder numbers.
