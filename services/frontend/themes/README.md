# Themes and festivals

A **theme** is the whole look: colours, type and art. Thar is the default; people switch in the user menu, under "Themes and festivals".
A **festival** or **month** is a visitor on top of any theme: one small drawing, a greeting, and optionally an accent colour.

## Add a theme

1. Colours: add a day and a night block to `tokens.css`, next to the others. This file is always loaded, so the page never flashes the wrong colours.
2. Art: make `<slug>/index.ts`, `<slug>/art.css` and `<slug>/art.js` (see `safar/`). `types.ts` lists what `art.js` returns. Everything here loads only when the theme is on.
3. Pictures go in `public/themes/<slug>/`. Fonts come from Fontsource packages, never from another site: the content policy blocks those.
4. Add one entry to `THEMES` in `index.ts`, and a 440 by 330 `picture.webp` for the picker.
5. Run the tests below.

The art follows four attributes on `<html>`: `data-dir` (theme), `data-mode` (`day`, `night`), `data-view` (`home`, `chat`) and `data-phase` (`idle`, `think`, `tool`, `write`).
Start every selector with `[data-dir=<slug>]` and give your own classes a prefix that Tailwind does not use.
Classes on the screen that you can style: `stage side side-art brand mark row me top scroll-y home sugs sug composer tog send dock user reply step calc`.
Motion must have a still version for people who ask for less motion.

## Add a festival or month

1. Add it to `../seasons/calendar.json`: name, region, greeting, dates (India time) and facts, each with a source. The same facts are what the AI is given, so check them.
2. Draw it in `../seasons/art/<id>.js`: 72 by 72, standing on the bottom edge.
3. Add one line to `ART` in `../seasons/index.ts`.

Dates are filled in year by year. Take them from Indian government holiday lists; many calendar sites shift dates to the visitor's own place.
Drawings show things people make, wear, cook or play. No deities, religious symbols, prayer, maps or flags.

To see one on any day: `/chat?festival=gangaur`, or `/chat?day=2027-04-10`.

## Tests

- `npm test` checks contrast, chart colours, dates, sources and that every theme and drawing is complete.
- `npm run build && npm run test:screens` opens every theme in a real browser, by day and night, on two phones, a phone held sideways, a tablet and a desktop. It sends a message and looks for errors, sideways scrolling, buttons too small to tap and art that hides the words and requests to other sites.
  Add `-- --only thar --festival onam --shots /tmp/shots` to try one and keep the pictures.
