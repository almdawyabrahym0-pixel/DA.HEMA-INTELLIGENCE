# Enterprise premium interface upgrade — plan

Status: inspection done, plan agreed, work starting increment by increment. This
document is the map: what exists, what will change, in which order, and how each
step is checked before it reaches the live site.

## 1. What exists today (inspected)

- One stylesheet for the whole product: `backend/app/web/assets/styles.css`
  (468 lines). Tokens live in `:root`: `--navy-900 #070b14`, `--navy-800
  #0b1220`, `--navy-700 #111b2e`, `--electric #2563eb`, `--cyan #22d3ee`,
  `--text`, `--muted`, `--faint`, `--line`, `--radius`.
- 19 HTML pages, each loading `styles.css` plus the scripts it needs. Shared
  behaviour in `assets/ui.js` (alert and empty helpers), `assets/lang.js`
  (language and direction), `assets/i18n.js` (642 keys per language),
  `assets/app.js` (the shell).
- Components that already exist and only need polish, not replacement: `.panel`,
  `.kpis`/`.kpi-card`, `table.grid`, `.field`/`.btn` variants, `.alert`,
  `.filters`, `.sidebar`, `.topline`/`.topbar`.
- What is inconsistent: colour values are written inline in a few rules
  (`#cbd5e1`, `#fff`, `#2f6fed`, `#070b14`), the auth-card input rule originally
  covered only email and password, empty states are a bare sentence in some
  pages and absent in others, there are no loading skeletons, no toasts, no
  breadcrumbs, and the mobile shell is a plain stacked column.

## 2. Design system, additive

Introduce the requested palette as new tokens and **map the existing ones onto
them**, so every rule that already uses `--navy-900` or `--electric` picks up the
new value without touching hundreds of declarations:

| New token | Value | Replaces |
| --- | --- | --- |
| `--ink-900` | `#07111F` | `--navy-900` |
| `--ink-800` | `#0B1728` | `--navy-800` |
| `--ink-700` | `#102238` | `--navy-700` |
| `--ink-600` | `#162B43` | (new: raised surfaces) |
| `--blue-600` | `#2563EB` | `--electric` |
| `--blue-500` | `#3B82F6` | (new: hover) |
| `--cyan-500` | `#06B6D4` | `--cyan` |
| `--paper` | `#F8FAFC` | `--text` |
| `--slate-400` | `#94A3B8` | `--muted` |

Old names stay as aliases, so no page or script breaks.

## 3. Order of work, one safe push per step

| Step | What | Files | Check before push |
| --- | --- | --- | --- |
| 1 | Token layer + core components: buttons, panels, tables, forms, focus rings, scrollbars, motion | `styles.css` | 4 pages x 2 widths x 2 languages, screenshots inspected |
| 2 | Shell: sidebar hierarchy, active indicator, page header, breadcrumbs, mobile nav | `styles.css`, `app.js`, page HTML for the breadcrumb slot | same sweep |
| 3 | Overview: welcome block, KPI cards, onboarding empty state, quick actions, recent imports and alerts | `app.html`, `app.js`, `styles.css`, `i18n.js` | browser at both widths, both languages |
| 4 | Module polish, one push per pair: executive + analytics; planning + quality; reports + decisions; integrations + settings + members | page HTML where a hook is needed, `styles.css`, page scripts | browser check per pair |
| 5 | States: loading skeletons, toasts, confirm dialogs, tooltips, inline validation | `ui.js`, `styles.css`, pages that use them | browser check |
| 6 | Regression: full suite, the 14-page sweep at both widths in both languages, docs updated | tests, `docs/UI_UPGRADE_PLAN.md`, `docs/testing/UX_TEST_REPORT.md` | green suite, clean sweep |

## 4. Rules this work follows

- No page, route, API or schema is removed. Nothing is rebuilt.
- Every number shown comes from the application's own data. A page with no data
  shows onboarding guidance, never a zero dressed as a metric.
- Every control that looks pressable does something; no decorative buttons.
- Both languages at every step, and Arabic is checked as a mirrored layout in a
  browser, not as translated strings.
- Each push is safe on its own: the live site auto-deploys from `main`, so a
  half-styled page in production is treated as a failure.

## 5. Progress log

- Step 1 - design tokens and the component layer (`72dc6f9`).
- Step 2 - one shell for every signed-in page, breadcrumbs, mobile navigation (`ccdd815`, `553354b`).
- Step 3 - overview welcome block, onboarding for an organisation with no data (`eea6995`).
- Step 4a - executive dashboard and analytics: every control sits under its own label, KPI cards put their definition on one baseline and show "Not available" as a badge instead of a broken-looking value, a chart with nothing to draw gets a quiet placeholder instead of a tall empty box, and `table.grid` is a real table again (the `.grid` utility had been setting `display: grid` on every table in the app, which left a header row stopping short of the panel edge).
- Step 4b - planning and data quality: the forecast, reorder, scenario and correction forms put each control under its own label in one shared row that stacks on a phone; the dataset score table, which was floating on the page background, sits in a panel with a heading like every other table.
- Step 4c - reports and decisions: the generate, schedule and order rows put each control under its own label; the decision table stopped squeezing its seven columns until the action buttons spilled into their neighbours, so every column including Actions is visible at 1280; the saved-report download buttons wrap instead of pushing the last one past the panel edge.
- Step 4d - integrations, members, settings: the API-key and webhook rows put their controls under labels and the event checkboxes got an "Events to send" heading; a member's state is a pill instead of a bare word; and the three tables that carry controls in their rows (API keys, webhooks, members) lay out as cards below 700 px, because a sideways-scrolling row always left the select or the button half outside the card.
- Step 5 - interaction states: `ui.js` gained a toast stack, a confirmation dialog, a loading skeleton and a `data-tip` tooltip style. Revoking a key, removing a webhook, deleting a report and suspending a person now ask first and say what cannot be undone; a successful action raises a toast as well as its inline message; the members, API-key, webhook and reports lists show a skeleton while they load. Verified in Chrome: the dialog appears with the person's name, Cancel leaves the row unchanged, Suspend completes and the toast confirms it.
