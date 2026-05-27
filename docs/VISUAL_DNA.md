# Visual DNA — design-system reference

> **For UI work**: this is the source of truth. Build everything new
> from these tokens + primitives. If the primitive you need doesn't
> exist, add it here first.

CareerOS is **"Quantum Architect"** — a dark, terminal-adjacent
dashboard for AI agents. Glassmorphism on near-black, indigo +
signal-green accents, monospace for status text, custom display
type (Unbounded) for titles, professional sans (Inter) for body.

The aesthetic only works when applied **consistently**. The Phase-3
contrast audit lifted every secondary text to WCAG-AA on purpose —
keep that bar. If you find yourself reaching for `text-white/30` on
a content surface, you're regressing.

---

## 1. Tokens

All tokens live in two places: `frontend/tailwind.config.ts`
(`theme.extend`) and `frontend/app/globals.css` (CSS custom
properties + global utilities). Don't hardcode hex values in
components — extend the config.

### 1.1 Color palette

#### Surfaces

| Token | Hex | Tailwind | When |
| --- | --- | --- | --- |
| `obsidian` | `#050505` | `bg-obsidian` | Page background |
| `onyx` | `#0A0A0A` | `bg-onyx` | Holographic-card body, nav rail, status bar |
| `slate` | `#1E1E1E` | `bg-slate` | Elevated surfaces (modals on backdrop) — rare |
| `void` | `#000000` | `bg-void` | Backdrop overlay base |
| `glass-ultra-light` | `rgba(255,255,255,0.02)` | `glass-ultra-light` | Inactive list rows |
| `glass-light` | `rgba(255,255,255,0.05)` | `glass-light` | Form inputs, sub-cards |
| `glass-medium` | `rgba(255,255,255,0.10)` | `glass-medium` | Hover states, kbd chips |
| `glass-heavy` | `rgba(255,255,255,0.15)` | `glass-heavy` | Active selection |

#### Brand + accents

| Token | Hex | Tailwind | Use for |
| --- | --- | --- | --- |
| `indigo-glow` | `#6366f1` | `text-indigo-glow` `bg-indigo-glow` | **Primary action** — submit buttons, active nav, focus rings |
| `indigo-500` | `#6366f1` | same | Same as glow — alias |
| `indigo-600` | `#4f46e5` | `bg-indigo-600` | Pressed/dark variant |
| `teal-400` | `#2dd4bf` | `text-teal-400` | Secondary CTA, "request access" links, research areas |
| `signal-green` | `#10b981` | `text-signal-green` | Healthy status, success badges, terminal text |
| `warning-amber` | `#f59e0b` | `text-warning-amber` | Paused state, warnings |
| `alert-red` | `#dc2626` | `text-alert-red` | Errors, destructive actions, "Sign out other devices" |
| `info-blue` | `#3b82f6` | `text-info-blue` | Informational, discovered status |
| `neutral-grey` | `#6b7280` | `text-neutral-grey` | Inactive icons |

#### Text on dark — contrast hierarchy

| Class | Opacity | Contrast ratio (on `#050505`) | Use |
| --- | --- | --- | --- |
| `text-white` | 100% | 19.6:1 | Primary content, headings, key data |
| `text-white/80` | 80% | 14.5:1 | Body copy |
| `text-white/60` | 60% | 9.8:1 | Secondary copy, labels (**AA pass**) |
| `text-white/40` | 40% | 6.0:1 | Decorative dividers — **not content** |
| `text-white/30` | 30% | 4.4:1 | Decorative only — fails AA for content |
| `text-white/20` | 20% | 2.7:1 | Inactive/skeleton — fails AA, decoration only |

**Rule**: if it's text a user reads to make a decision, ≥`/60`. If
it's a placeholder mid-fetch or a divider line, lower is fine.

### 1.2 Typography

Fonts loaded via `next/font/google` in `app/layout.tsx` so they're
preloaded and self-hosted:

| Variable | Font | Weight | Use |
| --- | --- | --- | --- |
| `--font-unbounded` | Unbounded | 700, 800 | Display headings, brand wordmark |
| `--font-satoshi` | Inter (proxy) | 400, 500, 600 | Body, form labels, buttons |
| `--font-mono` | JetBrains Mono | 400, 500 | Terminal text, status labels, system data, kbd |

Tailwind classes: `font-unbounded`, `font-satoshi`, `font-mono`.

Type scale (in practice):

| Class | Size / line-height | Use |
| --- | --- | --- |
| `text-4xl sm:text-5xl font-unbounded` | 36/40 → 48/52 | Marketing hero (`CareerOS` logo) |
| `text-3xl font-unbounded` | 30/36 | Page titles ("Settings") |
| `text-2xl font-unbounded` | 24/32 | Section titles, pipeline counters |
| `text-xl font-bold` | 20/28 | Card titles, modal titles |
| `text-sm font-satoshi` | 14/20 | Body copy, primary readable text |
| `text-xs font-mono uppercase tracking-wider` | 12/16 | Labels, status text, footer |
| `text-[10px] font-mono uppercase tracking-widest` | 10/14 | Tiny labels, version tag, breadcrumb |

### 1.3 Spacing + radii + shadows

- **Spacing scale** is Tailwind default + custom shorthand in `tailwind.config.ts::spacing` (`0..32`). Don't introduce arbitrary `p-[13px]` — use the scale.
- **Radii**: `rounded` (4px) for chips, `rounded-lg` (8px) for buttons + inputs, `rounded-xl` (12px) for cards via `.holographic-card`. Never `rounded-full` except `StatusDot` and `Magnetic`'s ripple.
- **Shadows**: only the holographic-card uses heavy shadow. Everything else is borderless or `border-white/10`. The indigo glow at `0 0 50px -12px rgba(99,102,241,0.3)` is the design's signature — preserve it.

### 1.4 Motion

Defined in `tailwind.config.ts::keyframes` + `globals.css`. Reduced motion is honored via `prefers-reduced-motion` **and** the user-toggled `.reduce-motion-override` class on `<html>`.

| Animation | Class | Duration | Use |
| --- | --- | --- | --- |
| `pulse-glow` | `animate-pulse-glow` | 2s loop | StatusDot active state |
| `shimmer` | `animate-shimmer` | 3s loop | Primary button gleam |
| `shimmer-slide` | `animate-shimmer-slide` | 2s loop | Skeleton loaders |
| `fade-in-up` | `animate-fade-in-up` | 0.6s once | Page enter |
| `ripple` | `animate-ripple` | 0.6s once | Magnetic click effect |
| `glitch` | `animate-glitch` | 0.3s loop | Error states — sparingly |

Page-level entrance uses `framer-motion` for orchestration (staggered fades) but per-element transitions should prefer Tailwind animations.

### 1.5 Background grid

`body` ships with a 20px grid via two crossed linear gradients at 3% opacity, with a slow `grid-pulse` breathing animation. This is the floor of the design — never put a card flush against the page background; always sit on `obsidian` or inside a `holographic-card`.

---

## 2. The holographic card

The single most-used surface. Defined in `globals.css::.holographic-card`:

```
background: rgba(10, 10, 10, 0.6)
backdrop-filter: blur(24px) saturate(180%)
border-radius: 12px
border: 1px solid rgba(255, 255, 255, 0.1)
box-shadow: 0 0 50px -12px rgba(99,102,241,0.3),
            inset 0 1px 1px rgba(255,255,255,0.1)
+ top edge highlight via ::before pseudo-element
+ hover: -2px translate + brighter indigo glow
```

Use the `HolographicCard` React component, **not** the class directly, so you get the consistent `p-6` default + accept `className` for overrides.

```tsx
<HolographicCard className="p-8 max-w-md">
  <h2 className="text-xl font-bold mb-4">Title</h2>
  ...
</HolographicCard>
```

**Anti-patterns**:

- Don't nest holographic cards. Use `glass-light` for sub-surfaces.
- Don't override the border to a brighter color except on `:hover` (handled).
- Don't remove the top edge highlight — it's the cue that this is a "panel" not a "block".

---

## 3. Component primitives

All live in `frontend/components/ui/`. Import from there, not from anywhere else.

### 3.1 `<Button>` — `components/ui/Button.tsx`

Three variants. Magnetic hover effect enabled by default; pass `magnetic={false}` for buttons inside modals (focus trap + magnetic don't compose well).

| Variant | Use | Looks like |
| --- | --- | --- |
| `primary` | Confirm action, primary CTA, form submit | Indigo gradient, shimmer overlay, shadow glow |
| `ghost` | Secondary action, cancel, "back" | Transparent, white/20 border, indigo on hover |
| `danger` | Destructive ("Sign out other devices", "Reject") | Transparent, red border, red text, red on hover |

```tsx
<Button variant="primary" onClick={handleSubmit}>SAVE</Button>
<Button variant="ghost" magnetic={false} onClick={onClose}>Cancel</Button>
<Button variant="danger" onClick={onDelete}>Delete</Button>
```

**Rules**:

- Button text is `uppercase tracking-wider` already — don't double-uppercase.
- Loading state: replace children with a flex row of a spinner + text. Pattern in `app/login/page.tsx::handlePasswordLogin`.
- Disabled buttons set `disabled` — don't dim them via class.
- Icon + text: pass both as children, the wrapper handles `gap-2`.

### 3.2 `<GlassInput>` and `<TerminalInput>` — `components/ui/Inputs.tsx`

| Component | Use |
| --- | --- |
| `GlassInput` | Default form input. White/5 bg, white/10 border, focus → indigo-glow. |
| `TerminalInput` | Terminal-style green-on-black for `>` command surfaces (e.g. Command Center). |

```tsx
<label htmlFor="name" className="block text-xs font-mono text-white/60 mb-2 uppercase tracking-wider">
  Name
</label>
<GlassInput id="name" value={name} onChange={(e) => setName(e.target.value)} />
```

**Rules**:

- Always pair with a `<label htmlFor>` for a11y. The label uses the mono-uppercase style above.
- Placeholder text: `text-white/40` is the input's default — that's fine for placeholders specifically (it's not content).
- Validation errors live below the input as `text-sm text-alert-red font-mono`.

### 3.3 `<Modal>` — `components/ui/Modal.tsx`

The only modal pattern. Wraps `focus-trap-react` and adds `role="dialog"` + `aria-modal="true"` + `aria-labelledby` + Escape-to-close + click-outside-to-close + body scroll lock + focus restoration. Use this for every overlay.

```tsx
<Modal open={open} onClose={() => setOpen(false)} title="Add target" description="Optional one-line">
  <div className="space-y-4">
    ...
    <Button variant="primary" className="w-full">Submit</Button>
  </div>
</Modal>
```

Props:

| Prop | Type | Default | When |
| --- | --- | --- | --- |
| `open` | `boolean` | — | Source of truth from parent state |
| `onClose` | `() => void` | — | Called on backdrop click, Esc, X button |
| `title` | `string` | — | Used in `aria-labelledby` |
| `description` | `string?` | — | Used in `aria-describedby` |
| `maxWidthClassName` | `string` | `max-w-md` | Tailwind width — `max-w-lg`/`max-w-xl` for wider forms |
| `hideHeader` | `boolean` | `false` | Custom title bar — skip the default X button row |

**Anti-patterns**:

- Don't inline-render a `<div className="fixed inset-0 bg-black/80...">` overlay. Always use `<Modal>` so focus management is consistent.
- Don't autofocus a button or input *inside* the modal manually — the focus trap handles `initialFocus` (defaults to the X close button).
- Don't conditionally render the Modal as `{open && <Modal ...>}`. Render it always; let the internal `<AnimatePresence>` handle exit animations.

### 3.4 `<SkeletonCard>` and `<SkeletonLine>` — in `DesignSystem.tsx`

Loading placeholders. Match the layout footprint of the eventual content so the page doesn't jump on hydrate.

```tsx
if (loading) {
  return (
    <div className="grid grid-cols-3 gap-6">
      {Array.from({ length: 3 }).map((_, i) => <SkeletonCard key={i} lines={4} />)}
    </div>
  )
}
```

### 3.5 `<EmptyState>` — in `DesignSystem.tsx`

Use whenever a list comes back empty. Always provide a `title` and `subtitle`.

```tsx
{filteredContacts.length === 0 && (
  <EmptyState
    icon={<Users size={40} />}
    title="No contacts yet"
    subtitle="Hit 'Add target' to start your pipeline."
  />
)}
```

### 3.6 `<StatusDot>` — in `DesignSystem.tsx`

A 2-color pulsing dot. Used in the status bar, the campaign cards, the dashboard health badges.

```tsx
<StatusDot status="healthy" size="sm" />
```

| `status` | Color | When |
| --- | --- | --- |
| `healthy` | signal-green | All clear |
| `warning` | warning-amber | Paused, degraded |
| `error` | alert-red | Failed |
| `inactive` | neutral-grey | No data, dormant |

### 3.7 `<SystemAlert>` — in `DesignSystem.tsx`

Inline modal-style error/warning/info popup. Use sparingly — prefer toasts for transient feedback. Use `SystemAlert` when the user **must acknowledge**.

### 3.8 `<AnalysisLoader>` — in `DesignSystem.tsx`

Terminal-style step-by-step loader for long-running operations (resume parsing, discovery). Pass an array of step strings; advances one step every 800ms.

```tsx
<AnalysisLoader steps={[
  '> Parsing resume...',
  '> Extracting skills...',
  '> Matching to opportunities...',
  '> Done.',
]} />
```

### 3.9 `<AmbientLight>` and `<LensCursor>`

Decorative — use only on landing / auth pages, not in the dashboard (they'd compete with content). `AmbientLight` renders a slow-rotating indigo radial gradient behind the content; `LensCursor` swaps the OS cursor for a custom lens-style cursor on desktop.

### 3.10 `<Magnetic>`

Wraps a child element with cursor-following micro-movement on hover. The default `<Button>` includes this. Use it directly when you want the effect on a non-button (e.g. a clickable card).

---

## 4. Layouts

### 4.1 Dashboard grid

`app/dashboard/layout.tsx` defines the canonical chrome:

```
┌──────┬─────────────────────────────────────────┐
│  R   │  ─── status bar (56px) ───              │
│  a   ├─────────────────────────────────────────┤
│  i   │                                         │
│  l   │  main content (children)                │
│  64  │                                         │
└──────┴─────────────────────────────────────────┘
```

- **Left rail** is 64px wide, holds the icon nav. Active item has indigo-glow icon + `bg-indigo-glow/10`.
- **Status bar** is 56px tall, shows system status + per-device health badges + date + user email.
- **Main content** scrolls; the chrome stays fixed.

### 4.2 Form layout convention

```tsx
<div className="space-y-4">
  <div>
    <label htmlFor="x" className="text-xs font-mono text-white/60 mb-2 block uppercase tracking-wider">
      Field name
    </label>
    <GlassInput id="x" ... />
  </div>
  ...
  <Button variant="primary" className="w-full mt-4">Submit</Button>
</div>
```

The label-on-top / input-below / `space-y-4` rhythm is the design's default. Don't use placeholder-as-label.

---

## 5. Accessibility — non-negotiables

These are tested and load-bearing. Don't ship a UI change that breaks them.

| Concern | What we do |
| --- | --- |
| Server-side route protection | `frontend/middleware.ts` redirects unauth users before any page renders |
| WCAG-AA contrast | All content text ≥ `text-white/60` on dark backgrounds (4.5:1 minimum) |
| Focus visible | Global rule: `*:focus-visible { outline: 2px solid indigo-glow; outline-offset: 4px }` |
| Focus trap | `<Modal>` wraps `focus-trap-react`; tabbing inside a modal stays inside |
| Focus restoration | `<Modal>` restores focus to the trigger on close |
| Keyboard close | Esc closes any modal |
| Reduced motion | `@media (prefers-reduced-motion: reduce)` strips animations; `.reduce-motion-override` user toggle in Settings does the same |
| High contrast | `.high-contrast-mode` user toggle increases card opacity to 95% + drops the backdrop blur |
| Skip link | `<a href="#main-content">` at the top of `<body>` |
| Screen-reader announcements | Use `aria-live="polite"` regions for transient status (see `messages/page.tsx::announcement`) |
| Modal semantics | `role="dialog" aria-modal="true" aria-labelledby aria-describedby?` |
| Form labels | Every input pairs with `<label htmlFor>` |
| Icon-only buttons | `aria-label` required |

If you add a new modal, accessible component, or focusable surface, run through this list. The Phase-3 work earned all of these — don't regress.

---

## 6. Iconography

[`lucide-react`](https://lucide.dev/) is the only icon library. Common sizes: `size={14}` for inline (button leading icon), `size={18}` for nav, `size={20}` for action icons, `size={40}` for empty-state hero icons.

Don't introduce another icon library. If `lucide-react` doesn't have what you need, inline an SVG (see the Google "G" mark in `login/page.tsx`).

---

## 7. Patterns for common situations

### 7.1 Async load + empty + content

```tsx
const { data: contacts = [], isLoading } = useContacts({ limit: 200 })

if (isLoading) {
  return (
    <div className="grid grid-cols-3 gap-6 p-6">
      {[0,1,2].map(i => <SkeletonCard key={i} lines={4} />)}
    </div>
  )
}

if (contacts.length === 0) {
  return <EmptyState icon={<Users size={40} />} title="No contacts" subtitle="..." />
}

return <div className="grid grid-cols-3 gap-6">{contacts.map(...)}</div>
```

Use the SWR hooks from `lib/swr.ts` — they share cache across the app and give you optimistic mutations for free.

### 7.2 Form submission

```tsx
const [loading, setLoading] = useState(false)
const handleSubmit = async (e: React.FormEvent) => {
  e.preventDefault()
  if (!formIsValid) return
  setLoading(true)
  try {
    await api.x.create(payload)
    toast.success('Saved')
    router.refresh()
  } catch (err) {
    toast.error('Save failed')
  } finally {
    setLoading(false)
  }
}
```

Show success via toast (`react-hot-toast`), error via toast. Use `<SystemAlert>` only for must-acknowledge errors.

### 7.3 Status badges

```tsx
<span className="flex items-center gap-2">
  <StatusDot status="healthy" />
  <span className="text-xs font-mono text-signal-green uppercase tracking-wider">
    SYSTEM ACTIVE
  </span>
</span>
```

The pattern is `StatusDot + mono-uppercase-tracking-wider label` in the matching color.

### 7.4 Keyboard shortcuts

Document them. Keyboard-help modal in `messages/page.tsx` is the template — `?` opens the shortcuts modal, lists `Action` ↔ `<kbd>Key</kbd>` rows. Wire shortcuts at the page level via `useEffect(() => document.addEventListener('keydown', ...))`.

---

## 8. What to avoid

- **Hardcoded colors** outside `tailwind.config.ts` and `globals.css`.
- **Nested holographic cards** — flat panels, then sub-surfaces use `glass-light`.
- **Arbitrary spacing** — `p-[13px]` instead of `p-3` or `p-4`. Stick to the scale.
- **More than three primary CTAs visible at once** — choose one, demote the others to `ghost`.
- **Decorative motion that doesn't honor reduced-motion**.
- **`text-white/30` or `/40` for anything you'd ask a user to read.**
- **New icon libraries.** Lucide only.
- **Different fonts.** The three loaded fonts are the design — adding a fourth dilutes it.
- **Bypassing the design system.** If you find yourself styling around a primitive, extend the primitive instead.

---

## 9. Adding a new primitive

The bar for adding a new component to `components/ui/`:

1. It's used in **two or more places** (otherwise inline it).
2. It composes the existing tokens — no new colors, fonts, or spacing constants.
3. It has documented props with `interface` types.
4. It exports a single named export.
5. You add a section to this file under §3.

Then the rest of the codebase imports it from `@/components/ui/<name>`.

---

## 10. Reference files

| File | What |
| --- | --- |
| `frontend/tailwind.config.ts` | Color tokens, fonts, spacing, animations |
| `frontend/app/globals.css` | CSS variables, holographic-card, glass utilities, accessibility CSS |
| `frontend/components/ui/HolographicCard.tsx` | Card wrapper |
| `frontend/components/ui/Button.tsx` | Three button variants |
| `frontend/components/ui/Inputs.tsx` | `GlassInput` + `TerminalInput` |
| `frontend/components/ui/Modal.tsx` | Accessible modal |
| `frontend/components/ui/DesignSystem.tsx` | SkeletonCard, EmptyState, StatusDot, SystemAlert, AnalysisLoader |
| `frontend/components/ui/AmbientLight.tsx` | Decorative background (auth pages only) |
| `frontend/components/ui/LensCursor.tsx` | Custom cursor (auth pages only) |
| `frontend/components/ui/Magnetic.tsx` | Hover micro-movement wrapper |
| `frontend/app/layout.tsx` | Root layout, font loading, AuthProvider |
| `frontend/app/dashboard/layout.tsx` | Dashboard chrome (rail + status bar) |

Build new things on these. Don't reinvent.
