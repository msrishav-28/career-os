# Accessibility — testing + auditing

CareerOS targets **WCAG 2.1 Level AA** on every dashboard surface.
This doc lists what we've built in, how to verify a new surface
before merging, and the failure modes to watch for.

## What's already wired in

Most of the load-bearing accessibility work is in the design system,
so most new UI gets it for free if it uses the primitives in
`frontend/components/ui/`.

### Color contrast

Every content text color on the dark background is at least
`text-white/60` (~9.8:1, AA pass). Decorative dividers and the version
footer are the only places below that. See
[VISUAL_DNA.md §1.1](VISUAL_DNA.md#11-color-palette) for the full
contrast table.

The body background is the obsidian color (`#050505`). Anything
lighter (`onyx`, glass surfaces) needs the **same** text contrast
because the user's eye adapts to the lightest surface in view.

### Focus management

- Global rule in `app/globals.css`: `*:focus-visible { outline: 2px solid var(--indigo-glow); outline-offset: 4px }`.
- The `<Modal>` primitive wraps `focus-trap-react`, sets initial focus on the X close button, restores focus to the trigger on close, and stops Tab from leaving the modal.
- Every form input has a `<label htmlFor>` pairing — no placeholder-as-label.
- Icon-only buttons (`<button aria-label="...">`) — required for nav rail, modal close, status toggles.

### Keyboard

- Esc closes any open modal (registered at document level in `Modal.tsx`).
- The messages page has documented shortcuts (`A` approve, `R` reject, `E` edit, `?` help) — the help modal is the template for any future shortcut surface.
- All interactive elements reachable via Tab; no keyboard traps outside the modal trap.
- Skip link at the top of `<body>`: `<a href="#main-content">Skip to main content</a>`.

### Motion

- `@media (prefers-reduced-motion: reduce)` strips animations + transitions site-wide.
- User-toggle override in Settings → Accessibility adds `.reduce-motion-override` to `<html>` for the same effect (good when the OS setting isn't honored, e.g. some embedded webviews).
- `framer-motion` animations also honor reduced-motion when wrapped in `<motion>` (its built-in).

### High contrast

User toggle adds `.high-contrast-mode` to `<html>`:

- Holographic cards: background opacity 95%, no backdrop blur, border at 40% white.
- Glass surfaces: opaque dark instead of translucent.

### Screen-reader announcements

Live-region pattern for transient status (used in `messages/page.tsx`):

```tsx
<span className="sr-only" aria-live="polite">{announcement}</span>
```

Use `aria-live="polite"` for non-urgent updates ("Message approved")
and `aria-live="assertive"` only for errors that interrupt flow.

## How to audit a new UI surface

Before merging a new page or significant UI change:

### 1. Keyboard-only walk

Unplug your mouse. Tab through every interactive element on the page:

- [ ] Focus ring is visible on every focusable element
- [ ] Tab order matches the visual reading order
- [ ] You can reach every action (no mouse-only buttons)
- [ ] Modals trap focus and restore on close
- [ ] Esc closes overlays

### 2. Screen reader check

VoiceOver (macOS), NVDA (Windows), or TalkBack (Android). Navigate
the page once with the screen reader on:

- [ ] Headings announce in the right hierarchy (`h1` then `h2`, no skips)
- [ ] Form inputs announce their label
- [ ] Buttons announce their purpose (icon-only buttons → `aria-label`)
- [ ] Modal opening announces its title (`aria-labelledby`)
- [ ] Live-region updates announce when they change
- [ ] No "graphic" or "image" announcements for decorative SVGs (add `aria-hidden="true"`)

### 3. Contrast check

Pick the smallest text on the surface. In Chrome DevTools, hover the
element in the Elements panel — the color picker shows the contrast
ratio against the computed background. Should be ≥4.5:1 for normal
text, ≥3.0:1 for text 18pt+ or 14pt+ bold.

For batch auditing, install the [axe DevTools extension](https://www.deque.com/axe/devtools/)
and run it on each page. It catches contrast, missing labels,
incorrect ARIA, and a lot more.

### 4. Reduced motion

In Chrome DevTools: Cmd+Shift+P → "Emulate prefers-reduced-motion".
The page should still be usable — every animated transition should
either disappear instantly or shorten dramatically. The
`animate-shimmer-slide` and `animate-pulse-glow` are heavy animations
to spot-check first.

### 5. Zoom

The page should be usable at 200% zoom without horizontal scroll. The
dashboard rail (`64px` wide) is fixed but the main content reflows.

## Failure modes to watch for

| Symptom | Common cause |
| --- | --- |
| Focus ring missing | Custom button that didn't reset `:focus` to use `:focus-visible` |
| Modal doesn't trap focus | Inline-rendered overlay div instead of `<Modal>` primitive |
| Keyboard shortcuts fire while typing | Missing `if (e.target instanceof HTMLInputElement) return` guard |
| Screen reader silent on dynamic content | Forgot the `aria-live` region |
| Contrast fails on labels | Used `text-white/40` where content lives (`/60` minimum) |
| Page jumps during load | Skeleton doesn't match content footprint |
| Reduced motion still has motion | Used a CSS animation property directly instead of Tailwind's `animate-*` or framer-motion |

## Tools

| Tool | What for |
| --- | --- |
| Chrome DevTools — Lighthouse | Quick a11y score (catches ~50% of issues) |
| axe DevTools extension | Better automated checks than Lighthouse |
| Color contrast eyedropper | Inline contrast verification |
| NVDA / VoiceOver | Real screen reader walkthrough |
| Keyboard-only navigation | The most important test — unplug the mouse |

## What's *not* covered

These are known gaps to address in future work, not blockers for the
current scope:

- No high-contrast Windows mode integration (`forced-colors` media query — TODO).
- No language attribute on dynamically loaded content (the app is English-only today).
- Long-form content surfaces don't yet have reading-level optimization (no copy long enough to matter yet).
- No automated a11y test in CI (axe + Playwright is the right answer; it's a Phase-5+ item).

## References

- [WCAG 2.1 at a glance](https://www.w3.org/WAI/standards-guidelines/wcag/glance/)
- [WAI-ARIA Authoring Practices](https://www.w3.org/WAI/ARIA/apg/)
- [Inclusive Components](https://inclusive-components.design/) — Heydon Pickering's pattern library, our north star for primitive design
- [VISUAL_DNA.md §5](VISUAL_DNA.md#5-accessibility--non-negotiables) — the design-system contract
