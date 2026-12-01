# AGENTS.md — Novy Backend Engineering Rules

All contributors and AI agents working in this repository must follow these rules.

## 1. Repository locations

- **Backend repository (this project):** `C:\Users\Calexx\Desktop\novy-backend`
- **Frontend repository:** `C:\Users\Calexx\Desktop\novy-web`

The repositories are separate applications. Backend code belongs here. Frontend React code belongs
in `novy-web`. Coordinate contract changes across both repositories without copying backend business
logic into the frontend or frontend framework code into the backend.

## 2. Product goal and scope

Novy is a no-code **web application and website builder**. Application builders create responsive
React web apps or scrolling websites through a visual editor, configure event-condition-action
workflows, manage project-scoped data, export generated React projects, and later publish them.

The backend is responsible for:

- Builder registration, login, sessions, and profile lookup.
- User-owned project persistence and authorization.
- Project database, collection schema, and record persistence.
- Validation of versioned frontend contracts.
- Deterministic React/Vite project generation and source export.
- Generated-application runtime APIs for approved non-AI actions.
- Separate generated-app passwordless identity plus provider-neutral liveness, biometric enrollment,
  verification, credential revocation, and session establishment through protected runtime APIs.
- Deployment orchestration, status, history, and live URLs when that phase is implemented.
- Generated-application RAG execution for the current Logic Builder node set: document loading,
  chunking, embedding, project-scoped vector storage, retrieval, reranking, prompt compilation,
  conversation memory, and a restricted retrieval-only AI Agent through explicitly selected
  Ollama or OpenRouter profiles.
- Builder-assistant app proposals and citation-grounded Novy documentation help through an explicit
  OpenCode, loopback Ollama, or optional OpenRouter selection. Ollama supplies local embeddings;
  providers never fall back automatically. This is separate from generated applications.

The following are deferred unless the user explicitly changes scope:

- A general generated-app code or tool agent, and generated-app model use beyond the explicitly
  selected RAG profiles.
- Automatic provider fallback for the builder assistant or for generated-app RAG. Remote providers
  require explicit selection and clear locality/cost disclosure.
- A real production Computer Vision provider adapter remains deferred until a provider is explicitly
  selected. Development simulation must never be represented as production biometric processing.
- Platform-administration screens and multi-role account administration.
- Custom domains and native mobile/desktop app generation.

Novy currently has one builder role. Do not introduce property-rental roles, unrelated moderation,
bookings, messaging, or other concepts from the project from which the old instructions were copied.

## 3. Canonical product and contract sources

Before changing authentication, projects, app data, generation, runtime execution, or deployment,
review the relevant files in the frontend repository:

1. `C:\Users\Calexx\Desktop\novy-web\AGENTS.md`
2. `C:\Users\Calexx\Desktop\novy-web\PROGRESS.md`
3. `C:\Users\Calexx\Desktop\novy-web\project_information\PD6_A-04.pdf`
4. `C:\Users\Calexx\Desktop\novy-web\docs\pd6-traceability.md`
5. `C:\Users\Calexx\Desktop\novy-web\src\data\dto\project.dto.ts`
6. `C:\Users\Calexx\Desktop\novy-web\src\data\dto\appData.dto.ts`
7. `C:\Users\Calexx\Desktop\novy-web\src\data\dto\deployment.dto.ts`
8. `C:\Users\Calexx\Desktop\novy-web\src\data\dto\generatedApp.dto.ts`
9. `C:\Users\Calexx\Desktop\novy-web\src\data\mappers\`
10. `C:\Users\Calexx\Desktop\novy-web\src\domain\validation\`

When documentation conflicts, use this priority:

1. Canonical PD6 product baseline and explicit current scope decisions.
2. Frontend domain contracts, DTOs, mappers, validation, migrations, and tests.
3. Frontend `PROGRESS.md`.
4. Supplemental discussion documents.

At the time this file was written, the current handoff is Project schema v14, generated-app
manifest v2, and generated layout v2. Verify current constants before implementation; do not assume
these versions will remain fixed.

## 4. Planned technical baseline

Only report libraries as implemented after they are actually installed and imported. The planned
baseline is:

- Python 3.13.
- FastAPI and Uvicorn.
- Pydantic 2 and pydantic-settings.
- Supabase Auth for builder identity.
- PostgreSQL for profiles, ownership, projects, app data, artifacts, and deployments.
- SQLAlchemy 2 async with `asyncpg`.
- Alembic migrations.
- `httpx` for external HTTP integrations.
- pytest and pytest-asyncio.

Use one primary database for the initial implementation. Do not add MongoDB, Redis, object storage,
or a task queue until a demonstrated requirement justifies the operational cost.

## 5. Clean Architecture dependency rule

Use the following dependency direction:

```text
app/domain          <- pure entities, value objects, repository/service interfaces, errors
app/application     <- use cases and application DTOs; depends only on domain
app/infrastructure  <- SQLAlchemy, Supabase, generator, email, and provider implementations
app/presentation    <- FastAPI routes, Pydantic schemas, dependencies, exception mapping
```

- `domain` must not import FastAPI, Pydantic, SQLAlchemy, Supabase, or provider SDKs.
- `application` must not import `infrastructure` or `presentation`.
- Infrastructure implements interfaces owned by the domain/application boundary.
- FastAPI dependency composition belongs in `presentation/dependencies.py` or the application
  bootstrap, not inside use cases.
- Never return ORM models directly from routes.
- Never pass Pydantic request models into core domain logic.

## 6. Authentication and authorization rules

- Use Supabase Auth for passwords; do not create a second password store.
- Never log credentials, access tokens, refresh tokens, API keys, or cookie contents.
- Prefer `HttpOnly`, `Secure`, appropriately scoped cookies for browser sessions.
- Use exact credentialed CORS origins; never combine credentialed requests with wildcard origins.
- Protect state-changing cookie-authenticated requests against CSRF.
- Rate-limit registration, login, refresh, export, runtime actions, and email delivery.
- Every builder resource query must be scoped by the authenticated owner ID.
- Return `404` for inaccessible project resources when revealing existence would leak information.
- Builder sessions and generated-app end-user sessions are separate security realms. Never expose or
  reuse a builder session in an exported application.

## 7. Persistence and migration rules

- Store each project document as a versioned aggregate; JSONB is appropriate for the component tree
  and logic graphs.
- Keep project ownership, collections, records, app versions, and deployments relationally scoped.
- Enforce app-data field types and required values at the backend boundary.
- Use backend-generated immutable record IDs.
- Use transactions for template provisioning, cascades, and multi-record mutations.
- Use optimistic concurrency for project autosave; do not silently overwrite a newer revision.
- Every database schema change requires an Alembic migration.
- Review generated migrations manually; Alembic autogenerate output is only a candidate.
- Preserve existing Project schema versions through explicit compatibility or migration behavior.
  Never discard unknown saved nodes merely to satisfy the newest schema.

## 8. React generation rules

- Treat every manifest and project document as untrusted input, even from an authenticated builder.
- Validate IDs, references, routes, graph topology, input mappings, collection references, nesting
  depth, node counts, and payload sizes before generation.
- Generation must be deterministic for equivalent canonical input.
- Do not evaluate user-supplied code or interpolate unescaped values into executable source.
- Sanitize archive paths and generated filenames to prevent path traversal or ZIP-slip issues.
- Never place provider secrets, builder sessions, raw camera captures, or biometric data in a
  generated bundle.
- Generated projects must typecheck and build with their pinned React/Vite toolchain.
- Static export may include unsupported workflow metadata, but unsupported actions must be reported
  explicitly and must not silently execute or follow a success branch.

## 9. Generated-app runtime rules

Browser-only actions belong in the generated React runtime:

- Triggers, conditions, Change Text, Show Message, Navigate, Set Variable,
  Set Theme, Set Component Value, Add Local List Item, and Refresh Collection/refetch.
- Chat Input and Chat Output, which read the configured question component and render the answer
  plus canonical citations into their declared components.

Protected server actions belong behind runtime APIs:

- Get Records, Get Record, Insert Record, Update Record, Delete Record, and Send Email.
- CV Liveness, CV Enroll, and CV Verify through one-time challenges and bounded multipart media.
- Generated-application RAG actions: Document Loader, Text Splitter, Embedding Model, Vector Store,
  Reranker, Prompt Template, Conversation Memory, and the restricted AI Agent.

Do not accept arbitrary action definitions from a public generated app. Resolve an action by its ID
from an immutable validated app version, then enforce its declared collection, fields, mappings, and
capabilities. Mutations must return canonical record data so generated clients can reconcile caches.

Generated-app RAG resolves attached resource edges server-side, keeps provider credentials, raw
embeddings, provider responses, and internal prompts on the backend, and never falls back between
providers, models, or profiles. Computer Vision uses a provider-neutral boundary; production must
fail closed until a real provider is selected and configured. Raw biometric media must stay in
memory and must never enter project JSON, app data, logs, exports, or persistent browser storage. The
local builder assistant and its curated documentation retrieval do not change generated-app
capabilities.

## 10. API and error conventions

- Prefix public APIs with `/api/v1` and generated runtime APIs with `/runtime/v1`.
- Use camelCase JSON fields to match frontend DTOs unless an approved mapper says otherwise.
- Serialize timestamps as UTC ISO-8601 strings.
- Use a stable structured error envelope with machine-readable codes and a request ID.
- Keep OpenAPI accurate and add examples for public request/response contracts.
- Validate request size before expensive parsing or generation.

## 11. Testing and verification

Every feature, fix, migration, or refactor requires relevant tests.

- **Unit tests:** pure validation, use cases, graph rules, expression resolution, and generation.
- **API tests:** route wiring, cookies, CSRF, authorization, errors, and status codes.
- **Integration tests:** PostgreSQL repository behavior, constraints, cascades, and migrations.
- **Contract tests:** real frontend ProjectDTO and manifest fixtures.
- **Generation tests:** archive safety, deterministic output, generated TypeScript typecheck, and
  generated Vite production build.
- **Security tests:** cross-user/project access, undeclared runtime actions, payload limits, and
  unsupported capabilities.

Before completion, run the full applicable backend suite. At integration milestones, also run the
frontend typecheck, tests, and build in `C:\Users\Calexx\Desktop\novy-web`.

## 12. Documentation maintenance

- Update `CHANGELOG.md` under **Unreleased** for every repository change; keep prior history.
- Keep `PROGRESS.md` synchronized with implemented versus planned capabilities and verification.
- Update `PROJECT_STRUCTURE.md` whenever repository files or directories are added, moved, renamed,
  or removed.
- Update `BACKEND_PLAN.md` only when scope, ordering, architecture, or acceptance criteria change;
  do not mark planned work as complete there.
- Update `.env.example` when configuration names change, but never commit real secrets.

## 13. External documentation and repository analysis

- Use Context7 for current official documentation before implementing or changing library,
  framework, SDK, API, CLI, or cloud-provider behavior.
- Use Repomix to inspect relevant repository structure and contracts before non-trivial work when it
  is available for the active workspace.
- Do not guess current provider or framework APIs from memory when official documentation can be
  queried.

## 14. Delivery sequence

Follow `BACKEND_PLAN.md`. The priority order is:

1. Repository rules and foundation.
2. Builder registration/login and frontend auth integration.
3. Static React project export.
4. Remote project and app-data persistence.
5. Generated client logic runtime.
6. Non-AI server nodes and frontend/generated-app connection.
7. Deployment integration and hardening.
8. Local builder assistant and curated documentation help.
9. Generated-app identity and provider-neutral Computer Vision, with production provider selection
   as a separate explicit gate.

Do not add generated-app AI/RAG work or a production biometric provider without explicit approval.
