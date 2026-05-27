# Research outreach

CareerOS supports a dedicated "research internship" outreach flow on
top of the same agent + crew infrastructure that handles industry
career outreach. This doc covers what's live, what changed after the
Phase-2 cleanup, and the prompts you'd reuse to build on it.

> **Status note.** The Phase-2 AI-stack modernization removed the
> `crewai_tools.BaseTool` wrappers that previously bound Google
> Scholar / arXiv / faculty-page scrapers to the agent. The
> **prompts** for research discovery and outreach are still here and
> still used by the outreach crew; the **scraping tools** are not.
> If you want live faculty-page scraping back, build it as plain
> async functions in `backend/services/` and call them from a new
> Celery task — don't reintroduce CrewAI.

## What's live

### Prompts (still used)

- `backend/agents/discovery_agent.py::create_researcher_discovery_prompt`
  builds the user-message for a research-discovery LLM call. Wraps
  every untrusted field via `ud()`, passes through the
  `DISCOVERY_SYSTEM_PROMPT` for caching.
- `backend/agents/outreach_agent.py::create_research_outreach_prompt`
  builds the user-message for research outreach. Pairs with
  `RESEARCH_OUTREACH_SYSTEM_PROMPT`, which carries higher quality
  bars (minimum personalization score 80/100 vs 70/100 for industry).
- `backend/agents/outreach_agent.py::calculate_research_personalization_score`
  + `validate_research_email_quality` — pure-function scoring helpers
  with academic-specific signals (cites a paper, mentions a
  methodology, respects timeline conventions, etc.).

### Enums (still used)

- `ContactType.RESEARCHER` — set on contacts created from research
  discovery.
- `CampaignType.RESEARCH` — set on campaigns grouping research
  outreach.

### Data shape (still used)

`contacts.publications` JSONB column holds the researcher's recent
papers (title + year + key contribution), populated when a researcher
is added either manually or by a future scraper.

## What's gone

| Removed in | What | Replace with (if needed) |
| --- | --- | --- |
| Phase 2 | `backend/tools/academic_tools.py::GoogleScholarTool` | Plain async function calling the `scholarly` library from a Celery task |
| Phase 2 | `backend/tools/academic_tools.py::ArXivSearchTool` | Plain async function calling the `arxiv` library |
| Phase 2 | `backend/tools/academic_tools.py::UniversityFacultyScraperTool` | Plain Playwright scraper in `backend/services/` |
| Phase 2 | `backend/tools/academic_tools.py::ResearchMatchScoringTool` | Inline the scoring logic in the Celery task — no need to wrap it |

These were CrewAI `BaseTool` subclasses that only worked when invoked
through a CrewAI `Agent`. Once we moved off CrewAI, they had no
callers. The libraries (`scholarly`, `arxiv`) are still pinned in
`requirements.txt` so building them back is a one-task job.

## End-to-end research outreach flow

A research campaign today looks like this:

```
1. User creates a campaign with campaign_type=research
2. User adds researcher contacts (manual today; future: scraper task)
   - Each contact gets contact_type=researcher
   - publications array populated with paper titles + years
3. User triggers POST /api/messages/generate?contact_id=X&context=Y
4. OutreachCrew routes to RESEARCH_OUTREACH_SYSTEM_PROMPT when
   contact.contact_type == 'researcher'
5. LLM (Sonnet 4.7) drafts a 150-200 word email referencing a
   specific paper + connecting to user's research background
6. calculate_research_personalization_score validates >= 80/100
7. validate_research_email_quality blocks generic phrases
8. User reviews + approves in /dashboard/messages
9. Send via the standard message pipeline
```

The crew code that decides which system prompt to use is in
`backend/crews/outreach_crew.py::OutreachCrew.generate_outreach`.
Today it always uses `OUTREACH_SYSTEM_PROMPT`; switching to the
research prompt when the contact type is `researcher` is a 3-line
conditional. (See the TODO comment in that file if it's still there
when you read this.)

## Prompt design notes (for future reference)

The research outreach prompt enforces:

1. **Reference a specific paper by title** (30 points).
2. **Cite a technical detail** — methodology, finding, dataset (10 bonus).
3. **Connect to user's own project** with concrete numbers if possible (25 points).
4. **Show research-area overlap** between user interests + researcher areas (20 points).
5. **150-200 words** — professors are busy (10 points).
6. **Respectful ask** — "would love to discuss research opportunities" not "do you have an internship?" (10 points + 5 bonus for timeline).

The full criteria + a good/bad example pair live in
`backend/config/prompts.py::RESEARCH_OUTREACH_CRITERIA`. If you're
tuning the prompt, modify the criteria there — `RESEARCH_OUTREACH_SYSTEM_PROMPT`
splices the criteria in via f-string, so the system prompt updates
in lockstep.

## When to build the scraping back

If/when active researcher discovery becomes a paid feature, the
shape would be:

1. New scheduled Celery task in `backend/tasks/scheduled_tasks.py`
   (e.g. `discover_researchers_for_user`) — runs daily or on demand.
2. New module `backend/services/academic_discovery.py` with plain
   async functions: `search_google_scholar`, `search_arxiv`,
   `scrape_faculty_page`. No BaseTool inheritance.
3. The task calls those, scores each result, and inserts contacts
   with `contact_type=researcher` + populated `publications` JSONB.
4. Idempotency via the partial-unique index on `(user_id, source_url)`
   that's already in place (migration `0006`).

The agent prompts in this doc are ready to consume those contacts
the moment they show up.
