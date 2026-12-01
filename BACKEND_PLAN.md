# Novy Backend Implementation Plan

**Last reviewed:** 2026-11-18

## 1. Goal and implementation order

Build the production backend for the Novy no-code web application builder in this priority order:

1. Builder registration, login, and secure sessions.
2. Export a project as a real, buildable React/Vite application with static UI.
3. Persist projects, collection schemas, and records remotely.
4. Execute supported non-AI workflow nodes and connect generated apps to runtime APIs.
5. Add deployment orchestration and production hardening.
6. Add the explicitly approved local builder assistant behind deterministic contracts.
7. Add separate generated-app identity and provider-neutral Computer Vision behind one-time media
   challenges; require an explicit provider decision before production activation.

The implemented website-project extension adds persisted `app` / `website` project metadata and
height-elastic generated website pages. It originally shipped in schema v13 and remains compatible
with current schema v14. See
`WEBSITE_PROJECTS_PLAN.md` for its contracts and verification gates.

Generated-app AI/RAG/vector/agent nodes are now implemented behind the Phase 12 boundary with
explicit provider selection, project-scoped pgvector persistence, and fail-closed defaults. A
general generated-app code or tool agent, platform administration, native applications, and custom
domains remain deferred. Computer Vision is approved at the provider-neutral contract,
identity, persistence, generated-client, and development-simulation layers. Real production biometric
processing remains blocked until a provider is explicitly selected and implemented.

## 2. Current contract baseline

The frontend repository is located at `C:\Users\Calexx\Desktop\novy-web`. It currently provides:

- `AuthRepository`, `ProjectRepository`, `AppDataRepository`, and `DeploymentRepository` seams.
- A versioned ProjectDTO; current output is schema v14 with strict schema-v13 compatibility.
- Generated-app manifest v2 and generated layout v2.
- Responsive mobile/tablet/desktop component geometry and appearance.
- Multiple screens and explicit static/dynamic routes.
- Event, condition, action, edge, and dynamic input-mapping contracts.
- Project database, collection, field, record identity, and record DTOs.
- Local repositories and safe preview simulation that must be replaced by API repositories.

Contract versions must be verified before implementation because the frontend may evolve.

## 3. Target architecture

Use one FastAPI deployment initially, separated internally into three modules:

### 3.1 Builder control plane

- Authentication and profiles.
- User-owned projects and autosave.
- Project databases, collection schemas, and records.
- Export and deployment commands.

### 3.2 React app generator

- Validates versioned project/manifest contracts.
- Normalizes layouts and routes.
- Generates deterministic React/TypeScript/Vite source.
- Returns source archives and later deployment artifacts.

### 3.3 Generated-app runtime

- Serves declared collection data to published/generated applications.
- Executes declared protected actions by immutable action ID.
- Remains isolated from builder APIs and builder sessions.

These are modules rather than microservices until demonstrated scaling or security requirements
justify separate deployments.

## 4. Recommended technical baseline

- Python 3.13.
- FastAPI, Uvicorn, Pydantic 2, and pydantic-settings.
- Supabase Auth for builder identity.
- PostgreSQL, SQLAlchemy 2 async, `asyncpg`, and Alembic.
- JSONB for project documents, collection field definitions, and record values.
- `httpx` for provider integrations.
- pytest, pytest-asyncio, and HTTPX ASGI tests.
- Generated React + TypeScript + Vite applications using React Router.

Use one primary database for the initial version. Avoid adding MongoDB, Redis, object storage, or a
job queue until a phase requires them.

---

## Phase 0 — Repository governance and contract lock

### Work

1. Replace the copied property-platform `AGENTS.md` with Novy-specific rules.
2. Record both repository paths in both projects' `AGENTS.md` files.
3. Establish the initial Python package, formatting, typing, testing, and migration conventions.
4. Create backend contract fixtures from actual frontend mapper output:
   - Blank project.
   - Landing page.
   - Login form.
   - Student list.
   - Notes CRUD project.
   - Nested responsive layout.
   - Multi-screen project with a dynamic record route.
   - Valid and invalid graph examples.
5. Add a contract compatibility matrix covering Project schema, manifest, and layout versions.

### Exit criteria

- Backend instructions contain no unrelated rental-platform concepts.
- Current supported and deferred Novy features are explicit.
- Frontend-produced fixtures parse in backend contract tests.
- Schema version behavior is documented rather than inferred.

## Phase 1 — Minimal backend foundation

### Project structure

```text
app/
├── domain/          # Pure entities, contracts, validation, and errors
├── application/     # Use cases and application DTOs
├── infrastructure/  # Database, auth, generation, email, deployment implementations
├── presentation/    # FastAPI routes, Pydantic schemas, DI, exception mapping
└── main.py
migrations/
generator_template/
tests/
├── unit/
├── api/
├── integration/
├── contract/
└── generation/
```

### Work

1. Initialize `pyproject.toml` with pinned application and development dependencies.
2. Add typed settings and `.env.example`.
3. Configure structured logging and request IDs.
4. Add exact-origin credentialed CORS configuration.
5. Add a stable API error envelope.
6. Configure SQLAlchemy async sessions and Alembic's async environment.
7. Implement `/health/live` and `/health/ready`.
8. Establish unit, API, integration, contract, and generation test markers.

### Exit criteria

- The application starts locally.
- Health endpoints pass.
- An empty database upgrades to the latest migration.
- OpenAPI generation works.
- All initial quality gates run in CI or an equivalent local command.

## Phase 2 — Builder registration and login

This is the first user-facing backend milestone.

### Persistence

Use Supabase Auth for credentials. Create a backend `profiles` table with:

- `user_id`
- `display_name`
- `email`
- `status`
- `created_at`
- `updated_at`

Do not store passwords or duplicate Supabase password hashes.

### API

```text
POST /api/v1/auth/register
POST /api/v1/auth/login
GET  /api/v1/auth/session
POST /api/v1/auth/refresh
POST /api/v1/auth/logout
```

The successful session payload must map directly to the frontend `User` entity:

```json
{
  "id": "user-id",
  "displayName": "Builder Name",
  "email": "builder@example.com"
}
```

### Session security

1. Store access and refresh credentials in separate `HttpOnly` and `Secure` cookies.
2. Use an appropriate same-site policy and explicit cookie paths.
3. Rotate refresh credentials.
4. Protect state-changing cookie-authenticated requests against CSRF.
5. Use exact CORS origins and credentialed requests.
6. Rate-limit registration, login, and refresh.
7. Return a generic invalid-credentials result instead of revealing account existence.
8. Never log credentials or token/cookie contents.

### Frontend connection

1. Add `ApiAuthRepository` in `novy-web`.
2. Configure the central Axios client for credentials and CSRF.
3. Normalize API errors to typed domain errors.
4. Update the frontend's separate unknown-email/wrong-password handling to one
   `invalid-credentials` error.
5. Keep demo login development-only or protect it behind an explicit non-production endpoint.
6. Test registration, login, reload restoration, logout, expiry, and unavailable-backend states.

### Acceptance gate

- A builder can register and log in.
- Reload restores the session.
- Logout invalidates protected access.
- Protected deep links resume after login.
- No token is stored in localStorage or sessionStorage.
- Invalid credentials do not reveal whether an account exists.

## Phase 3 — Static React project export

This phase precedes remote project persistence. The frontend can already produce a complete
manifest, allowing export to be delivered immediately after authentication.

### Initial API

```text
POST /api/v1/exports/react
Content-Type: application/json
Body: GeneratedAppManifestDTO v2
Response: application/zip
```

After remote projects exist, add:

```text
POST /api/v1/projects/{projectId}/exports/react
```

Both endpoints must call the same generator use case.

### Validation

Validate:

- Manifest, project, and layout versions.
- Unique screen, component, graph, node, edge, collection, and field IDs.
- Unique and valid routes and route-parameter mappings.
- Component hierarchy and maximum depth.
- Behavior, graph, edge, action, component, screen, and collection references.
- Graph cycles, incoming-edge limits, and typed ports.
- Input mappings and referenced node outputs.
- Payload, node-count, route-count, and archive-size limits.
- Security flags stating that secrets, raw media, and biometric templates are absent.

### Generated source

Produce a real editable project:

```text
generated-app/
├── src/
│   ├── generated/project.ts
│   ├── generated/layout.ts
│   ├── generated/routes.ts
│   ├── runtime/ComponentRenderer.tsx
│   ├── runtime/ScreenRenderer.tsx
│   ├── runtime/responsive.ts
│   ├── runtime/theme.ts
│   ├── App.tsx
│   ├── main.tsx
│   └── styles.css
├── index.html
├── package.json
├── package-lock.json
├── tsconfig.json
├── vite.config.ts
├── README.md
└── UNSUPPORTED_FEATURES.md
```

### Static renderer coverage

Support all current visual component types, nested layout, ListView item frames, appearance and dark
overrides, breakpoint inheritance, hidden state, static records, explicit routes, dynamic route
parameters, and accessibility labels.

At this phase:

- Logic metadata is exported but not executed.
- Collection-backed lists show their empty state because manifest v2 excludes records.
- RAG, AI, and CV actions are listed as unsupported.
- Unsupported actions never silently report success.

### Frontend connection

Add a **Download React app** action to the deployment screen. Keep the existing manifest download as
a separate diagnostics action. Display backend validation, generation, timeout, and network errors.

### Acceptance gate

For blank, landing, login, student-list, and Notes fixtures:

- ZIP extraction succeeds without unsafe paths.
- `npm ci` succeeds.
- TypeScript typecheck succeeds.
- Vite production build succeeds.
- Direct route loading works.
- Responsive layouts match expected fixture behavior.
- Equivalent canonical input produces deterministic source.

## Phase 4 — Remote project persistence

### Data model

Create a `projects` table with:

- `id`
- `owner_id`
- `name`
- `schema_version`
- `document` JSONB
- `revision`
- `created_at`
- `updated_at`
- Optional `deleted_at`

Keep the project document as one versioned aggregate rather than relationalizing each component.

### API

```text
GET    /api/v1/projects
POST   /api/v1/projects
GET    /api/v1/projects/{projectId}
PUT    /api/v1/projects/{projectId}/document
PATCH  /api/v1/projects/{projectId}
POST   /api/v1/projects/{projectId}/duplicate
DELETE /api/v1/projects/{projectId}
```

### Rules

1. Scope every query by authenticated owner ID.
2. Return `404` for missing and inaccessible projects.
3. Validate versioned project documents at the API boundary.
4. Use ETags or expected revisions for autosave.
5. Return `409 Conflict` for stale saves.
6. Create a project and its template data blueprint in one transaction.
7. Preserve IDs and schema migrations when importing existing local projects.

### Frontend connection and migration

1. Add `ApiProjectRepository` without changing presentation components.
2. Add an explicit local-project import experience after login.
3. Upload current ProjectDTO and local app data.
4. Preserve local data after import until the user confirms success.
5. Mark imported projects to prevent accidental duplicate imports.

### Acceptance gate

- Users only see their own projects.
- Create, list, open, rename, duplicate, autosave, and delete work remotely.
- Concurrent stale autosave does not overwrite newer work.
- Template provisioning is atomic.
- Existing local projects can be imported safely.

## Phase 5 — App data persistence

### Data model

Create:

- `project_databases`
- `data_collections`
- `data_records`

Keep collection fields and record values in JSONB while preserving relational project, database,
collection, and ownership boundaries.

### API

```text
GET/POST          /api/v1/projects/{projectId}/databases
PATCH/DELETE      /api/v1/projects/{projectId}/databases/{databaseId}
GET/POST          /api/v1/projects/{projectId}/collections
GET/PUT/DELETE    /api/v1/projects/{projectId}/collections/{collectionId}
GET/POST          /api/v1/projects/{projectId}/collections/{collectionId}/records
PUT/DELETE        /api/v1/projects/{projectId}/collections/{collectionId}/records/{recordId}
```

### Validation

- Unique field IDs and keys.
- Supported text, number, boolean, and date values.
- Required-field enforcement.
- Unknown-field rejection.
- Valid backend-generated identifier key with no field collision.
- Transactional schema updates and cascades.
- Cross-project reference rejection.

### Frontend connection

Add `ApiAppDataRepository`. Preview remains isolated by default; only the existing explicit saved-data
mode may write remote records.

### Acceptance gate

The Notes template works against remote data for insert, list, detail navigation, prefill, update,
detail delete, and card-menu delete. Every successful mutation returns canonical record data.

## Phase 6 — Generated client logic runtime

The browser must execute browser-only effects rather than sending all nodes to the server.

### Client-side support

- Click, change, and screen-load triggers.
- If/Else conditions.
- Change Text.
- Show Message.
- Navigate.
- Set Variable.
- Set Theme (Light, Dark, System, or Toggle).
- Set Component Value.
- Add Local List Item.
- Refresh Collection/refetch.
- Load Chart Data and Load List Items: browser-owned Logic actions that resolve an immutable
  collection query into widget runtime state. Widget props and Inspectors must not hold direct
  collection/database bindings.

### Runtime state

Manage component values, text overrides, variables, local ListView additions, Logic-loaded chart and
list data, current repeated-item context, route context, previous outputs, collection caches, and
in-flight execution guards.

Resolve literal, component, list-item, variable, and previous-node expressions in the client. Do not
trust the browser to invent protected session identity.

### Acceptance gate

A generated app can execute a fully client-side graph, branch through conditions, navigate dynamic
routes, and update local visual state without backend calls.

## Phase 7 — Non-AI server nodes and runtime API

### Server-supported actions

- Get Records.
- Get Record.
- Insert Record.
- Update Record.
- Delete Record.
- Send Email.
- Generated-application RAG actions under the Phase 12 boundary.

### Immutable app versions

Store a validated immutable manifest/app version before exposing runtime actions. A public generated
application must not submit replacement action definitions or arbitrary collection IDs.

Suggested API:

```text
GET  /runtime/v1/apps/{appId}/collections/{collectionId}/records
POST /runtime/v1/apps/{appId}/actions/{actionId}/execute
```

The backend loads the action by ID, confirms that it belongs to the immutable app version, validates
its declared collection/fields/mappings, executes it, and returns a structured output plus the
`success` or `error` branch.

### Client reconciliation

- Insert returns and appends/prepends the canonical record as declared.
- Update replaces the cached record with the canonical response.
- Delete removes the record from every view using that collection.
- Normal mutations rerender bound ListViews without a mandatory Refresh node.
- Failures leave cached data unchanged and follow the error branch.

### Email

Define an `EmailDelivery` interface. Start with fake and development adapters, then add one selected
production provider. Apply recipient validation, size limits, rate limits, safe content handling,
delivery IDs, and sanitized provider errors.

### Generated-app authentication boundary

Builder and generated-app end-user identities are separate. The current frontend can reference
`session.user.*` but does not define generated-app login actions. Until that contract exists,
session mappings without configured runtime auth must return a clear auth-required error; they must
never substitute the builder's identity.

### Explicitly unsupported actions

Deprecated granular RAG actions (`rag-index`, `rag-query`, `rag-remove`, `vector-upsert`,
`vector-delete`, `query-embedding`, `vector-retrieve`, `llm-generate`) and all CV actions return a
structured unsupported-capability error and follow the error branch when one exists.

### Acceptance gate

A generated Notes app can load, insert, update, navigate to, and delete real records; all views stay
synchronized; success/error branches are correct; and undeclared actions or collections are denied.

## Phase 8 — Deployment integration

**Implementation status (2026-11-14):** Implemented behind provider-neutral ports with persisted
targets/history, asynchronous FastAPI background submission using an independent database session,
Vercel source uploads/provider builds, Netlify constrained local builds/static ZIP deploys, and
frontend status polling. Automated adapters use mocked provider transports; live provider calls
remain unverified until platform tokens and a public backend origin are configured.

### Deployment records

Persist project ID, immutable app-version ID, environment, provider, provider job ID, status, URL,
sanitized error, and lifecycle timestamps.

### API

```text
GET  /api/v1/projects/{projectId}/deployments
POST /api/v1/projects/{projectId}/deployments
GET  /api/v1/projects/{projectId}/deployments/{deploymentId}
```

### Pipeline

1. Authorize and load the saved project.
2. Validate project and app-data schema.
3. Freeze an immutable manifest version.
4. Generate source/build assets.
5. Submit to the deployment provider.
6. Poll or receive provider status.
7. Persist success or failure.
8. Preserve the previous successful live deployment after failure.

Long builds must not block a normal API request. Introduce a job queue only in this phase if the
selected deployment provider cannot perform the build asynchronously.

### Acceptance gate

- Deployment history is remote and project-scoped.
- A successful release returns a real URL.
- A failed release reports a useful sanitized error.
- The prior successful deployment remains live after failure.

## Phase 9 — Security and release hardening

### Security

- Exact CORS allowlist and CSRF protection.
- Rate limits for auth, generation, runtime actions, and email.
- Request, manifest, graph, tree-depth, and archive limits.
- ZIP path and filename safety.
- No shell interpolation or user code evaluation.
- No secrets in generated bundles.
- Cross-user/project integration tests.
- Runtime action allowlisting from immutable versions.
- Dependency, secret, and migration scanning.

### Observability

- Correlation IDs and structured logs.
- Auth, generator, runtime action, and deployment metrics.
- Sanitized provider errors.
- Liveness and readiness checks.

### Performance

- Ownership and update-time indexes.
- Project/collection record indexes.
- Record pagination.
- Canonical manifest hashes and immutable artifact caching.

## Phase 10 — Local builder assistant and grounded help

### Implemented boundary

- A provider registry exposes restricted OpenCode, loopback Ollama, and optional direct OpenRouter
  adapters behind `AssistantModel`. Selection is explicit per editor session; unavailable providers
  fail closed and never trigger automatic fallback.
- The model returns strict `AppBlueprintV1` JSON for screens, components, workflows, conditions, and
  collection schemas. It never returns Project v14, manifest v2, source code, or direct database
  commands.
- Novy deterministically compiles and validates each blueprint into a Project v14 preview and new
  project-scoped collection schemas.
- Generation does not mutate persistence. Acceptance requires the proposal base revision and applies
  the project document plus collection schemas in one transaction; stale proposals return
  `409 stale_revision`.
- Compact context excludes records and secrets, strict JSON Schema output receives bounded repair
  when invalid, and provider failures do not trigger another model or endpoint.
- A versioned provider-neutral Builder Skill Pack selects only relevant approved recipes and golden
  examples for the current request. Deterministic completion and quality gates enforce essential
  create/form/landing structure, screen reachability, required field mappings, and safe record
  context before preview; arbitrary repository access remains unnecessary and denied.
- A separate provider-neutral Design Skill Pack distills 21 approved design disciplines into bounded,
  request-selected build guidance and quality gates. The full licensed corpus remains available to
  citation-grounded Ask Novy retrieval rather than being injected wholesale into generation prompts.
- Models select a strict visual-direction preset and a flat, bounded layout list rather than CSS or
  recursive component trees. The deterministic compiler owns the allowlisted light/dark palettes,
  typography, radii, density, screen surfaces, reusable styles, nested column/row/container geometry
  (including centered layouts and surface borders), concise ListView hierarchy, route-aware record
  IDs, and responsive website section structure. Minimalist/centering requests are enforced by a
  deterministic Design Polish pass rather than model discretion.
- Pending proposals accept bounded conversation and a validated draft blueprint so builders can
  refine them without persistence before explicit acceptance.
- Explicitly approved scope expansion (2026-11-23): Build app mode may author document-chat/RAG apps
  through two composite blueprint actions (`ingest-document`, `answer-with-documents`). Novy
  deterministically expands them into the canonical ingestion and retrieval graphs with resource
  edges, embeddings, reranking, prompt, agent, and backend-resolved profile ids. The model never
  emits low-level RAG nodes, endpoints, credentials, or provider secrets. Profile selection is an
  explicit allowlist from the configured registry; disabled, unavailable, or hallucinated profiles
  fail closed without fallback, and the preview discloses locality and cost. Generated bundles still
  contain only action ids and never keys, raw embeddings, or uploaded media.
- Ask Novy mode retrieves from a curated PostgreSQL-backed documentation index using local embeddings,
  hybrid semantic/exact-token ranking, and backend-validated source citations. This builder help
  capability does not itself enable or modify generated-app RAG or AI actions.
- OpenCode sessions use a pinned model and deny every tool; OpenCode/OpenRouter may receive one
  validated image, while the existing preview and explicit acceptance boundary remains authoritative.
- An authenticated capability probe checks `/v1/models` and can explicitly test a minimal
  structured-output request before a model is relied upon.

### Acceptance gate

- The editor waits for autosave, previews proposal counts and details, and offers explicit Apply and
  Reject controls.
- Closing/reopening the sheet preserves the current conversation for the editor session.
- Project and app-data caches adopt the accepted backend response and refreshed collection snapshot.
- Representative collection app, website/form, and document-chat benchmark prompts compile into
  validation-clean Project v14 previews with complete design systems and no provider fallback.
- Document-chat proposals keep the file-input and chat widgets when the builder only requests
  responsive layout changes, and exportable manifests pass semantic validation.
- Contract, provider, compiler, API, repository, hook, and accessible UI tests pass.

## Phase 11 — Generated-app identity and Computer Vision

### Approved boundary

- Passwordless email codes remain available for user-scoped generated-app features and establish
  sessions that never reuse builder identities, tokens, cookies, or authorization.
- CV Liveness, CV Enroll, and CV Verify resolve immutable app-version actions by ID and accept only
  declared mappings plus bounded multipart camera media after a one-time server challenge.
- Enrollment requires dynamically mapped consent but no email or prior sign-in. It creates an opaque
  generated-app user when necessary and a signed long-lived HttpOnly same-device binding to the
  active credential. Verification identifies the candidate through that binding, resolves provider
  references and thresholds on the server, and establishes a short-lived runtime session only after
  liveness and matching succeed. Clearing browser data or changing devices requires re-enrollment.
- Raw media remains an in-memory browser `Blob`, is sent directly to the provider boundary, and is
  excluded from project JSON, app data, logs, generated bundles, and persistent browser storage.
- Relational metadata supports challenges, runtime users/sessions, consent, provider references, and
  credential revocation. Credentialed runtime CORS uses exact generated-app origins and CSRF tokens.
- The deterministic development adapter is simulation-only and production configuration rejects it.
  A real provider adapter, credentials, retention terms, and operational review require a separate
  explicit provider-selection decision.

### Acceptance gate

- Challenge replay, undeclared inputs, missing consent, cross-project sessions, oversized media, and
  revoked credentials fail closed with stable errors.
- Enrollment and verification tests prove account-free same-device identity, binding tamper and
  revocation handling, and successful biometric session issuance without persisting raw media.
- Representative CV exports typecheck and build with their pinned React/Vite toolchain.
- Production cannot start with the development vision provider.

## Phase 12 — Generated-application RAG

### Approved boundary

- The current Logic Builder RAG node set executes server-side for generated applications:
  Document Loader, Text Splitter, Embedding Model, Vector Store (upsert, delete, retrieve-tool),
  Reranker, Prompt Template, Conversation Memory, and a restricted AI Agent. Chat Input and Chat
  Output remain browser-owned.
- Actions are resolved by ID from an immutable validated app version. Attached resource edges are
  resolved from that same manifest, so the client never submits provider configuration, index
  names, namespaces, collection names, or action definitions.
- Provider selection is explicit and backend-owned. Ollama supplies loopback chat and embeddings;
  OpenRouter supplies remote chat with provider fallback disabled. There is never automatic
  fallback between providers, models, or profiles, and `NOVY_RAG_MODE=disabled` fails closed.
- Credentials, raw embeddings, provider responses, and internal prompts never reach the client,
  project JSON, app data, logs, or generated bundles. Public outputs carry opaque references only.
- Vector persistence uses pgvector in the existing primary database, scoped to the owning project
  and cascading on project deletion. Cross-project reads and writes are impossible.
- Citations are derived from retrieved chunk identity on the server. The model never authors
  citation claims.
- The AI Agent is not a general code or tool agent. It accepts only declared Vector Store retrieval
  tools, bounds iterations, and treats retrieved context as untrusted data.
- Deprecated granular RAG actions stay parseable but fail closed with `unsupported_capability`.

### Acceptance gate

- All five Document Loader sources work within their security bounds, and private, loopback,
  metadata, and credential-bearing remote targets are rejected.
- Representative ingestion and chat graphs execute end to end with stable canonical outputs and
  error branches.
- A retried execution ID cannot duplicate provider calls or memory appends.
- Retrieval, memory, and file sources are isolated by project and by declared scope.
- Production configuration cannot start without an explicit provider decision, and disabling RAG
  leaves indexed data intact.

## 5. Verification strategy

### Backend gates

Run the configured equivalents of:

```text
ruff check .
mypy app
pytest
alembic upgrade head
```

### Generated-app gates

For representative fixtures:

```text
npm ci
npm run typecheck
npm run build
```

### Frontend integration gates

At coordinated milestones in `C:\Users\Calexx\Desktop\novy-web`:

```text
npm run typecheck
npm test -- --run
npm run build
```

## 6. Milestones

### Milestone A — Real accounts

Phases 0–2. Builders register, log in, restore sessions, and log out through the real backend.

### Milestone B — Downloadable React app

Phase 3. An authenticated builder downloads a static, type-safe, buildable React/Vite project.

### Milestone C — Cloud projects and data

Phases 4–5. Projects, autosave, schemas, and records are remotely persisted and user-scoped.

### Milestone D — Non-AI runtime

Phases 6–7. Client UI actions, conditions, navigation, CRUD, refresh, and email work without AI,
RAG, or CV execution.

### Milestone E — Real publishing

Phases 8–9. Generated apps can be deployed, monitored, and safely rolled forward while preserving
the prior live version after failures.

### Milestone F — Structured builder assistant

Phase 10. Builders can request, refine, and inspect complete local app proposals, ask grounded Novy
documentation questions, then explicitly apply a revision-safe deterministic Project v13 and
collection-schema transaction.

### Milestone G — Provider-neutral biometric runtime

Phase 11. Generated apps can use passwordless identity for user-scoped features or independently
enroll an opaque same-device biometric identity with explicit consent, perform challenged
liveness/verification, revoke credentials, and receive a separate short-lived app session after
successful face unlock. Production activation remains gated on a real provider.

### Milestone H — Grounded generated applications

Phase 12. Generated applications can ingest project documents, index them, retrieve grounded
context, and answer questions with backend-derived citations through explicitly selected local or
remote models.
