# Sana-Chan website design

The rules every page of the website follows. The shared styles live in
`dashboard_shell_assets.py` (`DASHBOARD_REDESIGN_STYLE` and `SIDEBAR_STYLE`).
Change a rule here first, then in the styles, so the two never drift apart.

## Colour

One accent colour, Sana rose. Everything a person can click uses it: buttons,
links, the active menu item, focus rings and tick boxes. Nothing else is
coloured, apart from the status colours below.

| Use | Light theme | Dark theme |
|---|---|---|
| Accent (buttons, active menu) | `#c0265a`, white text 5.7:1 | `#c0265a`, white text 5.7:1 |
| Accent on hover | `#a01f4b` | `#a01f4b` |
| Links | `#c0265a` (5.4:1 on the page) | `#f58fae` (6.0:1 on cards) |
| Page background | `#f8f9fa` | `#212529` |
| Cards | `#ffffff` | `#2b3035` |
| Text | `#212529` | `#f8f9fa` |
| Quiet text (hints, labels) | `#5f666e` (4.5:1 or better) | `#adb5bd` |
| Borders | `#dee2e6` | `#495057` |

Status colours are only for status: green `#198754` (ok), amber `#ffc107`
(warning), red `#dc3545` (problem).

All text must reach 4.5:1 contrast against what is behind it, 3:1 for large
headings. Check with
`node .claude/skills/unprompted-a11y/scripts/contrast-check.mjs --fg <colour> --bg <colour>`.

A server owner can still set their own colours on the Theme page. Those
replace the accent for their server only.

## Type

The system font (`system-ui`). Six sizes, from the `--fs-*` variables:

| Variable | Size | Used for |
|---|---|---|
| `--fs-xs` | 12px / .75rem | badges, small print |
| `--fs-sm` | 14px / .875rem | hints, tables, menu items |
| `--fs-md` | 16px / 1rem | body text, every form field |
| `--fs-lg` | 20px / 1.25rem | section headings (h3) |
| `--fs-xl` | 24px / 1.5rem | panel headings (h2), big numbers |
| `--fs-2xl` | 32px / 2rem | the page title (h1) |

Three weights: 400 for text, 500 for headings and numbers, 600 for labels and
badges.

Form fields are never smaller than 16px, or iPhones zoom in on them.

## Spacing

Multiples of 4px: 4, 8, 12, 16, 24, 32, 48. Cards get 16–24px of padding.

## Controls

- Buttons and fields are 38px tall, 44px on touch screens.
- Every form field has a label a screen reader can say: a `<label>`, or an
  `aria-label` when the label is a table heading or the field sits in a
  toolbar.
- Table headings carry `scope="col"` (or `scope="row"` down the side).
- Fixed buttons (the colour-mode toggle, Edit This Page, Install App) never
  sit on top of each other.

## Pages

- One `h1` per page, then `h2` for panels and `h3` inside them, never skipping
  a level.
- Numbers at a glance are a plain row of figures (`<dl class="sdac-stats">`),
  not cards inside a card. A score says what it is out of.
- An empty list says what is missing and what to do next, for example
  "No submissions here yet. Members can add the first one with /submit."
