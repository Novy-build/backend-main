# Builder assistant V2 rollout and operations

This document records the Phase 10 rollout contract. V2 remains feature-flagged; V1 request and
acceptance behavior is preserved for a documented compatibility window.

## Configuration and rollout decision

| Setting | Default | Purpose |
|---|---:|---|
| `NOVY_ASSISTANT_MODE` | `disabled` | Must be `local` for any assistant generation. |
| `NOVY_ASSISTANT_DESIGN_PIPELINE_V2` | `true` | Immediate reversible rollback switch. `false` disables V2 in every environment. |
| `NOVY_ASSISTANT_DESIGN_PIPELINE_ROLLOUT` | `development` | `disabled`, `development`, or `production`. Production requires `production` explicitly. |
| `NOVY_ASSISTANT_PROVIDER` | `opencode` | Explicit provider. There is no automatic fallback. |
| `NOVY_ASSISTANT_ENABLED_PROVIDERS` | `opencode,ollama,openrouter` | Allowlist; the selected provider must be present. |
| `NOVY_ASSISTANT_PROMPT_MAX_CHARACTERS` | `4,000` | Request text bound. |
| `NOVY_ASSISTANT_REQUEST_MAX_BYTES` | `17,825,792` | Body bound including Base64 expansion. |
| `NOVY_ASSISTANT_REFERENCE_MAX_COUNT` | `6` | Ordered references per request. |
| `NOVY_ASSISTANT_IMAGE_MAX_BYTES` | `3,145,728` | Per-image decoded byte bound. |
| `NOVY_ASSISTANT_REFERENCE_MAX_TOTAL_BYTES` | `12,582,912` | Aggregate decoded byte bound. |
| `NOVY_ASSISTANT_REFERENCE_MAX_PIXELS` | `16,000,000` | Per-image pixel bound. |
| `NOVY_ASSISTANT_REFERENCE_MAX_TOTAL_PIXELS` | `40,000,000` | Aggregate pixel bound. |
| `NOVY_ASSISTANT_GENERATION_TIMEOUT_SECONDS` | `240` | End-to-end Standard-mode deadline. |
| `NOVY_ASSISTANT_DESIGN_STAGE_TIMEOUT_SECONDS` | `60` | Per-stage Standard-mode deadline. |
| `NOVY_ASSISTANT_HIGH_FIDELITY_TOTAL_TIMEOUT_SECONDS` | `300` | End-to-end high-fidelity deadline; matches the browser request timeout. |
| `NOVY_ASSISTANT_HIGH_FIDELITY_STAGE_TIMEOUT_SECONDS` | `120` | Per-stage high-fidelity deadline for slower reasoning variants. |
| `NOVY_ASSISTANT_TIMEOUT_SECONDS` | `240` | Provider HTTP client deadline. |
| `NOVY_ASSISTANT_VISUAL_REVIEW_RATE_LIMIT` | `10/hour` | Separate review-route rate limit. |
| `NOVY_ASSISTANT_METRICS_MAX_SAMPLES` | `1,000` | Bounded in-memory aggregate sample window. |

`Settings.assistant_design_pipeline_enabled` is the effective gate: the boolean rollback switch must
be true, rollout must not be `disabled`, and production additionally requires `rollout=production`
plus a configured assistant provider. Starting the application with production V2 enabled without a
configured provider is rejected at configuration validation.

## Provider, locality, and cost

- OpenCode and Ollama must remain bound to loopback URLs. OpenCode can still invoke a selected remote
  model through its own configuration; the builder sees the selected model's location and cost note.
- OpenRouter is an explicitly selected, independent paid provider. There is never automatic fallback
  between providers, models, or profiles.
- GPT-6.1 Terra `high` stays the recommended OpenCode default for high-fidelity work.
- Reference images, render captures, prompts, and model responses are transient. They are never
  persisted by the assistant pipeline, written to exports, or included in generated applications.
- Remote provider use may expose prompts and attachments outside Novy and may incur cost. The editor
  shows this disclosure before high-fidelity generation and before visual review.

## Activation and rollback

1. Keep `NOVY_ASSISTANT_DESIGN_PIPELINE_V2=true` and rollout `development` in development.
2. For production, add an operator-approved change that sets
   `NOVY_ASSISTANT_DESIGN_PIPELINE_ROLLOUT=production` and configures the selected provider.
3. Confirm `/api/v1/assistant/capabilities` reports `designPipelineV2: true`, the intended rollout,
   and accurate reference limits.
4. Roll back by setting `NOVY_ASSISTANT_DESIGN_PIPELINE_V2=false`. V1 request handling, generation,
   and acceptance remain available; no Project document migration is required for rollback.

## Compatibility window

- `images` remains accepted as a legacy single-reference field; `references` is preferred. Supplying
  both is rejected. Removal requires a separately approved breaking change.
- V1 blueprints remain accepted by the proposal acceptance endpoint. The compiler still emits
  Project v14 for both V1 and V2 blueprints.
- Existing Project documents with v14, including optional design-system, viewport, anchor, and seed
  fields, remain valid when V2 is disabled. No data is rewritten on rollback.

## Operations metrics

`GET /api/v1/assistant/operations` is authenticated and returns only aggregate, content-free fields:
total/succeeded/failed, average and p95 duration, counts by operation and stable error code, and
alerts. It never records prompts, OCR, filenames, blueprints, images, captures, provider bodies,
cookies, project IDs, user IDs, or record data.

Alerts are emitted when:

- at least 10 samples exist and the failure rate is at least `0.25`;
- at least 5 samples exist and p95 duration reaches `240,000 ms`;
- any stage-budget error occurs in the bounded sample window.

Metrics are process-local by design; no new persistence layer or user content is introduced.

## Validation commands

```bash
uv run ruff check .
uv run pytest -q
uv run python scripts/evaluate_assistant_benchmark.py
cd ../novy-web && npm run typecheck && npm test -- --maxWorkers=4 && npm run build
```
