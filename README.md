# Novy Backend

FastAPI backend for the Novy no-code web application builder. The repository follows the
phased delivery plan in [`BACKEND_PLAN.md`](BACKEND_PLAN.md) and the engineering rules in
[`AGENTS.md`](AGENTS.md).

Current implementation status is tracked in [`PROGRESS.md`](PROGRESS.md). Repository changes are
recorded in [`CHANGELOG.md`](CHANGELOG.md).

## Implemented foundation

- Typed settings and `.env` configuration.
- Structured JSON logs with request correlation IDs.
- Stable API error envelope with machine-readable codes.
- Exact-origin credentialed CORS and request body limits.
- Async SQLAlchemy sessions and Alembic migrations.
- `/health/live` and `/health/ready`.
- Supabase Auth-backed builder registration, login, session restoration, refresh, and logout.
- `HttpOnly` access/refresh cookies, refresh rotation, double-submit CSRF protection, and
  in-process rate limiting for auth endpoints.
- Local `profiles` persistence synchronized from Supabase identities.
- Authenticated React/Vite source export from generated-app manifest v2.
- Immutable content-addressed app versions and public generated-app runtime APIs for declared CRUD
  and email actions.
- Generated client execution for triggers, conditions, navigation, visual state, Light/Dark/System
  theme preferences, variables, local list items, collection caching, and success/error branches.
- Separate generated-app passwordless sessions and provider-neutral CV Liveness, Enroll, Verify, and
  credential revocation through one-time challenges and bounded multipart camera uploads.
- Owner-scoped asynchronous Vercel and Netlify publishing with persisted history and live URLs.
- Local Ollama-backed `AppBlueprintV1` proposals with deterministic Project v14 compilation,
  explicit preview/acceptance, and revision-checked atomic project/collection persistence.
- Citation-grounded builder help over an approved, locally embedded Novy documentation index.

Generated-app RAG actions execute through an explicitly selected provider profile: loopback Ollama
for local chat and embeddings, or OpenRouter for remote chat with provider fallback disabled. There
is never automatic fallback between providers, models, or profiles, and `NOVY_RAG_MODE=disabled`
fails closed. Computer Vision has secure runtime contracts, a
deterministic development adapter, and an optional self-hosted DeepFace/SFace + MiniFASNet adapter for
the university demonstration. Neither adapter is production biometric security, and production
configuration rejects both. The builder assistant is a separate control-plane feature and never
grants generated apps model access.

## Local setup

Requires Python 3.13 and [uv](https://docs.astral.sh/uv/).

```powershell
uv sync --extra dev
Copy-Item .env.example .env
```

The checked-in development default is `NOVY_AUTH_MODE=dummy`. It requires no Supabase project or
database:

- Registration creates an in-memory account and browser cookie session.
- Login accepts any syntactically valid email/password combination, including an email that was not
  registered first.
- Passwords are ignored and never stored.
- Accounts, profiles, and sessions disappear whenever the backend restarts.
- Production configuration rejects dummy mode.

This is intended only for local UI, source-export, and runtime development. Set the frontend API URL to
`http://localhost:8000/api/v1`, start both applications, and use the normal Login or Register form.

When Supabase is available, change `NOVY_AUTH_MODE=supabase` and fill in:

- `NOVY_SUPABASE_URL`: the project URL, for example `https://abcdefgh.supabase.co`.
- `NOVY_SUPABASE_PUBLISHABLE_KEY`: the project's `sb_publishable_...` API key. The legacy
  `NOVY_SUPABASE_ANON_KEY` name remains accepted during migration, but a secret or service-role key
  must not be used.
- `NOVY_DATABASE_URL`: the session-pooler connection URI from **Connect → ORMs → SQLAlchemy**. Use
  port `5432`, percent-encode special characters in the database password, and select the asyncpg
  driver (`postgresql+asyncpg://`).

In Supabase mode, the backend never stores passwords. Supabase owns credentials, password hashing,
and refresh tokens.

### Supabase project configuration

1. Enable the Email provider under Authentication → Providers.
2. For local development, disable **Confirm email** so registration returns a session. If email
   confirmation is enabled, `POST /api/v1/auth/register` returns `202` with
   `{ "user": ..., "requiresEmailConfirmation": true }` and no cookies.
3. Add `http://localhost:5173` to the allowed redirect URLs if you later add email links.
4. Apply the backend migrations to the same PostgreSQL database. Migration
   `0007_harden_public_schema` enables RLS and removes `anon`/`authenticated` Data API grants because
   these tables are accessed only through Novy's owner-scoped backend:

```powershell
uv run alembic upgrade head
```

## Run

```powershell
uv run uvicorn app.main:app --reload
```

- API docs: `http://127.0.0.1:8000/docs`
- Liveness: `GET /health/live`
- Readiness: `GET /health/ready`

## Authentication API

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/auth/register` | Create a Supabase account and local profile. |
| `POST` | `/api/v1/auth/login` | Exchange email/password for a browser session. |
| `GET` | `/api/v1/auth/session` | Restore the current session; refreshes an expired access token. |
| `POST` | `/api/v1/auth/refresh` | Rotate the refresh token and issue new cookies. |
| `POST` | `/api/v1/auth/logout` | Revoke the provider session and clear cookies. |

Successful login/session/refresh responses map directly to the frontend `User` entity:

```json
{
  "id": "0f2b7a4e-7b6d-4c5a-9e0f-7a8b9c0d1e2f",
  "displayName": "Builder Name",
  "email": "builder@example.com"
}
```

### Cookies

- `novy_access_token`: `HttpOnly`, `Secure` in production, path `/`.
- `novy_refresh_token`: `HttpOnly`, `Secure` in production, path `/api/v1/auth`.
- `novy_csrf`: readable by the frontend, path `/`.

The frontend must send the `novy_csrf` cookie value in the `X-CSRF-Token` header for state-changing
cookie-authenticated requests, including `/auth/refresh` and `/auth/logout`. Axios must use
`withCredentials: true`.

No token is stored in `localStorage` or `sessionStorage`.

### Frontend connection

Set the frontend API base URL in `novy-web/.env.local`:

```text
VITE_API_BASE_URL=http://localhost:8000/api/v1
```

Use `localhost` for both applications during local development. `localhost:5173` and
`localhost:8000` are same-site despite the different ports, so `SameSite=Lax` cookies are sent.
Mixing `localhost` and `127.0.0.1` makes the requests cross-site and the session cookies will not be
attached.

The frontend switches from its local mock auth, project, and app-data repositories to API-backed
implementations whenever `VITE_API_BASE_URL` is set. The same configuration enables the deployment
screen's React source download and the dashboard's explicit browser-project import path. Leaving it
unset keeps auth, projects, and app data local and reports source export as unavailable.

## Builder AI assistant

The assistant offers an explicit per-editor-session choice between a restricted OpenCode agent,
local Ollama, and an optional direct OpenRouter adapter. It never falls back automatically. Start a
dedicated loopback OpenCode V2 server; the backend pins the zero-priced vision model and rejects it
if OpenCode reports nonzero input or output pricing:

```powershell
$env:OPENCODE_SERVER_PASSWORD = '<generate-a-long-random-password>'
opencode serve --hostname 127.0.0.1 --port 4096
```

Ollama remains available for local generation tests and always supplies the documentation embeddings.
Install Ollama, keep its API on loopback, and pull the pinned models:

```powershell
ollama pull qwen3:4b-instruct
ollama pull embeddinggemma-2:270m-q8_0-text
```

For a 4 GB GPU, use one loaded model and one request at a time. On Windows, set these user
environment variables, quit the Ollama tray application, and restart it:

```text
OLLAMA_MAX_LOADED_MODELS=1
OLLAMA_NUM_PARALLEL=1
OLLAMA_FLASH_ATTENTION=1
OLLAMA_KV_CACHE_TYPE=q8_0
OLLAMA_NO_CLOUD=true
```

Configure FastAPI:

```env
NOVY_ASSISTANT_MODE=local
NOVY_ASSISTANT_DESIGN_PIPELINE_V2=true
NOVY_ASSISTANT_DESIGN_PIPELINE_ROLLOUT=development
NOVY_ASSISTANT_DESIGN_STAGE_TIMEOUT_SECONDS=60
NOVY_ASSISTANT_DESIGN_STAGE_MAX_REPAIR_ATTEMPTS=1
NOVY_ASSISTANT_PROVIDER=opencode
NOVY_ASSISTANT_ENABLED_PROVIDERS=opencode,ollama,openrouter
NOVY_OPENCODE_BASE_URL=http://127.0.0.1:4096
NOVY_OPENCODE_USERNAME=opencode
NOVY_OPENCODE_PASSWORD=<the-same-password-used-to-start-opencode>
NOVY_OPENCODE_PROVIDER_ID=opencode
NOVY_OPENCODE_MODEL=nemotron-3.5-super-vl-free
NOVY_OPENCODE_OPENAI_PROVIDER_ID=openai
NOVY_OPENCODE_OPENAI_MODEL=gpt-6.1-terra
NOVY_OPENCODE_AGENT_ID=novy-assistant
NOVY_OPENCODE_REQUIRE_ZERO_COST=true
NOVY_OLLAMA_BASE_URL=http://127.0.0.1:11434
NOVY_OLLAMA_MODEL=qwen3:4b-instruct
NOVY_OLLAMA_EMBEDDING_MODEL=embeddinggemma-2:270m-q8_0-text
NOVY_OLLAMA_CONTEXT_LENGTH=8192
NOVY_ASSISTANT_MAX_OUTPUT_TOKENS=4096
NOVY_ASSISTANT_KNOWLEDGE_PATHS=../novy-web/project_information/PD6_A-04.pdf;../novy-web/docs/pd6-traceability.md;../novy-web/docs/notes-app-workflow.md;../novy-web/docs/website-projects-plan.md;README.md
# Optional; leave blank to show OpenRouter as unavailable.
NOVY_OPENROUTER_API_KEY=
NOVY_OPENROUTER_MODEL=
```

Apply the knowledge migration and index the approved sources after Ollama is running:

```powershell
uv run alembic upgrade head
uv run python -m app.tools.index_assistant_knowledge
```

OpenCode and OpenRouter inference are remote: compact project structure, bounded conversation,
approved documentation chunks, and user-attached images leave the device when selected. Project
records and credentials remain excluded. Ollama inference and embeddings stay local, and Ollama
requests are serialized to protect limited RAM/VRAM. With the default-disabled V2 flag off, images
are restricted to one validated PNG, JPEG, GIF, or WebP of at most 3 MiB and require prompt text.
When explicitly enabled for Phase 1 evaluation, a request may contain up to six ordered references
within the configured per-image and aggregate byte/pixel limits, including image-only requests. Raw
reference bytes are held only for the request and are never written to proposals, projects, or logs.
With the V2 flag enabled, references first enter a strict observation-only analysis stage using
server-derived dimensions. A second strict stage derives capability-independent product/design
intent. Only analysis receives raw images; intent and `AppBlueprintV1` generation receive validated
structured output. Each stage stays on the explicitly selected provider/model, has a bounded timeout
and repair count, and never requests private reasoning or falls back to another provider.
Phase 3 then evaluates design intent against a contract-derived capability catalog before blueprint
generation. Unsupported primary requirements are rejected as `assistant_feasibility_blocked`; safe
approximations are returned as concise fidelity notices rather than silently lowering the design.
Phase 5 adds optional persisted default-theme, viewport-fill, and bottom-action intent to the Project
v14 document and mirrored v2 manifest/layout, with no database migration. Generated apps read the
project default theme unless a builder has stored an explicit preference, and viewport-height layouts
follow the mobile visual viewport. Legacy documents omit the new fields and render unchanged.
Phase 6 adds bounded, typed seed records to accepted V2 proposals: document, collection schemas, and
seed rows commit atomically with backend-generated immutable record IDs, while sensitive-looking
fields are excluded and disclosed rather than silently seeded.
Phase 7 adds guarded standard/high-fidelity quality modes: high fidelity runs a bounded, traceable
V2 analysis-to-repair sequence with a shared call ceiling and never substitutes a V1 draft if a
stage fails. Generation reads do not hold a database transaction while model calls are in flight.
Phase 8 adds guarded visual review: offscreen captures of the first two screens at the three design
viewports are compared with the original references through a strict critique contract, with one
bounded repair, final reverification, and memory-only capture handling.
Phase 9 adds deterministic weighted quality gates for layout, usability, accessibility, contrast,
responsiveness, and reference fidelity. Proposal responses expose the resulting quality label and
category scores. All 16 benchmark categories have declared thresholds; `scripts/evaluate_assistant_benchmark.py`
runs deterministic CI evaluation by default and requires explicit opt-in for any live provider call.
Phase 10 makes rollout explicit: development enables V2 by default, production stays fail-closed until
an operator sets `NOVY_ASSISTANT_DESIGN_PIPELINE_ROLLOUT=production` with a configured provider, and
`NOVY_ASSISTANT_DESIGN_PIPELINE_V2=false` is an immediate rollback. Aggregate operations metrics are
available at `GET /api/v1/assistant/operations`; see `docs/assistant-rollout.md` and
`docs/assistant-security-review.md`.
With V2 enabled, the final proposal uses strict `AppBlueprintV2`: bounded semantic colors,
typographic/spacing scales, per-screen layout intent, repeated-row and text/record bindings, and
typed seed records. Faithful intent is lowered deterministically into Project v14 with default theme,
viewport anchoring, bounded layout intent, and seed provisioning; unsupported intent is reported
instead of silently invented. Flag-off requests still return `AppBlueprintV1`.

Within the OpenCode provider, GPT-6.1 Terra is the default through the OpenAI account already
connected to OpenCode; it runs with the `high` reasoning variant, which uses more reasoning tokens
and therefore costs more than `low`. Its usage counts against that account's ChatGPT plan or API
billing. Builders can also explicitly choose GPT-6.1 Terra Fast or the free Nemotron model (both
`low`) when Nemotron's quota is available. The browser sends only the backend allowlisted model
alias; OpenAI credentials remain inside OpenCode, and a quota failure never selects another model.

```text
GET  /api/v1/assistant/capabilities
GET  /api/v1/assistant/capabilities?testStructuredOutput=true
POST /api/v1/projects/{projectId}/assistant/proposals
POST /api/v1/projects/{projectId}/assistant/help
POST /api/v1/projects/{projectId}/assistant/proposals/{proposalId}/accept
```

Run the capability endpoint before using a provider. It returns all three choices, locality, image
support, availability, and a cost warning. The optional structured-output probe makes a minimal
completion for each provider. Generation requests strict JSON Schema output, parses and validates
`AppBlueprintV1`, allows bounded repair attempts, then deterministically compiles Project v14. A
pending proposal can be refined through bounded conversation context but remains preview-only until
acceptance. Acceptance requires its quoted base revision in `If-Match` and atomically writes the
project document plus newly declared collection schemas. Ask Novy mode uses hybrid semantic and
exact-token retrieval and exposes only backend-validated citations. Provider choice is explicit;
there is no automatic fallback or browser-visible model credential.

### How local proposals are generated

The model receives a *flat* generation schema whose component and action types are plain enums.
Constrained decoding does not reliably choose a branch from a large discriminated union, so the
model selects the type itself and Novy validates the result against the strict `AppBlueprintV1`
contract. A deterministic normalizer then repairs mechanical mistakes and binds the record
plumbing the editor requires: a list is bound to its collection and given a row template, a
detail route is bound to the collection's record identifier, and list rows open that record.

Proposals that would produce an unusable app are rejected instead of being applied: screens made
only of dividers, lists without a row template, multi-screen proposals with no way to navigate
between screens, and dynamic routes that no record identifier is bound to.

## Deployment API

```text
GET  /api/v1/deployments/providers
GET  /api/v1/projects/{projectId}/deployments
POST /api/v1/projects/{projectId}/deployments
GET  /api/v1/projects/{projectId}/deployments/{deploymentId}
```

Publishing validates the generated-app manifest against the saved owner-scoped project, freezes an
immutable app version, returns `202`, and submits the provider job in a background worker with its
own database session. Status reads reconcile Vercel/Netlify state; failed attempts do not replace a
previous successful production release.

For side-effect-free local testing, set `NOVY_DEPLOYMENT_MODE=development` and
`NOVY_PUBLIC_BACKEND_URL=http://localhost:8000`. For live publishing, set
`NOVY_DEPLOYMENT_MODE=live`, a public HTTPS `NOVY_PUBLIC_BACKEND_URL`, and at least one platform
token: `NOVY_VERCEL_TOKEN` (optionally `NOVY_VERCEL_TEAM_ID`) and/or `NOVY_NETLIFY_TOKEN`. Netlify
publishing also requires Node 22/npm on the backend host because Novy builds the static `dist/`
bundle before upload. Vercel builds the generated source on its own build infrastructure. Provider
tokens are never sent to the frontend or generated application.

### Database pooling

Against a remote PostgreSQL pooler, every database round trip is expensive. The engine therefore
recycles connections instead of pre-pinging them on each checkout, warms the pool during startup so
the first request after a restart is fast, and reuses a synced builder profile for a short
time-to-live instead of reading and rewriting it on every authenticated request.

```env
NOVY_DATABASE_POOL_PRE_PING=false
NOVY_DATABASE_POOL_SIZE=5
NOVY_DATABASE_MAX_OVERFLOW=10
NOVY_DATABASE_POOL_TIMEOUT_SECONDS=30
NOVY_DATABASE_POOL_RECYCLE_SECONDS=300
NOVY_DATABASE_WARM_POOL_CONNECTIONS=2
NOVY_PROFILE_CACHE_TTL_SECONDS=60
```

Set `NOVY_PROFILE_CACHE_TTL_SECONDS=0` to read the stored profile on every request. A cached
profile means a newly disabled account is accepted for at most the configured time-to-live.

### Local development origins

Credentialed CORS requires exact origins. The development default allows the loopback spellings
the Vite dev server can be reached through:

```env
NOVY_CORS_ORIGINS=["http://localhost:5173","http://127.0.0.1:5173","http://[::1]:5173"]
```

A browser blocked by CORS reports an unreachable backend rather than a permission error, so keep the
origin you actually open in the list.

### Hosted development tunnels

A locally hosted backend is unreachable from a published site, and the free ngrok tier answers real
requests with a browser-warning page. Configure the tunnel origin and the header that bypasses it:

```env
NOVY_PUBLIC_BACKEND_URL=https://example.ngrok-free.dev
NOVY_RUNTIME_EXTRA_REQUEST_HEADERS={"ngrok-browser-warning":"bypass"}
NOVY_RUNTIME_CROSS_SITE_COOKIES=true
```

The extra headers are validated as a JSON object of header names and values, are written into the
published application's public build environment, and are allowed by runtime CORS. Credentialed
generated-app routes (passwordless identity and Computer Vision) admit only exact origins from
successful live deployment records and issue `SameSite=None; Secure` cookies per cross-site request;
same-site editor requests keep the configured stricter cookie policy. The public backend URL must be
HTTPS. Chrome is the supported development browser for Vercel-to-ngrok testing; Safari may block and
Firefox may partition these third-party cookies. Restarting ngrok changes the backend URL, so publish
again after the tunnel URL changes. Remove the bypass header once the backend has a permanent public
origin.

### Vercel specifics

Novy disables Vercel Authentication on the projects it creates so published apps are publicly
reachable, and it publishes a `vercel.json` SPA rewrite so direct React Router loads resolve to the
generated application.

## Project and app-data API

All project routes require a builder cookie session and are scoped to the authenticated owner.
Inaccessible projects and app data return `404`.

```text
GET/POST           /api/v1/projects
GET/PATCH/DELETE   /api/v1/projects/{projectId}
PUT                /api/v1/projects/{projectId}/document
POST               /api/v1/projects/{projectId}/duplicate
POST               /api/v1/projects/import
GET/POST           /api/v1/projects/{projectId}/databases
PATCH/DELETE       /api/v1/projects/{projectId}/databases/{databaseId}
GET/POST           /api/v1/projects/{projectId}/collections
GET/PUT/DELETE     /api/v1/projects/{projectId}/collections/{collectionId}
GET/POST           /api/v1/projects/{projectId}/collections/{collectionId}/records
PUT/DELETE         /api/v1/projects/{projectId}/collections/{collectionId}/records/{recordId}
```

Project responses include a quoted `ETag` revision. Document autosave requires
`If-Match: "<revision>"` and returns `428 precondition_required` when it is missing or
`409 stale_revision` when another save won. Template creation provisions the starter database,
collections, fields, and records in one transaction. `POST /projects/import` accepts a local
ProjectDTO plus optional app data, preserves compatible IDs and schema versions, and rejects
duplicate project IDs.

## React source export API

`POST /api/v1/exports/react` accepts generated-app manifest v2 as JSON and returns an
`application/zip` archive. The endpoint requires a valid builder cookie session, the CSRF header,
and is protected by manifest, graph, tree, route, source, archive, timeout, and rate limits.

`POST /api/v1/exports/runtime-preview` accepts the same manifest and returns `{ "appId": "..." }`
without generating a ZIP. The editor's **Run App** mode uses that immutable app version to call the
same public runtime action endpoints as a published app. Preparation requires project ownership,
builder authentication, CSRF, validation, and rate limiting. Vector actions are isolated in a
deterministic `novy-preview-*` namespace; they do not write to the published namespace.

The archive contains an editable, dependency-pinned React/Vite project with rendering for
all current visual components, nested and responsive layout, dark appearance overrides, ListView
item frames, explicit static/dynamic routes, and an event-condition-action executor. Export creates
an immutable content-addressed app version; generated source contains only its public app ID, never
the builder session. Collection-backed lists and declared CRUD/email actions use `/runtime/v1`.
Deployment orchestration and production biometric-provider activation remain deferred and are
distinct from the supported runtime identity, CV, and RAG contracts.

```powershell
# After extracting the response:
npm ci
npm test
npm run typecheck
npm run build
```

## Quality gates

```powershell
uv run ruff check .
uv run mypy app
uv run pytest
uv run alembic upgrade head
```

Integration tests use `TEST_DATABASE_URL` when provided and are skipped otherwise. API tests use an
isolated SQLite database and a fake Supabase adapter.

## Generated-app runtime

Public collection and non-authenticated action routes under `/runtime/v1` remain credential-free and
use wildcard CORS. Authentication, vision, and multipart media routes use exact credentialed origins
and a generated-app cookie realm that is completely separate from builder sessions.

```text
GET  /runtime/v1/apps/{appId}/collections/{collectionId}/records
POST /runtime/v1/apps/{appId}/actions/{actionId}/execute
POST /runtime/v1/apps/{appId}/actions/{actionId}/execute-upload
POST /runtime/v1/apps/{appId}/auth/code
POST /runtime/v1/apps/{appId}/auth/code/verify
GET  /runtime/v1/apps/{appId}/auth/session
POST /runtime/v1/apps/{appId}/auth/logout
POST /runtime/v1/apps/{appId}/vision/challenges
POST /runtime/v1/apps/{appId}/actions/{actionId}/execute-media
DELETE /runtime/v1/apps/{appId}/vision/credential
```

The backend loads action definitions and collection capabilities from the immutable app version.
Clients submit only values for declared input mappings. Undeclared actions, collections, fields, and
inputs are denied. Mutations return canonical records so every generated ListView cache can reconcile
without a page refresh. CV actions require one-time challenges, declared Camera mappings, bounded
multipart media, and server-owned provider references and thresholds. Enrollment additionally
requires a passwordless app session and dynamically mapped consent; successful verification creates
the same separate app-session type. RAG actions resolve their attached resource edges server-side,
keep provider credentials, raw embeddings, and prompts on the backend, and derive citations from
retrieved chunk identity. Deprecated granular RAG actions still return `unsupported_capability`.

In the current editor milestone, **Run App** provides real document upload, RAG indexing, pgvector
retrieval, and configured Ollama/OpenRouter execution inside the shared Preview renderer. **Stop**
returns to isolated simulation, and **Apply changes** prepares a new immutable version after editor
changes. Selected files remain transient in the browser. CRUD keeps Preview's existing optional
project-data mode; email and CV remain simulated there. A generated-app iframe, runtime console,
and automatic preview-version/vector cleanup are not implemented yet.

For a generated app hosted separately from the backend, configure:

```text
VITE_NOVY_RUNTIME_BASE_URL=https://api.example.com
```

Configure `NOVY_RUNTIME_CREDENTIALED_ORIGINS` with every exact generated-app origin that uses runtime
identity or CV. For cross-site HTTPS deployments, set
`NOVY_RUNTIME_SESSION_COOKIE_SAMESITE=none`, keep secure cookies enabled, and provide a random
`NOVY_RUNTIME_AUTH_SECRET` of at least 32 characters. The runtime returns its double-submit CSRF
token only through credentialed auth/session responses; generated apps retain it in memory.

`NOVY_VISION_MODE=development` enables deterministic local simulation and is rejected in production.
For the experimental self-hosted university demonstration:

```powershell
uv sync --extra dev --extra vision
uv run python scripts/setup_vision_models.py --confirm
uv run python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b'=').decode())"
```

Place the generated key in ignored `.env` as `NOVY_VISION_TEMPLATE_ENCRYPTION_KEY`, set a runtime auth
secret of at least 32 characters, and select `NOVY_VISION_MODE=deepface`. The setup command downloads
only five commit-pinned SFace, MiniFASNet, and OpenCV cascade artifacts and verifies their checked-in
sizes and SHA-256 hashes. Application runtime downloads are rejected. Losing the encryption key makes
existing enrollments unreadable and requires re-enrollment.

The adapter accepts bounded JPEG, PNG, and WebP images, runs synchronous inference off the event loop
with bounded concurrency, and stores only an AES-256-GCM encrypted normalized embedding. It remains a
single-image educational demonstration, not certified liveness or biometric authentication. Keep
vision disabled in production until a production provider, retention policy, and operational review
are explicitly approved. Raw camera captures are kept as browser `Blob`s and are not written to
project JSON, app data, logs, exports, database rows, or persistent browser storage.

### Generated-app RAG

Generated applications execute their RAG nodes through backend-owned connection profiles. The builder
selects a profile in the Logic workspace; the project document stores only the profile identifier and
never a credential.

```text
NOVY_RAG_MODE=disabled
NOVY_RAG_OLLAMA_BASE_URL=http://127.0.0.1:11434
NOVY_RAG_OLLAMA_EMBEDDING_MODEL=embeddinggemma-2:270m-q8_0-text
NOVY_RAG_OLLAMA_CHAT_MODELS=qwen3:4b-instruct
NOVY_RAG_OPENROUTER_API_KEY=
NOVY_RAG_OPENROUTER_CHAT_MODELS=
```

`NOVY_RAG_MODE=disabled` rejects every RAG action with `rag_not_configured`. `development` enables
the configured local profiles. `live` additionally requires an OpenRouter key for its remote chat
profiles. Ollama must stay bound to loopback. OpenRouter requests disable provider fallback and
require parameter support, so a model never silently moves to a different provider.

Enable RAG in this order:

1. Run `uv run alembic upgrade head`. PostgreSQL needs the `vector` extension, which the migration
   enables.
2. Set `NOVY_RAG_MODE` and the provider values, then confirm `GET /api/v1/runtime-profiles` lists
   the expected profiles.
3. Upload project document sources through the editor or
   `POST /api/v1/projects/{projectId}/rag/files`. Text, Markdown, HTML, and PDF are extracted in
   memory; uploaded binaries are discarded.
4. Publish the app and run an ingestion workflow, then a chat workflow.

Remote document sources are fetched with HTTPS-only production requests, DNS revalidation before
every request and redirect, and rejection of loopback, private, link-local, multicast, reserved,
and credential-bearing targets.

### Developer-only university evaluation

Phase 7 is limited to local developer testing. Do not put names, emails, student numbers, or other
identifiers in directory names. For the minimal prototype, capture at least five varied genuine
images and one phone-screen replay for one developer:

```powershell
uv run python scripts/capture_vision_evaluation.py --participant p01 --category genuine --count 5
uv run python scripts/capture_vision_evaluation.py --participant p01 --category screen_replay --count 1
```

Additional `p02`–`p05` developers are optional and enable different-developer rejection measurement
and recognition-threshold selection. The headless capture waits for Enter and writes JPEGs only under
ignored `vision_evaluation/samples/`. Then produce the aggregate-only report:

```powershell
uv run python scripts/evaluate_vision_models.py
```

The report contains participant/sample counts, genuine acceptance, screen-replay rejection,
failure-to-acquire count, latency, baseline metrics, and a demonstration-only liveness threshold.
With only one developer, different-developer rejection and recognition-threshold selection are
explicitly unavailable. It never contains participant IDs, filenames, embeddings, or images. Review
the report, then rerun with explicit erasure confirmation:

```powershell
uv run python scripts/evaluate_vision_models.py --erase-media-after --confirm-erase DELETE-LOCAL-VISION-MEDIA
```

The erasure command only removes a capture directory carrying Novy's exact marker file. Database or
filesystem backups remain outside this local evaluation workflow.

Local/test email mode returns side-effect-free delivery IDs. Production email can use Resend by
setting `NOVY_EMAIL_MODE=resend`, `NOVY_RESEND_API_KEY`, and a verified
`NOVY_EMAIL_FROM_ADDRESS`. Provider errors are sanitized and requests use idempotency keys.
"# backend-main" 
