# Figma prototype · how to build it in ~20 minutes

The final product is the **TapAid mobile app** (iOS + Android). Make the Figma frames **iPhone 14/15 (390 × 844)**.
Ready-made screens of the real app are in `docs/screenshots/mobile/`:
`01_sign_in`, `02_queue`, `03_queue_scrolled`, `04_change_label`, `05_decided`.

Quickest route: create 5 iPhone frames, drop one screenshot into each, then rebuild the header, the chips and
the buttons as real layers/components on top (so they are editable and clickable), and wire the clicks (section 3).
Alternative: the **html.to.design** plugin can import the web version of the same screen as editable layers
(set its viewport to Mobile 390).

## 1. Import the screens (editable layers, not pictures)
1. Open Figma → New design file → name it **TapAid · Final prototype**.
2. Plugins → search **html.to.design** → Run → paste a URL → Import. Do it for:
   | Frame name | URL | Viewport |
   |---|---|---|
   | 01 Sign in | `https://YOUR-APP.onrender.com/` (logged out) | Desktop 1280 |
   | 02 Queue | `https://YOUR-APP.onrender.com/` after sign-in and 3 sample alerts (use the plugin's Chrome extension for logged-in pages) | Desktop 1280 |
   | 03 Monitoring board | `https://YOUR-APP.onrender.com/monitor` | Desktop 1280 |
   | 04 Queue · mobile | same as 02 | Mobile 390 |
   If the plugin can't reach a page, drag the PNGs from `docs/screenshots/` in instead.
3. Duplicate **02 Queue** into two more frames and edit them by hand:
   - **02b Changing label**: open the "Needs check" dropdown on the fall card.
   - **02c Decided**: move the fall card to "Decided" with "Approved · 21:41".

## 2. Design tokens (match the code)
| Token | Value | Used for |
|---|---|---|
| Navy | `#1F3F73` | header, primary buttons |
| Red | `#C62828` | Urgent chip, emergency banner, worrying KPI |
| Amber | `#B26A00` | Needs check |
| Green | `#2E7D6B` | Likely false alarm, OK KPI |
| Background | `#F4F6FA` | page |
| Muted text | `#5B6472` | meta lines |
| Font | Inter / system-ui, 15–18 px body, 52 px KPI values | |
Make **Card**, **Chip** (3 variants) and **Button** (primary / ghost) components.

## 3. Prototype connections (Prototype tab)
| From | Trigger | To | Animation |
|---|---|---|---|
| 01 "Sign in" button | On click | 02 Queue | Dissolve 200 ms |
| 02 "Real fall" | On click | 02 Queue (new card on top) | Smart animate |
| 02 Queue | On drag (scroll) | 03 Queue scrolled | Set overflow scrolling = vertical instead |
| 02 "Approve" on fall card | On click | 05 Decided | Smart animate |
| 02 "Change label" | On click | 04 Change label | Instant |
| 04 "Needs check" | On click | 05 Decided | Smart animate |
| 04 "Cancel" | On click | 02 Queue | Instant |
| 05 "Needs decision" tab | On click | 02 Queue | Instant |
| "Open the monitoring board" | On click | Monitoring frame (import `docs/screenshots/03_monitor.png`) | Dissolve |
In Prototype settings choose device **iPhone 14** and set **01 Sign in** as the flow starting point (name the flow "Caregiver handles a fall").

## 4. Share
Share → "Anyone with the link" → **can view** → Copy link. Open it in a private window to check, then paste it
into the README and the Canvas notes.
