---
name: Dive Diary
description: A personal dive logbook. Light, modern and minimal: white cards on a pale-blue ground, sky-blue primary, one coral-orange accent.
colors:
  bg: "#f3f9fe"
  card: "#ffffff"
  sky-50: "#f0f9ff"
  sky-100: "#e0f2fe"
  sky-200: "#bae6fd"
  primary: "#0ea5e9"
  primary-strong: "#0369a1"
  ink: "#0b2a42"
  ink-2: "#33536b"
  muted: "#55708a"
  border: "#d9eaf6"
  accent: "#ea580c"
  accent-strong: "#c2410c"
  accent-soft: "#fff1e7"
  map-water: "#dff1fc"
  map-shallow: "#ecf7fe"
  map-coast: "#a9d6f0"
typography:
  display:
    fontFamily: "Plus Jakarta Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "clamp(1.9rem, 4.4vw, 2.75rem)"
    fontWeight: 700
    lineHeight: 1.12
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Plus Jakarta Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.05rem"
    fontWeight: 700
    lineHeight: 1.3
  body:
    fontFamily: "Plus Jakarta Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: "Plus Jakarta Sans, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.82rem"
    fontWeight: 600
    lineHeight: 1.4
  code:
    fontFamily: "ui-monospace, SF Mono, Menlo, Consolas, monospace"
    fontSize: "0.84em"
    fontWeight: 400
    lineHeight: 1.7
rounded:
  card: "16px"
  small: "10px"
  control: "12px"
  pill: "999px"
spacing:
  page-max: "1160px"
  page-pad: "clamp(1rem, 3.4vw, 2rem)"
  gap: "1.25rem"
  card-pad: "1.25rem"
---

# Dive Diary design

The look is **modern and minimal: light blue and white, one accent colour and a clear structure.** It avoids dark grounds, serif or monospace type, duotone photographs and chart-frame decoration.

All tokens are CSS custom properties in `:root` of `public/css/app.css`. The map's colours are the `INK` object at the top of `public/js/chart.js`.

## Colour

- **Ground** `bg` is a very pale blue; every surface that holds content is a white `card` with a `border` hairline and a soft shadow.
- **Sky blue** carries identity and interaction: `primary` for fills (map pins, bars, the logo), `primary-strong` for links and text on white (5.9:1), `sky-100` for icon tiles, date blocks and the active nav item.
- **Coral-orange accent** is used sparingly and only for: rating stars, the selected or hovered map pin, the active filter chip, the "Sample" badge and "seen on N dives" counts. Use `accent-strong` for accent text (5.2:1 on white), `accent` for fills.
- Text is `ink` for headings and values, `ink-2` for body copy, `muted` for labels and secondary lines. All meet 4.5:1 on white and on `bg`.

## Type

One family, Plus Jakarta Sans (variable, self-hosted in `public/fonts`). The only exception is the system monospace stack for code samples on the "How entries are made" page. Hierarchy comes from weight and size, not from a second typeface. Numbers use `font-variant-numeric: tabular-nums`; units sit in a smaller muted `.u` span. No uppercase labels, no letter-spaced captions.

## Structure

- **Navigation.** Five sections: Overview, Dives, Species, Sites, Stats. A sticky top bar on desktop; below 720px the same five links become a bottom tab bar with icons and labels. Detail pages start with a "back to list" link.
- **Page pattern.** Title and one-line summary, then a row of stat tiles, then cards. Lists (dives, sites) are rows inside one card; each row is a single link with a 44px minimum height.
- **Overview.** Stat tiles, then the map beside the five latest dives, then recently seen species.
- **Dive page.** Title, date, site and rating; four key figures as tiles (depth, time, water, visibility); notes, photos, species and depth profile in the main column; location map and detail lists in the side column.
- **Filtering.** Dives: search plus year chips. Species: search plus group chips. Both show an empty state with a way out. The owner never fills in a form to add data; these are the only inputs on the site.

## Components

- **Card**: white, 16px radius, 1px `border`, soft shadow. Header row with a bold title and an optional "All …" link.
- **Stat tile**: icon in a `sky-100` square, small label, large tabular value, optional one-line note. Linked tiles lift 1px on hover.
- **Dive row**: date block, title and place, key figures, rating, chevron.
- **Chip**: pill, white with a border; pressed state is `accent-soft` with an `accent` border.
- **Map**: pale water, white land with a thin coast line, round blue pins with white rings, white pill labels placed where they fit. A plain wheel scrolls the page; pinch or ctrl/cmd-wheel zooms, as do the buttons.
- **Photographs** are shown in colour, cropped to 4:3 tiles, and open uncropped in the lightbox.
- **Icons** are inline SVG in one 1.75px round stroke (Lucide style). No emoji.

## Motion

Short and functional: 180ms colour and border transitions, a 450ms fade-in for the map, a 200ms cross-fade between pages. Everything is disabled under `prefers-reduced-motion`.

## Do and don't

- Do keep one accent. A second accent colour or a gradient is out.
- Do keep touch targets at 44px and visible focus rings.
- Do keep sample data labelled.
- Don't add decoration that carries no information.
