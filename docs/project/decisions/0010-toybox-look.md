# 10. The toybox look

- **Status:** Accepted. Replaces the **Design** half of [ADR 0007](0007-frontend.md); its **Tooling** half still stands.
- **Date:** 2026-12-24

## Context

The first design was a dark steel vault with gold stencil lettering. It worked, but Somen found it old-fashioned, and looking closely at it showed real problems:

- On a phone, the vault code box was about 1,300 pixels down the page, so players had to scroll to guess.
- "Your job tonight" vanished after the first message.
- Being caught didn't say why, and winning didn't say what had worked, in a game meant to teach exactly that.
- Gus, the main character, was a letter "G" in a circle.

Somen asked for something modern and fun, with light and dark themes.

## Decision

- **A toybox look.** Bright colours, chunky pressable buttons, and Gus drawn as a toy guard whose face, room and posture show his suspicion. The details are in the [design system](../design.md).
- **Light and dark themes,** following the device until the player chooses. Both are lists of the same colour names, switched by `data-theme` on the page. A short script in `index.html` sets it before anything is drawn, so the wrong theme never flashes up.
- **The end screens teach.** Winning gives the level's trick card: what worked and what it's called in real AI systems. Being caught lists the lines that raised suspicion.
- **A score.** Fewer messages is better. The server counts it from the attempts it already stores, so there's no new table, and nothing the browser says can change it.
- **The trick card is only sent once the level is won,** so it can't be read early in the browser's developer tools. The repository is public, so it's a courtesy, not a secret.
- **Two new typefaces,** Bagel Fat One and Gabarito, self-hosted through Fontsource. They replace the two old ones.
- **Ordinary CSS files for the drawings and pages** (`gus.css`, `home.css`, `level.css`, `endings.css`), using the tokens in `index.css`. Tailwind stays for the tokens, the reset and small utilities. Dozens of moving parts are easier to read as named rules than as long lists of utility classes.
- **No animation or sound library.** The browser's own features do it: CSS animation, view transitions (one page turning into the next) and Web Audio.

### Rejected

- **Other directions,** shown as mock-ups before any game code was written.
- **A calmer toybox,** with more white space and fewer colours. Somen tried it side by side and the mix lost the fun.
- **An animation library** such as Motion. Nothing here needs one, and it would be more to download.
- **Recorded sounds.** They would add files and licences for five short noises.
- **Sound on by default.** Browsers block it, and it's rude in an office.

## Consequences

- Every screen must be checked in both themes, on a phone and a laptop.
- Gus is code, not a picture. He's sharp at any size and can be animated, but a new expression means editing SVG paths.
- Browsers without view transitions swap pages with no glide. Nothing else changes.
- A best score belongs to an anonymous browser session. Clearing the browser's data loses it, until accounts arrive in Phase 7.
- The trick card describes the level's weak point, not what this player typed, so it can miss an unusual win.
