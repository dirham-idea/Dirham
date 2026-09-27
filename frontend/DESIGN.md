---
version: alpha
name: Derham
description: >-
  Light-only design system for Derham, an AI contract-review workspace for
  legal, procurement and finance teams. Calm cool-gray canvas, white "island"
  surfaces, pill-shaped controls, one warm orange signal, Phosphor icons.
  Token values mirror frontend/src/styles.css (the code wins on drift).
colors:
  background: "#eff2f9"
  foreground: "#09090b"
  card: "#ffffff"
  popover: "#ffffff"
  primary: "#ff9500"
  primary-foreground: "#fafafa"
  secondary: "#ffb534"
  secondary-foreground: "#18181b"
  muted: "#f4f4f5"
  muted-foreground: "#827a68"
  accent: "#f4f4f5"
  accent-foreground: "#18181b"
  destructive: "#e7000b"
  border: "#eeeef1"
  input: "#e4e4e7"
  ring: "#d4d4d8"
  brand-logo: "#ffb54b"
  ink-orange: "#ca3500"
  status-amber-bg: "#fff7f3"
  status-amber-text: "#bb4d00"
  status-green-bg: "#f3faf4"
  status-green-text: "#008236"
  status-red-bg: "#fff4f4"
  status-red-text: "#c10007"
  status-orange-bg: "#fff5f3"
  status-orange-text: "#ca3500"
  status-yellow-bg: "#fef9f3"
  status-yellow-text: "#a65f00"
  status-blue-bg: "#f4f6ff"
  status-blue-text: "#1447e6"
  status-gray-bg: "#f5f5f6"
  status-gray-text: "#364153"
typography:
  display:
    fontFamily: Inter
    fontSize: 3.75rem
    fontWeight: 800
    lineHeight: 1.25
  section-display:
    fontFamily: Inter
    fontSize: 3rem
    fontWeight: 800
    lineHeight: 1
  brand-headline:
    fontFamily: DM Sans
    fontSize: 2.25rem
    fontWeight: 700
    lineHeight: 1.25
  auth-title:
    fontFamily: DM Sans
    fontSize: 1.5rem
    fontWeight: 700
    lineHeight: 2rem
    letterSpacing: -0.025em
  page-title:
    fontFamily: DM Sans
    fontSize: 1.25rem
    fontWeight: 700
    lineHeight: 1.75rem
  card-title:
    fontFamily: Inter
    fontSize: 1.125rem
    fontWeight: 600
    lineHeight: 1.75rem
  body:
    fontFamily: Inter
    fontSize: 0.875rem
    fontWeight: 400
    lineHeight: 1.25rem
  body-strong:
    fontFamily: Inter
    fontSize: 0.875rem
    fontWeight: 500
    lineHeight: 1.25rem
  meta:
    fontFamily: Inter
    fontSize: 0.75rem
    fontWeight: 400
    lineHeight: 1rem
  chip:
    fontFamily: Inter
    fontSize: 0.75rem
    fontWeight: 500
    lineHeight: 1rem
  micro:
    fontFamily: Inter
    fontSize: 10px
    fontWeight: 500
    lineHeight: 1rem
rounded:
  checkbox: 4px
  md: 15.6px
  lg: 17.6px
  xl: 21.6px
  2xl: 25.6px
  full: 9999px
spacing:
  "1": 4px
  "1.5": 6px
  "2": 8px
  "3": 12px
  "4": 16px
  "5": 20px
  "6": 24px
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-foreground}"
    typography: "{typography.body-strong}"
    rounded: "{rounded.full}"
    height: 36px
    padding: 0 16px
  button-secondary:
    backgroundColor: "{colors.secondary}"
    textColor: "{colors.secondary-foreground}"
    typography: "{typography.body-strong}"
    rounded: "{rounded.full}"
    height: 36px
    padding: 0 16px
  link:
    backgroundColor: "{colors.card}"
    textColor: "{colors.ink-orange}"
    typography: "{typography.body-strong}"
  button-outline:
    backgroundColor: "{colors.background}"
    textColor: "{colors.foreground}"
    typography: "{typography.body-strong}"
    rounded: "{rounded.full}"
    height: 36px
    padding: 0 16px
  button-outline-hover:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.accent-foreground}"
  button-ghost-hover:
    backgroundColor: "{colors.accent}"
    textColor: "{colors.accent-foreground}"
  button-destructive:
    backgroundColor: "{colors.destructive}"
    textColor: "#ffffff"
    typography: "{typography.body-strong}"
    rounded: "{rounded.full}"
    height: 36px
    padding: 0 16px
  input:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    typography: "{typography.body}"
    rounded: "{rounded.full}"
    height: 36px
    padding: 0 12px
  auth-field:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    typography: "{typography.body}"
    rounded: "{rounded.xl}"
    height: 44px
    padding: 0 12px 0 40px
  island:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.xl}"
    padding: 24px
  island-compact:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.xl}"
    padding: 16px
  page-canvas:
    backgroundColor: "{colors.background}"
    textColor: "{colors.foreground}"
    typography: "{typography.body}"
  nav-rail:
    backgroundColor: "{colors.card}"
    textColor: "{colors.muted-foreground}"
    rounded: "{rounded.full}"
    padding: 16px
  popover:
    backgroundColor: "{colors.popover}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.xl}"
    padding: 12px
  nav-indicator:
    backgroundColor: "{colors.secondary}"
    rounded: "{rounded.full}"
    width: 6px
    height: 28px
  brand-mark:
    backgroundColor: "{colors.brand-logo}"
    rounded: "{rounded.full}"
    size: 24px
  divider:
    backgroundColor: "{colors.border}"
    height: 1px
  field-outline:
    backgroundColor: "{colors.input}"
    height: 1px
  focus-ring:
    backgroundColor: "{colors.ring}"
    width: 3px
  table-header:
    backgroundColor: "{colors.muted}"
    textColor: "{colors.foreground}"
    typography: "{typography.body-strong}"
    padding: 16px
  chip-neutral:
    backgroundColor: "{colors.muted}"
    textColor: "{colors.foreground}"
    typography: "{typography.chip}"
    rounded: "{rounded.full}"
    padding: 4px 10px
  status-amber:
    backgroundColor: "{colors.status-amber-bg}"
    textColor: "{colors.status-amber-text}"
    typography: "{typography.chip}"
    rounded: "{rounded.full}"
    padding: 4px 10px
  status-green:
    backgroundColor: "{colors.status-green-bg}"
    textColor: "{colors.status-green-text}"
    typography: "{typography.chip}"
    rounded: "{rounded.full}"
    padding: 4px 10px
  status-red:
    backgroundColor: "{colors.status-red-bg}"
    textColor: "{colors.status-red-text}"
    typography: "{typography.chip}"
    rounded: "{rounded.full}"
    padding: 4px 10px
  status-orange:
    backgroundColor: "{colors.status-orange-bg}"
    textColor: "{colors.status-orange-text}"
    typography: "{typography.chip}"
    rounded: "{rounded.full}"
    padding: 4px 10px
  status-yellow:
    backgroundColor: "{colors.status-yellow-bg}"
    textColor: "{colors.status-yellow-text}"
    typography: "{typography.chip}"
    rounded: "{rounded.full}"
    padding: 4px 10px
  status-blue:
    backgroundColor: "{colors.status-blue-bg}"
    textColor: "{colors.status-blue-text}"
    typography: "{typography.chip}"
    rounded: "{rounded.full}"
    padding: 4px 10px
  status-gray:
    backgroundColor: "{colors.status-gray-bg}"
    textColor: "{colors.status-gray-text}"
    typography: "{typography.chip}"
    rounded: "{rounded.full}"
    padding: 4px 10px
  dialog:
    backgroundColor: "{colors.background}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.lg}"
    padding: 24px
  notification-badge:
    backgroundColor: "{colors.destructive}"
    textColor: "#ffffff"
    typography: "{typography.micro}"
    rounded: "{rounded.full}"
    height: 16px
---

# Derham Design System

This is how Derham **looks, moves and speaks**. Read it before any UI change. It follows the [design.md spec](https://github.com/google-labs-code/design.md) (alpha): the YAML above holds the tokens, and the sections below hold the rules.

- **Code is the source of values.** Tokens live in [`src/styles.css`](src/styles.css) (`:root` plus `@theme inline`), primitives in [`src/components/ui/`](src/components/ui), and icon defaults in [`src/routes/__root.tsx`](src/routes/__root.tsx). If this file and the code disagree, fix one of them in the same PR.
- **Engineering rules live in [`AGENTS.md`](AGENTS.md)**, and product rules in [`../docs/PRD.md`](../docs/PRD.md). This file only covers look and feel.
- **The goal is to match the shipped pages.** When in doubt, copy the nearest existing page (§ Layout → page archetypes). Don't invent a new style.
- **Light only.** There are no dark themes, `dark:` classes, `.dark` palettes or theme toggles.
- Items marked ⚠️ are known gaps (§ Known Gaps). Don't copy them into new code; fix them when you touch that file.

## Overview

**"A calm desk with one warm signal."** Reviewers spend long sessions deciding whether a contract is safe to sign. The UI is **precise, quiet and trustworthy**, with a warm human accent. It's never playful or loud.

- **Calm canvas:** a cool blue-gray page (`bg-background`). Content lives on white **islands** that float on it: `bg-card border rounded-xl shadow-island`.
- **Soft geometry:** everything interactive is a **pill** (buttons, inputs, select triggers, chips, the nav capsules). Content surfaces are large rounded rectangles. There are no sharp corners.
- **One warm signal:** orange `#ff9500` marks *the* primary action, the current place and progress. There's one primary button per view and one active nav item.
- **Warm neutrals:** secondary text is a warm taupe (`#827a68`), not cold zinc, so it pairs with the orange.
- **Evidence over decoration:** scores, findings, clause IDs and statuses carry the page. Decoration is limited to soft blurred color blobs on the auth and marketing pages.
- **Brand:** Derham (درهم, "dirham"). The logo mark is amber `#FFB54B`, and the Arabic logotype appears on the splash screen.

**Non-negotiables:** (1) every content block is an island; (2) use semantic tokens, never raw hex; (3) orange is a fill, never a reading color; (4) status always carries a label or icon, not just color; (5) every view has loading, empty, error and disabled-with-reason states.

## Colors

Use the **semantic Tailwind class**, never the value: `bg-primary`, not `bg-[#ff9500]`.

| Role | Class | Use | Never |
|---|---|---|---|
| Canvas | `bg-background` | The page behind everything | Cards and inputs |
| Ink | `text-foreground` (`/80` for form labels) | Body text and headings | — |
| Surface | `bg-card` / `bg-popover` | Islands, inputs, popovers, dropdowns, toasts | The page background |
| Brand fill | `bg-primary`, `bg-primary/10`, `bg-primary/5` | Primary button, ＋ FAB, progress, checked checkbox, active tab underline, icon tiles, hover washes | Text on light surfaces (2.2:1) |
| Brand amber | `bg-secondary` | Active nav indicator bar, the end of `from-primary to-secondary` progress gradients | Large fills |
| Quiet surface | `bg-muted` (`/60` table headers, `/50` rows, `/20` action cards) | Neutral chips, skeletons, subtle hovers | — |
| Secondary ink | `text-muted-foreground` | Descriptions, metadata, placeholders, idle icons | Anything essential at `text-xs` (⚠️ 3.8:1 on the canvas) |
| Hover wash | `bg-accent` | Ghost and outline button hover | — |
| Danger | `bg-destructive`, `text-destructive`, `border-destructive` | Destructive buttons (use `text-white`), errors, invalid fields | Warnings |
| Lines | `border` (default `--border`), `border-input` | Island outlines, dividers, field borders | Heavy dividers |
| Readable orange | `text-orange-700` (5.22:1 on white) | Orange text, links, "AI-powered" chip text | — |

**The orange rule.** Orange fills are fine. Orange **text** fails WCAG (2.20:1 on white, 1.96:1 on the canvas), and so does white text on orange (2.11:1). On an orange fill, dark text reaches 9.05:1. The landing hero already uses it (`text-black font-bold`); the default `Button` doesn't yet (⚠️ G-1).

**Status and semantic colors.** Every status is a tinted pill: a `-500/10` background, **`-700` text**, and a label or icon. `-700` passes AA on every tint (4.67–9.49:1), while `-600` fails for amber, green, orange and yellow (2.79–3.36:1).

| Meaning | Hue | Used for |
|---|---|---|
| Pending / warning | amber | Draft, Under Review |
| Success | green (never emerald) | Approved, Signed |
| Danger | red | Rejected, critical findings |
| Pipeline stopped / high | orange | Processing Stopped, high findings |
| Medium | yellow (only for severity) | Medium findings |
| Low / info | blue | Low findings, informational notes |
| Neutral | gray or `muted` | Unknown, counts |

**Contract status** always goes through `getStatusColor()` and `getStatusLabel()` in `src/lib/contract-status.ts`. Never hand-roll a status color or label. `--chart-1…5` are reserved for future charts, and the `--sidebar-*` tokens are unused.

## Typography

There are two families, both loaded in `index.html`: **Inter** (`font-sans`, the body default) for all UI text, and **DM Sans** (`font-title`) for page titles, auth headings, hero-card titles, the brand wordmark and marketing headings. Don't add a third.

| Role | Classes | Where |
|---|---|---|
| Display | `text-6xl font-extrabold leading-tight` | Landing hero only |
| Section display | `text-5xl font-extrabold` | Landing section headings |
| Brand headline | `font-title text-4xl font-bold leading-tight text-balance` | Auth brand panel |
| Auth title | `font-title text-2xl font-bold tracking-tight` | Auth and onboarding form column |
| **Page title** | `font-title text-xl font-bold` | Rendered by `Header` via `useHeader("…")`, one per page |
| Hero card title | `font-title text-xl font-bold` | Dashboard upload card |
| **Card title** | `text-lg font-semibold` (+ `size-5` icon, `gap-3`) | Settings cards, panels |
| **Body** | `text-sm` | Default app text |
| Body strong | `text-sm font-medium` / `font-semibold` | Table primary column, list titles, table headers |
| Secondary | `text-sm text-muted-foreground` | Descriptions under titles |
| Meta | `text-xs text-muted-foreground` | Timestamps, helper text |
| Chip | `text-xs font-medium` | Status and severity pills |
| Micro | `text-[10px] font-medium` | Only the notification count badge |

**Rules:**
- Use `font-medium` for labels, `font-semibold` for titles, `font-bold` for page titles, and `font-extrabold` only on marketing.
- Use sentence case everywhere (§ Voice & Microcopy).
- Put `tabular-nums` on scores, counts, versions and table number columns.
- Use `text-balance` on multi-line headings and `text-pretty` on paragraphs.
- Keep clause text, comments and descriptions at or below `max-w-prose`.
- Truncate long names with `truncate` (and `min-w-0` on the flex child).

## Layout

**App shell** (`routes/(app)/route.tsx`):

```
max-w-[1600px] mx-auto · p-6 · gap-6 · h-screen · grid-cols-[auto_1fr]
┌────┐ ┌──────────────────────────────────────────────────────┐
│rail│ │ Header — sticky, fades into bg · title ········· bell │
│pill│ │ ──────────────────────────────────────────────────── │
│    │ │ <Outlet/> — only this column scrolls (pe-3)           │
└────┘ │                                                      │
┌────┐ │                                                      │
│ me │ │                                                      │
└────┘ └──────────────────────────────────────────────────────┘
```

- **The rail** is two `rounded-full bg-card p-4 shadow-island border` capsules. The top one holds the logo, Dashboard, Contracts, Policies, AI Chat, Settings and the orange ＋ (new contract). The bottom one holds Profile and Logout.
- **The Header** is sticky, with an `hr.border-muted-foreground/20` divider and a `bg-linear-to-b from-background` fade. Pages set it with `useHeader(title, layer?)`: layer 1 is for wizard sub-steps (the highest layer wins), or pass `{ type: "back", back, backPath }` for a back link. **Never render your own page `<h1>` inside `(app)`.**

**Page archetypes.** Copy the closest one.

| Archetype | Reference | Structure |
|---|---|---|
| Dashboard | `/dashboard` | A metric row (`grid-cols-2 md:grid-cols-4 gap-4` of `StatsCard`), then a `grid-cols-[5fr_3fr] gap-4` body |
| Collection | `/contracts` | Filter bar (search pill, date input, select) above an island that contains a table |
| Detail with tabs | `/contracts/$id` | `useTabs` synced to `?tab=`, each tab a stack of islands |
| Wizard | `/contracts/create/upload`, `/write` | `useHeader` layer 1 = the step, with `ContractProcessingStepper` on top |
| Settings | `/settings`, `/policies` | Tabs, then stacked setting islands (`p-6`, a card title with an icon, `mb-6`) |
| Auth | `/login`, `/register`, `/onboarding` | `AuthLayout`: 50/50 split, orange brand panel on the left (`md+`), `max-w-sm` form on the right |
| Marketing | `/` | Centered `max-w-3xl` hero and sections; Phosphor duotone allowed |

**Spacing** (4px grid):
- `gap-2` icon ↔ label (the button default) · `gap-3` or `gap-4` rows and field groups · `gap-4` card grids · `gap-6` the shell only.
- A page is a stack of islands at `gap-4`, with sections inside a card at `gap-6` (settings) or `gap-3` (lists).
- Island padding is `p-6` (standard) or `p-4` (compact: stats, rows, popover headers).
- Label ↔ field is `gap-1.5`.
- Older code uses `space-y-*`, which renders the same. New code uses `flex flex-col gap-*`. No arbitrary values like `mt-[13px]`.

**Responsive:**
- The app is desktop-first (the shell needs ≥ 1024px; ⚠️ G-12). Breakpoints are used sparingly: `md:` switches auth to its split and the dashboard metrics to 4 columns.
- In new code, write fluid grids (`grid-cols-1 md:grid-cols-2 xl:grid-cols-4`) and avoid fixed viewport heights.
- Tables get `overflow-x-auto` inside their island. The page never scrolls sideways.
- Planned shell (PRD NFR-07): below `lg` the rail becomes a top or bottom bar, and padding drops to `p-4`.

## Elevation & Depth

Depth = **surface color + hairline border + `shadow-island`**. Never use heavy shadows.

| Level | Recipe | Use |
|---|---|---|
| 0 canvas | `bg-background` | The page |
| 1 island | `bg-card border rounded-xl shadow-island` | Every content card (54 uses; the signature) |
| 1 field | `bg-card border-input shadow-xs` | Inputs, outline buttons |
| 2 popover | `bg-card border rounded-xl shadow-island` | Notification panel, menus |
| 3 modal | `bg-background border rounded-lg shadow-lg` over `bg-black/50` | Dialogs |

`shadow-island` = `inset 0 -2px 5px rgba(0,0,0,.03), 0 4px 6px rgba(0,0,0,.04)` (defined in `styles.css`, `@layer base`). The z-index layers are `z-10` for the sticky header and stepper nodes, `z-50` for overlays (Radix components manage their own), and `z-[100]` for the splash screen. Don't invent others.

## Shapes

`--radius: 1.1rem` (17.6px), mapped by `@theme inline`:

| Shape | Class | Use |
|---|---|---|
| Pill | `rounded-full` | Buttons, inputs, select triggers, chips, rail capsules, icon buttons, stat discs, avatars |
| Island | `rounded-xl` (21.6px) | Cards, popovers, table containers, action cards, `AuthField` (`h-11`) |
| Tile | `rounded-2xl` (25.6px) | Large icon tiles (`size-16`) |
| Overlay / nested | `rounded-lg` (17.6px) | Dialogs, blocks nested inside a card (finding rows), the bell trigger |
| Field (multi-line) | `rounded-md` (15.6px) | Textarea, select dropdown content |
| Checkbox | `rounded-[4px]` | Checkbox only |

⚠️ `rounded-3xl` is still Tailwind's 24px, which is *smaller* than `rounded-2xl` here. Never use it, and avoid bare `rounded`.

## Iconography

**Phosphor Icons only** (`@phosphor-icons/react` 2.x, about 9,000 icons in 6 weights). There's no lucide or any other icon set. shadcn's `components.json` has `iconLibrary: "phosphor"`, so newly added shadcn components come with Phosphor.

```tsx
import { CheckCircleIcon, type Icon as PhosphorIcon } from "@phosphor-icons/react";

<CheckCircleIcon className="size-4 text-green-700" />          // size and color through classes
function Tile({ icon: Icon }: { icon: PhosphorIcon }) { … }     // pass icons as components, not strings
```

- **Names:** always use the `*Icon` export (`PlusIcon`). The plain names (`Plus`) are deprecated in Phosphor 2.1. Type icon props as `PhosphorIcon`.
- **Defaults** come from the `IconContext.Provider` in `__root.tsx`: `size: 24`, `weight: "regular"`, and **`aria-hidden: true`**. Every icon is decorative by default. A meaningful standalone icon passes `alt="…"` and `aria-hidden={false}`. Icon-only buttons put the name on the button (`aria-label` or `sr-only`).
- **Size with classes:** `size-3`/`3.5` (tiny, in chips) · **`size-4`** (default, inline and in buttons) · `size-5` (card titles) · `size-6` (nav, stat discs) · `size-7` (action tiles) · `size-10`/`12` (hero status marks). Color comes from `currentColor` via `text-*`; don't use the `color` prop. The Button primitive auto-sizes unsized SVGs to `size-4`.
- **Weights carry meaning:**

| Weight | Use |
|---|---|
| `regular` (default) | Everything |
| `bold` | Small glyphs on colored fills (✓ in steppers and checklists, the FAB ＋, big success and upload marks) and the stat icon |
| `fill` | Active or selected state. The active nav item switches `regular` → `fill` |
| `duotone` | Marketing pages only |
| `light` / `thin` | Never in the app |

- **Canonical vocabulary.** Reuse these; don't pick synonyms.

| Concept | Icon |
|---|---|
| Dashboard | `SquaresFourIcon` |
| Contract | `ClipboardTextIcon` (lists), `FileTextIcon` (document) |
| Policies | `ScalesIcon` |
| AI chat | `ChatCircleDotsIcon` |
| AI | `SparkleIcon` |
| Settings | `GearIcon` |
| Profile / team | `UserIcon` / `UsersIcon` |
| Upload / scan / write | `FileArrowUpIcon`, `UploadSimpleIcon` / `ScanIcon` / `NotePencilIcon` |
| Analyze / review | `FileMagnifyingGlassIcon`, `MagnifyingGlassPlusIcon` |
| Compliance | `ShieldCheckIcon` (ok) · `ShieldWarningIcon` (risk) |
| Severity | critical `WarningCircleIcon` · high `WarningIcon` · medium `WarningCircleIcon` · low `CircleIcon` · info `InfoIcon` |
| Loading | `CircleNotchIcon className="animate-spin"` |
| Success / done | `CheckCircleIcon` / `CheckIcon` |
| Error | `XCircleIcon` (toast: `WarningOctagonIcon`) |
| Edit / delete / close | `PencilSimpleIcon` / `TrashIcon` / `XIcon` |
| Navigation | `CaretLeftIcon` back · `CaretDownIcon` expand · `ArrowRightIcon` go · `ArrowSquareOutIcon` external |
| Retry | `ArrowsClockwiseIcon` (restart: `ArrowCounterClockwiseIcon`) |
| History / activity | `ClockCounterClockwiseIcon` / `PulseIcon` |
| Other | notifications `BellIcon` · logout `SignOutIcon` · drag `DotsSixVerticalIcon` · new `PlusIcon` |

- **RTL:** add `mirrored` to directional icons (arrows, carets) inside right-to-left content.

## Motion

The library is `motion/react`. Radix enter/exit animations use `tw-animate-css` (`animate-in fade-in-0 zoom-in-95`).

| Name | Spec | Used for |
|---|---|---|
| hover | `transition-colors duration-300` | Nav icons, tabs, links, buttons |
| glide | spring `stiffness 400, damping 30`, `layoutId` | The active nav bar sliding between items |
| press | spring `200/10`, `whileTap={{ scale: 0.95 }}` | Stat icon discs |
| tab-slide | `x ±600` plus opacity, `0.3s easeInOut`, `AnimatePresence mode="popLayout"` | `TabContent` (skipped on first render) |
| overlay | 200ms fade and zoom-95 | Dialogs |
| entrance (marketing) | `fadeUp` y24→0 / `slideIn` x±32, `0.6s [0.22,1,0.36,1]`, stagger `0.12`, `viewport once` | `landing/motion-variants.ts` |
| splash | 950ms zoom + 650ms hold | `SplashScreen` (⚠️ G-15) |

**Rules:**
- Motion answers an action (open, switch, confirm, progress). It never decorates data-dense views.
- Feedback stays at or under 300ms and entrances at or under 600ms. Never animate table rows one by one.
- Animate `transform` and `opacity` only, and list properties explicitly (`transition-colors`, not `transition-all`, in new code).
- Respect reduced motion: `<MotionConfig reducedMotion="user">` plus `motion-safe:` for CSS animation (⚠️ G-11, not wired yet).

## Components

Use what exists (`src/components/ui/*`, restyled shadcn "new-york"). Add new primitives with `pnpm dlx shadcn@latest add …`, then restyle them to this file. Feature components go in `src/components/<feature>/`.

| Need | Use | Not |
|---|---|---|
| Action | `Button` (`default` primary · `outline` secondary and Cancel · `ghost` toolbars and icon actions · `destructive` behind a confirm · `link` inline) | Styled `<div onClick>` |
| Button size | `sm` h-8 · `default` h-9 · `lg` h-10 · `icon`/`icon-sm`/`icon-lg` | Custom heights |
| Button loading | Keep the label, prepend `CircleNotchIcon animate-spin`, set `disabled` | Swapping the button for a spinner |
| Text field | `Input` (pill) · `AuthField` for prominent single-column forms · `Textarea` · `InputGroup` for addons | Unlabeled inputs |
| Choice | `Select` (Radix, pill trigger) · `Checkbox` | Native `<select>` |
| Container | Island `p-6 border rounded-xl shadow-island bg-card` | Borderless cards, `shadow-2xl` |
| Metric | `StatsCard` (compact island, `size-12` round icon disc, label over a `text-lg font-semibold` value) | Big-number hero blocks |
| Action card | `rounded-xl border bg-muted/20 hover:bg-primary/5 hover:border-primary/40`, a `size-16 rounded-2xl bg-primary/10` tile that turns solid orange on `group-hover`, and an `ArrowRightIcon` that nudges `translate-x-1` | — |
| Status | Pill `inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium` plus a § Colors recipe · `getStatusColor`/`getStatusLabel` | Hand-rolled status colors |
| Sections | `useTabs` + `Tabs` / `TabContent` (URL `?tab=`, underline on `border-muted-foreground/40`, active `border-primary text-foreground`) | Radix Tabs for page sections |
| Table | Inside an island: header `bg-muted/60 p-4 text-sm font-semibold` (⚠️ G-2 uses `text-primary`), cells `p-4 text-sm`, meta columns `text-muted-foreground`, whole row clickable | Bare tables on the canvas |
| Modal | `Dialog` (title required, `outline` Cancel + primary Confirm on the right) | Custom overlays |
| Confirm | `const { confirm, confirmDialog } = useConfirm({ title: "Delete this policy?", description, destructive: true })` → `if (await confirm())` | `window.confirm` (⚠️ G-6) |
| Notice | `toast.success("Policy created")`, `toast.error(extractErrorMessage(err))`; 409 → reload prompt via `getVersionConflict` | Toasts in place of inline field errors |
| Progress | `ContractProcessingStepper` (a `from-primary to-secondary` bar, a `bg-primary/25` pulse on the current node), driven by the real `GET /jobs/{id}/stream` | Fake timers |
| Nav | `NavItem` (`size-6` icon, `title` + `sr-only`, gliding `bg-secondary` bar) | New destinations without a PRD reason |

## States & Feedback

| State | Pattern |
|---|---|
| Loading (first) | A skeleton in the final layout (`bg-muted rounded` blocks, optionally `CircleNotchIcon animate-spin text-muted-foreground`). No layout jump. |
| Loading (action) | A spinner inside the button, the button disabled, the form still readable. Loading copy ends in `…` ("Saving…"). |
| Empty | One sentence plus the next action, centered in the island: "No policies yet. Create your first policy to get started." |
| Error | What failed, plus **Retry**. A failed fetch never looks like an empty list. |
| Disabled | `opacity-50`, **plus a reason** (tooltip or helper text: role, pipeline running…). There are no dead buttons (PRD FR-UI-05). |
| Hover | Color only (`hover:bg-primary/90`, `hover:bg-accent`, `hover:text-foreground`), except the arrow nudge. |
| Focus | `focus-visible:ring-[3px]` on everything interactive (⚠️ G-4: the ring is too faint). |
| Selected | An orange indicator (bar, underline, check) or `fill` weight, never color alone. |
| Success | A toast, and the view refreshes through query invalidation. |
| Conflict | 409 → a reload prompt showing the newer version (FR-COL-07). Edits are never lost silently. |
| AI | Show only backend state (not treated, treating, treated or failed). Never show heuristics or timers as AI output (PRD NFR-01, FR-AI-08). |

## Accessibility

The target is **WCAG 2.2 AA**. These ratios were measured on the real tokens:

| Pair | Ratio | Verdict |
|---|---|---|
| foreground / background | 17.70 | ✅ |
| foreground / primary (dark on orange) | 9.05 | ✅ use this |
| white / primary (current `Button`) | 2.11 | ❌ G-1 |
| primary as text / card · canvas | 2.20 · 1.96 | ❌ G-2 |
| muted-foreground / card · canvas · muted | 4.28 · 3.81 · 3.89 | ❌ G-3 |
| white / destructive | 4.76 | ✅ |
| orange-700 / card · canvas | 5.22 · 4.65 | ✅ readable orange |
| status `-700` / `-500/10` tint | 4.67–9.49 | ✅ |
| ring / card | 1.48 (then halved by `/50`) | ❌ G-4 |

- **Focus:** a visible `:focus-visible` ring of at least 3:1 on every control. Until G-4 is fixed, add `focus-visible:ring-orange-700/60` on new custom controls.
- **Targets:** at least 32px (`h-8`), with 36px (`h-9`) the default.
- **Names:** icon-only controls have `aria-label` or `sr-only`, and icons are decorative by default (§ Iconography).
- **Color is never alone:** status and severity always carry text or an icon.
- **Keyboard:** Radix traps focus in dialogs, and Esc closes (it must mean Cancel; ⚠️ G-6). Actions are `<button>`, navigation is `<Link>`.
- **Live updates:** job progress uses `role="status"` / `aria-live="polite"`. Sonner announces toasts.
- **Forms:** a visible `<Label htmlFor>`, the right `type` and `autocomplete`, errors in `text-xs text-destructive` linked with `aria-describedby` and `aria-invalid`, and the first error focused on submit. Placeholders are examples ("you@company.com").
- **Arabic and RTL:** contracts can be Arabic (PRD FR-EXT-03).
  - Render contract, clause, comment and policy text with `dir="auto"` (0 uses today).
  - Use logical classes (`ps-*`, `pe-*`, `ms-*`, `me-*`, `text-start`).
  - Mirror directional icons.
  - Inter has no Arabic glyphs, so they fall back to the system font.

## Voice & Microcopy

A **precise, calm colleague**: clear about what happened and what to do next. It never hypes, apologizes or blames.

| Rule | ✅ | ❌ |
|---|---|---|
| Sentence case (a deliberate house style) | "Create account", "Contract defaults" | "Create Account" |
| Buttons name the outcome, and the same verb carries through the flow | "Assign reviewer" → toast "Reviewer assigned" | "Submit" → "Success!" |
| Errors say what failed and how to fix it | "Couldn't save the clause. Check your connection and retry." | "Something went wrong" |
| Success is short and past tense | "Policy created", "Decision recorded" | "Policy created successfully!!" |
| Empty states invite the next action | "No comments yet. Start the discussion." | "No data" |
| Truthful AI | "Compliance check failed: model unavailable" | "Looks compliant ✓" when nothing ran |
| No legal advice (PRD N-3) | "Flagged: liability is uncapped" | "This contract is safe to sign" |

- **Terms:** contract, clause, policy, **finding** (not "issue" or "problem"), treatment, reviewer, organization or team. Status labels only come from `getStatusLabel` ("Processing Stopped").
- **Formats:** `MMM d, yyyy` · `MMM d, yyyy 'at' h:mm a` · `formatDistanceToNow(…, { addSuffix: true })` in feeds · integer `%` scores · `v{n}` versions · `…` (not `...`).

## Do's and Don'ts

**Do**
- Build every content block as an island, and copy the nearest page archetype.
- Use semantic tokens and the recipes above. Keep one primary (orange) action per view.
- Set titles through `useHeader`, and put tab state in the URL through `useTabs`.
- Use `-700` text on `-500/10` tints, with a label or icon on every status.
- Use Phosphor `*Icon` exports sized with `size-*`, `bold` on fills and `fill` for active.
- Cover loading, empty, error and disabled-with-reason states. Use `tabular-nums` for numbers and `dir="auto"` for contract text.

**Don't**
- ❌ Add dark mode, `dark:` classes, a `.dark` palette, `next-themes` or a theme toggle.
- ❌ Use orange text on light surfaces, or white text on orange.
- ❌ Hardcode colors (`text-[#6B7280]`, `bg-[#ff9500]`) or add new hues.
- ❌ Use lucide or any other icon library, deprecated un-suffixed Phosphor names, the `strokeWidth` or `color` props, or `thin`/`light` weights in the app.
- ❌ Use heavy shadows, sharp corners, `rounded-3xl`, borderless cards or arbitrary spacing.
- ❌ Render a custom page `<h1>` inside `(app)`, or add a third font family.
- ❌ Fake progress, AI output, verification badges or success messages.
- ❌ Add frontend tests (repo rule, see AGENTS.md).

## Known Gaps

These are real differences between this spec and the code. Fix them in the stated direction when you touch the file. `npx @google/design.md lint frontend/DESIGN.md` reports 0 errors and exactly two contrast warnings, G-1 and G-3. They disappear once those gaps are fixed.

| # | Gap | Fix |
|---|---|---|
| G-1 | `--primary-foreground` is near-white on orange (the default `Button`), 2.11:1 | Point it at the ink color (9.05:1) |
| G-2 | `text-primary` used as text (table headers, links, chips), 2.20:1 | Add `--primary-ink: oklch(0.54 0.15 55)` (≈ `#ae5000`, 5.32:1 on card), or use `text-orange-700` |
| G-3 | `--muted-foreground` is 3.81–4.28:1 | Darken to `oklch(0.52 0.0283 86.89)` (≈ `#706857`, 5.51:1 on card, 4.90:1 on canvas) |
| G-4 | `--ring` is zinc-300 at `/50`, so focus is invisible | Use the orange ink without `/50` |
| G-5 | `--destructive-foreground` equals `--destructive`, so the bell's unread count is invisible | Set it to white |
| G-6 | `useConfirm` resolves **true** on Esc or overlay click | Dismissing = Cancel |
| G-7 | `getStatusColor` and severity chips use `-600` text | Use `-700` |
| G-8 | `emerald` next to `green`, `yellow` used as a warning | Green = success, amber = warning |
| G-9 | `text-[#6B7280]` on marketing pages | `text-muted-foreground` |
| G-10 | "Contract Intelligence" on auth pages; `manifest.json` says "Create TanStack App Sample" | "Derham" everywhere, `theme_color` `#ff9500` |
| G-11 | No reduced-motion support | `MotionConfig reducedMotion="user"` at the root |
| G-12 | Shell and dashboard aren't responsive (fixed rail, `grid-cols-[5fr_3fr]`, `h-[calc(82vh-5rem)]`) | § Layout → Responsive |
| G-13 | Logo `#FFB54B` ≠ `--secondary` `#ffb534` | Align in the next brand pass |
| G-14 | Radius outliers (bare `rounded` ×25) | § Shapes |
| G-15 | Splash screen on **every** full page load (at least 1.6s) | Once per session, and skipped under reduced motion |

## Agent Checklist

Before opening a PR that touches UI:

1. Found the closest page archetype and reused its primitives and recipes (no new visual patterns).
2. Only semantic tokens; no hex, no `dark:`, no new hues; orange only as a fill.
3. Phosphor `*Icon` only, sized with classes, with meaningful icons labeled.
4. Loading, empty, error and disabled-with-reason states all exist and are truthful.
5. Visible focus, labeled controls, status never shown by color alone, `dir="auto"` on contract text.
6. Copy is sentence case, verb-first, with specific errors.
7. If you touched a § Known Gaps file, you fixed that gap too.
8. `make check-frontend` passes. If a token or rule changed, this file changed in the same PR, and `npx @google/design.md lint frontend/DESIGN.md` still has 0 errors.
