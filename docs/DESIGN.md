# Design principles

Read this before you change the frontend. The exact values live in the `:root` tokens at the top of `frontend/styles.css`. This file says what they are for.

## The look

A city-pop poster: a cream page framed like a print, a palette-knife painting of a ski slope, and the name in spaced capitals. It should feel like a printed object, not like an app dashboard.

- **Light only.** There is no dark mode.
- **No pink.** Accents come from the painting.
- **One sun, upper right.** Hard shadows fall down and to the left, with no blur.
- **Space separates things.** Try spacing before you add a rule, a box or a card.

## Color

- Navy ink on cream does the work. `--link` blue is for things you can press.
- The `--pc-*` accents are decoration: dots, bars, borders and small icons. Most are too light for text.
- Text needs a contrast of 4.5:1 or more on its own background. Large headings need 3:1.
- Color is never the only signal. A shaded line in the heat map also shows its level in words.
- Use a token. If none fits, add one to `:root` and say what it is for.

## Type

- Jost for headings and labels. Inter for body text and controls.
- Both fonts are served from this site. Never load a font from another host.

## Behavior

- A touch target is at least 44 px high.
- Every control works with the keyboard and has a visible focus ring.
- A new animation needs a `prefers-reduced-motion` rule.
- Check a change at 390 px and at 1280 px wide. Neither may scroll sideways.
- Opening the chat, the resume or the fit graph never leaves the page. Closing it returns to the same place.

## Words

- Short, plain sentences. Say what a button does.
- An error says what the visitor can do next. It never shows a technical message.

## Code

- No framework and no build step. The page is plain HTML, CSS and JavaScript.
- The security policy allows scripts, styles and fonts from this site only, so a library must be copied into `frontend/vendor/`.
