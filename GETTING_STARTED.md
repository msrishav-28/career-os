# Run CareerOS for one person

## New installation

1. From the repository root run `python backend/scripts/init_personal.py`. It creates a private root `.env` with a random owner ID, API token, and database password. Running it again preserves the file. Back it up with your database.
2. Run `docker compose up -d --build backend`. This applies the migrations, provisions the owner, and starts the API. The database persists in a Compose volume. Only the API publishes a port, bound to loopback.
3. Open [the API console](http://127.0.0.1:8000/docs), choose **Authorize**, and enter the value of `OWNER_API_TOKEN`. API clients use the same value as a bearer token.

## Import a network

In the console, open **POST /api/network/import**. Upload your LinkedIn Connections CSV in `connections` and enter a goal such as `{"target_roles":["Robotics engineer"],"focus_topics":["robot perception"]}`. When goals are omitted, the importer uses the owner's saved onboarding roles and companies. Each CSV can be up to 8 MiB. The importer accepts up to 10,000 connections per request.

Use **GET /api/network/recommendations** to see the CRM contact ID, person key, scores and explanation. Filter by PRIORITIZE, REENGAGE, WATCH, DEPRIORITIZE_REVIEW or INSUFFICIENT_DATA. Use limit and offset for larger exports. For each result, **GET /api/contacts/{contact_id}** opens the same CRM record.

Add context on a subsequent import by supplying an enrichment CSV with the returned `person_key`. Supported fields include headline, role, company, topics_text, relationship_strength, and last_meaningful_interaction_at. For example, a known strength of 5 and a past interaction date can distinguish a dormant relationship from a new contact. Existing nonblank export fields take priority. Use **POST /api/network/recommendations/{contact_id}/feedback** to record an action such as `{"action":"reached_out","notes":"Discussed the robotics role"}`. Review your decisions with **GET /api/network/feedback**.

Reimporting the same LinkedIn profile URL preserves its CRM ID, status and feedback. Without a profile URL the fallback key depends on name, role, headline and company, so changes to those fields can create a new record. An import updates the included people. Omitted contacts remain in your CRM. Raw uploads are temporary. Imported fields, scores and feedback remain in your database.

## Optional features and costs

The default network ranker uses local TF-IDF text similarity, profile completeness, target ecosystems and relationship context. To use local sentence embeddings, put a downloaded Sentence Transformers model in `backend/local-models/model/`, set `LOCAL_SEMANTIC=true` and `NETWORK_RECOMMENDATION_EMBEDDING_MODEL=/app/local-models/model` in the root `.env`, and rebuild the backend. That model loads from local files.

Cloud drafting and vector-profile features require the installer's provider keys. Put your own `ANTHROPIC_API_KEY` and/or `OPENAI_API_KEY` in the root configuration for the features you use. Anthropic handles primary drafts. OpenAI handles fallback and cloud profile embeddings. These features can send selected text to the provider and incur charges on your account. Core networking uses neither provider. Hosting and hardware are the installer's responsibility.

Start the optional on-demand worker with `docker compose --profile automation up -d celery-worker`. The default setup has no scheduler. The existing optional browser UI uses Supabase sign-in. Network review is available through the API console.

## Existing installations

Back up the database and root configuration. Set `OWNER_USER_ID` to the UUID of the existing Supabase user whose records you want to keep using. Preserve the current database credentials, URL, and volume. The fresh-install image uses PostgreSQL 16. Check the existing server major version before changing images. For a different major version, keep the existing server or restore a verified backup into a fresh volume. For an existing local volume set `POSTGRES_PASSWORD` to its existing password. Set a random `OWNER_API_TOKEN` for local API access, or retain your configured Supabase JWT verifier for the same owner. Other identities lose API access. Their records are retained.

To run without Compose, execute `alembic upgrade head` and `python -m scripts.ensure_owner` from the backend directory before starting Uvicorn. If an old database has duplicate source URLs for the same owner, the unique-index migration stops for review. It does not delete contacts. Existing cloud deployments, identity-provider signup settings, and billing accounts remain under the operator's control.
