# Changelog

All notable repository changes are recorded here under **Unreleased**, newest first.

## Unreleased

### 2026-11-25 — Canonical saved-project publish comparison

#### Fixed
- Deployment publish checks now compare canonical JSON snapshots with contract defaults and nulls
  removed, in addition to browser `Date` millisecond precision. Frontend-added default tokens no
  longer cause a false `project_changed` conflict, while real content edits are still rejected.
- Added unit coverage for canonical comparison and for preserving genuine authored changes.

#### Verification
- Backend passes with 552 tests and 7 optional integration skips; Ruff and mypy pass.
- Frontend passes strict typecheck, 1,249 tests across 151 files, and the Vite production build.

### 2026-11-25 — Applied V2 draft validation and Standard timeout fix

#### Fixed
- V2 bottom anchors are translated from blueprint component keys into compiled node IDs, including
  components nested in layout groups, so applied screens no longer fail `screen-bottom-anchor-missing`.
- ListView divider tones compile to literal palette hex values (or are omitted for `transparent`),
  resolving `component-list-style` errors after Apply without weakening the frontend validators.
- Compiled proposals are verified for resolvable bottom anchors and literal divider colors before they
  are offered, so lowering bugs enter repair instead of the editor validation panel.
- Standard mode now uses a 120-second per-stage and 300-second end-to-end budget, matching the
  high-fidelity ceiling, so GPT-6.1 Terra Standard requests no longer cancel at 60 seconds.
- Frontend timeout guidance is quality-mode aware and still states that no lower-fidelity draft was
  substituted; the browser deadline is 360 seconds.

#### Verification
- Backend passes with 550 tests and 7 optional integration skips; Ruff and mypy pass.
- Frontend passes strict typecheck, 1,245 tests across 151 files, and the Vite production build.

### 2026-11-25 — V2 screen-intent ordering fix

#### Fixed
- Blueprint screens are now authoritative for V2 screen-intent count and order, so reordered,
  incomplete, or extra design-intent screens no longer fail contract validation.
- Visual and semantic repair payloads are normalized against the baseline screen order before
  validation; missing intents are restored and unknown intents are dropped.

#### Verification
- Backend passes with 540 tests and 7 optional integration skips; Ruff and scoped mypy pass.
- Frontend passes strict typecheck, 1,243 tests across 151 files, and the Vite production build.

### 2026-11-25 — V2 rationale validation fix

#### Fixed
- Long design-intent summaries are now bounded when deriving `designSystem.rationale`, which had a
  300-character source but a 200-character V2 contract.
- V2 validation errors now include safe field paths such as `designSystem.rationale` so recurring
  validation failures are immediately diagnosable.

#### Verification
- Backend passes with 538 tests and 7 optional integration skips; Ruff and scoped mypy pass.
- Frontend passes strict typecheck, 1,243 tests across 151 files, and the Vite production build.

### 2026-11-25 — V2 summary validation fix

#### Fixed
- Long model-authored summaries are now bounded at the V1→V2 boundary instead of producing an
  unhandled Pydantic error and a 500 response.
- V2 derivation failures now return a stable `invalid_assistant_response` error with a
  `v2-blueprint` stage code, without echoing raw model content.

#### Verification
- Backend passes with 536 tests and 7 optional integration skips; Ruff and scoped mypy pass.
- Frontend passes strict typecheck, 1,243 tests across 151 files, and the Vite production build.

### 2026-11-25 — High-fidelity timeout fix

#### Fixed
- High fidelity now uses a dedicated 120-second per-stage and 300-second end-to-end budget instead of
  the Standard 60/240 budget, so slower GPT-6.1 Terra reasoning stages no longer time out prematurely.
- Provider timeout messages now identify the failing pipeline stage and explain that no lower-fidelity
  draft was substituted.

#### Verification
- Backend passes with 533 tests and 7 optional integration skips; Ruff and scoped mypy pass.
- Frontend passes strict typecheck, 1,242 tests across 151 files, and the Vite production build.

### 2026-11-25 — Assistant design pipeline Phase 10 rollout and operations

#### Added
- Added environment-aware V2 rollout: enabled in development, fail-closed in production unless an
  operator explicitly configures rollout and a provider, and immediately reversible with the existing
  boolean flag.
- Added authenticated aggregate assistant operations metrics with bounded samples, latency percentiles,
  stable error-code counts, and failure/latency/budget alerts. No prompts, media, blueprints, provider
  bodies, or tenant identifiers are recorded.
- Added rollout and security/privacy review documentation, OpenAPI examples, and tests for concurrent
  generation, stage cancellation, V1 acceptance compatibility, rollback, and content-free metrics.

#### Verification
- Backend passes with 532 tests and 7 optional integration skips; Ruff and scoped Phase 10 mypy pass.
- Frontend passes strict typecheck, 1,241 tests across 151 files, and the Vite production build.

### 2026-11-25 — Assistant design pipeline Phase 9 universal quality gates

#### Added
- Added deterministic universal quality gates across the eight approved weighted categories with
  WCAG contrast, accessibility, usability, layout, responsiveness, and reference-fidelity checks.
  Severe deterministic failures block regardless of score, and proposal responses now expose the
  quality label, overall/category scores, and issue counts.
- Declared all 16 benchmark categories with explicit thresholds, a deterministic evaluation tool,
  and an opt-in live evaluation CLI that writes only aggregate content-free results.
- Added a human review rubric with a blind comparison protocol, fixture-independence checks, and
  editor/generated-runtime layout parity tests at mobile, tablet, and desktop viewports.

#### Verification
- Backend passes with 525 tests and 7 optional integration skips; Ruff and scoped Phase 9 mypy pass.
  Deterministic benchmark run reports 16/16 expected outcomes.
- Frontend passes strict typecheck, 1,241 tests across 151 files, and the Vite production build.

### 2026-11-25 — Assistant design pipeline Phase 8 visual review

#### Added
- Added strict `VisualCritiqueV1` and a guarded authenticated visual-review endpoint with its own rate
  limit, reference/capture revalidation, owner/revision/proposal-integrity checks, originals-before-renders
  image ordering, a two-call critique/repair ceiling, and final recompile/reverify.
- Proposal responses now expose visual-review status, quality status, bounded capture requests, fidelity
  score, category scores, and approximations. Capabilities expose visual review availability and modes.
- Frontend captures offscreen production-renderer frames with `modern-screenshot` after
  `document.fonts.ready`, keeps captures memory-only, and supports review/retry/continue-unreviewed/cancel
  with acceptance gating until review or an explicit skip.

#### Verification
- Backend passes with 513 tests and 7 optional integration skips; Ruff and scoped Phase 8 mypy pass.
- Frontend passes strict typecheck, 1,238 tests across 151 files, and the Vite production build.

### 2026-11-25 — Assistant design pipeline Phase 7 orchestration

#### Added
- Added explicit standard/high-fidelity quality modes with bounded stage call/repair budgets, shared
  call ledger, stable cancellation/timeout/quota error codes, and provider-body-free stage traces.
- High-fidelity generation authors and repairs V2 blueprints directly, feeds deterministic issues
  back into bounded repair, and fails closed without V1 fallback.
- Generation reads now use autocommit sessions so no database transaction is held during remote calls.
- Frontend quality-mode control (gated by the V2 flag), cost/locality/no-fallback disclosure, and
  stage-trace display on proposals.

#### Verification
- Backend passes with 506 tests and 7 optional integration skips; Ruff and scoped Phase 7 mypy pass.
- Frontend passes strict typecheck, 1,230 tests across 150 files, and the Vite production build.

### 2026-11-24 — Assistant design pipeline Phase 6 seed records

#### Added
- Added bounded seed-record projection from V2 blueprints with typed/required validation, backend-
  generated immutable IDs, sensitive-looking field exclusion, and explicit exclusion reporting.
- Extended proposal previews with seed records and proposal responses with seed counts/exclusions.
- Acceptance now provisions document, collection schemas, and seed records in one transaction in both
  in-memory and SQLAlchemy repositories, with owner scoping, collision detection, and rollback.
- Frontend proposal disclosure and sandbox Run App preview now use the same seed records.

#### Verification
- Backend passes with 496 tests and 7 optional integration skips; Ruff and scoped mypy pass.
  PostgreSQL seed/rollback tests are included behind `TEST_DATABASE_URL`.
- Frontend passes strict typecheck, 1,227 tests, and production build.

### 2026-11-24 — Assistant design pipeline Phase 5 project/runtime primitives

#### Added
- Added strictly optional `designSystem.defaultTheme`, `screen.viewportFill`, and
  `screen.bottomAnchorNodeId` to the Project v14 document, generated manifest v2, and layout v2, with
  parity validation and validation that a bottom anchor references an existing component.
- V2 compilation now persists default theme and viewport/bottom-anchor intent; capability reporting
  exposes those as V2-only capabilities.
- Added deterministic layout-intent style helpers in both the editor and generated runtime for
  bottom anchoring and dynamic viewport height, including mobile visual-viewport updates.
- Editor inspector controls for default theme, viewport fill, and bottom action; preview theme starts
  from the project default while preserving an explicit builder choice.
- Recorded the three-reference decision gate: nested rows/columns cover the dashboard grid, so no
  new grid primitive, Project version bump, database migration, or manifest/layout version bump.

#### Verification
- Backend passes with 495 tests and 5 optional integration skips; Ruff and scoped mypy pass.
- Frontend passes strict typecheck, 1,227 tests, and production build. Generated V2 archives pass
  deterministic path-safe export and pinned npm build checks.

### 2026-11-24 — Assistant design pipeline Phase 4 expressive blueprint

#### Added
- Added strict `AppBlueprintV2` reusing V1 vocabulary with bounded semantic palettes, typography and
  spacing scales, per-screen layout intent, numeric groups/placements, repeated-row templates with
  accessories, text/record bindings, and typed bounded seed records.
- Added canonical V2 normalization, strict semantic validation, deterministic derivation from
  validated design intent, and a compiler lowering faithful intent into Project v14 with validated
  design-token overlay and explicit deferred-intent reporting.
- Added V2 proposal/acceptance contracts across backend and frontend while preserving the existing
  V1 path when the feature flag is disabled.
- Added recorded determinism, reference-integrity, breakpoint vocabulary, seed-record, generation
  archive-safety, and pinned-toolchain build coverage.

#### Changed
- Capability catalog now reports the active blueprint version (1 or 2) without changing its facts.
  Unsupported layout/theme intent remains fail-closed for Phase 5 rather than silently lowered.

#### Verification
- Backend passes with 494 tests and 5 optional integration skips; Ruff and scoped mypy pass.
  Frontend passes strict typecheck, 1,217 tests, and production build.

### 2026-11-24 — Assistant design pipeline Phase 3 feasibility gate

#### Added
- Added versioned `CapabilityCatalogV1` facts derived from strict assistant, generated-app, and
  Project contracts plus a bounded descriptor of explicit unsupported categories.
- Added strict `FeasibilityReportV1` with deterministic direct/composable/approximation/unsupported
  mappings, fidelity scoring, severities, blocking issues, and safe alternatives.
- Added a guarded fail-closed `assistant_feasibility_blocked` response that stops generation before
  any blueprint model call when a primary purpose or composition cannot be represented safely.
- Returned concise non-blocking fidelity notices on proposals and exposed them in the builder UI.

#### Verification
- Tests cover authoritative catalog derivation, all classification tiers, grid/viewport-anchor/map/
  animation/font cases, aggregate/contract boundaries, no invented unsupported JSON, frontend
  parsing/disclosure, and blocked-request provider-call prevention. Backend passes with 474 tests
  and 5 optional integration skips; Ruff and scoped mypy pass. Frontend passes with strict typecheck,
  1,216 tests, and a production build.

### 2026-11-24 — Assistant design pipeline Phase 2 structured intent

#### Added
- Added strict bounded `ReferenceAnalysisV1` and `DesignIntentV1` contracts for multi-frame evidence,
  inferred viewport class/dimensions, themes, chrome, annotations, visible content, confidence,
  ambiguities, independent screen/region intent, semantic visual systems, and responsive strategy.
- Added isolated reference-analysis and design-intent model stages with their own prompts, schemas,
  timeouts, one bounded repair, safe stage-specific error details, and server-derived image metadata.
- Added a recorded analysis of the approved task board as three separate mobile screens, plus
  boundary, breakpoint, annotation/chrome, low-confidence, conservative-inference, timeout, and
  no-fallback tests.

#### Security
- Only reference analysis receives transient raw images. Design intent and blueprint generation use
  validated structured output. OCR/reference content remains explicitly untrusted, private reasoning
  is neither requested nor represented by a contract field, and all stages retain the builder's
  explicit provider/model selection without fallback.

#### Changed
- When the default-disabled V2 flag is enabled, proposal generation now derives structured design
  intent before the existing `AppBlueprintV1` generation/repair/compiler path. Flag-off behavior is
  unchanged.

#### Verification
- Backend suite passes with 464 tests and 5 optional integration skips; Ruff and scoped Phase 2 mypy
  pass. Frontend compatibility remains green with strict typecheck, 1,214 tests, and production build.

### 2026-11-24 — Assistant design pipeline Phase 1 safe references

#### Added
- Added the guarded `references` request contract with explicit roles/order, image-only OR validation,
  and legacy single-image compatibility while `NOVY_ASSISTANT_DESIGN_PIPELINE_V2` is disabled.
- Added restricted Pillow decoding for PNG/JPEG/GIF/WebP dimensions and integrity, decompression-bomb
  protection, per-reference/aggregate byte and pixel limits, canonical ordering, and first-frame GIF
  normalization. Raw media remains transient and is absent from proposals and project persistence.
- Added multi-image serialization and model limits for OpenCode, OpenRouter, and image-capable Ollama,
  plus capability responses exposing the rollout state and effective reference limits.

#### Changed
- Assistant proposal/help routes now have a dedicated bounded request-body limit for Base64 expansion.
  The V2 rollout flag still defaults to disabled, so the production default remains the text-required,
  one-image V1 path with no provider/model fallback.
- Pillow 13.0.0 is now a base dependency rather than a vision-extra-only dependency.

#### Verification
- Added media security, API matrix, provider multi-image, capability-clamping, provider-call prevention,
  and raw-media non-persistence coverage. Backend verification passes with 448 tests and 5 optional
  integration skips; Ruff and scoped Phase 1 mypy pass.

### 2026-11-24 — Assistant design pipeline Phase 0 baseline

#### Added
- Added a disabled-by-default `NOVY_ASSISTANT_DESIGN_PIPELINE_V2` rollout guard and explicit version
  locks for the current pipeline, planned design contracts, Project schema v14, generated manifest
  v2, and generated layout v2.
- Added a strict aggregate-only benchmark result contract that rejects prompts, Base64 media,
  blueprints, OCR text, provider responses, and all undeclared fields.
- Added the approved task-board reference with provenance, media hash, human-authored observation
  expectations, and deterministic recorded V1 blueprint/compiled output/benchmark fixtures.

#### Changed
- Marked Phase 0 complete in `AI_ENHANCEMENTS.md`; the V2 flag remains disabled and no production
  assistant behavior changes.
- Updated progress and repository structure documentation for the new baseline surfaces.

#### Verification
- Added configuration, version-lock, content-rejection, media-integrity, compiler-determinism,
  Project v14 validation, and assistant verification tests. The backend suite passes with 427 tests
  and 5 environment-dependent skips; Ruff passes. Mypy passes for all Phase 0 files, while the full
  repository check still reports the existing 117 findings in 25 unrelated files.

### 2026-11-24 — Sophisticated builder-assistant enhancement plan

#### Added
- `AI_ENHANCEMENTS.md` defines a phased cross-repository plan for image-only and multi-reference
  requests, reference analysis, independent design intent, capability-aware feasibility review,
  `AppBlueprintV2`, richer responsive layout/data/theme support, rendered visual critique and repair,
  universal benchmarks, security boundaries, rollout, and phase-level acceptance gates.

#### Documentation
- Added the plan to `PROJECT_STRUCTURE.md`. No assistant runtime behavior is changed by this
  documentation-only milestone.

### 2026-11-24 — GPT-6.1 Terra uses high reasoning

#### Changed
- The default `gpt-6.1-terra` assistant model now requests the `high` reasoning variant instead of
  `low`. `gpt-6.1-terra-fast` and the free Nemotron model remain on `low`. High reasoning uses more
  tokens and is billed through the OpenAI account connected to OpenCode.

#### Verification
- Extended the factory regression test to assert both the default model id and its `high` variant.
  Full backend suite and Ruff pass; mypy reports only pre-existing findings in unrelated modules.

### 2026-11-24 — Builder assistant defaults to GPT-6.1 Terra

#### Changed
- The OpenCode builder assistant now defaults to the allowlisted `gpt-6.1-terra` model instead of
  `nemotron-super`. The free Nemotron model remains available for explicit selection when its quota
  permits; GPT-6.1 Terra usage counts against the OpenAI account connected to OpenCode. There is
  still no automatic provider or model fallback.

#### Verification
- Added a factory regression test asserting the default OpenCode model id. Full backend suite
  (415 passed, 5 skipped) and Ruff pass; mypy reports only pre-existing findings in unrelated
  assistant modules.

### 2026-11-24 — The builder assistant can emit the new design fields

#### Added
- `AppBlueprintV1` now accepts token-only styling fields: list item/selected/pressed appearance,
  divider color/thickness, selection, empty-state surface/typography, and scrollbar visibility;
  Button text style and chevron icons, Input label style, Divider color, Text max lines, and a
  standalone Icon component. The compiler resolves token names to design-system CSS variables,
  never raw colors or CSS from the model.
- The assistant system prompt and design/builder skills now instruct vision-capable providers how
  to read an attached design reference and map it onto these allowlisted tokens. `chevron-right` was
  added to the standalone icon allowlist.

#### Verification
- Added compiler coverage for every new field; updated the normalization schema expectation for
  the Icon component. Full backend suite, generation build, Ruff, and mypy pass (only the two
  pre-existing assistant mypy findings remain).

### 2026-11-24 — Remaining widget styling props are accepted and exported

#### Added
- `ButtonProps.textStyle`, `InputProps.labelStyle`, `DividerProps.color`, and the `chevron-right`
  button icon are accepted by the strict generated-app contract and applied by the generated
  renderer. Divider colors are CSS-safety validated before export.
- Generated projects preserve these optional props and the existing typography/divider rendering
  helpers apply them without new dependencies.

#### Verification
- Added a generation test covering button/input typography, the new icon, and divider color.
  Generated-project typecheck/build, full backend suite, Ruff, and mypy pass. Coordinated frontend
  changes are in `novy-web/CHANGELOGS.md`.

### 2026-11-23 — ListView styling props are accepted and exported

#### Added
- `ListViewProps` accepts bounded item/selected/pressed appearances, opt-in row selection, divider
  color/thickness, empty-state styling, and scrollbar visibility. CSS-bearing values are validated
  by the generation validator; all props are optional so v14 projects and layout v2 stay valid.
- The generated app applies these styles to repeated rows, dividers, empty state, and scrollbars,
  tracks selected rows in the runtime, and includes a `chevron-right` icon.

#### Verification
- Added a generation test asserting the new props survive export and the template contains the
  styling hooks. Generated-project typecheck/build, backend suite, Ruff, and mypy pass. Coordinated
  frontend changes are in `novy-web/CHANGELOGS.md`.

### 2026-11-23 — Published app status is refreshed on demand

#### Added
- Deployment read endpoints (`/deployments/published`, project history, single deployment) now
  re-check the newest live releases with the provider, bounded by `deployment_max_concurrent_refreshes`
  and rate-limited by the new `deployment_status_rate_limit`. A provider 404 marks the release
  failed with `provider_project_missing`, so deleting a Vercel/Netlify project externally is
  reflected in Novy on the next status view.

#### Verification
- Added provider tests for 404 → failed mapping, service tests for failed/transient/bounded refresh,
  and an API test for the published list after external deletion. Targeted tests, full suite,
  Ruff, and mypy pass.

### 2026-11-23 — Vercel publishes recover from a deleted target project

#### Fixed
- `VercelDeploymentProvider.submit()` now retries once without the stored Vercel project ID when
  the provider returns 404, so a project deleted outside Novy no longer blocks all future
  publishes with a generic `deployment_provider_unavailable` error. Provider error codes and status
  are preserved in the deployment error message instead of being discarded.
- The stale target row for the affected project was removed from the local database.

#### Verification
- Added unit tests for the 404 retry/new-project submission and for provider error detail
  preservation. Targeted deployment tests, Ruff, and mypy pass.

### 2026-11-23 — Generated apps fill the viewport and theme chat text correctly

#### Changed
- Generated `ScreenRenderer` now computes canvas metrics from the real viewport: the fixed design
  space scales up on large displays (no 1x cap), is limited by viewport height so authored content
  is never clipped, and extends to fill the viewport height. The screen appearance background is
  applied to the full viewport and a residual gutter is centered.

#### Fixed
- Assistant chat bubbles use the theme-aware `--novy-app-text` fallback instead of a hardcoded dark
  color, so message text stays readable in dark themes on published apps.

#### Verification
- Added generated-app unit tests for canvas metrics across desktop, tablet, and mobile viewports,
  plus generation tests for viewport filling and theme-aware chat text. Generated-project
  typecheck/build and backend generation suite pass.

### 2026-11-23 — RAG document upload accepts PDFs with an empty user password

#### Fixed
- `DocumentExtractor` now attempts `decrypt("")` on encrypted PDFs before rejecting them, so
  PDFs encrypted with only a user password (permission restrictions) extract their text and
  upload successfully. Genuinely password-protected PDFs still return `rag_source_unsupported`
  with a clearer message.

#### Verification
- Added unit tests for empty-password-encrypted PDF acceptance, protected PDF rejection, and the
  page limit on encrypted PDFs; added API tests for encrypted PDF upload acceptance and
  protection rejection. Full backend suite passes.

### 2026-11-23 — Chat widget content typography is editable and exportable

#### Added
- `ChatStyle` now carries bounded token presets for header text size/weight/alignment, bubble text
  size/weight and max width, empty-state size/alignment, input text size/weight, and Send text
  size/weight, alongside the existing tones, radius, border, spacing, and variant tokens.
- Assistant design changes can set the new tokens; the compiler, generated runtime, and manifest
  contract preserve them through export.

#### Verification
- Added compiler and generated-app tests for the new tokens. Backend suite, generation suite,
  frontend typecheck, targeted tests, and production build pass.

### 2026-11-23 — Assistant resolves vague targets from the current editor view

#### Added
- Proposal requests now include the active screen, its components with labels and alignment state,
  and the selected component. Backend target resolution prefers the current screen, the selected
  component, and widgets whose state contradicts the request (e.g. the button that is not centered).
- Explicitly named screens still take precedence when the builder mentions them.
- Resolved targets are injected into the blueprint as exact `designChanges`, so the model no longer
  has to guess component keys or ask for the blueprint.
- Proposal summaries that ask “which button” or request a component key are converted into assistant
  messages instead of drafts.

#### Verification
- Added API tests for current-screen target resolution and the clarification guard; frontend tests
  confirm view context is sent with proposals. Backend and frontend suites and builds pass.

### 2026-11-23 — Targeted design edits and fully styleable chat widgets

#### Added
- `AppBlueprintV1.designChanges` accepts targeted, allowlisted edits to one named component:
  horizontal/vertical alignment, surface, border, field style, and chat style. Global minimal polish
  no longer overrides an explicit target, so unrelated components and layouts stay untouched.
- Ambiguous design requests (for example “make it aesthetic” without naming a component) now return
  a clarification message listing the available components before any model call.
- Chat widgets accept a token-only `style` object controlling header tone, bubble radius and tones,
  composer tone, Send variant, border, spacing, and citation tone. It is compiled into the project,
  rendered in editor previews and generated apps, and preserved through manifest validation.

#### Verification
- Added compiler, contract, API, repository, and generation tests for targeted changes, clarification,
  chat styling, and generated-app preservation. Backend suite, generation suite, frontend typecheck,
  frontend suite, and production build pass.

### 2026-11-23 — Authored layouts no longer clip wrapped text

#### Fixed
- Text widgets inside authored column/row layouts now grow to fit wrapped lines at every viewport.
  Previously they kept their original single-line heights, so narrow row children were clipped by
  the parent surface border. Responsive base and breakpoint heights are now estimated from the
  resolved width and compiler-owned font size, and compaction runs after that sizing.

#### Verification
- Added a compiler regression test with a narrow two-text row; all text heights grow above the old
  32px minimum and verification still passes. Backend suite passes.

### 2026-11-23 — Assistant can author centered, minimal layouts

#### Added
- `AppBlueprintV1` accepts a flat, bounded per-screen `layout` list with `column`, `row`, and
  `container` groups, parent references, ordering, allowlisted alignment/gap/padding/width/surface
  tokens, and component placements. The contract rejects cycles, missing parents, unplaced
  components, and nesting deeper than three levels.
- `BlueprintDesign` adds allowlisted `horizontalAlignment`, `verticalAlignment`, and `surface`
  controls. A curated minimal-centered design recipe maps “minimalist”, “center”, “border”, “card”,
  “clean”, and “aesthetic” requests to deterministic Design Polish that rewrites the layout,
  spacing, and surface treatment rather than trusting model output.
- The compiler builds nested Project nodes from the flat list, centers short screens at all three
  viewports, fits overflowing rows, and compiles surface borders/shadows from the design system.
  Verification resolves nested geometry once and checks centering and surface intent.
- The frontend parses the new design/layout contract with strict enum, size, parent, and depth
  guards; accepted proposals still use the backend-compiled document.

#### Verification
- Added contract/normalization/compiler/design-token/verification/API tests, including an assertion
  that the generation schema stays flat and bounded. Backend and frontend suites pass; see the
  coordinated frontend changelog entry.

### 2026-11-23 — Document-chat proposals use an explicit Open document chat button

#### Changed
- Assistant-generated document-chat apps no longer automatically navigate to the chat screen when
  the blueprint contains an explicit `navigate` workflow to a chat screen. The document-chat Builder
  Skill recipe now emits an **Open document chat** button with that workflow, and the build-mode
  prompt/guidance instruct models to provide it.
- Blueprints without an explicit chat navigation keep the previous automatic navigation, so older
  pending drafts still compile and verify correctly.

#### Verification
- Added tests covering both flows: manual button (no auto-navigate in the ingestion graph) and
  backward-compatible auto-navigation when no explicit workflow exists. Assistant unit/API suites
  pass and the generated manifest still validates.

### 2026-11-23 — Run App manifest issue traced to frontend design-system adoption

#### Fixed
- Assistant-generated document-chat apps failed `POST /api/v1/exports/runtime-preview` with
  `invalid_manifest` because two buttons referenced reusable styles while the submitted manifest
  had no `designSystem`. The saved project was correct; the frontend dropped `designSystem` when
  adopting backend project responses. Coordinated fix is in `novy-web/CHANGELOGS.md`.
- Local development `.env` now raises `NOVY_ASSISTANT_GENERATE_RATE_LIMIT` to `60/hour` and
  `NOVY_EXPORT_REACT_RATE_LIMIT` to `20/minute` so repeated proposal and Run App testing does not
  hit the conservative defaults. Backend defaults are unchanged.

### 2026-11-23 — Assistant can author document-chat/RAG apps

#### Added
- `AppBlueprintV1` now supports `file-input` and `chat` components, the composite
  `ingest-document`, `answer-with-documents`, and `chat-message` actions, and an explicit
  `ragProfiles` map. A new document-chat Builder Skill recipe supplies golden composition guidance.
- The compiler deterministically expands composite actions into the canonical RAG ingestion and
  retrieval graphs: file-input media mapping, document load, splitting, embeddings, vector upsert,
  retrieval tool, reranker-ready prompt, chat model, agent, and chat output, with correct control
  and resource edges. Chat panels receive responsive tablet/desktop geometry and fit the mobile
  viewport.
- RAG profile ids are selected only from an availability-filtered registry allowlist, revalidated
  on acceptance, and disclosed with locality/cost metadata in the preview. Missing or unavailable
  profiles fail closed with no provider fallback, and no key or secret enters a blueprint, preview,
  or generated bundle.
- Verification now checks attached RAG resource ports and explicit profile selections, and treats
  resource-only nodes as reachable from their consuming workflow.
- The frontend parses the new component/action/profile contracts and shows a RAG disclosure in the
  proposal card, including a remote-provider cost warning.

#### Fixed
- Asking the assistant to make an existing document-chat app responsive no longer silently
  replaces the file upload widget with an unrelated note. The assistant can now represent and
  regenerate the upload and chat widgets while applying mobile, tablet, and desktop layout.

#### Verification
- Added unit tests for contract/normalization/compiler/verification/manifest validity and fail-closed
  profile selection, plus an API test covering preview and acceptance of a full RAG proposal.
  Backend suite: 386 passed, 5 skipped. Frontend typecheck/build passed; assistant tests passed;
  full frontend suite passed on rerun of three timing-sensitive shell tests.

### 2026-11-23 — Assistant capabilities probe fails closed per provider

#### Fixed
- `GET /api/v1/assistant/capabilities` no longer returns 504/500 when a single provider times out, is unreachable, or reports quota exhaustion. Each configured provider is probed independently and reported as unavailable on failure, so healthy providers still reach the editor instead of leaving the provider dropdown permanently loading.
- The capabilities response now sets `Cache-Control: no-store` so a live probe result is not heuristically cached by browsers or proxies.
- Raised the default `NOVY_ASSISTANT_PROBE_RATE_LIMIT` from `5/hour` to `60/hour`; the old value was easy to exhaust during ordinary editor use and was only cleared by restarting the backend.

#### Verification
- Added unit coverage for timeout/unavailable/quota probes and an API test asserting a 200 response with a fail-closed provider plus the `no-store` header. Full backend suite: 377 passed, 5 skipped.

### 2026-11-23 — Per-widget Actions-menu colors preserved through export

#### Added
- `DropdownProps.menuBackgroundColor`, `menuTextColor`, and `menuHoverColor` are accepted by the
  generated-app contract and applied to the generated popup and its option hover state, falling back
  to app theme tokens when omitted.

#### Verification
- Extended the generation preservation test; generation suite passed (14 tests, including generated
  runtime tests and Vite builds).

### 2026-11-23 — Actions-menu icon size preserved through export

#### Added
- `DropdownProps.menuIconSize` (12–48 px) is accepted by the generated-app contract and applied to
  the generated Actions-menu trigger, replacing the hardcoded 24px glyph size.

#### Verification
- Added a generation test asserting the value survives into `generated/layout.ts` and the runtime.
  Generation suite passed (14 tests, including generated-app runtime tests and Vite builds).

### 2026-11-22 — Generated ListView items alias the first field as value

#### Fixed
- `resolveCollectionListItems` now injects `values.value` from the first stored field even when a
  `load-list-items` action has no explicit field list ("load all fields"). Item-template Text widgets
  bound to the **Value** field therefore render the record's real value instead of their static
  fallback text.

#### Verification
- Added a generated-runtime test for the empty-field alias; generation suite passed (13 tests),
  including generated-app runtime tests and Vite builds.

### 2026-11-22 — Input text typography preserved through export

#### Added
- `InputTextStyle` in the generated-app contract and generated runtime types carries optional font
  family, size, weight, line height, letter spacing, alignment, italic, and transform for text entered
  into Input/textarea widgets. The generated `InputView` applies it to the actual control.
- Generation tests assert the authored `textStyle` survives into `generated/layout.ts` and that the
  generated React project still typechecks and builds.

#### Changed
- Generated-app compact-size stylesheet caps `button/input/select/textarea` with `max-height: 100%`
  instead of forcing a 32px height, so controls fill their authored node frame without a dark gap.

#### Verification
- `pytest tests/generation/test_react_vite_generator.py -q` — 13 passed, including generated runtime
  tests and Vite production builds.

### 2026-11-22 — ListView collection loading moved to Logic

#### Added
- Strict `load-list-items` manifest action with target ListView, collection, fields, sort, and search
  configuration. Generated ListViews render items from Logic-produced runtime state and contain no
  collection/database reference in layout props.
- Validation checks the target is a ListView, collection and field references exist, and search
  components are Input widgets.

#### Removed
- `collection` from accepted generated ListView data sources. Backend manifest exports reject widget
  props that bind directly to collections.

#### Verification
- `pytest -q` — 371 passed, 5 optional integration skips; Ruff check and `mypy app` passed.
- Generated React runtime tests, typecheck, and Vite production builds passed.

### 2026-11-22 — Chart component in generated React apps

#### Added
- A new **Chart** component renders bar, line, and pie charts from bounded static series. The editor
  and generated runtime share the same accessible SVG approach, with no chart npm dependency.
- A browser-owned **Load Chart Data** Logic node is the only collection binding for charts. It owns
  the target chart, collection, category field, and numeric series fields; strict manifest validation
  checks every reference and generated chart component props contain no collection/database IDs.
- Legacy collection-backed chart props are automatically migrated by the frontend mapper into an
  on-load Logic graph. The generated runtime fetches the declared collection only when that immutable
  Logic action executes and writes resolved static data into chart-node runtime state.

#### Changed
- Generated widgets are CSS size containers with compact/small/regular density signals, bounded
  controls, adaptive padding, and clipped leaf frames. Layout containers retain their authored
  overflow behavior.
- Generated charts calculate their SVG viewBox, plot bounds, legends, labels, tick count, and pie
  radius from actual node geometry. Narrow charts move or hide secondary legends instead of drawing
  labels beyond the widget edge; truncated text retains SVG titles and accessible descriptions.

#### Verification
- `pytest -q` — 371 passed, 5 optional integration skips; Ruff check and `mypy app` passed.
- Generated React app runtime tests, typecheck, and Vite production build passed with the chart
  fixture; static and collection charts are both covered.
- Frontend strict typecheck, production build, and full suite (142 files / 1,138 tests with limited
  Vitest workers) passed.

### 2026-11-20 — Owner-wide published applications

#### Added
- `GET /api/v1/deployments/published` returns an authenticated, owner-scoped summary with one row
  per project that has deployment history. Each row includes the derived `active` state, latest
  attempt status, live URL, environment, provider, last-published timestamp, and deployment count.
- `PublishedApplication` domain value object plus a `DeploymentRepository.list_for_owner` method
  with SQLAlchemy and in-memory implementations using the existing owner-prefixed index. Active is
  derived from immutable live-deployment history rather than a mutable flag, so it cannot drift.
  No schema migration or new provider capability is required.

#### Verification
- `uv run pytest -q` — 364 passed, 5 optional integration skips.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` passed.
- Frontend strict typecheck, full suite (137 files / 1,093 tests), and production build passed.

### 2026-11-19 — Customizable form field styling

#### Added
- An allowlisted `fieldStyle` (`outline`, `underline`, `filled`) is available on assistant inputs,
  dropdowns, checkboxes, switches, and the generated chat input. The AI design presets choose a
  sensible default (editorial → underline, developer → filled, product/marketing → outline).
- Per-side border overrides (`borderSides.top/right/bottom/left` with width, style, and color) are
  part of `ComponentAppearance`, validated by manifest generation and applied by the generated
  runtime and editor previews.
- Generated apps now apply appearance and field style to the actual `<input>`/`<textarea>`/`<select>`
  rather than only the wrapper, so border, background, and underline styling survives export.

#### Verification
- `uv run pytest -q` — 358 passed, 5 optional integration skips; Ruff check/format and mypy passed.
- Generated React app typecheck, runtime tests, and Vite production build passed.
- Frontend strict typecheck, production build, and 122 files / 1,017 tests passed.

### 2026-11-19 — Builder-assistant design intelligence

### 2026-11-19 — Builder-assistant design intelligence

#### Added
- A provider-neutral Design Skill Pack distills all 21 approved design disciplines into bounded,
  request-selected build guidance for hierarchy, action priority, accessibility, responsive density,
  visual identity, conversion journeys, component consistency, and purposeful media.
- `AppBlueprintV1` now carries an allowlisted visual direction. Eight curated light/dark palettes,
  three typography directions, four radius systems, and three density levels compile
  deterministically into Project v14 design tokens and reusable component styles; models cannot
  submit arbitrary CSS, colors, fonts, or effects.
- The complete MIT-licensed 21-skill Markdown corpus is bundled under `docs/design-skills` for
  citation-grounded Ask Novy retrieval. `SKILL.md` sources use their parent skill name as the indexed
  title so citations remain distinguishable.

#### Changed
- Assistant compilation applies the selected screen surface, density rhythm, light/dark tokens, and
  primary/secondary/tertiary button, form-field, collection, and website-section styles. Design
  defaults also repair missing headings and competing solid actions before strict validation.
- The coordinated frontend assistant contract validates and preserves the visual direction through
  preview, refinement, and explicit Apply, keeping proposal hashes stable. Compiled design tokens now
  travel in the proposal preview, the acceptance response, project load/save/list responses, and the
  generated-app manifest, so drafts and saved projects render with the selected design system.

#### Verification
- `uv run pytest -q` — 354 passed, 5 optional integration skips; Ruff check/format and application
  mypy passed.
- Frontend strict typecheck and production build passed. All 122 files / 1,012 tests passed with four
  Vitest workers; seven unrelated resource-sensitive tests that timed out in the unrestricted run
  also passed together in isolation (41/41).
- The bundled design corpus was indexed into the local assistant knowledge store alongside the
  existing product documentation: 41 sources / 805 chunks.

### 2026-11-19 — Adaptive dense assistant form layouts

#### Changed
- The deterministic app compiler retains its spacious 32px top inset and 16px stack gap for screens
  that fit. Required create/detail forms that would overflow the fixed 390x780 app viewport are now
  reflowed to a 24px inset and 8px baseline-grid gap before verification, without dropping or
  resizing controls, changing component order, or altering workflows.
- Builder Skill Pack version `2026-11-19.1` tells selected providers to omit decorative content and
  duplicate record fields from dense CRUD forms and to place actions after the required fields.
- Responsive verification remains authoritative: compacted screens that still exceed any supported
  viewport continue through bounded repair and fail closed if they cannot be corrected.

#### Verification
- An eight-field job-application regression covers collection list/empty state, complete create form,
  required conditions, record-aware detail editing, confirmed deletion, navigation, and mobile,
  tablet, and desktop layout checks. Existing six-field forms retain the spacious layout.
- `uv run pytest -q` — 344 passed, 5 optional integration skips; Ruff check/format and application
  mypy passed.
- Coordinated frontend strict typecheck, 122 files / 1012 tests, and production build passed.

### 2026-11-19 — Grouped assistant repair diagnostics

#### Fixed
- Responsive verification no longer repeats the same generic overflow sentence once per compiled
  component. Failures are grouped by screen and viewport with the affected component count and
  explicit guidance to reduce vertical content or split the flow across screens.
- The bounded model-repair prompt now receives deduplicated, actionable diagnostics instead of a
  potentially unbounded concatenation. Final `invalid_assistant_response` details retain up to eight
  separate safe issues plus the total issue count for concise frontend recovery feedback.
- Strict responsive verification remains fail-closed: a proposal is still returned or accepted only
  after every supported viewport passes.

#### Verification
- `uv run pytest -q` — 343 passed, 5 optional integration skips.
- Ruff check/format and application mypy passed.
- Coordinated frontend typecheck, 122 files / 1012 tests, and production build passed.

### 2026-11-18 — Generated font, theme, and text-color parity

#### Added
- Project schema-v14 logic contracts accept the browser-only Set Theme action with Light, Dark,
  System, and Toggle modes. The generated runtime persists project-scoped preferences locally and
  follows operating-system changes in System mode without calling a server action. Stable callbacks
  avoid re-running screen-load workflows on theme changes; chained toggles use the latest state.
- Generated projects self-host normal and italic Inter and JetBrains Mono variable fonts.

#### Fixed
- Generated widget labels, values, helper text, controls, buttons, menus, chat, file, camera, and
  empty states now honor authored component Text colors instead of overriding them internally.
- Text-only appearance settings preserve solid backgrounds and default radii instead of clearing
  widget skinning; default text colors no longer have a blanket `!important` inheritance override.
- Italic Text styling now has matching font assets in generated production builds.

#### Verification
- Backend: 342 passed, 5 optional skips; Ruff check/format, application mypy, and Alembic check passed.
  Generated theme/logic tests and six representative React/Vite production builds passed.
- Frontend: strict TypeScript, 118 test files / 986 tests with two workers, and production build passed.
- Dependency audit reports six high-severity advisories in the existing pinned Vite/Vitest toolchain
  and its transitive dependencies; toolchain upgrades remain a separate follow-up.

### 2026-11-18 — Project schema v14 design-system export parity

#### Added
- Strict schema-v14 contracts cover project design tokens, reusable component styles, screen
  surfaces, standalone Icon nodes, responsive appearance/typography, gradients, layered shadows,
  backdrop blur, clipping, and expanded Text properties.
- Manifest validation now checks reusable-style references and component-type compatibility, plus
  unsafe values in design tokens, screen/style appearances, gradients, shadows, and responsive
  overrides. Schema v13 remains accepted through the strict compatibility path.

#### Changed
- Generated layout/manifest v2 carry the new design fields compatibly. The generated React runtime
  resolves semantic CSS variables and reusable styles, renders curated Lucide icons, and preserves
  border width, font family, hidden field labels, responsive typography, gradients, glow, and blur.
- Canonical project validation and assistant output now use Project schema v14 while accepting
  strict v13 documents and legacy versions 1–12.

#### Verification
- Backend: 336 tests passed and 5 optional integration tests skipped; Ruff check/format and
  application mypy passed. Fresh schema-v14 generated projects installed from the pinned lockfile
  and completed production builds alongside the existing runtime fixtures.
- Frontend: strict typecheck, 114 test files / 960 tests, and the production build passed.

### 2026-11-18 — Faster complete CRUD assistant builds

#### Fixed
- Build app now binds editable detail-screen inputs and dropdowns directly to route-record fields
  instead of generating duplicate read-only fields. Normalization also recognizes conventional edit
  control names, removing the duplicated layout that pushed six-field inventory screens beyond all
  verified viewports.
- Assistant blueprints and compiled Project v13 output now support native date inputs and multiple
  chained workflow conditions. The generated React runtime preserves the new input/dropdown record
  bindings so exported detail forms are prefilled as well as editor previews.
- Generation has one 240-second overall deadline, provider HTTP timeouts use a distinct stable error,
  and restricted OpenCode sessions request low reasoning for the allowlisted models. GPT-6.1 Terra
  Fast is available as an explicit cost-disclosed option; provider fallback and tool access remain
  disabled.
- Final invalid proposals retain their first sanitized verification issue for actionable frontend
  feedback instead of exposing only a generic repair-failure message.

#### Verification
- Backend: 333 tests passed and 5 optional integration tests skipped; Ruff format/check, strict
  mypy, and `alembic check` passed. The suite installed, tested, typechecked, and built representative
  generated React/Vite projects.
- Frontend: strict typecheck, 114 test files / 954 tests, and the production build passed.

### 2026-11-17 — Verified responsive assistant builds

#### Changed
- **Build app** now compiles every candidate as a responsive web app with intentional mobile,
  tablet, and desktop layouts, then runs deterministic Project-contract, overflow, breakpoint,
  route-reachability, interaction-wiring, and workflow-reachability checks before presenting it.
- Validation and verification failures re-enter the existing bounded model repair loop. Novy
  recompiles and retests each repaired candidate, and only a passing proposal can be returned or
  accepted. **Ask Novy** remains the only separate assistant mode.
- Assistant proposal responses include the verification stages, three viewport results, repair
  count, and structured issues for the existing preview-before-Apply experience.

#### Verification
- Backend: 329 tests passed and 5 optional integration tests skipped; Ruff format/check, strict
  mypy, and `alembic check` passed. Frontend: strict typecheck, 114 test files / 950 tests, and the
  production build passed.

### 2026-11-17 — Generated-app automatic face verification

#### Changed
- Generated Camera capture now emits the authored `change` event immediately after registering the
  accepted in-memory media Blob. Face projects can therefore run CV Verify automatically after
  guided or fallback manual capture without a separate unlock button.
- The CV fixture declares a Camera-change verification graph. Verification still routes completed
  responses through the authored `verified` condition; action success is not treated as proof of a
  biometric match.

#### Verification
- Runtime/API/manifest and generated-source coverage pass, and a freshly generated vision project
  installs, typechecks, tests, and builds. Backend full suite: 328 passed / 5 optional integration
  tests skipped. Ruff format/check, strict mypy, and `alembic check` pass; coordinated frontend
  strict typecheck, all 950 tests, and production build pass.

### 2026-11-17 — Generated-app guided face capture

#### Added
- Generated React applications now include pinned MediaPipe browser face guidance for Camera nodes
  declaring `captureMode: "guided-face"`. The runtime checks one-face presence, framing, frontal
  angle, face-region lighting/clarity, and stability before automatic capture, with a manual fallback.
- Generated face cameras render an accessible live instruction, oval guide, progress indicator,
  front-camera mirroring, 44 px controls, and reduced-motion styling. Live analysis remains local;
  only the accepted JPEG enters the existing in-memory runtime media registry.

#### Contracts and verification
- The manifest Camera contract accepts optional `manual` / `guided-face` capture mode while legacy
  manifests remain valid. The Face CV fixture exercises guided mode and generated-source assertions.
- Backend full suite: 328 passed / 5 optional integration tests skipped. Ruff format/check, strict
  mypy, and `alembic check` pass; freshly generated vision projects typecheck and build. Coordinated
  frontend strict typecheck, all 950 tests, lazy bundle build, and production build pass.

### 2026-11-17 — Account-free same-device face unlock

#### Changed
- CV enrollment can create an opaque generated-app user without email or a passwordless sign-in.
  A signed 180-day `HttpOnly` device cookie binds the browser to the active biometric credential;
  clearing browser data or changing devices requires re-enrollment.
- CV Verify resolves only the current runtime session or signed device binding and issues the normal
  short-lived generated-app session after successful liveness and face matching. Email lookup is no
  longer a face-identification path, and CV actions no longer infer an authentication capability.
- Credential revocation clears the device cookie and invalidates previously signed bindings through
  active-credential lookup. Raw camera media remains memory-only; persistence contains only opaque
  runtime identity and provider credential references/templates.
- Generated applications label anonymous biometric sessions as **Unlocked with face** and retain
  passwordless email identity for unrelated user-scoped features.

#### Verification
- Added use-case and API coverage for anonymous enrollment, tamper-resistant device bindings, face
  unlock session issuance, revocation, and same-site/cross-site cookie attributes.
- Backend full suite: 327 passed / 5 optional integration tests skipped. Ruff format/check, strict
  mypy, and `alembic check` pass; generated React/Vite typecheck/build coverage passes. Coordinated
  frontend strict typecheck, all 946 tests, and production build pass.

### 2026-11-17 — RAG indexing failure recovery

#### Fixed
- Runtime RAG execution-ledger rows are now marked `failed` when upload finalization, embedding,
  indexing, retrieval, or generation raises an error. Provider outages no longer leave attempts
  falsely and permanently marked `running`, and reuse of a failed execution ID is rejected
  deterministically.
- Diagnosed the **Chat with a document** Run App failure against the actual saved project: document
  uploads completed, but Ollama was offline, so vector indexing returned
  `rag_provider_unavailable` and the success-only navigation edge correctly did not run.

#### Verification
- Restored the explicitly configured loopback Ollama service and confirmed both configured models.
  The user's uploaded PDF then indexed successfully into 40 chunks in about 11 seconds; a real
  follow-up Agent request returned a grounded answer with 5 canonical citations.
- Added in-memory and SQL repository failure-state coverage plus an exact frontend template
  upload → index → Chat navigation regression test.
- Backend full suite: 325 passed / 5 optional integration tests skipped. Ruff format/check, strict
  mypy, and `alembic check` pass; frontend strict typecheck, all 944 tests, and production build
  pass.

### 2026-11-17 — Optimistic generated-app RAG chat

#### Changed
- Generated React applications now render submitted Chat messages immediately, reconcile the later
  browser-owned `chat-message` action without duplication, and expose one pending request per Chat.
- While RAG execution is pending, Chat shows an accessible assistant-thinking bubble, auto-scrolls
  the transcript, and disables the composer. Failures preserve the user message and always restore
  the composer; animations honor reduced-motion preferences.
- Local email configuration now selects the Resend adapter with an API key. The default
  `onboarding@resend.dev` sender remains restricted to the Resend account owner's email until a
  sender/domain is verified.

#### Verification
- Generated-source assertions and a freshly generated React/Vite typecheck and production build
  cover the optimistic transcript, pending state, accessibility label, and reduced-motion CSS.
- Backend full suite: 324 passed / 5 optional integration tests skipped. Ruff format/check, strict
  mypy, and `alembic check` pass; coordinated frontend typecheck, all 942 tests, and its production
  build pass.

### 2026-11-17 — Run App sandbox, generated-app sign-in, and published runtime origins

#### Added
- Run App versions now carry an explicit `preview` data scope. Migration
  `0012_runtime_preview_data` adds scoped records/app versions, deterministic one-time seeding from
  live project data, and authenticated `POST /api/v1/exports/runtime-preview/reset` without
  exposing published records to preview writes.
- Generated React apps now include a passwordless runtime sign-in sheet, signed-in account badge,
  sign-out control, and automatic prompting for user-scoped and biometric workflows.
- Credentialed runtime CORS now admits exact origins derived from successful live deployments via a
  short-TTL, fail-closed registry. Cross-site runtime cookies select `SameSite=None; Secure` per
  request while same-site editor traffic keeps the configured stricter policy.

#### Changed
- Runtime CRUD resolves the immutable app version's data scope, so editor Run App mutations remain
  in the resettable sandbox while published app versions continue to use live data.
- Local development is configured for live Ollama RAG, experimental DeepFace vision, generated
  runtime/vision secrets, cross-site Vercel-to-HTTPS-backend runtime sessions, and Resend email.
  `onboarding@resend.dev` remains owner-email-only until a sender/domain is verified.

#### Verification
- Backend full suite: 323 passed / 5 optional integration tests skipped. Generated React projects
  typecheck, test, and build; Ruff, strict mypy, migration `0012`, and `alembic check` pass.

### 2026-11-17 — PostgreSQL write-order and pgvector retrieval fixes

#### Fixed
- `SqlAlchemyRagRepository.replace_document` now flushes the document row before inserting its
  chunks. The two models have no ORM relationship, so the unit of work did not order the writes and
  PostgreSQL rejected indexing with `rag_chunks_document_row_id_fkey`. Real document indexing was
  broken on the configured PostgreSQL database; the SQLite suite passed because SQLite ignores
  foreign keys unless they are enabled per connection.
- `SqlAlchemyProjectProvisioner` now flushes the project row, then starter databases, collections,
  and records in dependency order. Project creation with starter data previously failed on
  PostgreSQL for the same reason.
- The provisioner reports `ProjectAlreadyExistsError` only when the project identifier already
  exists. An unrelated integrity failure is no longer misreported as "project already exists".
- The `rag_chunks.embedding` column type now declares a pgvector-aware comparator.
  `JSON().with_variant(VECTOR(256), "postgresql")` kept JSON's comparator, so
  `cosine_distance` was unavailable and PostgreSQL runtime retrieval raised `AttributeError`
  instead of using the HNSW index.
- The HNSW vector index and the pre-existing `runtime_sessions_token_hash_key` constraint are now
  declared in the ORM metadata. `alembic check` previously reported both as removed and would have
  proposed dropping the index that serves vector retrieval.

#### Changed
- SQLite databases created by the application now enable `PRAGMA foreign_keys=ON`, so tests fail
  the same way PostgreSQL does when a row is written before its parent.

#### Verification
- Added `tests/integration/test_rag_repository.py` and provisioner ordering/conflict tests; both
  reproduce the PostgreSQL failures before the fixes.
- `uv run alembic check` reports no new upgrade operations against the configured PostgreSQL
  database.
- Live end-to-end run against the configured PostgreSQL, pgvector, and Ollama: runtime-preview
  preparation, multipart upload, indexing, vector retrieval, and a citation-grounded AI Agent answer
  ("The launch codename is Aurora Pine.", citation score 0.858) all succeeded, and the isolated
  `novy-preview-*` namespace was confirmed. Temporary project, app versions, RAG rows, and profile
  were removed afterwards.
- Backend full suite: 310 passed / 5 optional integration tests skipped. Ruff format/check and
  strict mypy passed.

### 2026-11-17 — Real editor Run App runtime

#### Added
- Added authenticated `POST /api/v1/exports/runtime-preview`, which validates the editor's current
  generated-app manifest and creates/reuses an immutable content-addressed app version without
  generating a source archive.
- Added real Preview execution coverage for transient document upload, indexing, retrieval, and a
  citation-grounded AI Agent answer through the same immutable action IDs and `/runtime/v1`
  contracts used by published applications.

#### Security and isolation
- Runtime-preview preparation verifies project ownership and applies the normal manifest limits and
  semantic validation before exposing a public runtime app ID.
- Vector Store actions are rewritten to a deterministic owner/project-specific
  `novy-preview-*` namespace so editor experiments cannot change a published app's vector index.
  Uploaded binaries remain bounded and in memory; only the existing project-scoped extracted source
  metadata/text is retained.

### 2026-11-17 — PostgreSQL migration revision compatibility

#### Fixed
- Migration `0010_experimental_vision_reference` now widens Alembic's PostgreSQL
  `alembic_version.version_num` column before recording its revision. This prevents the default
  `VARCHAR(32)` column from rejecting the longer revision ID and blocking migrations `0010` and
  `0011_generated_app_rag`.

#### Verification
- The configured PostgreSQL database upgraded from `0008_assistant_knowledge` through
  `0011_generated_app_rag`; the recorded revision is now head. Migration regression tests, Ruff,
  and strict mypy passed.

### 2026-11-17 — Published-app document upload and chat starter

#### Added
- Added an anonymous, immutable-action `document-upload` runtime endpoint using bounded multipart
  input. It accepts text, Markdown, HTML, and PDF, extracts normalized text in memory, discards the
  original bytes, and returns only a project-scoped source reference and safe metadata.
- Added per-generated-app/per-IP upload limiting, idempotency, file/source/extracted-text/project
  storage caps, and filename normalization. Runtime uploads fail closed for undeclared actions,
  inputs, unsupported media, oversized files, unavailable RAG, and exhausted project quotas.
- Added generated React `file-input` and stateful `chat` widgets plus the browser-owned
  `chat-message` action. The generated client retains selected files only in memory, sends them only
  to the dedicated multipart endpoint, and releases the in-memory reference after a successful upload.
- Added contract, semantic-validation, API, generation, and generated-build coverage for the new
  components and upload/index flow.

#### Changed
- A file-reference Document Loader can consume the preceding `document-upload` source ID, allowing
  the upload → Vector Store → navigation chain to index a visitor-selected document before opening
  chat.

#### Verification
- Backend full suite: 304 passed / 5 optional integration tests skipped. Ruff format/check and
  strict mypy passed; generated React upload/chat projects typechecked and built successfully.

### 2026-11-16 — Generated-application RAG execution

#### Added
- Added backend execution for the current Logic Builder RAG nodes: Document Loader, Text Splitter,
  Embedding Model, Vector Store (upsert, delete, retrieve-tool), Reranker, Prompt Template,
  Conversation Memory, and a restricted AI Agent. Chat Input and Chat Output remain browser-owned.
  Actions are resolved by ID from the immutable app-version manifest, and attached resource edges are
  resolved server-side so the client never submits provider configuration.
- Added a separate generated-app provider boundary with explicit Ollama (loopback chat and
  embeddings) and OpenRouter (remote chat) profiles. OpenRouter requests disable provider fallback
  and require parameter support; there is never automatic fallback between providers, models, or
  profiles, and `NOVY_RAG_MODE=disabled` fails closed with `rag_not_configured`.
- Added builder-owned connection-profile discovery at `GET /api/v1/runtime-profiles`, exposing
  capability, provider, locality, cost warnings, allowed models, availability, and embedding
  dimensions without exposing credentials.
- Added project-scoped RAG file sources at `POST/GET/DELETE /api/v1/projects/{projectId}/rag/files`
  with bounded in-memory extraction of UTF-8 text, Markdown, HTML, and PDF. Uploaded binaries are
  discarded after extraction and only normalized text plus safe metadata is persisted.
- Added SSRF-resistant remote document loading with HTTPS-only production requests, DNS
  revalidation before every request and redirect, and rejection of loopback, private, link-local,
  multicast, reserved, and credential-bearing targets.
- Added migration `0011_generated_app_rag` creating project-scoped RAG file sources, documents,
  chunks, conversation messages, and a runtime execution ledger, with the PostgreSQL `vector`
  extension, an HNSW cosine index, and row-level security on every new table.
- Added a restricted AI Agent that accepts only declared Vector Store retrieval tools, bounds
  iterations, delimits retrieved context as untrusted data, and derives citations from retrieved
  chunk identity rather than model-authored claims.
- Added an idempotent runtime execution ledger so a retried execution ID cannot duplicate provider
  calls or memory appends, and a conflicting reuse of the same ID is rejected.

#### Changed
- Generated clients now preserve array and object node outputs across runtime mappings instead of
  flattening them to strings, and the runtime API accepts and bounds structured values.
- Chat Input and Chat Output execute in the generated browser, so the answer and its canonical
  citations render without a server round trip.
- Generated-app exports no longer list RAG as always deferred. Export validation now rejects an
  invalid chunk overlap, a vector store without an index name, a collection document source without
  a content field, and a remote document source without a reference.
- Added separate ingestion and query rate-limit budgets, document/chunk/context/token/iteration
  caps, and stable error codes for every RAG failure mode.

#### Verification
- Backend: 301 passed, 5 skipped; Ruff format/check and strict mypy passed. Generated-project
  TypeScript typecheck, unit tests, and Vite production build passed.

### 2026-11-16 — Developer-only local vision evaluation tooling

#### Added
- Added a headless local-developer capture command for pseudonymous genuine and phone-screen replay
  samples under ignored local storage.
- Added aggregate-only evaluation and demonstration threshold selection for genuine acceptance,
  different-user rejection, replay rejection, failure-to-acquire, and inference latency. Reports
  exclude participant IDs, filenames, images, and embeddings.
- Added opt-in post-report media erasure guarded by both an exact confirmation phrase and a Novy-owned
  marker file. No production accuracy/security claim is made.
- A one-developer prototype dataset is accepted, but different-developer rejection and recognition
  threshold selection are reported as unavailable until additional developers are added.
- Added unit coverage for minimum dataset structure, aggregate privacy, comparison counts, metrics,
  and deterministic threshold selection.
- Backend verification now passes with 253 tests and 5 optional integration skips; Ruff format/check
  and strict mypy also pass.

#### Reduced prototype result
- Evaluated five genuine captures and one phone-screen replay for one pseudonymous developer. Baseline
  end-to-end genuine acceptance was 25%, post-acquisition acceptance was 50%, replay rejection was 0%,
  and two captures failed acquisition; median/worst inference was 108.12/353.69 ms.
- A fitted 0.99 liveness threshold rejected the single replay but retained only 25% end-to-end
  genuine acceptance. Different-developer rejection and recognition-threshold selection were
  unavailable, so no runtime threshold was changed.
- All six raw images were erased through the marker-protected command after aggregate reporting.

### 2026-11-16 — University-only local DeepFace vision adapter

#### Added
- Added optional pinned `vision` dependencies and an experimental `deepface` mode using SFace plus
  PyTorch MiniFASNet V1SE/V2. Synchronous inference runs in bounded worker threads and the adapter is
  rejected in production configuration with no remote or development fallback.
- Added explicit provisioning for five commit/tag-pinned SFace, MiniFASNet, and OpenCV detector
  artifacts. The setup utility reports provenance/licences and verifies checked-in sizes and SHA-256
  hashes; application runtime downloads are unsupported.
- Added strict JPEG/PNG/WebP byte, pixel, decode, single-face, detector-confidence, and face-size
  checks with stable liveness failure reasons.

#### Security and persistence
- Added versioned AES-256-GCM encryption for normalized 128-dimensional SFace embeddings. The key,
  plaintext embedding, raw media, and opaque ciphertext are excluded from responses and logs.
- Added migration `0010_experimental_vision_reference` to store encrypted opaque references as
  `Text`; SQL and in-memory revocation now replace active references with the `revoked` tombstone.

#### Verification
- Python 3.13.5 compatibility, manifest provisioning, in-memory model inference, encrypted enrollment,
  and same-image verification passed with the pinned optional stack. A developer participant/replay
  accuracy evaluation remains pending and no production-grade claim is made.
- Backend: 247 passed / 5 optional integration tests skipped; Ruff format/check and strict mypy
  passed. Frontend regression: typecheck, 107 files / 903 tests, and production build passed.

### 2026-11-15 — Experimental local vision implementation plan

#### Documentation
- Added `CV_PLAN.md`, a build-ready university-project plan for an optional self-hosted
  DeepFace/SFace and MiniFASNet provider, including dependency/model provisioning, encrypted
  embeddings, configuration, migration, testing, evaluation, rollback, and acceptance gates.
- The plan keeps the existing challenged multipart runtime and separate generated-app identity,
  prohibits raw-media persistence, and continues to reject the experimental provider in production.

### 2026-11-15 — Provider-neutral generated-app Computer Vision

#### Added
- Separate generated-app users, passwordless email codes, HttpOnly sessions, CSRF protection,
  relational consent/challenge/credential metadata, and credential revocation without reusing
  builder identity.
- Immutable action-by-ID CV Liveness, Enroll, and Verify endpoints using one-time challenges and
  bounded multipart media; successful verification establishes an app-user session.
- Provider-neutral vision contracts plus deterministic development and unavailable adapters.
  Production rejects development simulation and remains blocked on an explicit provider selection.
- Generated Camera media stays as an in-memory `Blob`; CV requests never serialize raw captures into
  project JSON, app data, exports, logs, or persistent browser storage.

#### Security and frontend integration
- Enrollment derives identity from the passwordless runtime session and requires dynamically mapped
  consent. Verification credential references and thresholds are server-controlled.
- Credentialed runtime CORS uses exact generated-app origins. Cross-origin CSRF tokens are returned
  only by credentialed auth/session responses and retained in generated-app memory.
- The coordinated frontend removes misleading CV Verify credential/threshold controls and requires
  explicit CV Enroll consent mapping.

#### Tests
- Added challenge replay, multipart liveness, passwordless enrollment, biometric session issuance,
  credential revocation, and generated CV typecheck/build coverage.
- `uv run pytest -q` passed with 236 tests and 4 PostgreSQL-only skips; Ruff format/check and mypy
  passed. Coordinated frontend typecheck, 107 files / 903 tests, and production build passed.

### 2026-11-15 — Provider-neutral builder skills and deterministic app completion

#### Added
- A versioned Novy Builder Skill Pack selects compact collection, form, and landing-page recipes for
  the current request and supplies the same approved guidance/examples to OpenCode, Ollama, and
  OpenRouter without exposing repository source, records, credentials, or automatic fallback.
- Request-aware quality gates now require the essential collection/create, form/submit, and
  landing-page hierarchy capabilities implied by the selected recipes.

#### Improved
- Deterministic completion supplies omitted collection create/save flows, form feedback, and landing
  hero hierarchy before validation, while models still choose product content, schemas, and screens.
- Multi-screen validation now checks reachability from `/`, insert workflows must map required fields,
  and record mutations/navigation must use valid route record context.
- Compiled apps receive stronger typography and two-field ListView card hierarchy; website proposals
  are wrapped in a responsive 390/768/1200-pixel section, and detail-screen record actions resolve
  `route.recordId` instead of invalid list-item context.

#### Tests and verification
- Added recipe selection, context-safety, deterministic completion, quality-gate, reachability,
  route-record, and responsive website compilation regressions.
- Live local Qwen/Ollama benchmarks produced a validated three-screen Notes app and a validated
  responsive agency website with a contact form; neither benchmark used provider fallback.

### 2026-11-15 — Atomic assistant collection acceptance

#### Fixed
- Assistant proposal acceptance now flushes a newly created project database before inserting its
  dependent collections, preventing PostgreSQL foreign-key failures while retaining one atomic
  transaction.
- SQLAlchemy persistence failures now roll back the complete proposal and return the stable
  `assistant_acceptance_failed` API error instead of escaping the ASGI stack as a browser network
  failure.
- The coordinated frontend distinguishes an Apply persistence failure from backend connectivity and
  reports once that the project was not changed.

#### Tests
- Added isolated-schema PostgreSQL coverage for parent-before-child persistence and rollback of the
  database, collection, project document, and revision after a dependent write fails.

#### Verification
- `.venv\\Scripts\\python.exe -m pytest -q` — 222 passed, 4 skipped; the skips require
  `TEST_DATABASE_URL`.
- Ruff, formatting, and mypy passed. Coordinated frontend: 107 test files / 901 tests, typecheck, and
  production build passed.

### 2026-11-15 — Reliable assistant conversations

#### Fixed
- Removed the one-step OpenCode agent limit that forced a final-step summary and could leak
  “Maximum agent steps reached” into otherwise valid GPT-6.1 Terra proposal summaries. Tool access
  remains denied by both the agent and each ephemeral session.
- Build-mode greetings now return a conversational message without generating or applying a trivial
  one-component proposal.
- Invalid model output now has clearer recovery guidance, while a synchronous frontend guard blocks
  duplicate requests before React has rerendered its working state.
- The coordinated frontend now preserves route parameters and record fields when returning an
  assistant blueprint for hash-checked acceptance, allowing dynamic detail-screen proposals to apply.

#### Verification
- `uv run pytest -q` — 221 passed, 2 skipped; Ruff, formatting, and mypy passed.
- Coordinated frontend: 107 test files / 899 tests run serially, typecheck, and production build
  passed.

### 2026-11-15 — Explicit OpenCode model selection

#### Added
- A backend-allowlisted OpenCode model catalog with Nemotron 3.5 Super VL and GPT-6.1 Terra through
  the OpenAI account connected to OpenCode. Model choice remains scoped to the editor session.
- Per-model availability, image support, remote-processing, and account-usage metadata in assistant
  capabilities while keeping OpenAI credentials inside OpenCode.

#### Fixed
- OpenCode free-limit and HTTP 429 responses now produce a quota-specific error instead of being
  reported as provider connectivity failures; Novy still never falls back automatically.

#### Verification
- Live OpenCode discovery found both allowlisted vision models, and a deny-all GPT-6.1 Terra JSON
  completion returned the expected structured response.
- `uv run pytest -q` — 220 passed, 2 skipped; Ruff, formatting, and mypy passed.
- Coordinated frontend: 107 test files / 893 tests run serially, typecheck, and production build
  passed.

### 2026-11-15 — Selectable assistant providers and images

#### Added
- Restricted OpenCode V2 and optional direct OpenRouter assistant adapters alongside the existing
  Ollama adapter, with explicit provider selection and no automatic fallback.
- Capability metadata for locality, image input, availability, and cost warnings; OpenCode's pinned
  free model fails closed if its reported price becomes nonzero.
- Validated single-image assistant input for PNG, JPEG, GIF, and WebP, plus provider adapter tests.

#### Changed
- Ollama remains available for local generation tests and documentation embeddings while OpenCode is
  the configured default generation provider.

#### Verification
- `uv run pytest -q` — 218 passed, 2 skipped; Ruff, formatting, and mypy passed.
- Coordinated frontend: 107 test files / 890 tests, typecheck, and production build passed.
- Live OpenCode capability discovery confirmed the pinned model is available, accepts images, and
  reports zero cost. A completion probe failed closed because the free usage limit was exhausted;
  no fallback provider was invoked.

### 2026-11-15 — Reliable local app proposals

#### Fixed
- Builder proposals no longer collapse into divider-only screens. The strict `AppBlueprintV1`
  discriminated union produced a decoding grammar that funnelled every component into the
  branch with the fewest required properties, so a request for a notes app produced only
  dividers and a self-referential `set-component-value` action.
- Generation now uses a flat schema whose discriminators are plain enums, so the model chooses
  the component and action types itself while the strict contract stays the validation authority.
- A deterministic normalizer repairs mechanical mismatches (a `text` carrying `label`, a `button`
  carrying `options`) and binds collections, route parameters, list rows, and record fields.
- The repair loop now varies its sampling seed. A fixed seed and temperature made every repair
  attempt reproduce the same invalid response.
- Proposals that are structurally valid but unusable — divider-only screens, lists without a row
  template, screens without navigation, and unbound route segments — are now rejected with an
  actionable message instead of being saved as a valid-looking empty app.

#### Added
- Blueprint support for route parameters, list item templates, record fields, record-aware
  navigation, and `update-record` / `delete-record` actions, compiled into Project v13 route
  bindings, list children with `list-item` bindings, and record-aware navigation with `$recordId`.

#### Changed
- The editor now reports an unmapped dynamic route segment as an error, so a route that can never
  receive a record cannot present as valid.

#### Tests
- Added generation-schema, normalization, semantic-gate, and extended-compilation coverage, plus
  an API test proving the flat schema is used for generation and the strict contract for
  validation.

#### Verification
- `uv run pytest -q` — 213 passed, 2 skipped; Ruff, formatting, and mypy passed.
- Frontend `novy-web`: 107 test files / 887 tests, typecheck, and production build passed.
- Live local verification: a two-screen notes request produced a `notes` collection, a bound list
  with a row template, a route-bound detail screen, and record-aware navigation; the compiled
  Project v13 document passes frontend validation with no issues.

### 2026-11-15 — Grounded assistant identity replies

#### Fixed
- Ask Novy now answers greetings and assistant-identity questions deterministically before document
  retrieval, so conversational prompts do not trigger irrelevant RAG context or fail strict citation
  validation.

#### Tests
- Added API coverage proving identity answers work without invoking a model or knowledge index.

#### Verification
- `uv run pytest -q` — 193 passed, 2 skipped; Ruff, formatting, and mypy passed.
- Ollama `0.40.16` and backend readiness checks passed.

### 2026-11-15 — Local Ollama assistant and grounded help

#### Added
- Loopback-only Ollama generation with `qwen3:4b-instruct`, strict JSON Schema responses, serialized
  local inference, deterministic settings, model discovery, and local embedding support.
- Pending app-proposal refinement using bounded conversation and a validated prior blueprint without
  changing saved project state.
- Ask Novy mode with approved Markdown/PDF ingestion, local compact embeddings, PostgreSQL/in-memory
  knowledge persistence, hybrid semantic/exact-token retrieval, explicit insufficient-context
  responses, and backend-validated citations.
- Alembic migration `0008_assistant_knowledge` and an operator-only documentation indexing command.

#### Changed
- Removed the OpenRouter runtime and all paid/cloud assistant credentials and settings. Generated-app
  AI/RAG actions remain unsupported; retrieval is limited to the authenticated builder help mode.

#### Security
- Ollama URLs are restricted to HTTP loopback origins and cloud model tags are rejected. Project
  records and credentials remain excluded from model context, and indexed sources are treated as
  untrusted reference data rather than prompt instructions.

#### Tests
- Added local Ollama request/probe/embedding/error coverage, knowledge ingestion and hybrid retrieval
  tests, migration coverage, grounded-help API tests, proposal-refinement tests, and accessible
  Build/Ask Novy UI coverage.

#### Verification
- `uv run pytest -q` — 192 passed, 2 skipped; skips require `TEST_DATABASE_URL`.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Alembic upgraded the configured PostgreSQL database through `0008_assistant_knowledge`.
- Coordinated frontend: 107 test files / 887 tests, typecheck, and production build passed.
- Ollama 0.40.16 passed model discovery and strict-output probing; Qwen generated a valid two-screen
  Project v13 proposal, five approved sources produced 92 chunks, and a live help query returned one
  validated citation. The 8K model runs at approximately 66% GPU / 34% CPU on the 4 GB RTX 3050.

### 2026-11-15 — OpenRouter assistant provider

#### Changed
- Replaced the coding-client-only AgentRouter transport with OpenRouter as the sole live builder
  assistant gateway. The blueprint, deterministic compiler, preview, and atomic acceptance contracts
  remain unchanged.
- Live requests now use strict JSON Schema output, require parameter support, reject data-collecting
  endpoints, disable OpenRouter provider fallback, and require an exact pinned model ID rather than a
  dynamic router, rolling alias, or routing suffix.

#### Security
- OpenRouter credentials remain backend-only. The retired AgentRouter settings are no longer read,
  and disabled mode continues to fail closed when OpenRouter is not configured.

#### Tests
- Replaced AgentRouter adapter/config tests with OpenRouter authentication, strict schema,
  no-fallback/privacy routing, model discovery, sanitization, and exact probe-output coverage.

#### Verification
- `uv run pytest -q` — 185 passed, 2 skipped; skips require `TEST_DATABASE_URL`.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Coordinated frontend: 107 test files / 882 tests, typecheck, and production build passed. Live
  OpenRouter verification remains pending a configured key and pinned model.

### 2026-11-15 — AgentRouter app proposals

#### Added
- AgentRouter-only builder assistant integration behind a provider-neutral model port, strict
  `AppBlueprintV1` output, bounded JSON repair, and an authenticated capability probe.
- Deterministic compilation into Project v13 screens, components, workflows, and collection schemas,
  with a side-effect-free preview and explicit revision-checked atomic acceptance.

#### Security
- AgentRouter credentials remain in FastAPI. Model context excludes records and secrets, and provider
  failures fail closed without Ollama or automatic model-provider fallback.

#### Tests
- Added compiler determinism/reference, AgentRouter request/sanitization, configuration, API preview,
  atomic acceptance, and stale-revision coverage.

#### Verification
- `uv run pytest -q` — 182 passed, 2 skipped; skips require `TEST_DATABASE_URL`.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Coordinated frontend: 107 test files / 882 tests, typecheck, and production build passed. Live
  AgentRouter verification remains pending a configured key and model.

### 2026-11-14 — Immediate template publishing

#### Fixed
- Deployment project comparison now accounts for JavaScript's millisecond timestamp precision, so
  a newly created template can be published immediately even when PostgreSQL retained additional
  microseconds. All project content continues to require an exact saved-snapshot match.

#### Tests
- Added deterministic regression coverage for the backend-microsecond to frontend-millisecond
  project timestamp round trip during publish preparation.

#### Verification
- Backend: 172 passed, 2 skipped; Ruff, formatting, and mypy passed.

### 2026-11-14 — Navigation and remote-database latency

#### Added
- Offline Supabase ES256 access-token verification against the project's cached JWKS, with strict
  issuer/audience/expiry checks and a short-TTL provider fallback keyed by token digest.
- `GET /api/v1/projects/{projectId}/app-data`, which returns databases, collections, and records in
  one owner-scoped payload and one SQL statement.
- `scripts/benchmark_api_latency.py` for repeatable route/statement measurements and
  `scripts/migrate_database_region.py` for a safe, transactional move to an empty PostgreSQL region.

#### Changed
- Read-only project, app-data, and deployment routes use autocommit sessions, reducing remote reads
  from `BEGIN`/query/`ROLLBACK` to one database round trip. Writes remain transactional.
- Authentication service/profile caches are application-scoped instead of being recreated for every
  request. Profile reads use a one-round-trip read session.
- App-data list queries fold ownership resolution into the data query without weakening 404 behavior.

#### Performance
- On the configured Sydney database from Calamba, project list/document and complete app-data
  snapshot reads now measure roughly 247–262 ms and one SQL statement, down from 1.1–2.4 seconds in
  the backend and roughly seven seconds for the old frontend app-data waterfall.
- The fresh database was provisioned in Singapore (`ap-southeast-1`), migrated through revision
  `0007_harden_public_schema`, and measured at 64–65 ms for project and app-data reads. The previous
  Sydney database remains untouched; the new Auth/database intentionally start without old users or data.

#### Tests
- Added valid, expired, tampered, wrong-issuer/audience, unknown-key, JWKS caching, provider fallback,
  session caching, owner-scoped snapshot, empty snapshot, and malformed snapshot coverage.

#### Verification
- Backend: 171 passed, 2 skipped; Ruff, formatting, and mypy passed.
- Frontend: 105 test files / 882 tests, typecheck, and production build passed.
- Live Singapore benchmark: session cache 2 ms; project list/document and app-data reads 64–65 ms,
  each with exactly one SQL statement.

### 2026-11-14 — Supabase publishable keys and database hardening

#### Changed
- Supabase Auth now accepts current `sb_publishable_...` API keys and sends application keys only in
  the `apikey` header; user access-token JWTs remain isolated to the `Authorization` header.
- `NOVY_SUPABASE_PUBLISHABLE_KEY` is the canonical setting. The old
  `NOVY_SUPABASE_ANON_KEY` environment name remains a compatibility alias.
- Supabase setup guidance now uses the migration-compatible session pooler on port `5432`.

#### Security
- Alembic migration `0007_harden_public_schema` enables row-level security and revokes all direct
  `anon` and `authenticated` Data API privileges from backend-owned tables and future tables created
  by the migration role.

#### Tests
- Added publishable/legacy environment-name coverage and verified that anonymous Supabase Auth calls
  never send a non-JWT publishable key as a bearer token.

#### Verification
- `uv run pytest -q` — 142 passed, 2 skipped; the skips require `TEST_DATABASE_URL`.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Frontend `novy-web`: `npm run typecheck`, 105 test files / 870 tests, and `npm run build`
  passed with only the existing non-blocking chunk-size advisory.
- A live login handshake reached the configured Supabase project with its publishable key and
  returned the expected sanitized invalid-credentials response. Database migration and end-to-end
  registration remain pending until `NOVY_DATABASE_URL` points at the Supabase session pooler.

### 2026-11-14 — Vercel and Netlify publishing

#### Added
- Owner-scoped deployment targets and history through Alembic migration `0006_deployments`, with
  preview/production environments, immutable app-version linkage, statuses, URLs, sanitized errors,
  and lifecycle timestamps.
- Provider-neutral deployment orchestration and authenticated `/api/v1` provider, publish, history,
  and status endpoints. Submission runs after the `202` response with an independent database
  session; status reads reconcile provider state.
- Platform-owned Vercel direct-source uploads and Vite builds, Netlify constrained local Node/Vite
  builds and static ZIP uploads with SPA fallback, and a side-effect-free development provider.

#### Security
- Provider tokens remain backend-only `SecretStr` settings. Generated deployments contain only the
  public runtime origin and immutable app id; provider response bodies and credentials are never
  exposed as deployment errors.
- Publishing is authenticated, CSRF-protected, owner-scoped, rate-limited, manifest-validated, and
  blocked when the submitted project differs from the saved aggregate.
- Vercel projects created for published apps disable Vercel Authentication so visitors reach the
  generated site instead of a provider login page. Extra runtime request headers are configurable,
  validated, and limited to the credential-free runtime CORS policy.

#### Fixed
- The credentialed CORS allowlist now covers the `localhost`, `127.0.0.1`, and `[::1]` development
  origins. A browser on any other loopback spelling was blocked by CORS, which the browser reports
  as an unreachable backend rather than as a permission error.
- Database pooling no longer pre-pings on every checkout, which added a remote round trip to each
  request. Connections are recycled instead, and the pool is warmed during startup so the first
  request after a restart no longer pays for connection setup.
- A synced builder profile is reused for a short time-to-live instead of being read and rewritten on
  every authenticated request, and an unchanged profile is no longer written again.
- Generated applications for projects without a database now keep an explicit `database: null`
  app-data value, so their production build satisfies the generated app-data contract instead of
  failing with a TypeScript error.
- Published Vercel apps include the SPA route fallback, so directly loading a React Router path
  returns the generated application instead of a 404.
- Generated-app verification now decodes npm output as UTF-8 instead of the Windows console code
  page, which previously failed on multi-byte build output.
- A release that never reaches a terminal provider state, for example after a backend restart, is
  closed as timed out instead of staying pending forever.
- A Supabase email-confirmation rate limit now explains that confirmation emails are the cause
  instead of reporting a generic authentication limit.

#### Performance
- `GET /api/v1/projects` against a remote PostgreSQL pooler dropped from roughly 4.5 s to 1.4 s.

#### Tests
- Added provider transport tests, deployment API/auth/history/status tests, migration assertions,
  constrained local-build/archive-safety tests, runtime-header configuration tests, stale-release
  reconciliation tests, and a generated project without a database that must typecheck and build.

#### Verification
- `uv run pytest -q` — 151 passed, 2 skipped; the skips require `TEST_DATABASE_URL`.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Frontend `novy-web`: `npm run typecheck`, 105 test files / 874 tests, and `npm run build`
  passed with only the existing non-blocking chunk-size advisory.
- Live Vercel publishing was verified end to end against a real account: the generated project
  built successfully, the published app answered on its root and deep routes, and the public
  runtime origin plus tunnel bypass header were present in the deployed bundle.
- Live PostgreSQL, Supabase, and Resend verification remains blocked by missing credentials.

### 2026-11-14 — Website project persistence and generated pages

#### Added
- Alembic migration `0005_project_type` adds a non-null, legacy-safe `projects.project_type`
  column defaulting to `app`.
- Project creation, listing, retrieval, duplication, import, and autosave now preserve and return
  the strict `app` / `website` type through template, project, summary, and manifest contracts.
- The generated React runtime recognizes website projects, calculates each responsive page's
  authored content height, and allows the page to scroll instead of clipping it to one viewport.

#### Changed
- Project schema remains v13 because project type is aggregate metadata rather than a component
  document change. Older request and import payloads that omit the field default to `app`.

#### Fixed
- Current project canonicalization now excludes unset optional fields. Partial responsive overrides
  remain partial instead of being expanded with `null` geometry and visibility values that the
  frontend correctly rejected as invalid.

#### Tests
- Added API round-trip/default/duplicate/autosave coverage, migration-column/head assertions, and
  generated website archive assertions. Generated-source verification continues to run its own
  Vitest, TypeScript, and production Vite build gates.

#### Verification
- `uv run pytest -q` — 129 passed, 2 skipped.
- `uv run ruff check .` and `uv run ruff format --check .` — passed.
- `uv run mypy app` — passed.
- Frontend `novy-web`: `npm run typecheck`, 104 test files / 866 tests, and `npm run build` passed.

### 2026-11-12 — Website project implementation plan

#### Added
- `WEBSITE_PROJECTS_PLAN.md` documents the planned website-project type for this repository: a
  persisted `projects.project_type` column with Alembic migration `0005_project_type`, the
  `projectType` wire contract on template, project, project-summary, manifest, and import
  payloads, and the generated-app template change that renders a website page as a scrolling page
  instead of a clipped fixed viewport.

#### Notes
- This entry records a plan only. No website-project behaviour is implemented in this repository
  yet, and the Project schema version stays at 13 because `projectType` is project metadata
  rather than document content.
- Website projects are an explicit scope extension beyond the PD6 baseline, which covers web
  applications only.

### 2026-11-11 — Generated non-AI application runtime

#### Added

- Content-addressed immutable app versions persisted by Alembic migration `0004_app_versions` when
  a builder exports React source. Generated bundles receive only the public app-version ID.
- A generated React graph executor for click/change/load triggers, If/Else, Change Text, Show
  Message, navigation and record routes, variables, component values, local ListView items,
  collection refetch, expression mappings, prior outputs, and in-flight execution guards.
- Credential-free `/runtime/v1/apps/{appId}` APIs for declared collection reads and action-by-ID
  execution. The runtime denies undeclared actions, collections, fields, and inputs, and filters
  record output to the immutable version's declared schema.
- Get Records, Get Record, Insert, Update, and Delete execution with canonical mutation responses
  and generated-client cache reconciliation across collection-backed ListViews.
- Provider-neutral email delivery with side-effect-free development, unavailable, and Resend REST
  adapters; delivery validates recipients and size limits, uses idempotency/rate limiting, and
  sanitizes provider failures.
- Explicit `runtime_auth_required` for unconfigured generated-app session mappings and
  `unsupported_capability` for deferred AI, RAG, and Computer Vision actions.
- Credential-free wildcard CORS only on `/runtime/v1`, generated runtime unit tests, API security
  tests, provider tests, migration coverage, and generated-project test/build verification.

#### Changed

- Generated exports now include typed project/app-data/runtime modules, an API client, executable
  workflows, and runtime configuration documentation instead of preserving logic as metadata only.
- Frontend deployment copy now explains the generated client runtime and its backend base URL.

#### Verification

- `uv run pytest -q` — 125 passed, 2 skipped; generated-source verification runs its Vitest suite
  and production Vite build after `npm ci`.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Frontend `novy-web`: `npm run typecheck`, 101 test files / 839 tests, and `npm run build` — passed.
- Live PostgreSQL, Supabase, and Resend credentials remain unavailable in this workspace.

### 2026-11-11 — Remote project and app-data persistence

#### Added

- Owner-scoped project persistence API under `/api/v1/projects`: list, create from a validated
  template, get, autosave document, rename, duplicate, delete, and explicit local-project import.
- Revision-based optimistic concurrency with quoted `ETag` responses and `If-Match` preconditions;
  missing preconditions return `428 precondition_required` and stale saves return
  `409 stale_revision`.
- Project database, collection, field, and record APIs under `/api/v1/projects/{project_id}` with
  backend-generated IDs, field-type/required/unknown-field validation, immutable record identifiers,
  and cross-project reference checks.
- Atomic template provisioning of starter databases, collections, and records in the same
  transaction as project creation, with template collection aliases remapped to generated IDs.
- Strict Project schema v13 validation plus top-level-compatible import of legacy versions 1–12;
  unsupported future versions return `unsupported_schema_version`.
- SQLAlchemy project and app-data repositories, Alembic migrations `0002_projects` and
  `0003_app_data`, and in-memory stores for dummy-auth development and tests.
- Project body-size limits, project/app-data write rate limits, and stable error codes for
  inaccessible resources.

#### Verification

- `uv run pytest -q` — 110 passed, 2 skipped.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- SQLite-backed repository integration tests cover atomic provisioning, owner scoping, revision
  conflicts, removed-field pruning, and cascading project deletion.
- Frontend `novy-web`: `npm run typecheck`, 101 test files / 839 tests, and `npm run build` — passed.

### 2026-11-11 — Full-viewport generated apps

#### Fixed

- Generated React apps now render on a full-width, full-height app surface instead of centering the
  authored screen inside a padded, editor-like canvas.
- Responsive design coordinates still use their authored mobile, tablet, and desktop spaces and
  scale down on narrow viewports without exposing a contrasting outer gutter.

#### Verification

- `uv run pytest -q` — 66 passed, 2 skipped.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Generated React fixture: `npm ci`, `npm run typecheck`, and `npm run build` — passed.

### 2026-11-10 — Development dummy authentication

#### Added

- Development-default `NOVY_AUTH_MODE=dummy` for login, registration, cookie sessions, refresh, and
  logout without a Supabase project or PostgreSQL connection.
- Ephemeral in-memory identities and profiles. Dummy login accepts any valid credentials, while
  submitted passwords are ignored and never stored.
- Configuration validation that rejects dummy authentication in production.
- API tests for dummy registration, unregistered login, ignored passwords, and cookie-session
  restoration without a database schema, plus a production-safety settings test.

#### Changed

- `.env.example` and local setup documentation now start in dummy mode and explain how to switch to
  `NOVY_AUTH_MODE=supabase` later.

#### Verification

- `uv run pytest -q` — 65 passed, 2 skipped.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.

### 2026-11-10 — Static React/Vite project export

#### Added

- Strict manifest v2, Project schema v13, generated layout v2, component, app-data, route, and logic
  contracts with semantic validation for identifiers, references, graph topology, typed ports,
  responsive layout agreement, security flags, and configured limits.
- Authenticated `POST /api/v1/exports/react` with CSRF protection, export rate limiting, request-size
  enforcement, a generation timeout, and stable export error codes.
- Deterministic, ZIP-slip-safe source archives containing a pinned React 19/Vite 8 project, all
  current static visual components, nested Row/Column/Container/ListView rendering, dark appearance
  overrides, breakpoint inheritance, static records, and React Router routes.
- Explicit generated documentation for metadata-only logic, empty collection-backed lists, and
  unsupported database, email, AI/RAG, Computer Vision, and deployment execution.
- Backend unit, API, contract-style fixture, archive safety, and deterministic generation coverage.
- Frontend API export repository and deployment-screen **Download React app** action with typed
  validation, generation, timeout, session, rate-limit, unavailable-backend, and network feedback.

#### Verification

- `uv run pytest -q` — 61 passed, 2 skipped.
- `uv run ruff check .`, `uv run ruff format --check .`, and `uv run mypy app` — passed.
- Extracted generated project: `npm ci`, `npm run typecheck`, and `npm run build` — passed.
- Generated dynamic route `/students/student_1` returned the Vite SPA entry point with HTTP 200.
- `uv build` — source distribution and wheel built; the wheel contains the generator template and
  pinned lockfile.
- Frontend `npm run typecheck`, 96 test files / 815 tests, and `npm run build` — passed.

### 2026-11-10 — Auth backend and frontend integration

#### Added

- FastAPI application foundation with typed settings, structured JSON logs, request correlation IDs,
  a stable error envelope, exact-origin credentialed CORS, and request body limits.
- Async SQLAlchemy engine/session setup, Alembic configuration, and the `0001_profiles` migration.
- Liveness and readiness endpoints.
- Supabase Auth REST adapter for registration, login, token refresh, logout, and access-token
  verification, with typed mapping of provider failures.
- Auth endpoints for registration, login, session restoration, refresh, and logout.
- `HttpOnly` access/refresh cookies, refresh-token rotation, readable CSRF cookie, double-submit CSRF
  middleware, and auth rate limits.
- Profile persistence synchronized from Supabase identities.
- Unit, API, contract, and optional PostgreSQL integration tests.

#### Changed

- Backend `PROGRESS.md` and `PROJECT_STRUCTURE.md` now describe the implemented foundation and auth
  capabilities instead of the planning-only repository state.
- `README.md` documents the frontend API base URL and the `localhost` requirement for same-site
  session cookies.
- The frontend `novy-web` repository now consumes the auth contract through an API-backed
  repository, credentialed Axios requests, and `X-CSRF-Token` headers.

#### Verification

- `uv run pytest -q` — 45 passed, 2 skipped.
- `uv run ruff check .` — passed.
- `uv run ruff format --check .` — passed.
- `uv run mypy app` — passed.
- Frontend `npm run typecheck`, 807 tests, and `npm run build` — passed.
- Live Supabase and PostgreSQL verification remain pending until credentials and a database are
  configured.

### 2026-11-10 — Novy backend implementation baseline

#### Added

- Added `BACKEND_PLAN.md` with phased delivery from builder authentication through static React
  export, remote projects/app data, non-AI runtime nodes, deployment, and hardening.
- Added `PROJECT_STRUCTURE.md` and `PROGRESS.md` to track repository structure and current status.

#### Changed

- Replaced the copied property-platform `AGENTS.md` with Novy-specific backend architecture,
  security, generation, runtime, test, and documentation rules.
- Recorded the absolute frontend and backend repository locations for coordinated contract work.

#### Verification

- Documentation files were reviewed for consistent repository paths, phase ordering, and explicit
  AI/RAG/Computer Vision exclusions.
