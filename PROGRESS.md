# Novy Backend Progress

**Last reviewed:** 2026-11-25

This document records current backend implementation status. Planned work is not production-complete.

## Repository foundation

- [x] Novy-specific contributor and architecture rules.
- [x] Website project type: `projects.project_type` persistence, the `projectType` wire contract,
  and scrolling-page rendering in generated React apps, implemented without changing Project
  schema semantics. See `WEBSITE_PROJECTS_PLAN.md`.
- [x] Reciprocal frontend/backend repository locations documented.
- [x] Detailed phased backend plan and acceptance gates.
- [x] Python 3.13 FastAPI project with pinned dependencies and a `uv` lockfile.
- [x] Typed settings loaded from `NOVY_*` environment variables.
- [x] Structured JSON logging with request correlation IDs.
- [x] Stable API error envelope with machine-readable codes.
- [x] Exact-origin credentialed CORS and request body limits.
- [x] Async SQLAlchemy 2 sessions and Alembic migration `0001_profiles`.
- [x] `/health/live` and `/health/ready` endpoints.
- [x] pytest suite covering unit, API, contract, and integration layers.
- [x] Supabase public-schema hardening: backend-owned tables have RLS enabled and direct Data API
  grants revoked from `anon` and `authenticated` roles.

## Product capabilities

- [x] Builder registration and login through Supabase Auth's REST API, including current
  `sb_publishable_...` keys without misusing them as bearer JWTs.
- [x] Development-only dummy auth mode that needs no Supabase/PostgreSQL connection, accepts any
  valid login, ignores passwords, stores accounts/profiles only in memory, and is rejected in
  production.
- [x] Secure browser sessions with `HttpOnly` access/refresh cookies and refresh rotation.
- [x] Supabase ES256 access tokens verified locally against cached JWKS, with a bounded short-TTL
  provider fallback cache for key rotation or unavailable JWKS responses.
- [x] Double-submit CSRF protection and in-process rate limits for auth endpoints.
- [x] Generic invalid-credentials responses that do not reveal account existence.
- [x] Pending-email-confirmation response when Supabase requires confirmation before login.
- [x] Local `profiles` persistence synchronized from Supabase identities.
- [x] Frontend API auth repository, credentialed Axios client, and CSRF header integration in the
  `novy-web` repository.
- [x] Authenticated `POST /api/v1/exports/react` from generated-app manifest v2.
- [x] Strict Project v13/v14 and layout v2 contracts and semantic validation for IDs, references, routes,
  component trees, logic topology, typed ports, input mappings, and security flags.
- [x] Deterministic, path-safe ZIP generation with a pinned React/Vite runtime, responsive renderer,
  explicit routes, source/archive limits, timeout, CSRF, and rate limiting.
- [x] Generated screens use a full-viewport app surface without the padded, contrasting canvas used
  to frame content inside the editor. The authored design space scales to the real viewport (up on
  large displays, height-limited so content is never clipped), fills the viewport background, and
  keeps assistant chat text readable in both themes through theme-aware color fallbacks.
- [x] Frontend deployment-screen React download with typed validation, generation, timeout, session,
  rate-limit, and network errors; diagnostics manifest export remains separate.
- [x] Owner-scoped remote project persistence and autosave, including list, create from a template,
  get, rename, duplicate, delete, and explicit browser-project import.
- [x] Persisted `app` / `website` project type with a non-null legacy-safe database default,
  create/list/get/duplicate/import response coverage, and autosave preservation.
- [x] Revision-based optimistic concurrency: quoted `ETag` responses, required `If-Match` preconditions
  (`428`), stale-save conflicts (`409 stale_revision`), and revision adoption after successful writes.
- [x] Atomic template provisioning of starter databases, collections, fields, and records alongside
  project creation, with template aliases remapped to backend-generated collection IDs.
- [x] Canonical Project schema v14 validation, strict v13 compatibility, and top-level-compatible
  legacy import for versions 1–12; future versions are rejected without discarding unknown nodes.
- [x] Canonical Project v14 output omits unset optional fields, preserving partial responsive
  inheritance instead of expanding missing geometry/visibility values to `null`.
- [x] Schema-v14 design contracts cover semantic light/dark tokens, typography/radius tokens,
  reusable styles, screen surfaces, standalone Icons, expanded Text styling, typed gradients,
  shadows/glow, blur, clipping, and responsive appearance/typography. Manifest validation enforces
  style references/types and rejects unsafe design values.
- [x] Generated React resolves design-system CSS variables and reusable styles with canvas/export
  parity for border width, font family, hidden field labels, icons, effects, and responsive text.
- [x] Generated React self-hosts normal/italic Inter and JetBrains Mono variable faces, honors one
  authored Text color throughout every text-bearing widget, and preserves semantic defaults when no
  color is authored.
- [x] Remote project database, collection, and record persistence with owner scoping, backend-generated
  immutable record IDs, field-type/required/unknown-field validation, and cascade behavior.
- [x] One-request project app-data snapshot for the editor; ownership, databases, collections, and
  records are resolved by one SQL statement instead of a request/query waterfall.
- [x] Generated client logic runtime for click/change/load triggers, conditions, Change Text, Show
  Message, navigation with record routes, variables, component values, local list additions,
  collection refetch, expression resolution, prior outputs, and in-flight guards.
- [x] Browser-only Set Theme logic supports Light, Dark, System, and Toggle; generated apps persist
  the preference locally and react to operating-system theme changes without a runtime API call.
- [x] Generated React website pages calculate their responsive content height and scroll without
  clipping; app projects retain their fixed-viewport surface.
- [x] Immutable content-addressed app versions created during source export; generated bundles contain
  a public app ID but no builder session, record data, or provider secrets.
- [x] Authenticated real editor runtime previews prepare the current manifest as an immutable
  content-addressed app version without generating a ZIP, then reuse the public `/runtime/v1`
  immutable-action contracts. Preview Vector Store actions use deterministic owner/project-specific
  `novy-preview-*` namespaces so their embeddings do not pollute published-app vector indexes.
- [x] Run App CRUD uses an explicitly scoped preview-data sandbox seeded deterministically from live
  records, retained across immutable preview versions, and cleared only through the authenticated
  reset endpoint. Published versions remain scoped to live records.
- [x] Public credential-free `/runtime/v1` APIs resolve collections/actions from immutable versions,
  reject undeclared actions/collections/inputs, filter records to declared fields, and return
  canonical records for generated-client cache reconciliation.
- [x] Non-AI Get Records/Get Record/Insert/Update/Delete execution plus Send Email through a
  provider-neutral port, development adapter, and Resend REST adapter with recipient/content limits,
  idempotency, rate limiting, and sanitized failures.
- [x] Separate generated-app passwordless email codes, one-time login codes, HttpOnly runtime
  sessions, in-memory CSRF tokens, and session expressions without reusing builder identity.
  Passwordless identity remains available for user-scoped features but is not required by CV.
- [x] Generated apps expose the runtime identity flow through an accessible passwordless sign-in
  sheet, signed-in badge, and sign-out action; user-scoped workflows prompt when authentication is
  required, while biometric enrollment and unlock remain account-free.
- [x] Published apps can use credentialed runtime identity/CV calls from exact successful deployment
  origins. Dynamic CORS is fail-closed and cross-site cookies use per-request `SameSite=None; Secure`
  without weakening same-site editor sessions.
- [x] Provider-neutral CV Liveness, CV Enroll, and CV Verify execution through immutable action IDs,
  one-time challenges, bounded multipart media, server-controlled credentials/thresholds, explicit
  runtime consent, and credential revocation. Anonymous enrollment creates an opaque runtime user
  and signed long-lived HttpOnly same-device binding; successful face verification resolves that
  active credential and issues the normal short-lived runtime session without email or sign-in.
- [x] Generated Camera captures remain in-memory `Blob`s; raw biometric media is excluded from
  Project JSON, app data, logs, exports, and persistent browser storage. Camera manifests can opt
  into browser-local guided face analysis for framing, angle, face-region lighting/clarity, and
  stability before automatic capture; only the accepted JPEG reaches the existing media registry.
  Registering that media emits Camera `change`, allowing the Face starter to invoke CV Verify
  automatically while its authored `verified` condition still separates matches from non-matches.
- [x] Development-only deterministic vision simulation and unavailable adapters. Production rejects
  simulation and remains blocked until a real provider is selected and implemented.
- [x] Generated-application RAG execution for the current Logic Builder node set: Document Loader,
  Text Splitter, Embedding Model, Vector Store (upsert/delete/retrieve-tool), Reranker, Prompt
  Template, Conversation Memory, and a restricted AI Agent. Chat Input and Chat Output remain
  browser-owned. Actions are resolved by ID from the immutable app-version manifest and their
  attached resource edges are resolved server-side.
- [x] Separate generated-app RAG provider boundary with explicit Ollama (loopback chat and
  embeddings) and OpenRouter (remote chat, `allow_fallbacks` disabled) profiles. There is never
  automatic fallback between providers, models, or profiles.
- [x] Backend-owned RAG connection-profile discovery (`GET /api/v1/runtime-profiles`) exposing
  locality, cost warnings, allowed models, and availability without exposing credentials.
- [x] Project-scoped RAG file sources (`POST/GET/DELETE /api/v1/projects/{id}/rag/files`) with
  bounded in-memory extraction of UTF-8 text, Markdown, HTML, and PDF. PDFs encrypted with only a
  user password (permission restrictions) decrypt with the empty password and extract; genuinely
  password-protected PDFs return `rag_source_unsupported`. Original binaries are discarded after
  extraction.
- [x] Anonymous published-app document upload through an immutable `document-upload` action and a
  bounded multipart `/runtime/v1` endpoint. Limits cover media type, bytes, extracted text,
  project source count, project retained text, and per-app/per-IP request rate; original bytes are
  discarded after extraction.
- [x] Generated File input and Chat widgets plus browser-owned `chat-message` transcript updates,
  enabling upload → indexing → `/chat` starter flows without generated-app authentication. Chat
  submissions render optimistically, deduplicate the authored user-message action, auto-scroll, and
  show an accessible reduced-motion-aware thinking bubble while one response is pending. Failures
  preserve the user message and restore the composer.
- [x] Generated Chart widget renders bounded static bar, line, and pie data using dependency-free
  SVG. Collection data reaches it only through the browser-owned `load-chart-data` Logic action,
  whose target/collection/category/numeric fields are strictly validated. Chart component props and
  Inspectors contain no collection/database binding; no new server capability or npm dependency is
  introduced. Actual node geometry controls plot bounds, legends, labels, and pie radius.
- [x] Generated widgets expose compact/small/regular content-size tiers and CSS size containers so
  labels, controls, padding, chat panes, list rows, and empty states remain bounded as nodes resize;
  leaf widgets clip safely while layout widgets preserve authored overflow behavior.
- [x] ListView collection loading is owned by the strict `load-list-items` Logic action. Generated
  ListView layout props are static-only and widgets render runtime items supplied by that action.
  Runtime items always include a `value` alias (from the first selected or first stored field), so
  item-template bindings work in both explicit-field and load-all-field modes.
- [x] Generated ListViews apply bounded item/selected/pressed appearance, divider color/thickness,
  empty-state styling, and scrollbar visibility; selection is opt-in and tracked in the runtime.
- [x] Generated Buttons and Input labels accept bounded typography overrides; Divider lines accept a
  CSS-safety-checked color; `chevron-right` is available in the button icon allowlist.
- [x] SSRF-resistant remote document loading: HTTPS-only in production, DNS revalidation before
  every request and redirect, and rejection of loopback, private, link-local, multicast, reserved,
  and credential-bearing targets.
- [x] PostgreSQL and pgvector persistence for RAG documents, chunks, embeddings, conversation
  messages, and runtime execution idempotency, scoped to the owning project and cascading on
  project deletion. Migration `0011_generated_app_rag` enables the `vector` extension.
- [x] Server-derived citations. The model never authors citation claims; the backend returns
  canonical references, document IDs, titles, snippets, and scores for retrieved chunks only.
- [x] Idempotent runtime execution ledger so a retried execution ID cannot duplicate provider
  calls or memory appends, and a conflicting reuse of the same ID is rejected. Failed provider or
  persistence attempts are finalized as `failed` rather than remaining indefinitely `running`.
- [x] Structured runtime values: generated clients preserve array/object node outputs instead of
  flattening them to strings, and the runtime API bounds value depth, width, and text size.
- [x] Separate ingestion and query rate-limit budgets for generated-app RAG, plus document,
  chunk, context, token, and iteration caps. `NOVY_RAG_MODE=disabled` fails closed with a stable
  error code.
- [x] Deprecated granular RAG actions (`rag-index`, `rag-query`, `rag-remove`, `vector-upsert`,
  `vector-delete`, `query-embedding`, `vector-retrieve`, `llm-generate`) remain parseable but still
  fail closed with `unsupported_capability`.
- [x] Provider-neutral asynchronous deployment orchestration with owner-scoped persisted history,
  immutable app-version linkage, preview/production environments, and status polling.
- [x] Owner-wide publishing summary at `GET /api/v1/deployments/published`: one row per project with
  deployment history, with `active` derived from the existence of a live URL in immutable history.
  Read-only, no provider polling, and no schema migration.
- [x] Saved-project deployment checks compare canonical JSON snapshots at the millisecond precision
  supported by browser `Date` serialization, ignoring contract defaults that the frontend may
  materialize while still rejecting real content edits, so newly created templates publish without
  a false unsaved-changes conflict.
- [x] Platform-owned Vercel direct-source uploads and provider-side Vite builds, plus Netlify static
  deploys built locally with constrained Node/npm execution and SPA route fallback.
- [x] Development deployment adapter for credential-free local verification. Live Vercel and
  Netlify calls remain unverified in this workspace because provider credentials are not configured.
- [x] Configurable extra runtime request headers so published apps can call the runtime through a
  hosted development tunnel that requires a bypass header.
- [x] Vercel published projects disable Vercel Authentication and include the SPA route fallback so
  visitors reach the generated site and deep links resolve to the client router.
- [x] A Vercel submission whose stored target project was deleted outside Novy retries once without
  the project ID to create a fresh target, and provider error codes are retained for diagnosis.
- [x] Deployment status views refresh the newest live releases on demand; a provider 404 marks them
  failed with `provider_project_missing`, bounded per request and rate-limited per builder.
- [x] Releases that never reach a terminal provider state are closed as timed out, and one history
  request refreshes at most the configured number of recent pending releases.
- [x] Latency-aware database pooling: connections are recycled instead of pre-pinged on every
  checkout, the pool is warmed during startup, and a synced builder profile is reused for a short
  time-to-live so an authenticated request performs one database round trip instead of three.
- [x] Read-only API dependencies use autocommit connections (one remote round trip instead of
  `BEGIN`/query/`ROLLBACK`), while all mutation paths retain transactional sessions.
- [x] Measured latency benchmark and an empty-target database-region migration utility with
  migrations, transactional row copying, and row-count verification.
- [x] Active development database moved from Sydney to a fresh Singapore Supabase project and
  migrated through `0008_assistant_knowledge`; measured one-statement reads are 64–65 ms from the
  current development machine. New Auth and application storage intentionally start empty.
- [x] Explicit builder-assistant provider registry: deny-all OpenCode sessions pinned to a zero-cost
  vision model, loopback Ollama for local testing, and optional direct OpenRouter. Capability probes
  report locality/image/cost status, and provider failures never trigger automatic fallback.
- [x] Capability probes fail closed per provider: a timeout, connectivity error, or quota error on one
  provider is reported as an unavailable capability instead of failing the whole response. The
  response is not cached, and the probe rate limit defaults to 60/hour so ordinary editor use does
  not exhaust it.
- [x] The default V1 path accepts one validated PNG/JPEG/GIF/WebP attachment with text, a 3 MiB
  decoded limit, and capability-aware rejection for text-only models.
- [x] Explicit editor-session OpenCode model selection between allowlisted Nemotron 3.5 Super VL,
  GPT-6.1 Terra, and GPT-6.1 Terra Fast through the account connected to OpenCode. Restricted
  deny-all sessions request an explicit reasoning variant (`high` for GPT-6.1 Terra, `low` for the
  fast and free models), model capabilities and usage disclosures are returned by the backend, and
  quota, timeout, and connectivity failures remain distinct.
- [x] GPT-6.1 Terra is the default OpenCode model because the free Nemotron quota is not reliable;
  Nemotron remains explicitly selectable when its quota is available, with no automatic fallback.
- [x] Assistant design-pipeline Phase 0 locks Project schema v14, generated manifest/layout v2,
  versioned future-stage identifiers, an approved hashed/provenance-tracked visual fixture, a
  deterministic recorded V1 compiler baseline, an aggregate-only benchmark result contract, and a
  disabled-by-default V2 feature flag. This baseline changes no production assistant path.
- [x] Phase 1 behind that disabled-by-default flag accepts text, image-only, or text plus up to six
  ordered references; derives dimensions with restricted Pillow decoding; enforces per-file and
  aggregate byte/pixel limits; normalizes animated GIFs to one in-memory PNG frame; and passes
  bounded images to explicitly selected OpenCode/OpenRouter/Ollama models. Legacy V1 behavior is
  unchanged while the flag is off, and raw media is never persisted or logged.
- [x] Phase 2 adds strict observation-only reference analysis and capability-independent design
  intent before blueprint generation when the flag is enabled. It segments multi-screen and
  multi-breakpoint boards, infers viewport classes from server-derived image metadata, separates
  device chrome/annotations from app content, records confidence/ambiguity, and requires image-only
  screens to cite observed frames. Only the analysis stage receives raw media; every stage uses the
  explicitly selected provider/model with bounded stage timeouts and no fallback.
- [x] Phase 3 derives a versioned active-capability catalog from authoritative contracts and
  evaluates design intent deterministically before blueprint generation. Direct, composable,
  approximation, and unsupported requirements carry severity, fidelity, and safe alternatives;
  primary-purpose or composition blockers return `assistant_feasibility_blocked` without a
  blueprint call, while non-blocking approximations are disclosed to the builder.
- [x] Phase 4 adds strict `AppBlueprintV2` with bounded expressive intent and a deterministic
  compiler into Project v14. Semantic palettes, type/spacing/radius scales, per-screen alignment,
  numeric layout groups, repeated-row accessories, text/record bindings, and typed bounded seed
  records are validated and lowered where faithful. Theme persistence, viewport anchoring, grids,
  overlay/freeform intent, and seeded-record provisioning remain explicitly deferred.
- [x] Phase 5 adds optional default-theme, viewport-fill, and bottom-anchor persistence across the
  Project v14/manifest v2/layout v2 contracts without a database migration or serialized version
  bump. Editor and generated runtime share deterministic anchor/viewport-height rules; generated apps
  and the editor preview start from the project default theme while preserving explicit user choice.
  The three-reference decision gate proved nested rows/columns sufficient for the dashboard grid.
- [x] Phase 6 provisions bounded, typed seed records with backend-generated immutable IDs in the same
  acceptance transaction as the project document and collection schemas. Sensitive-looking fields are
  excluded and reported, failures roll back atomically, and in-memory/PostgreSQL isolation and
  rollback coverage are included.
- [x] Phase 7 adds bounded multi-stage orchestration with explicit standard/high-fidelity quality
  modes, shared call/repair ceilings, stable stage error codes, cancellation, and traceable stage
  outcomes. High-fidelity V2 repair never falls back to V1, and generation no longer holds a
  database transaction during remote model calls.
- [x] Phase 8 adds guarded visual review: offscreen production-renderer captures are compared with the
  originals through a strict `VisualCritiqueV1`, bounded repair is recompiled and reverified, and the
  editor gates acceptance until review succeeds or the builder explicitly continues unreviewed. Raw
  captures stay in memory and are never persisted or logged.
- [x] Phase 9 adds deterministic universal layout, usability, accessibility, contrast, and responsive
  gates with weighted category scores and blocking severe issues. All 16 benchmark categories have
  declared thresholds, an opt-in live evaluation CLI, and a documented blind human review protocol.
  Editor/generated-runtime layout parity is verified at all three viewports, and production code is
  checked for fixture-specific logic. No live human scoring run was performed.
- [x] V2 screen intents now follow blueprint screen order and count; repair payloads are normalized
  against the baseline so reordered or incomplete model output is corrected deterministically.
- [x] Long model summaries and design rationales are bounded when deriving `AppBlueprintV2`, and V2
  derivation failures return structured stage errors with safe field paths instead of unhandled 500s.
- [x] V2 bottom anchors are translated from component keys to compiled node IDs and ListView divider
  tones compile to literal hex, with both invariants verified before a proposal is offered.
- [x] Standard and high-fidelity assistant modes share a 120s stage / 300s total timeout budget, with
  quality-mode-aware timeout feedback and no automatic fallback.
- [x] Phase 10 adds environment-aware rollout, authenticated aggregate operations metrics/alerts,
  rollout and security/privacy documentation, OpenAPI examples, and resilience/rollback tests. V2 is
  enabled in development and fail-closed in production until explicitly enabled by an operator; the
  boolean flag remains an immediate rollback with no project-data migration.
- [x] Build-mode greetings bypass proposal generation, OpenCode runs without a summary-forcing
  one-step limit, and duplicate frontend submissions are synchronously suppressed.
- [x] Coordinated frontend acceptance preserves route-bound blueprint fields so backend proposal
  integrity checks succeed for dynamic detail-screen apps.
- [x] PostgreSQL proposal acceptance explicitly flushes a newly created project database before its
  dependent collections, rolls the whole mutation back on persistence failure, and returns a stable
  `assistant_acceptance_failed` response instead of an unhandled ASGI exception.
- [x] Deterministic blueprint compilation into validated Project v14 screens, components,
  event-condition-action workflows, and collection schemas. Proposal generation is side-effect-free;
  explicit revision-checked acceptance stores the document and schemas atomically.
- [x] Flat generation schema with enum discriminators, a deterministic normalizer, a semantic
  quality gate, and a seed-varying repair loop, so local models produce usable app proposals
  instead of divider-only screens.
- [x] Versioned, provider-neutral Builder Skill Pack with request-selected collection, form, and
  landing-page recipes. Only approved compact guidance/examples are supplied; repository source,
  records, and credentials remain excluded, and explicit provider/model selection is unchanged.
- [x] Provider-neutral Design Skill Pack distilled from 21 approved design disciplines, with bounded
  request-selected guidance, deterministic heading/action-priority completion, and repair gates for
  hierarchy, placeholder copy, competing primary actions, and meaningful image alternatives.
- [x] Assistant blueprints select only allowlisted style, palette, typography, radius, and density
  presets. The compiler maps them to complete light/dark Project v14 design tokens, screen surfaces,
  responsive rhythm, and reusable component styles; model-authored CSS/colors/fonts are rejected.
  Blueprints can also emit token-only list row/selected/pressed styling, divider colors, button and
  input label typography, text line clamping, chevron icons, and a standalone icon component, with
  explicit guidance for mapping an attached design reference onto those allowlisted tokens.
- [x] The full MIT-licensed 21-skill corpus is bundled for citation-grounded Ask Novy indexing, with
  distinct source titles for each `SKILL.md` document.
- [x] Compiled design tokens flow through proposal previews, explicit acceptance, project load/save,
  project summaries, and generated-app manifests, so assistant drafts render with their selected
  light/dark tokens and reusable styles before and after Apply.
- [x] Form controls support an allowlisted `fieldStyle` (outline, underline, filled) selected manually
  in the Inspector or inherited from the AI design preset. Per-side border overrides are validated
  and applied to the real control element in both editor previews and generated applications.
  Input text typography (`textStyle`) is contract-validated and applied to the generated
  input/textarea; compact-tier controls use `max-height: 100%` so they fill their authored node frame.
  Actions-menu Dropdowns carry an optional `menuIconSize` (12–48 px) applied to the generated ⋮ trigger
  and optional `menuBackgroundColor` / `menuTextColor` / `menuHoverColor` popup styling.
- [x] Deterministic skill completion supplies commonly omitted create/save flows, form feedback, and
  landing hero hierarchy before strict validation; request-aware quality gates reject decorative
  substitutes for the requested functionality.
- [x] Multi-screen reachability, required insert-field coverage, and route-safe record-context checks,
  plus responsive website section composition and stronger app typography/ListView hierarchy.
- [x] Build app deterministically compiles intentional 390x780 mobile, 768x1024 tablet, and
  1200x800 desktop layouts, then checks Project validity, viewport overflow, breakpoint coverage,
  route reachability, behavior wiring, and workflow reachability before showing a proposal.
- [x] Build verification failures, including compiler/Project-contract failures, feed the bounded
  model repair loop. Every repaired candidate is recompiled and retested; only a passing report is
  returned or accepted, and the report is exposed to the existing preview-before-Apply UI.
- [x] Blueprint route parameters, list item templates, record fields, record-aware navigation, and
  `update-record` / `delete-record` actions, compiled into Project v14 bindings.
- [x] Editable route-record fields compile directly to Input/Dropdown value bindings, native date
  controls remain date inputs, and multiple workflow conditions compile as a chained true path.
  Normalization removes duplicate read-only fields. App screens that overflow the spacious 32px/16px
  stack are deterministically reflowed to a 24px top inset and 8px baseline-grid gap before
  verification, keeping complete eight-field CRUD create/detail flows inside the viewport without
  changing controls, order, bindings, or workflows; screens that still overflow fail closed.
- [x] Build app uses one configurable 240-second overall deadline across initial generation and its
  repair attempts. Per-component responsive failures are grouped by screen and viewport before
  repair, with component counts and actionable split/reduction guidance; final failures expose up to
  eight deduplicated safe issues plus the total count for concise frontend feedback.
- [x] Pending-proposal refinement through bounded conversation and validated draft-blueprint context.
- [x] Builder-assistant document-chat/RAG authoring through `file-input`/`chat` components and
  `ingest-document`/`answer-with-documents`/`chat-message` composite actions. The compiler expands
  them into canonical ingestion and retrieval graphs with resource edges and explicit,
  allowlist-validated profile ids; resource ports and profile selections are verified before a
  preview is shown or accepted. Missing/unavailable profiles fail closed, remote use is disclosed,
  and no credentials, embeddings, or raw media enter a blueprint, preview, or export. Responsive
  document-chat requests now keep the upload and chat widgets instead of replacing them.
- [x] Document-chat proposals include an explicit **Open document chat** button that navigates to
  the chat screen. Automatic post-upload navigation applies only when the blueprint has no
  explicit chat-navigation workflow, preserving older drafts.
- [x] Build-mode requests can author flat, bounded layout lists that compile into nested column,
  row, and container trees with allowlisted alignment, spacing, padding, and surface tokens.
  Minimalist/centering requests trigger deterministic Design Polish and backend verification of
  nested geometry and surface intent.
- [x] Targeted design edits apply only to a named component and ambiguous requests ask which
  component to change before generation. Chat widgets support a token-only style object for header,
  bubbles, composer, Send button, border, spacing, and citations in both editor and generated apps.
- [x] Vague design targets resolve from the active editor screen and component alignment state, with
  explicit screen names taking precedence and clarification only when several candidates remain.
- [x] Chat style contracts include bounded text presets for header, bubbles, empty state, input, and
  Send, and they are preserved through compilation, export, and generated runtime rendering.
- [x] Separate Ask Novy mode with approved Markdown/PDF ingestion, local 256-dimensional embeddings,
  PostgreSQL/in-memory knowledge repositories, hybrid semantic/exact-token retrieval, strict grounded
  answers, and backend-validated citations.
- [x] Deterministic greeting and assistant-identity answers before retrieval, preventing irrelevant
  source lookup while keeping documentation claims citation-grounded.
- [x] Optional university-only self-hosted DeepFace `0.0.105` adapter using SFace recognition and
  PyTorch MiniFASNet V1SE/V2 passive anti-spoofing, with commit-pinned checksum-verified model setup,
  bounded worker-thread inference, strict still-image/face validation, and no remote fallback.
- [x] AES-256-GCM encrypted normalized SFace templates in opaque versioned provider references;
  credential revocation replaces the active ciphertext with a tombstone and migration `0010` expands
  the storage column to `Text` without adding raw-media persistence.
- [x] Privacy-bounded Phase 7 tooling for pseudonymous developer-only webcam/replay capture,
  minimum-dataset validation, aggregate acceptance/rejection/latency/FTA reporting, threshold
  suggestion, and explicit marker-protected raw-media erasure.
- [x] Reduced single-developer prototype mode explicitly reports different-developer rejection and
  recognition-threshold selection as unavailable instead of deriving unsupported claims.
- [x] Reduced p01 evaluation completed with 5 genuine / 1 phone-screen sample: baseline end-to-end
  genuine acceptance 25%, post-acquisition acceptance 50%, screen-replay rejection 0%, 2 acquisition
  failures, and 108.12/353.69 ms median/worst inference. A fitted 0.99 liveness threshold rejected the
  single replay but did not improve genuine acceptance, so no threshold was adopted. Raw images were
  erased; only the ignored aggregate report remains locally.

Generated-app AI Agent execution now uses only declared, validated vector-retrieval tools and
bounded provider calls; a general code or tool agent, generated-app chat models beyond the
configured profiles, and platform administration, custom domains, and native application generation
remain intentionally deferred. A real production Computer Vision provider, platform
administration, custom domains, and native application generation remain intentionally deferred. The
DeepFace/SFace + MiniFASNet adapter is implemented only as an experimental university demonstration;
production configuration rejects it. The reduced developer-only evaluation did not find an acceptable
operating point and did not measure different-developer rejection; this is documented in `CV_PLAN.md`.
The builder assistant's build mode can now author document-chat/RAG apps with explicitly selected
profiles, but its Ask Novy help mode remains separate from generated-app RAG execution and never
grants it additional capabilities.

Run App deliberately reuses the shared editor renderer. It does not yet provide a sandboxed
generated-app iframe, runtime console, or preview-version TTL cleanup. Its CRUD writes use a
resettable backend preview sandbox, while email, CV, and RAG use configured backend providers.

## Verification

Verified on 2026-11-23 for fail-closed assistant capability probes:

- `.venv\\Scripts\\python.exe -m pytest -q` — 377 passed, 5 skipped; optional skips require
  `TEST_DATABASE_URL` or explicitly configured local vision model/sample paths.
- `ruff check`, `ruff format --check` on the changed files, and `mypy app` passed.
- Added unit coverage for timeout/unavailable/quota probes and an API test for a 200 response with a
  fail-closed provider and `Cache-Control: no-store`.
- Frontend `novy-web`: strict typecheck, 148 files / 1,194 tests, and production build passed.

Verified on 2026-11-18 for generated font, theme, and widget-color parity:

- `.venv\\Scripts\\python.exe -m pytest -q` — 342 passed, 5 skipped; optional skips require
  `TEST_DATABASE_URL` or explicitly configured local vision model/sample paths.
- Ruff check/format, application mypy, and Alembic check passed.
- Generated runtime Set Theme/system-preference tests passed; all 11 generation tests passed,
  including production builds for six representative React/Vite fixtures with bundled italic faces.
- Frontend `novy-web`: strict typecheck, 118 test files / 986 tests with `--maxWorkers=2` and the normal
  five-second test timeout, and production build passed.
- `npm audit` in the generated template reports six high-severity advisories in the existing pinned
  Vite/Vitest toolchain and its transitive dependencies. No automatic toolchain upgrade was applied.

Verified on 2026-11-19 for builder-assistant design intelligence:

- `uv run pytest -q` — 354 passed, 5 optional integration skips.
- `uv run ruff format --check app tests migrations`, `uv run ruff check app tests migrations`, and
  `uv run mypy app` — passed.
- Frontend strict typecheck and production build passed; 122 test files / 1,012 tests passed with
  four workers. Seven resource-sensitive tests from the unrestricted run passed together in
  isolation (41/41).
- Local knowledge indexing with the bundled design corpus included: 41 sources / 805 chunks.

Verified on 2026-11-19 for adaptive dense assistant form layouts:

- `uv run pytest -q` — 344 passed, 5 optional integration skips requiring `TEST_DATABASE_URL` or
  explicitly configured local vision model/sample paths.
- Ruff check/format and application mypy passed.
- Eight-field job-application CRUD regression passes mobile, tablet, and desktop checks while the
  existing six-field form retains spacious geometry.
- Frontend `novy-web`: strict typecheck, 122 test files / 1012 tests, and production build passed.

Verified on 2026-11-19 for grouped assistant repair diagnostics:

- `uv run pytest -q` — 343 passed, 5 optional integration skips requiring `TEST_DATABASE_URL` or
  explicitly configured local vision model/sample paths.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` passed.
- Frontend `novy-web`: strict typecheck, 122 test files / 1012 tests, and production build passed.

Verified on 2026-11-18 for Project schema v14 design-system parity:

- `.venv\\Scripts\\python.exe -m pytest -q` — 336 passed, 5 skipped; optional skips require
  `TEST_DATABASE_URL` or explicitly configured local vision model/sample paths.
- Ruff check/format and application mypy passed.
- Representative schema-v14 generated React/Vite output installed pinned dependencies and completed
  its production build with design tokens, responsive typography, effects, and standalone icons.
- Frontend `novy-web`: strict typecheck, 114 test files / 960 tests, and production build passed.

Verified on 2026-11-18 for complete CRUD assistant generation and timeout handling:

- `uv run pytest -q` — 333 passed, 5 skipped; optional skips require `TEST_DATABASE_URL` or
  explicitly configured local vision model/sample paths.
- Ruff formatting/checks across application, tests, migrations, and scripts, strict mypy, and
  `uv run alembic check` passed.
- Generated React/Vite coverage installed its pinned dependencies, ran runtime tests, and completed
  TypeScript/Vite production builds with editable route-record bindings and date input support.
- Frontend `novy-web`: strict typecheck, 114 test files / 954 tests, and production build passed.

Verified on 2026-11-17 for automatic responsive Build app verification and repair:

- `uv run pytest -q` — 329 passed, 5 skipped; optional skips require `TEST_DATABASE_URL` or
  explicitly configured local vision model/sample paths.
- `uv run ruff format --check app tests`, `uv run ruff check app tests`, strict mypy, and
  `uv run alembic check` passed.
- Frontend `novy-web`: strict typecheck, 114 test files / 950 tests, and production build passed.
- Build app now reports deterministic compiled-project checks. Per-proposal exported React/Vite
  execution in a browser sandbox is not part of this milestone; repository generation coverage
  continues to typecheck, test, and build representative generated projects globally.

Verified on 2026-11-17 for guided automatic capture and face verification:

- `uv run pytest -q` — 328 passed, 5 skipped; the skips require `TEST_DATABASE_URL` or explicitly
  configured local vision model/sample paths.
- Ruff format/check, strict mypy, and `uv run alembic check` passed.
- Freshly generated Face CV projects install from the pinned lockfile, typecheck, and build with the
  MediaPipe SDK lazy-loaded only after guided camera activation. Generated Camera capture emits the
  authored change behavior, and the fixture automatically executes CV Verify without bypassing its
  match/non-match condition.
- Frontend `novy-web`: strict typecheck, 114 test files / 950 tests, and production build passed.

Verified on 2026-11-17 for account-free same-device face unlock:

- `uv run pytest -q` — 327 passed, 5 skipped; the skips require `TEST_DATABASE_URL` or explicitly
  configured local vision model/sample paths.
- Ruff format/check, strict mypy, and `uv run alembic check` passed.
- Focused generated React/Vite coverage typechecked and built the biometric runtime with anonymous
  session reconciliation and face-unlock account labeling.
- Frontend `novy-web`: strict typecheck, 113 test files / 946 tests, and production build passed.

Verified on 2026-11-17 for RAG template upload recovery:

- `uv run pytest -q` — 325 passed, 5 skipped; the skips require `TEST_DATABASE_URL` or explicitly
  configured local vision model/sample paths.
- Ruff format/check, strict mypy, and `uv run alembic check` passed.
- The actual saved template project was diagnosed against PostgreSQL: uploads succeeded while
  Ollama was offline and indexing attempts remained `running`. Nine stale attempts were finalized
  as `failed`.
- After restoring Ollama, the uploaded PDF indexed into 40 chunks and a real Agent request returned
  an answer with 5 canonical citations.
- Frontend `novy-web`: strict typecheck, 113 test files / 944 tests, and production build passed.

Verified on 2026-11-17 for optimistic RAG chat feedback:

- `uv run pytest -q` — 324 passed, 5 skipped; the skips require `TEST_DATABASE_URL` or explicitly
  configured local vision model/sample paths.
- Ruff format/check, strict mypy, and `uv run alembic check` passed.
- Generated-source assertions and a freshly generated React/Vite typecheck and production build
  cover optimistic transcript updates, deduplication, pending accessibility, composer locking,
  auto-scroll, failure recovery, and reduced-motion behavior.
- Frontend `novy-web`: strict typecheck, 113 test files / 942 tests, and production build passed.

Verified on 2026-11-17 for real editor Run App execution:

- `uv run pytest -q` — 310 passed, 5 skipped; the skips require PostgreSQL or explicitly configured
  model/sample paths.
- Ruff format/check and strict mypy passed (164 application files).
- A live end-to-end run against the configured PostgreSQL database, pgvector, and loopback Ollama
  exercised `POST /api/v1/exports/runtime-preview`, multipart document upload, indexing, vector
  retrieval, and a citation-grounded AI Agent answer. Vector rows used the isolated
  `novy-preview-*` namespace, and all temporary rows were deleted afterwards.
- That live run found and fixed three PostgreSQL-only defects invisible to the previous SQLite suite:
  missing parent-before-child write ordering in RAG indexing and project provisioning, and a missing
  pgvector distance comparator that broke real retrieval. SQLite now enforces foreign keys and
  regression tests cover both ordering paths.
- `uv run alembic check` reports no upgrade operations against the configured PostgreSQL database;
  the HNSW vector index and a pre-existing runtime-session constraint are now declared in the ORM
  metadata so autogenerate cannot drop them.
- The browser Run App controls and shared-renderer execution were covered by frontend typecheck,
  932 tests, and a production build in `novy-web`; the controls were not yet clicked through manually.

Verified on 2026-11-16 for Phase 7 evaluation tooling:

- `uv run pytest -q` — 253 passed, 5 skipped; no participant images were used by the automated suite.
- Ruff format/check and strict mypy passed across application code, scripts, migrations, and tests.
- Both developer-only CLIs load successfully; dataset minimums, aggregate-only output, deterministic
  threshold selection, and exclusion of pseudonymous IDs/embeddings are unit tested.
- The later reduced one-developer run is documented separately and did not justify threshold adoption.

Verified on 2026-11-16 for the university-only self-hosted vision adapter:

- `uv run pytest -q` — 247 passed, 5 skipped; four skips require PostgreSQL and one optional smoke
  test requires explicitly configured local model/sample paths.
- The optional real-model smoke test passed separately with provisioned checksum-verified models.
- Ruff formatting/checks and strict mypy passed for backend application, tests, migrations, and
  scripts.
- Frontend `novy-web`: typecheck, 107 test files / 903 tests, and production build passed unchanged.
- No developer multi-participant accuracy/replay evaluation or production biometric claim has been
  made; production rejects `deepface` mode.

Verified on 2026-11-15 for generated-app identity and provider-neutral Computer Vision:

- `uv run pytest -q` — 236 passed, 4 skipped; the skips require `TEST_DATABASE_URL`.
- `uv run ruff format --check app tests migrations`, `uv run ruff check app tests migrations`, and
  `uv run mypy app` — passed.
- Generated React/Vite coverage, including the CV fixture, typechecked and built successfully.
- Frontend `novy-web`: typecheck, 107 test files / 903 tests, and production build passed.
- No production vision provider was configured or claimed; production rejects the development
  simulator.

Verified on 2026-11-15 for builder skills and atomic assistant proposal acceptance:

- `.venv\\Scripts\\python.exe -m pytest -q` — 233 passed, 4 skipped; the skips require
  `TEST_DATABASE_URL`, including isolated-schema acceptance ordering and rollback tests.
- Ruff, formatting, and mypy through the project virtual environment — passed.
- Frontend `novy-web`: 107 test files / 902 tests, typecheck, and production build passed.
- Live OpenCode capability discovery passed for the pinned zero-cost vision model. The structured
  completion probe failed closed on OpenCode's exhausted free usage quota and did not fall back.
- Ollama 0.40.16 live verification passed: model discovery, exact structured output, a compiled
  three-screen Notes proposal, a responsive agency/contact website proposal, 5 sources / 92 indexed
  chunks, and a grounded answer with one validated citation. Both new app benchmarks passed Project
  v13 validation without provider fallback. Qwen uses an 8K context at approximately 66% GPU / 34%
  CPU on the 4 GB GPU.

Verified on 2026-11-14 for immediate template publishing:

- `python -m pytest -q` — 172 passed, 2 skipped. The skips require `TEST_DATABASE_URL`.
- `python -m ruff check .`, `python -m ruff format --check .`, and `python -m mypy app` — passed.
- The real newly created Landing project snapshot was verified against its browser-round-tripped
  manifest using the corrected saved-project comparison.

Verified on 2026-11-14 for Supabase publishable-key compatibility and public-schema hardening:

- `uv run pytest -q` — 142 passed, 2 skipped. The skips require `TEST_DATABASE_URL`.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Frontend `novy-web`: `npm run typecheck`, 105 test files / 870 tests, and `npm run build` passed
  with only the existing non-blocking chunk-size advisory.
- A live login handshake reached the configured Supabase project using its `sb_publishable_...` key
  and returned the expected invalid-credentials response, proving the key was accepted without being
  parsed as a bearer JWT.
- Applying migration `0007_harden_public_schema` and exercising live registration remain blocked
  until `NOVY_DATABASE_URL` is changed from the unavailable local PostgreSQL URL to the Supabase
  session-pooler URI.

Verified on 2026-11-14 for deployment orchestration:

- `uv run pytest -q` — 151 passed, 2 skipped. Vercel and Netlify REST behavior is covered with
  mocked HTTP transports; constrained Netlify build preparation covers runtime-origin injection,
  static output collection, and Windows-style archive traversal rejection.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Frontend `novy-web`: `npm run typecheck`, 105 test files / 874 tests, and `npm run build` passed.
- Live Vercel publishing was verified end to end against a real account: the generated project
  built, the published app served its root and a deep React Router path, and the public runtime
  origin plus tunnel bypass header were present in the deployed bundle.
- Live Netlify, PostgreSQL, Supabase, and Resend verification remains blocked by missing
  credentials and `TEST_DATABASE_URL`; the SQLite migration/API suite passed.

Verified on 2026-11-14 for website project persistence and generated scrolling pages:

- `uv run pytest -q` — 129 passed, 2 skipped. The generated-project verification runs `npm ci`,
  its Vitest runtime suite, TypeScript checking, and a Vite production build.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Frontend `novy-web`: `npm run typecheck`, 104 test files / 866 tests, and `npm run build` passed.
- Live PostgreSQL remains unverified because `TEST_DATABASE_URL` is not configured; the SQLite
  migration and repository integration suite passed.

Verified on 2026-11-11 for the generated non-AI runtime:

- `uv run pytest -q` — 125 passed, 2 skipped. The generated-project test runs `npm ci`, the generated
  Vitest runtime suite, TypeScript checking, and a Vite production build.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Runtime API tests cover immutable action lookup, undeclared action/collection/input denial,
  canonical mutation output, post-version field filtering, and credential-free CORS.
- Frontend `novy-web`: `npm run typecheck`, 101 test files / 839 tests, and `npm run build` passed.
- Live PostgreSQL, Supabase, and Resend verification remains blocked by missing credentials.

Verified on 2026-11-11 for remote project and app-data persistence:

- `uv run pytest -q` — 110 passed, 2 skipped. The skipped tests require `TEST_DATABASE_URL` for
  PostgreSQL integration coverage.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- SQLite-backed repository integration tests cover atomic provisioning, owner scoping, revision
  conflicts, removed-field pruning, and cascading project deletion.
- Frontend `novy-web`: `npm run typecheck`, 101 test files / 839 tests, and `npm run build` passed.

Verified on 2026-11-11 for the generated-app viewport update:

- `uv run pytest -q` — 66 passed, 2 skipped.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Generated React fixture: `npm ci`, `npm run typecheck`, and `npm run build` passed.

Verified on 2026-11-10:

- `uv run pytest -q` — 65 passed, 2 skipped. The skipped tests require `TEST_DATABASE_URL` for
  PostgreSQL integration coverage.
- `uv run ruff check .` — passed.
- `uv run ruff format --check .` — passed.
- `uv run mypy app` — passed.
- Alembic migration SQL execution test passed against SQLite; a live PostgreSQL `alembic upgrade
  head` still requires a configured database.
- Generated component-gallery fixture: `npm ci`, `npm run typecheck`, and `npm run build` passed.
- Generated dynamic-route direct load returned the SPA entry point with HTTP 200.
- `uv build` passed and the wheel includes the generated-app template and package lock.
- Frontend `novy-web`: `npm run typecheck`, 96 test files / 815 tests, and `npm run build` passed.
- Live Supabase registration/login was not exercised because this workspace has no real Supabase
  credentials.
