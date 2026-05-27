# Contributing

Thanks for taking the time. This doc covers the workflow, the
expectations on commits + tests, and the load-bearing constraints
you need to know about before changing anything.

## Workflow

1. Fork + clone, run `docker-compose up --build` to confirm baseline works.
2. Branch off `main`: `git checkout -b feat/<short-name>`.
3. Make your change. Add tests if you're touching anything in the
   "load-bearing constraints" list below.
4. Run the validation gates locally (`pytest`, `npx tsc --noEmit`,
   `npm run build`, `eslint . --max-warnings 0`).
5. Push, open a PR. CI runs the same gates — green CI is required.
6. After review, maintainer merges to `main`. The deploy workflow ships
   to Fly.io + Vercel automatically (see `.github/workflows/deploy.yml`).

## Commit style

Conventional-commit style with a focused subject:

```
fix(authz): scope contacts.update to authenticated user
feat(ui): SWR-backed contacts page with optimistic create
refactor(auth): drop legacy JWT path now Supabase is canonical
docs: rewrite VISUAL_DNA as design-system reference
```

Subjects under ~72 chars. Body explains **why** (the problem you're
solving) more than **what** (the diff already shows that). One change
per commit, unless two diffs are genuinely coupled.

Co-author trailer for AI-assisted contributions is welcome:

```
Co-Authored-By: <Your Name> <noreply@example.com>
```

## Load-bearing constraints

Don't change these without a discussion (file an issue first):

| Constraint | Where | Why it matters |
| --- | --- | --- |
| Supabase Auth is the **only** identity source | `backend/auth/dependencies.py`, `frontend/middleware.ts` | Multi-device, Google OAuth, RLS-native — undoing this returns us to hand-rolled JWT |
| **`BaseRepository.get/update/delete` require `user_id`** | `backend/db/base_repo.py` | Defense-in-depth tenant isolation. Three tests in `test_authz.py::TestRepoOwnershipScoping` use `inspect.signature` to assert this. |
| **`backend/llm/router.py` is the only LLM call site** | All agent + crew code | Bypass = no budget tracking, no cost ledger, no fallback chain |
| **RLS on every domain table** | `alembic/versions/0002_rls.py` + per-table migrations | Defense-in-depth alongside the repo + route checks |
| **No `text-white/30` or `/40` on readable content** | All UI | WCAG-AA contrast is load-bearing — the Phase-3 audit earned it |
| **`<Modal>` is the only modal pattern** | `components/ui/Modal.tsx` | Focus trap, aria-modal, escape — never inline a custom overlay |

If you're sure you need to change one of these, the PR description
should say so explicitly so a reviewer doesn't miss it.

## Run before pushing

**Backend**

```bash
cd backend
pytest tests/test_authz.py tests/test_agents.py tests/test_auth.py
black --check .
flake8 . --max-line-length=120 --ignore=E501,W503,E203
```

If you added a migration: also run
`DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/careeros alembic upgrade head`
against a clean database and verify it applies cleanly.

**Frontend**

```bash
cd frontend
npx tsc --noEmit
npx eslint . --max-warnings 0
NEXT_PUBLIC_API_URL=http://localhost:8000 \
NEXT_PUBLIC_SUPABASE_URL=https://placeholder.supabase.co \
NEXT_PUBLIC_SUPABASE_ANON_KEY=placeholder \
npm run build
```

## PR description template

Briefly answer:

- **What** — one or two sentences
- **Why** — what motivated this
- **How** — the high-level approach, especially if non-obvious
- **Tests** — what you ran locally; what new tests you added
- **Risk** — anything a reviewer should pay extra attention to

## Code style

- **Python**: black 24.x, line length 120, double quotes, type hints
  on new code.
- **TypeScript**: strict mode (no `any` outside obvious boundaries),
  zod schemas in `lib/schemas.ts` for any new API shape.
- **CSS**: Tailwind classes only. No CSS-in-JS, no `style={...}`
  except for animated values that have to be computed (e.g.
  `style={{ width: "${pct}%" }}` for progress bars).
- **Imports**: group external first, then `@/...`, then relative.
  Don't reach across layers (e.g. `app/` shouldn't import from
  `lib/supabase/middleware.ts` — that's only for `middleware.ts`).
- **Comments**: explain *why*. The diff already shows *what*. If
  you're commenting *what*, the code likely needs renaming instead.

## Adding a new design-system primitive

The bar for putting something in `frontend/components/ui/`:

1. Used in two or more places (otherwise inline it).
2. Composes existing tokens — no new colors / fonts / spacing.
3. Documented props with `interface`.
4. Single named export.
5. **You add a section to `docs/VISUAL_DNA.md`.**

See [VISUAL_DNA.md §9](VISUAL_DNA.md#9-adding-a-new-primitive).

## Adding a backend route

1. Add the handler in `backend/api/routes/<resource>.py`.
2. Use `Depends(get_current_user)` — every protected route.
3. Pass `current_user["id"]` to repo calls — never accept untrusted UUIDs as the sole identifier.
4. Catch errors via the global exception handler, **not** with `try/except Exception: HTTPException(500, str(e))`. The handler returns sanitized payloads; per-route handling leaks internals.
5. Add a corresponding zod schema to `frontend/lib/schemas.ts` + typed method in `frontend/lib/api.ts`.
6. Add an entry to `docs/API.md`.
7. If the route is cross-tenant sensitive (touches a row by id),
   add a test to `tests/test_authz.py`.

## License

MIT — see [LICENSE](../LICENSE). By contributing you agree your work
is MIT-licensed.
