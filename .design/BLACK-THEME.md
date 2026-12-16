# RawBlock / Black — Implementation Notes

Source design system: [RawBlock by chef](https://designmd.ai/chef/rawblock) (saved in `.design/DESIGN.md`, MIT).
This project applies the **inverted/black variant** for a low-light trading dashboard.

## Token mapping (light RawBlock → black variant)

| RawBlock token | Light value | Dashboard value | Use |
|---|---|---|---|
| Black | `#000000` | `--ink: #000000` | Page + card background |
| White | `#FFFFFF` | `--paper: #FFFFFF` | Text, 1/3/5px borders, inverted surfaces |
| Blue | `#0000FF` | `--blue: #0000FF` | Links (hover text on white), info, oversold meter fill |
| Success | `#008000` | `--green: #008000` | BUY, success, connected, positive status |
| Warning | `#FFA500` | `--orange: #FFA500` | DRY RUN, OPEN, overbought, scanning |
| Error | `#FF0000` | `--red: #FF0000` | SELL, live mode, error toasts |
| Surface base | `#FFFFFF` | `#000000` | App background |
| Surface inverted | `#000000` | `#FFFFFF` | Safety block, table header, primary button, hover inversion |
| Content secondary | grey | `--muted: #BFBFBF` | Labels, meta |
| Content tertiary | grey | `--muted-2: #8C8C8C` | Disabled controls |

## Typography

- Headings / panel titles / big status labels: **Archivo Black** (`--font-display`)
- Body / UI copy: **Work Sans** (`--font-body`)
- Numbers, labels, timestamps, tables: **Space Mono** (`--font-mono`)
- Labels and buttons are uppercase with tracking (1–2px).

## Shape & hierarchy

- Border radius is **0** everywhere (no rounded corners, no pills as capsules).
- **No shadows, no gradients, no blur/glassmorphism.** Removed the old orbs, grid glow, gold gradient logo, SVG gauge, and blurred toasts.
- Hierarchy comes only from border weight:
  - `1px` — inner data fields (`.kv`), RSI block
  - `3px` — cards, panels, buttons, inputs, table rules
  - `5px` — primary signal panel, PnL card, trade proposal card
- **Full inversion** for interaction: primary button hover, secondary button hover, table row hover, link hover.

## Components applied

- **Buttons**: primary white fill / black text; secondary black fill / white text; both 3px border, square, uppercase; hover fully inverts; active thickens to 5px; disabled uses grey border/text.
- **Status chips** (`.pill`): square, 2px border in the semantic color, black fill, 11px bold uppercase tracked.
- **KPIs**: black cards, 3px border (PnL 5px + 2-col span); Bot Config is a full-width strip. No card hover effects (cards are not clickable).
- **RSI meter**: raw rectangular 18px meter with 3px white border and solid flat fill (white neutral / orange overbought / blue oversold) — replaces the old gradient SVG arc gauge.
- **Safety block**: white inverted section with black chips.
- **Journal table**: inverted white header row, 1px row rules, 3px closing rule; row hover inverts the row to white/black.
- **Proposal card**: 5px border, square action buttons.
- **Toasts**: black blocks, 3px white border, 10px colored left edge (green/red/blue), square close button, text labels instead of decorative icons.

## Rules kept from DESIGN.md

- No border radius anywhere.
- No shadows or gradients.
- Blue reserved for links / info.
- No decorative icons or illustrations; typography and borders carry the UI.
- Motion is minimal; `prefers-reduced-motion` disables transitions/animations.
