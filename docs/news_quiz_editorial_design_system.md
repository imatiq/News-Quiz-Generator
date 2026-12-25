---
name: "News Quiz Editorial"
description: "An editorial news and quiz publication system built on crisp white surfaces, deep purple accents, classic serif-humanist typography, and full dark mode support."
---

## Overview

News Quiz Editorial transforms a daily news-reading and RAG-powered quiz companion into a credible, print-inspired digital broadsheet. Built for curious readers who want to read the day's reporting, test their recall with daily quizzes, and interrogate headlines with source-backed Q&A, the aesthetic balances authoritative newspaper hierarchy with clean, approachable interactive modules. The interface operates on crisp white (`#FFFFFF`) surfaces in light mode by default, with a matching deep plum-charcoal (`#161219`) dark mode toggleable from the edition bar, avoiding heavy shadows or SaaS dashboard chrome in favor of crisp hairline rules and clear typographic contrast.

## Colors

The palette pairs a crisp white (`#FFFFFF`) page and card surface with a deep editorial purple (`#500088` / `#6B21A8`) for primary actions and active masthead states, and a warm ochre-amber (`#9B4500`) secondary accent for quiz highlights and edition badges. In dark mode, deep neutral-plum surfaces (`#161219` / `#1F1A22`) pair with luminous lavender-purple (`#DFB7FF`) primary accents and warm amber (`#FFB68E`) secondary highlights.

- **Primary:** Deep purple (`#500088` light / `#DFB7FF` dark) anchors primary CTAs, active navigation indicators, and interactive quiz triggers.
- **Secondary:** Warm ochre (`#9B4500` light / `#FFB68E` dark) highlights editorial callouts, quiz streaks, and category badges without overwhelming body copy.
- **Surfaces & Borders:** Crisp white (`#FFFFFF`) and subtle neutral-tinted (`#F8F5FA`) tiers in light mode, or deep plum-charcoal (`#161219` / `#1F1A22`) tiers in dark mode, separated by `1px` `outline-variant` hairline rules.

```yaml
colors:
  light:
    primary: "#500088"
    on-primary: "#FFFFFF"
    primary-container: "#6B21A8"
    on-primary-container: "#D7A8FF"
    secondary: "#9B4500"
    on-secondary: "#FFFFFF"
    secondary-container: "#FD8A42"
    on-secondary-container: "#682C00"
    tertiary: "#4E2D00"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#6D4100"
    on-tertiary-container: "#EEAF68"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#FFFFFF"
    on-background: "#1F1A22"
    surface: "#FFFFFF"
    surface-dim: "#E1D7E2"
    surface-bright: "#FFFFFF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F8F5FA"
    surface-container: "#F3EEF6"
    surface-container-high: "#EDE6F1"
    surface-container-highest: "#E7DFEC"
    on-surface: "#1F1A22"
    surface-variant: "#EBDEF1"
    on-surface-variant: "#4C4452"
    outline: "#7E7383"
    outline-variant: "#CFC2D4"
    inverse-surface: "#342E37"
    inverse-on-surface: "#F8EDF9"
    inverse-primary: "#DFB7FF"
    shadow: "#000000"
    scrim: "#000000"
  dark:
    primary: "#DFB7FF"
    on-primary: "#4A007F"
    primary-container: "#6B21A8"
    on-primary-container: "#D7A8FF"
    secondary: "#FFB68E"
    on-secondary: "#532200"
    secondary-container: "#AB4C00"
    on-secondary-container: "#FFE2D5"
    tertiary: "#FABA72"
    on-tertiary: "#482900"
    tertiary-container: "#6D4100"
    on-tertiary-container: "#EEAF68"
    error: "#FFB4AB"
    on-error: "#690005"
    error-container: "#93000A"
    on-error-container: "#FFDAD6"
    background: "#161219"
    on-background: "#E9DFEB"
    surface: "#161219"
    surface-dim: "#161219"
    surface-bright: "#3D3740"
    surface-container-lowest: "#110C14"
    surface-container-low: "#1F1A22"
    surface-container: "#231E26"
    surface-container-high: "#2D2831"
    surface-container-highest: "#38333C"
    on-surface: "#E9DFEB"
    surface-variant: "#4C4452"
    on-surface-variant: "#CFC2D4"
    outline: "#988D9E"
    outline-variant: "#4C4452"
    inverse-surface: "#E9DFEB"
    inverse-on-surface: "#342E37"
    inverse-primary: "#803ABD"
    shadow: "#000000"
    scrim: "#000000"
```

## Typography

This system pairs **Crimson Pro** for masthead and article headlines with **Recursive** for clean, legible body copy and **Spline Sans Mono** for dates, quiz scores, and source citations.

```yaml
typography:
  display-lg:
    fontFamily: "Crimson Pro"
    fontSize: 44px
    fontWeight: 700
    lineHeight: 48px
    letterSpacing: -0.75px
  display-lg-mobile:
    fontFamily: "Crimson Pro"
    fontSize: 32px
    fontWeight: 700
    lineHeight: 36px
    letterSpacing: -0.5px
  headline-lg:
    fontFamily: "Crimson Pro"
    fontSize: 34px
    fontWeight: 700
    lineHeight: 40px
    letterSpacing: -0.5px
  headline-lg-mobile:
    fontFamily: "Crimson Pro"
    fontSize: 26px
    fontWeight: 700
    lineHeight: 32px
    letterSpacing: -0.25px
  headline-md:
    fontFamily: "Crimson Pro"
    fontSize: 26px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.25px
  headline-sm:
    fontFamily: "Crimson Pro"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: -0.15px
  title-lg:
    fontFamily: "Recursive"
    fontSize: 18px
    fontWeight: 600
    lineHeight: 24px
    letterSpacing: 0px
  title-md:
    fontFamily: "Recursive"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Recursive"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0px
  body-md:
    fontFamily: "Recursive"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Recursive"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Recursive"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.25px
  label-sm:
    fontFamily: "Spline Sans Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.4px
```

## Layout & Spacing

The desktop layout uses a **12-column broadsheet grid** constrained to a `1280px` max-width container with `24px` page margins and `24px` column gutters. Above the fold, a full-width publication masthead and category strip sit over a 3-column front-page grid: lead editorial story on the left, Today's Quiz edition feature in the center, and Ask the News + Score Digest on the right, followed by a structured lower article feed.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 24px
```

## Elevation & Depth

Hierarchy is achieved through **Subtle Magazine Cards** and **tonal paper layering** rather than drop shadows. Primary article cards and interactive modules sit on crisp `surface-container-lowest` (`#FFFFFF`) or `surface-container-low` (`#F1F4F3`) surfaces framed by `1px` `outline-variant` (`#BEC9C8`) hairline borders. Zero drop shadows are used across cards, navigation, or inputs.

## Shapes

Corners are restrained (`6px`–`8px`) to preserve editorial crispness while keeping interactive quiz buttons and search inputs approachable. Category tags and prompt chips use `9999px` pill geometry.

```yaml
rounded:
  sm: 4px
  DEFAULT: 6px
  md: 8px
  lg: 12px
  full: 9999px
```

## Motion & Micro-interaction

Motion is crisp and editorial. Hover states on article links, category filters, and quiz buttons respond in `100ms` with subtle color or border shifts. Nothing bounces, loops, or animates layout geometry.

```yaml
motion:
  state-change:
    duration: 100ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
```

## Voice & Content Strategy

- **Tone of voice:** Authoritative, concise, and journalistic — like a morning briefing editor. Avoids SaaS buzzwords or chatty filler.
- **Capitalisation:** Sentence case for headlines, quiz questions, and button labels; uppercase monospace for edition dates and category eyebrows only when paired with a hairline rule.
- **Button and action labels:** Action-oriented verbs (`Start today's quiz`, `Ask the news`, `Read full story`, `View quiz report`).
- **Numbers, dates, and units:** Tabular monospace (`16 Dec 2026`, `70% avg`, `6 questions`) for consistent vertical scanning.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Searchbar** → `@components/searchbar.html` — `searchbar-standard`, `searchbar-with-suggestions`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
