# Novy Backend Project Structure

**Last reviewed:** 2026-11-24

```text
novy-backend/
├── .env.example                 # Environment variable template (no secrets)
├── .opencode/agents/novy-assistant.md # Deny-all agent used by the OpenCode adapter
├── .gitignore                   # Ignores local env files, caches, and build output
├── AGENTS.md                    # Backend architecture, scope, and contributor rules
├── AI_ENHANCEMENTS.md           # Phased sophisticated builder-assistant design intelligence plan
├── BACKEND_PLAN.md              # Ordered backend implementation phases and acceptance gates
├── CHANGELOG.md                 # Append-only repository change history
├── CV_PLAN.md                   # Experimental DeepFace/MiniFASNet implementation plan
├── PROGRESS.md                  # Current implemented/planned backend capability inventory
├── PROJECT_STRUCTURE.md         # This file
├── README.md                    # Local setup, auth API, cookies, and quality gates
├── WEBSITE_PROJECTS_PLAN.md     # Planned website-project type, persistence, and export work
├── alembic.ini                  # Alembic configuration
├── pyproject.toml               # Project metadata, dependencies, pytest, Ruff, and mypy config
├── uv.lock                      # Resolved dependency lockfile
├── app/
│   ├── __init__.py
│   ├── main.py                  # ASGI entry point
│   ├── factory.py               # App factory, middleware, lifespan, provider wiring
│   ├── application/
│   │   ├── assistant/           # Blueprint compilation (incl. RAG graphs), quality gates, retrieval
│   │   │   ├── capability_catalog.py # Contract-derived active capability facts
│   │   │   ├── design_pipeline.py # Bounded reference-analysis and design-intent model stages
│   │   │   ├── feasibility.py   # Deterministic design-intent feasibility critic
│   │   │   ├── v2_blueprint.py  # V2 derivation and deterministic Project v14 lowering
│   │   │   ├── v2_normalization.py # Canonical sibling ordering for V2 intent
│   │   │   ├── v2_seed.py       # Seed projection, validation, exclusions, immutable IDs
│   │   │   ├── quality_gates.py # Universal weighted deterministic gates and labels
│   │   │   ├── benchmark.py     # 16 categories, thresholds, aggregate results
│   │   │   ├── v2_generation.py # V2 schema, deterministic repair, verification
│   │   │   ├── visual_review.py # Critique/repair, capture plan, image ordering
│   │   │   └── orchestration.py # Stage ledger, call budgets, cancellation, traces
│   │   │   ├── builder_skills.py # Versioned recipes, selection, gates, and safe completion
│   │   │   ├── design_skills.py # Distilled 21-discipline design guidance and quality gates
│   │   │   ├── design_tokens.py # Allowlisted direction to Project v14 token/style compilation
│   │   │   │                   # and AI-selected field-style preset mapping
│   │   │   ├── compiler.py      # Deterministic Project v14 and responsive-layout compilation
│   │   │   ├── verification.py  # Contract, viewport, navigation, and workflow build checks
│   │   │   └── versions.py      # Current/baseline and planned design-pipeline contract versions
│   │   ├── contracts/           # Strict generated-app, Project v13/v14, and assistant contracts
│   │   │   ├── assistant_design.py # Strict ReferenceAnalysisV1 and DesignIntentV1 contracts
│   │   │   ├── assistant_feasibility.py # Catalog/report contracts and feasibility aggregates
│   │   │   ├── assistant_orchestration.py # Quality modes, budgets, stage trace contracts
│   │   │   └── assistant_visual.py      # VisualCritiqueV1 and quality status contracts
│   │   │   ├── assistant_v2.py      # Strict AppBlueprintV2 and bounded design intent
│   │   │   └── assistant_benchmark.py # Aggregate-only design benchmark result contract
│   │   ├── dto/                 # Application DTOs/commands/results
│   │   ├── generation/          # Semantic manifest validation and export limits
│   │   ├── ports/               # Provider and persistence boundaries
│   │   ├── projects/            # Project/app-data validation and legacy compatibility
│   │   └── use_cases/           # Auth, assistant, export, persistence, runtime/CV/RAG, deployment
│   │       └── runtime_previews.py # Validated immutable editor Run App preparation and isolation
│   ├── domain/
│   │   ├── errors.py            # Domain/application errors and stable codes
│   │   ├── entities/            # User, project, app-data, deployment, knowledge, RAG, vision
│   │   └── repositories/        # Persistence interfaces including knowledge, RAG, runtime vision
│   ├── infrastructure/
│   │   ├── assistant/           # OpenCode, Ollama, OpenRouter, ingestion, unavailable adapters
│   │   │   └── operations.py    # Bounded aggregate-only operations metrics and alerts
│   │   ├── auth/                # Supabase REST, offline JWKS JWT, dummy, and unavailable adapters
│   │   ├── build/               # Constrained local Node/Vite static-site builder
│   │   ├── deployment/          # Development, Vercel, and Netlify provider adapters
│   │   ├── email/               # Development, unavailable, and Resend delivery adapters
│   │   ├── generation/          # Deterministic React/Vite source and safe ZIP generator
│   │   ├── persistence/         # SQL/in-memory stores, assistant acceptance, knowledge, RAG
│   │   │   ├── rag/                 # Generated-app Ollama/OpenRouter adapters, profiles, fetch, quota
│   │   ├── vision/              # Development, unavailable, and experimental local ML adapters
│   │   │   ├── deepface.py      # Encrypted SFace/MiniFASNet provider and lazy engine
│   │   │   ├── model_files.py   # Local artifact manifest loading and SHA-256 verification
│   │   │   └── model_manifest.json # Pinned model provenance, licences, sizes, and hashes
│   │   ├── config.py            # Typed pydantic-settings configuration
│   │   ├── database.py          # Async engine and session factory
│   │   ├── logging.py           # Structured JSON logging
│   │   ├── rate_limit.py        # In-process sliding-window limiter
│   │   ├── runtime_origins.py   # Cached exact-origin allowlist from live deployments
│   │   └── request_context.py   # Request ID context
│   ├── presentation/
│   │   ├── assistant_media.py   # Bounded transient reference decode, verification, and metadata
│   │   ├── cookies.py           # Session, refresh, and CSRF cookie helpers
│   │   ├── content.py           # JSON content-type enforcement
│   │   ├── dependencies.py      # FastAPI dependency composition
│   │   ├── errors.py            # Exception handlers and error envelope
│   │   ├── middleware/          # Request context, limits, CSRF, and public runtime CORS
│   │   ├── routes/              # Health, auth, project, assistant, export, runtime, deployment, RAG
│   │   └── schemas/             # Pydantic request/response schemas
│   │       └── exports.py       # Runtime-preview response contract
│   └── tools/                   # Operational assistant knowledge-indexing command
│       └── vision_evaluation.py # Aggregate-only Phase 7 metrics and threshold selection
├── docs/
│   ├── assistant-rollout.md      # Rollout settings, limits, provider locality/cost, rollback
│   ├── assistant-security-review.md # Trust boundaries, privacy controls, residual risks
│   ├── assistant-benchmark-rubric.md # Human rubric and blind comparison protocol
│   └── design-skills/            # MIT-licensed 21-skill Ask Novy knowledge corpus and index
├── scripts/
│   ├── benchmark_api_latency.py # Route timing and SQL-statement benchmark
│   ├── evaluate_assistant_benchmark.py # Deterministic/unsafe opt-in live aggregate evaluation
│   ├── capture_vision_evaluation.py # Pseudonymous developer-only local camera capture
│   ├── evaluate_vision_models.py # Aggregate reporting and guarded raw-media erasure
│   ├── migrate_database_region.py # Safe empty-target PostgreSQL region migration
│   └── setup_vision_models.py   # Explicit checksum-verified local model provisioning
├── generator_template/
│   └── generated-app/           # Pinned React renderer, self-hosted fonts, theme/logic runtime/client
│       └── src/
│           ├── fontsource.d.ts  # Font CSS import declarations for the pinned TypeScript toolchain
│           └── runtime/
│               ├── theme.tsx    # Light/Dark/System preference, project-scoped storage, live OS sync
│               ├── theme.test.ts # Preference resolution, first-render restoration, blocked storage
│               ├── ChartView.tsx # Logic-produced chart-state renderer entry point
│               ├── ChartGraphic.tsx # Dependency-free SVG bar/line/pie rendering
│               ├── chartData.ts # Logic collection-result conversion and shared palette
│               ├── chartData.test.ts # Chart data resolution and accessible SVG output
│               ├── contentSizing.ts # Shared compact/small/regular node content tiers
│               ├── contentSizing.test.ts # Generated content-tier boundary coverage
│               ├── responsive.ts # Design-to-viewport canvas scaling and breakpoint geometry
│               ├── responsive.test.ts # Canvas metrics coverage for desktop, tablet, and mobile
│               ├── layoutIntent.ts # Bottom-anchor and dynamic-viewport-height style rules
│               └── layoutIntent.test.ts # Layout intent style coverage
├── migrations/
│   ├── env.py                   # Async Alembic environment
│   ├── script.py.mako
│   └── versions/
│       ├── 0001_profiles.py     # Profiles table
│       ├── 0002_projects.py     # Projects and revision metadata
│       ├── 0003_app_data.py     # Databases, collections, fields, and records
│       ├── 0004_app_versions.py # Immutable generated-application versions
│       ├── 0005_project_type.py # App/website project metadata
│       ├── 0006_deployments.py  # Provider targets and deployment history
│       ├── 0007_harden_public_schema.py  # RLS and Data API grant hardening
│       ├── 0008_assistant_knowledge.py   # Curated assistant source/chunk index
│       ├── 0009_runtime_vision.py        # App users, sessions, challenges, consent, credentials
│       ├── 0010_experimental_vision_reference.py # Text storage for encrypted templates
│       ├── 0011_generated_app_rag.py   # RAG sources, documents, chunks, messages, executions
│       └── 0012_runtime_preview_data.py # Scoped preview records and app-version data scope
└── tests/
    ├── conftest.py              # SQLite app fixtures and fake auth provider
    ├── fakes.py                 # In-memory auth provider and profile repository
    ├── manifest_fixtures.py     # Generated-app manifest fixtures
    ├── project_fixtures.py      # Project v13/v14/legacy and app-data fixtures
    ├── api/                     # Auth, projects, export, runtime, deployment, and RAG route tests
    ├── contract/                # Frontend DTO contract fixtures
    ├── fixtures/assistant_design/ # Approved provenance plus deterministic V1/Phase 2 records
    ├── integration/             # SQLite/PostgreSQL tests plus optional real-model vision smoke test
    ├── generation/              # Determinism, archive safety, generated-source and V2 build tests
    │   └── test_editor_runtime_parity.py # Compiled geometry and layout-intent parity at 3 viewports
    └── unit/                    # Auth, assistant, RAG, encrypted vision, validation, use-case tests
        ├── test_assistant_media.py # MIME/decode/dimension/byte/pixel/GIF reference security
        ├── test_assistant_design_contracts.py # Phase 2 strict contracts and recorded evidence
        ├── test_assistant_design_pipeline.py # Isolated stages, grounding, timeout, and no fallback
        ├── test_assistant_orchestration.py # Budgets, cancellation, trace validation, same model
        ├── test_assistant_phase7.py  # High-fidelity sequence, repair ceiling, no V1 fallback
        ├── test_assistant_visual_review.py # Image order, capture plan, repair, tamper/stale
        ├── test_assistant_quality_gates.py # Universal gates, contrast, blocking, labels
        ├── test_assistant_benchmark.py # 16 categories, thresholds, no fixture-specific logic
        ├── test_assistant_operations.py # Aggregate metrics, bounded samples, alerts
        ├── test_assistant_resilience.py # Concurrent generation and bounded-stage cancellation
        ├── test_assistant_feasibility.py # Catalog derivation, classification, and blockers
        └── test_assistant_v2.py      # V2 contract, determinism, seeds, and bindings
```

Update this file whenever repository files or directories are added, moved, renamed, or removed.
