# Builder assistant security and privacy review

Scope: the guarded V2 design pipeline, visual review, quality gates, aggregate operations metrics,
and their editor integration. This is a design review of implemented controls, not a claim of an
external penetration test.

## Trust boundaries

| Boundary | Control |
|---|---|
| Builder browser -> backend | Exact credentialed CORS origins, HttpOnly/Secure cookies, CSRF protection on state-changing requests, request-size limits. |
| Backend -> selected model provider | Explicit provider/model selection, deny-all tools/session where supported, no automatic fallback, bounded timeouts and call counts. |
| Model output -> compiler | Strict Pydantic contracts, normalization, semantic checks, deterministic compiler, verification, and quality gates. |
| Editor captures -> visual-review route | Owner/project scope, CSRF, separate rate limit, revalidation, project/revision/proposal integrity checks. |
| Metrics -> operations reader | Authenticated route, bounded aggregate counters only, no content fields. |

## Sensitive data handling

- Raw references and render captures are decoded in memory, validated with Pillow, normalised when
  animated, and passed only to the explicitly selected provider for the active operation.
- No image bytes, data URLs, Base64 payloads, filenames, OCR text, prompts, provider bodies, or
  private reasoning are written to logs, database tables, exports, benchmark results, or metrics.
- Pending references live in React state and are cleared on accept, reject, supersede, unmount, or
  terminal proposal state. They are never placed in local storage, URLs, analytics, or conversation
  DTOs.
- Seed records exclude sensitive-looking field names and report the exclusion. Raw visible text is
  never copied into persistent records without field/type validation.
- Generated applications receive no provider secrets, builder sessions, raw camera captures,
  biometric templates, or assistant conversations.

## Abuse resistance

- Image count, byte size, pixel count, and total request size are bounded before expensive decoding
  or model calls.
- Registration, generation, help, acceptance, visual review, and probe have independent rate limits.
- Both quality modes have a 120-second per-stage and 300-second end-to-end deadline. High fidelity has
  a hard seven-call ceiling and at most two semantic repairs; Standard has four calls and one repair.
  Visual review allows one repair. Cancellation/timeout mapping and fail-closed error codes apply to
  all modes.
- Visual review requires the original reference count and an exact screen/viewport capture plan;
  missing, duplicate, or unexpected captures fail closed.
- Proposal integrity is recomputed from project, revision, and canonical blueprint. Tampered IDs and
  stale revisions are rejected before any model call.
- Unsupported capabilities block with safe alternatives; quality scores never hide severe failures.
- Compiled styling uses semantic colors and bounded numeric tokens. Arbitrary CSS, executable code,
  and model-generated external image URLs are not accepted by the compiler.

## Authorization and isolation

- Every builder route resolves the project through the authenticated owner id. Inaccessible projects
  return 404 where existence would leak information.
- Acceptance provisions document, collection schemas, and seed records in one transaction with
  immutable backend-generated IDs and full rollback.
- Generated-application end-user sessions are a separate realm from builder sessions.
- Operations metrics aggregate across the process and expose no tenant identifiers or content.

## Residual risks and follow-ups

- Live provider quality, cost, and latency were not exercised in CI; explicit opt-in evaluation is
  required before production activation.
- Human visual scoring is specified in `docs/assistant-benchmark-rubric.md` but has not been
  performed. CI uses recorded critiques only.
- Process-local metrics reset on restart and are not a durable audit log. Durable operational
  dashboards must consume only the content-free aggregate fields documented in
  `docs/assistant-rollout.md`.
- Production activation remains an explicit operator decision; no live rollout is enabled by this
  change.
