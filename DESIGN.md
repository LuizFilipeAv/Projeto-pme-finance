# DESIGN.md — blue, sky and a flame

## World

A calm, rounded finance dashboard built on three brand colors and the 60-30-10 rule. **Blue
`#1C77C3` is dominant (60%)**: the top bar, the page header band on every page, the footer, primary
actions and the "with tools" series. **Sky `#39A9DB` supports (30%)**: section header bands, panel
and table tints, borders, the Gemini series and hover states. **Flame orange `#FF4A1C` is rare
(10%)**: only what must catch the eye, such as invented figures, high-severity pills and the one call
to action per page. White and near-white surfaces and near-black ink stay neutral for tables, code and
long text. Light by default; dark mode follows the system and keeps the same proportions with
lighter variants. Calm and exact, never "fintech neon".

How each page applies 60-30-10:

| Page      | 60% blue                                                  | 30% sky                                                | 10% flame                               |
| --------- | --------------------------------------------------------- | ------------------------------------------------------ | --------------------------------------- |
| Overview  | top bar, hero band, footer, "with tools" bars             | `h2` bands, track of the bars, table and panel borders | the "See the eval results" button       |
| Dashboard | top bar, company header band, footer, revenue bars, lines | `h2` bands, table headers, year switch hover           | negative result, 90+ bucket, high pills |
| Evals     | top bar, page band, footer                                | `h2` bands, table headers, row hover, Gemini series    | invented figures, high pills            |
| Tools     | top bar, page band, footer                                | `h2` bands, table headers, tool name chip, code border | none (no key number on this page)       |

## Color tokens (CSS custom properties on `:root`, dark under `prefers-color-scheme: dark`)

| Token           | Light     | Dark      | Use                                                           |
| --------------- | --------- | --------- | ------------------------------------------------------------- |
| `--bg`          | `#F2F8FD` | `#0A141F` | page background                                               |
| `--surface`     | `#FFFFFF` | `#111E2C` | panels, tables, code                                          |
| `--ink`         | `#0F1B2A` | `#E8F0F7` | primary text, axes                                            |
| `--ink-2`       | `#41546A` | `#A9BACB` | secondary text, labels (≥ 4.5:1 on `--bg`)                    |
| `--rule`        | `#B9DAEC` | `#2A5170` | hairlines, borders, gridlines                                 |
| `--sky-tint`    | `#E1F1FA` | `#12324A` | section bands, table headers, hover tint                      |
| `--brand-solid` | `#1C77C3` | `#17609F` | large blue areas: top bar, bands, footer (white text ≥ 4.5:1) |
| `--on-brand`    | `#FFFFFF` | `#FFFFFF` | text and icons on `--brand-solid`                             |
| `--brand`       | `#1C77C3` | `#4DA3E8` | chart marks and UI marks (≥ 3:1)                              |
| `--brand-ink`   | `#14609F` | `#80BDF2` | blue text and links (≥ 4.5:1)                                 |
| `--sky`         | `#39A9DB` | `#5CC3F0` | decorative sky fills, selection; never text on light          |
| `--sky-strong`  | `#2593C9` | `#5CC3F0` | sky chart marks (≥ 3:1; raw sky is 2.5:1 on light)            |
| `--flame`       | `#FF4A1C` | `#FF6A45` | orange fills: CTA, key marks                                  |
| `--flame-ink`   | `#BD300F` | `#FF9174` | orange text (≥ 4.5:1)                                         |
| `--on-flame`    | `#0F1B2A` | `#0F1B2A` | dark ink on `--flame` fills                                   |
| `--positive`    | `#177A47` | `#4FC184` | gains, correct, grounded                                      |
| `--negative`    | `#BD300F` | `#FF9174` | losses, wrong, invented figures (alias of `--flame-ink`)      |
| `--focus`       | `#14609F` | `#80BDF2` | focus ring (2px solid, 2px offset); white on blue bands       |

Rules: never white body text on full `#39A9DB` (about 2.6:1); use ink or a tint. Never encode meaning
by color alone: pair it with a sign, label or icon. Text selection uses `--sky` at 40%. Custom
scrollbars use `--rule` / `--ink-2`. Orange stays under 10% of any screen.

## Type

- **Everything:** Nunito (variable, rounded), weights 400 to 800. Headings 800, labels and nav
  600 to 700. Self-hosted via `@fontsource-variable/nunito`, no CDN. Nunito's digits are tabular
  by default (checked: `1111`, `0000` and `8888` measure the same width);
  `font-variant-numeric: tabular-nums` stays on every table, chart label and figure.
- **Code / JSON only:** JetBrains Mono 400 via `@fontsource/jetbrains-mono`. Never as decoration.
- Scale (rem): 0.875 · 1 · 1.125 · 1.375 · 1.75 · 2.5 · 3.5. Body 1rem/1.6, measure 65–75ch.
  Headings line-height 1.15, tracking −0.01em; more space above a heading than below.

## Space, shape, depth

- 4px base, steps 4 · 8 · 12 · 16 · 24 · 32 · 48 · 64 · 96.
- Max content width 1200px, side gutter 16px (mobile) / 32px (≥ 768px).
- Radius 10px on controls and panels, 999px only for small status pills.
- Depth by hairline borders (`1px solid var(--rule)`) and surface tone, not shadows. One soft shadow
  allowed for the sticky top bar when scrolled: `0 1px 0 var(--rule), 0 8px 24px -16px var(--shadow-color)`.

## Components

- **Top bar and bands:** the top bar, the page header band and the footer are solid
  `--brand-solid` with `--on-brand` text, full width. Wordmark `pme-finance-mcp` (Nunito 800) left;
  nav (Overview, Dashboard, Evals, Tools) right; GitHub link icon. Active item: weight 800 with a 2px
  white underline. Collapses to a menu button below 640px.
- **Section headers:** every `h2` sits on a `--sky-tint` band with the panel radius.
- **Figure row:** the dashboard's key figures sit in one row separated by vertical hairlines, label
  above in `--ink-2` 0.875rem, value in Nunito 700 1.375rem tabular. Not cards, not a hero metric.
- **Tables:** full-width, hairline row separators, numbers right-aligned and tabular, negative values
  in `--negative` with a real minus sign (U+2212), header on `--sky-tint`, row hover in a light sky tint.
- **Charts:** Recharts. Horizontal hairline gridlines only, no chart border, direct labels where
  possible, legend only when there are ≥ 3 series. Series: with tools `--brand`, baseline `--ink-2`,
  Gemini `--sky-strong`, positive/negative for result bars. Tooltips use the data's `brl` strings.
- **Code blocks:** `--surface` panel, JetBrains Mono 0.875rem, copy button with "Copied" state.
- **Pills:** severity high `--flame-ink` on a flame tint, medium `--brand-ink` on `--sky-tint`, low
  `--ink-2`; text plus icon.
- **Call to action:** one `--flame` button per page (Overview hero), `--on-flame` text.
- **Empty state:** one sentence of what is missing, one of how to get it, and the command in a code
  block. No illustration.
- **Icons:** lucide-react, 1.5px stroke, 16/20px.

## Motion

Archetype: corporate. Calm, exact, no overshoot. Only `transform` and `opacity` move; layout never
shifts. Every value comes from a token in `web/src/styles/tokens.css`; none is written inline.

| Token              | Value                           | Use                                       |
| ------------------ | ------------------------------- | ----------------------------------------- |
| `--ease-out`       | `cubic-bezier(0.16, 1, 0.3, 1)` | entrances and bar draw (signature curve)  |
| `--ease-standard`  | `cubic-bezier(0.2, 0, 0, 1)`    | hover, focus colour, press                |
| `--dur-fast`       | 120ms                           | hover, press, colour                      |
| `--dur-base`       | 200ms                           | route fade, block entrance, state change  |
| `--dur-slow`       | 320ms                           | reserved for larger changes; unused today |
| `--dur-draw`       | 700ms                           | chart draw, once per page view            |
| `--stagger`        | 40ms                            | step between blocks                       |
| `--enter-distance` | 8px                             | rise of an entering block                 |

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
