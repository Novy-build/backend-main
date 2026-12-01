# Experimental DeepFace + MiniFASNet Implementation Plan

**Status:** Reduced single-developer Phase 7 completed; operating-point gate not passed

**Target:** University demonstration only

**Last reviewed:** 2026-11-16

### Implementation record

Phases 1–6 were implemented on 2026-11-16. The resulting adapter is intentionally still blocked in
production and does not change the provider-neutral runtime contract.

- Compatibility was verified with Python `3.13.5`, DeepFace `0.0.105`, PyTorch `2.9.1`, NumPy
  `2.5.5`, OpenCV contrib headless `5.0.0.93`, Pillow `13.0.0`, and cryptography `50.0.2` on Windows.
- A real local smoke check produced one MiniFASNet result, one 128-dimensional SFace embedding, a
  742-character encrypted template reference, and a same-image cosine similarity of `1.0`.
- The five runtime artifacts are commit/tag pinned in `model_manifest.json`: SFace ONNX
  `0ba9fbfa…c34e79`, MiniFASNetV2 `a5eb02e1…99bec0`, MiniFASNetV1SE
  `84ee1d37…2f5990`, frontal-face cascade `0f7d4527…5aafb0`, and eye cascade
  `71cc64fc…b2fd8c`.
- `scripts/setup_vision_models.py` is the only supported downloader. Application requests verify the
  complete manifest before model initialization and never download or remotely fall back.
- Migration `0010_experimental_vision_reference` expands the opaque reference to `Text`; enrollment
  stores a versioned AES-256-GCM ciphertext and revocation replaces it with `revoked`.
- The developer-only multi-participant webcam/replay measurements in Phase 7 remain pending. The current
  `0.80` liveness and `0.55` cosine thresholds are demonstration starting points, not validated
  security values.
- Phase 7 now has local developer capture and aggregate-only evaluation commands. They require
  pseudonymous IDs, the minimum participant/sample structure, and an exact confirmation before
  marker-protected media erasure. Reports exclude IDs, filenames, images, and embeddings.
- The reduced prototype evaluation used one developer, five genuine captures, and one phone-screen
  replay. At the baseline `0.80` liveness / `0.55` recognition thresholds, end-to-end genuine
  acceptance was `25%` (one of four attempts), acceptance after successful acquisition was `50%`,
  phone-screen replay rejection was `0%`, and two genuine captures failed acquisition. Median/worst
  inference latency was `108.12` / `353.69` ms.
- A data-fitted `0.99` liveness threshold rejected the single phone-screen replay but retained only
  `25%` end-to-end genuine acceptance. Different-developer rejection and recognition-threshold
  selection were unavailable. No threshold was adopted because this does not establish an acceptable
  operating point. All six raw evaluation images were erased after the aggregate report was written.

## 1. Goal

Add an optional, self-hosted experimental provider alongside the byte-equality
`DevelopmentVisionProvider`. The new provider will perform real face processing for the existing
generated-app actions:

- `cv-liveness`: estimate whether one camera image contains a live face rather than a basic photo or
  screen presentation.
- `cv-enroll`: derive a face embedding for the passwordless-authenticated generated-app user.
- `cv-verify`: compare a new live capture with the enrolled embedding and establish the existing
  generated-app session when it matches.
- Credential revocation: make the enrolled embedding unusable and remove it from the active
  credential row.

The implementation will use DeepFace as the face-processing facade, SFace as the recognition model,
and DeepFace's MiniFASNet integration for passive anti-spoofing. It must remain clearly labeled
experimental and must be rejected by production configuration.

## 2. Non-goals

This university implementation will not claim or attempt to provide:

- Certified or independently audited biometric authentication.
- KYC, banking, healthcare, government, or high-value account security.
- Protection against every deepfake, camera-injection, replay, or 3D-mask attack.
- Training a new recognition or anti-spoofing model.
- Continuous surveillance, identification of unknown people, or one-to-many face search.
- Demographic, emotion, age, gender, or race analysis.
- Persistent raw-image or raw-video storage.
- Automatic fallback to AWS, Azure, or any remote provider.
- A new frontend workflow contract or Project schema version.

## 3. Existing foundation to preserve

The following implemented boundaries should remain authoritative:

- `RuntimeVisionService` resolves CV actions by ID from an immutable app version.
- One-time `VisionChallenge` records bind execution to the app version, action, and runtime user.
- Enrollment derives identity only from the separate passwordless runtime session.
- Enrollment requires a dynamically mapped `consent` value.
- Verification thresholds are supplied by backend configuration, never by generated clients.
- A successful verification issues a generated-app runtime session, not a builder session.
- Generated Camera captures remain in-memory browser `Blob`s and use multipart upload.
- Raw camera media must not enter Project JSON, app data, logs, exports, database rows, or persistent
  browser storage.
- Credential revocation remains available through
  `DELETE /runtime/v1/apps/{appId}/vision/credential`.
- `VisionProvider` remains the application boundary; DeepFace must stay in infrastructure code.

No public runtime endpoint or generated manifest contract needs to change for the first version.

## 4. Technology decision

### 4.1 Selected components

| Concern | Initial selection | Reason |
| --- | --- | --- |
| Face-processing facade | DeepFace | Provides detection, alignment, representation, and anti-spoof integration behind one Python API. |
| Recognition model | SFace | Lightweight OpenCV model with an Apache 2.0 model-directory licence and practical CPU inference. |
| Face detector | DeepFace `opencv` backend initially | Lowest setup complexity for the first demonstration; change to YuNet only after a measured comparison. |
| Anti-spoofing | MiniFASNet V1SE + V2 through DeepFace | DeepFace already combines these Apache 2.0 models and exposes `is_real` plus a score. |
| Recognition engine | SFace ONNX through current DeepFace | Avoids using TensorFlow for recognition. |
| Anti-spoof engine | Explicitly selected PyTorch backend | Loads the original MiniFASNet V1SE/V2 `.pth` weights used by the approved plan. |
| Template protection | AES-256-GCM | Authenticated encryption with a random nonce and a backend-only key. |
| Durable template location | Encrypted opaque `provider_reference` in the existing credential row | Avoids a second database/table/service for a small university implementation. |

DeepFace `0.0.105` is pinned after the Phase 1 compatibility spike succeeded on this repository's
Python 3.13 Windows environment.

### 4.2 Licensing record

Before committing dependencies or model files, record the exact licence and source for every enabled
artifact:

- DeepFace source: MIT.
- Silent-Face-Anti-Spoofing/MiniFASNet source and supplied weights: Apache 2.0.
- OpenCV SFace model directory: Apache 2.0.
- OpenCV detector assets used by the selected DeepFace backend: verify and record their exact licence.
- Do not use InsightFace `buffalo_*` weights; their public pretrained model terms are generally
  non-commercial/research-only and are unnecessary here.

Educational use does not remove the need to retain licence notices and model provenance.

## 5. Proposed architecture

```text
Generated React Camera
    -> in-memory JPEG Blob
    -> one-time Novy challenge
    -> multipart execute-media request
    -> RuntimeVisionService
    -> DeepFaceVisionProvider
         -> bounded decode and image validation
         -> exactly-one-face check
         -> MiniFASNet passive liveness
         -> SFace embedding generation
         -> cosine similarity
         -> AES-GCM template encryption/decryption
    -> existing biometric credential metadata
    -> existing runtime session on successful verification
```

For the university build, inference may run in the backend process because adding another service
would increase operational complexity without a demonstrated need. All synchronous model work must
run through `asyncio.to_thread`, behind a small semaphore, so it never blocks FastAPI's event loop.
The provider boundary leaves a later sidecar migration possible without changing runtime routes.

## 6. Credential and template format

Migration `0010_experimental_vision_reference` changes the former 500-character
`provider_reference` column to `Text` so it can hold the encrypted embedding.

Use a versioned opaque format similar to:

```text
deepface:v1:SFace:<base64url(nonce || aes_gcm_ciphertext)>
```

The encrypted plaintext should be compact binary data:

```text
version byte
embedding dimension (unsigned integer)
embedding values (normalized float32 array)
```

Rules:

- Validate the version, model name, dimension, total decoded size, and every finite float before use.
- L2-normalize embeddings before encryption and again defensively after decryption.
- Use AES-GCM associated data containing `novy-vision`, the format version, and model name.
- Generate a fresh 12-byte nonce for every enrollment.
- Never place the key, plaintext embedding, decrypted bytes, or media in logs or error details.
- On revocation, replace `provider_reference` with a fixed tombstone such as `revoked`, set status to
  `revoked`, and set `revoked_at`. The provider's delete operation can otherwise remain a no-op
  because there is no external template store.
- Re-enrollment updates the unique project/user credential row, naturally replacing the old encrypted
  reference.
- Database backups may still contain historical encrypted values; secure backup erasure is outside
  the university scope and must be documented as a limitation.

## 7. Configuration changes

Extend `Settings` with an explicit experimental mode and provider options:

```env
NOVY_VISION_MODE=deepface
NOVY_VISION_DEEPFACE_MODEL=SFace
NOVY_VISION_DEEPFACE_DETECTOR=opencv
NOVY_VISION_LIVENESS_THRESHOLD=0.80
NOVY_VISION_VERIFICATION_THRESHOLD=0.55
NOVY_VISION_INFERENCE_CONCURRENCY=1
NOVY_VISION_MODEL_HOME=./models/vision
NOVY_VISION_TEMPLATE_ENCRYPTION_KEY=<base64url 32-byte key>
NOVY_VISION_ALLOW_MODEL_DOWNLOADS=false
```

The numeric values above are starting points for a demonstration, not validated security values.
They must be adjusted after the local evaluation described in Phase 7.

Validation rules:

- Extend `vision_mode` to `disabled | development | deepface`.
- Require a valid 32-byte base64url encryption key when mode is `deepface`.
- Allow only an explicit model allowlist; initially only `SFace`.
- Allow only an explicit detector allowlist; initially `opencv`, optionally `yunet` after testing.
- Keep liveness and verification thresholds in bounded `0..1` ranges.
- Keep inference concurrency small, initially `1` and at most `4`.
- Reject `vision_mode=deepface` when `environment=production`, just like the deterministic simulator.
- Continue requiring the runtime authentication secret whenever vision is enabled.
- Do not silently switch to `development` or another model when DeepFace is unavailable.

Generate the encryption key once with a documented command and keep it only in ignored `.env`. Losing
the key makes existing enrollments unreadable and requires re-enrollment.

## 8. Dependency and model provisioning

### 8.1 Optional dependency group

Do not force the large ML stack into every backend installation. Add a `vision` optional dependency
group in `pyproject.toml`, then update `uv.lock`:

```text
uv sync --extra dev --extra vision
```

The compatibility spike determines the exact pins. Directly pin every package imported by Novy,
including at least DeepFace, NumPy, PyTorch, and `cryptography`. Prefer headless OpenCV packages and
avoid installing both GUI and headless OpenCV variants.

DeepFace imports must be lazy. Normal startup, tests, and disabled/development modes must work when
the `vision` extra is not installed.

### 8.2 Explicit model setup

DeepFace currently downloads missing weights automatically. Runtime downloading is not acceptable,
even for this project, because it makes startup non-deterministic and hides model provenance.

Add an explicit setup utility, for example `scripts/setup_vision_models.py`, that:

1. Creates the configured model directory.
2. Downloads/builds only the selected SFace and MiniFASNet artifacts.
3. Calculates SHA-256 for every file.
4. Compares hashes with a checked-in model manifest.
5. Prints the source URL, licence, filename, size, and hash.
6. Never downloads when invoked without an explicit confirmation flag.

Add the local model directory to `.gitignore`; do not commit model binaries. The application should
fail closed with `vision_provider_unavailable` when required files are absent or hashes differ.

Before writing the utility, inspect the pinned DeepFace version's official weight path and
`DEEPFACE_HOME` behavior. Do not guess its cache layout.

## 9. Provider implementation details

Add `app/infrastructure/vision/deepface.py` with `DeepFaceVisionProvider`. Keep optional library
imports inside the adapter or a private engine class.

### 9.1 Internal structure

Use small internal collaborators so most tests do not load real models:

- `DeepFaceEngine`: synchronous protocol for decode, liveness, and embedding operations.
- `InstalledDeepFaceEngine`: lazy optional-import implementation.
- `VisionTemplateCipher`: serialize, encrypt, decrypt, and validate templates.
- `DeepFaceVisionProvider`: asynchronous `VisionProvider` implementation using `to_thread` and a
  semaphore.

The application-layer `VisionProvider` protocol should remain unchanged unless the compatibility
spike proves a required capability cannot fit it.

### 9.2 Media validation

Before model inference:

- Accept JPEG, PNG, and WebP only in the first version.
- Reject video even though the generic endpoint permits it; return a safe invalid-media error rather
  than attempting partial support.
- Enforce the existing byte limit before decoding.
- Decode from bytes directly into memory; never create a temporary image file.
- Reject decode failures, zero-sized images, extreme dimensions, and decompression bombs.
- Set a maximum pixel count, for example 12 megapixels, independent of compressed byte size.
- Require exactly one detected face.
- Reject a face that is too small relative to the image or has inadequate detector confidence.

No error response should reveal whether a different person's credential exists.

### 9.3 Liveness

`check_liveness(media)` should:

1. Decode and validate the image.
2. Detect exactly one face.
3. Run DeepFace extraction with anti-spoofing enabled.
4. Read MiniFASNet's `is_real` result and score defensively.
5. Return live only when `is_real` is true and the score meets the configured liveness threshold.

Use stable reasons such as:

- `live`
- `spoof_detected`
- `no_face`
- `multiple_faces`
- `low_quality`
- `invalid_media`

Unexpected dependency/model failures should become `VisionProviderUnavailableError`, with detailed
exceptions logged only as sanitized class/message metadata and never with input data.

### 9.4 Enrollment

`enroll(subject_id, media)` should:

1. Revalidate the image and exactly-one-face condition.
2. Generate one SFace embedding with detection, alignment, and normalization enabled.
3. Validate and L2-normalize the vector.
4. Encrypt it with `VisionTemplateCipher`.
5. Return the encrypted opaque reference and a bounded quality score.

The use case already performs liveness immediately before enrollment. Repeating only the basic face
and quality checks in `enroll` is acceptable defense in depth. Do not retain `subject_id` in model
files or use DeepFace's folder-database/search feature.

### 9.5 Verification

`verify(provider_reference, media, threshold)` should:

1. Validate and decrypt the stored template.
2. Ensure its format version and model match the configured provider.
3. Generate a normalized embedding from the new capture.
4. Calculate cosine similarity between normalized vectors.
5. Clamp only small floating-point drift; reject non-finite values.
6. Return verified only when similarity meets the server threshold.

Return the similarity as confidence for the university UI. Never accept a credential ID, embedding,
model, distance metric, or threshold supplied by the browser.

### 9.6 Concurrency and lifecycle

- Wrap synchronous model operations in `asyncio.to_thread`.
- Limit inference with an adapter-owned `asyncio.Semaphore`.
- Protect first model initialization with a lock so two requests cannot download/load twice.
- With automatic downloads disabled, initialization must only load verified local model files.
- Do not unload/reload models per request.
- `aclose()` may release adapter references; no persistent worker process is required initially.
- Do not emit media, embeddings, encrypted references, session tokens, or model inputs in logs.

## 10. Persistence changes

Create migration `0010_experimental_vision_reference`:

- Change `biometric_credentials.provider_reference` from `String(500)` to `Text`.
- Preserve existing development references.
- Keep ownership and project/user uniqueness unchanged.
- Keep RLS enabled and direct `anon`/`authenticated` grants revoked.
- Ensure SQLite migration tests can apply the change, using Alembic batch operations if required.

Update both SQL and in-memory `revoke_credential` implementations to replace the provider reference
with `revoked` while setting status and timestamp. Add tests proving the encrypted template is no
longer returned after revocation or replacement.

No raw media column and no standalone face-image table should be added.

## 11. Factory wiring

Update `app/factory.py`:

- `disabled` -> `UnavailableVisionProvider`.
- `development` -> current deterministic `DevelopmentVisionProvider`.
- `deepface` -> `DeepFaceVisionProvider` configured from validated settings.

The DeepFace adapter module must be safe to import without optional dependencies, or factory imports
must be conditional. Missing packages, weights, encryption keys, or invalid model hashes must fail
closed; never fall back to development simulation.

The current route, dependency, service, cookie, challenge, CORS, and CSRF wiring should be reused.

## 12. Frontend/generated-app scope

No contract change is required for the first implementation:

- Camera already captures a JPEG into an in-memory `Blob`.
- CV actions already obtain a one-time challenge and upload multipart media.
- CV Enroll already maps runtime consent.
- CV Verify already leaves credential and threshold selection to the backend.
- Successful verification already refreshes the separate runtime session.

Only adjust user-facing wording if needed to say “experimental local face check” rather than
“production biometric verification.” Do not expose model names, thresholds, encrypted references,
or embeddings in the editor.

A later optional enhancement may capture a 3–5 frame burst and aggregate results. It is deliberately
excluded from the first build because it would change generated-client media handling and the
provider interface.

## 13. Implementation phases

### Phase 1 — Compatibility and licence spike

1. Query current official DeepFace, PyTorch, OpenCV, and cryptography documentation.
2. In a disposable environment, install the candidate packages under Python 3.13 on Windows.
3. Confirm imports without TensorFlow being required for the chosen path.
4. Confirm SFace representation works from an in-memory NumPy image.
5. Confirm `anti_spoofing=True` loads MiniFASNet and returns `is_real` plus score.
6. Record exact model filenames, paths, source URLs, licences, and SHA-256 values.
7. Test one live webcam capture, one phone-screen replay, and one different face.

**Gate:** do not change application dependencies until this spike succeeds. If DeepFace packaging is
unstable, use a thin ONNX/OpenCV SFace engine plus direct MiniFASNet implementation behind the same
planned provider instead of weakening the architecture.

### Phase 2 — Configuration, optional dependencies, and model setup

1. Add and lock the optional `vision` dependency group.
2. Add settings and validation.
3. Add the explicit model setup/checksum utility and ignored model directory.
4. Add configuration and model-provisioning unit tests.

**Gate:** disabled/development installs and tests still run without the optional ML packages.

### Phase 3 — Template encryption and persistence migration

1. Implement binary serialization and AES-GCM encryption.
2. Add round-trip, wrong-key, tamper, wrong-model, invalid-dimension, and non-finite-vector tests.
3. Add migration `0010` and update ORM models.
4. Clear references during revocation and test replacement/revocation behavior.

**Gate:** no plaintext embedding or raw media reaches persisted models, API responses, or logs.

### Phase 4 — DeepFace provider

1. Implement the engine abstraction and fake engine.
2. Implement bounded decode, one-face checks, liveness, quality, enrollment, and verification.
3. Add asynchronous thread/semaphore handling.
4. Wire `vision_mode=deepface` without fallback.
5. Add safe exception translation.

**Gate:** provider unit tests pass without loading actual models, and one marked local integration test
passes with provisioned models.

### Phase 5 — Runtime/API verification

Use existing runtime fixtures to prove:

1. Passwordless user signs in.
2. Enrollment without consent fails.
3. Phone-screen replay/liveness rejection follows the error result path.
4. Live enrollment stores only an encrypted opaque reference.
5. Same user capture verifies and issues a runtime session.
6. A different face does not verify.
7. Challenge replay fails.
8. Missing CSRF on authenticated enrollment/revocation fails.
9. Credential revocation prevents later verification and removes the encrypted active reference.
10. Cross-project sessions and credential references cannot be reused.

**Gate:** API responses and captured logs contain no raw media, embedding, encryption key, or opaque
template value.

### Phase 6 — Generated-app and frontend regression

1. Export the CV fixture.
2. Run generated TypeScript typecheck, Vitest, and Vite production build.
3. Exercise Camera -> Liveness -> Enroll -> Logout -> Verify manually.
4. Run frontend typecheck, full tests, and production build.
5. Confirm browser storage contains no camera image, embedding, or credential reference.

### Phase 7 — University evaluation and threshold selection

**Tooling status:** Implemented and exercised in reduced single-developer prototype mode. The result
did not pass an operating-point gate and must not be generalized.

Create a small developer-only evaluation set without committing it:

- At least one developer for the minimal prototype; 3–5 enables different-developer measurement.
- At least 5 genuine captures per participant across different lighting/angles.
- Same-user verification attempts.
- Different-user verification attempts only when additional developers are available.
- Phone-screen replay attempts.

Record only aggregate results:

- Genuine acceptance rate.
- Different-user rejection rate.
- Screen replay rejection rate.
- Median and worst inference latency.
- Failure-to-acquire count.

Select demonstration thresholds from these measurements and document that the sample is too small for
general security claims. Delete the evaluation images after measurements.

Operational commands and the pseudonymous dataset structure are documented in `README.md`.
`scripts/evaluate_vision_models.py` reports baseline and suggested thresholds without changing
configuration automatically; threshold adoption requires review of the aggregate report.

## 14. Test matrix

### Unit tests

- Media decode failure and pixel limit.
- No face, multiple faces, low-quality face, live face, spoof face.
- Embedding dimension, normalization, finite-value validation.
- Cosine comparison immediately below/at/above threshold.
- Template encryption round trip and tamper rejection.
- Provider exception sanitization.
- Inference semaphore behavior.
- Production configuration rejects `deepface` mode.
- Disabled mode does not import DeepFace.

### API tests

- Existing liveness, enrollment, verification, challenge, CSRF, and revocation tests.
- Opaque encrypted reference is never returned to the browser.
- Revocation clears the active encrypted reference.
- Invalid/corrupt encrypted references fail safely without a 500 response.
- Oversized and unsupported media fail before inference.

### Integration tests

- Alembic upgrades an empty database through `0010`.
- SQL credential replacement and revocation behavior.
- Optional real-model smoke test with locally provisioned model files.

### Generation/frontend tests

- CV generated app typechecks and builds.
- Camera data remains an in-memory `Blob`.
- Verify UI exposes no credential or threshold control.
- Enroll validation still requires runtime consent mapping.

## 15. Documentation updates during implementation

Update all of the following in the same change:

- `.env.example`: experimental provider settings and key-generation/model-setup instructions.
- `README.md`: local installation and manual demonstration flow.
- `CHANGELOG.md`: implementation and verification results.
- `PROGRESS.md`: distinguish experimental self-hosted CV from validated production biometrics.
- `PROJECT_STRUCTURE.md`: list new adapter, setup script, migration, and tests.
- `BACKEND_PLAN.md` only if this plan changes the approved architecture or acceptance gates.
- Frontend `PROGRESS.md` and `CHANGELOGS.md` only if frontend wording or behavior changes.

Never state that DeepFace/MiniFASNet is production-grade or certified.

## 16. Verification commands

Backend baseline:

```powershell
uv sync --extra dev --extra vision
uv run python scripts/setup_vision_models.py --confirm
uv run ruff format app tests migrations scripts
uv run ruff check app tests migrations scripts
uv run mypy app
uv run pytest -q
uv run alembic upgrade head
```

Generated project verification remains through
`tests/generation/test_react_vite_generator.py`, because the raw template intentionally lacks generated
modules until an archive is produced.

Frontend integration:

```powershell
npm run typecheck
npm test -- --run
npm run build
```

Do not run `alembic upgrade head` against the configured shared/remote database until the migration
has passed the empty SQLite migration test and optional PostgreSQL integration review.

## 17. Demonstration flow

1. Start the backend with dummy builder auth and `NOVY_VISION_MODE=deepface`.
2. Export or run a generated CV app from the representative fixture.
3. For a manual browser demonstration, configure the existing Resend adapter and request the runtime
   code through a real university/test email address. For automated demonstration, use the existing
   capturing development email adapter directly from the API test fixture. Never print or log OTPs.
4. Verify the code to create the generated-app session.
5. Check the runtime consent Checkbox.
6. Capture a live face and run CV Enroll.
7. Log out of the generated-app session.
8. Enter the same email, capture the same person, and run CV Verify.
9. Show that verification creates a generated-app session.
10. Try a phone display and show liveness rejection.
11. Revoke the credential and show that verification no longer succeeds.

Keep a passwordless OTP route available so the demonstration never depends exclusively on face
matching.

## 18. Known limitations to present

- MiniFASNet passive liveness can fail under different cameras, lighting, compression, and display
  conditions.
- A single still image provides weaker evidence than a provider-managed short video challenge.
- Camera-injection, advanced deepfake, and sophisticated mask resistance are not established.
- Evaluation on a handful of university participants does not establish demographic fairness.
- Similarity and liveness scores are model-specific and not universal probabilities.
- The first model load may be slow.
- CPU inference throughput is deliberately limited.
- Encrypted templates remain biometric data and require consent and careful handling.
- Revocation clears the active row but cannot guarantee erasure from historical database backups.
- This feature is educational and must not be used as the sole factor for consequential access.

## 19. Rollback

If the adapter is unstable:

1. Set `NOVY_VISION_MODE=disabled` or `development`.
2. Leave runtime identity, challenge, and credential schemas intact.
3. Do not automatically convert encrypted templates to another model/provider.
4. Require users to re-enroll after any model change.
5. Downgrade migration `0010` only after confirming no encrypted reference exceeds 500 characters;
   otherwise retain the `Text` column.

No fallback should happen automatically during a request.

## 20. Definition of done

The university implementation is complete only when:

- DeepFace/SFace and MiniFASNet run locally on Python 3.13 with pinned dependencies.
- Models are provisioned explicitly with recorded licences and verified hashes.
- The provider runs inference without blocking the event loop.
- Enrollment persists only an encrypted, versioned embedding reference.
- Liveness, enrollment, matching, session issuance, and revocation work end to end.
- Raw camera media is absent from persistence, logs, exports, and browser storage.
- The implementation fails closed when dependencies, models, hashes, or keys are missing.
- Production configuration rejects the experimental provider.
- Backend, generated-app, and frontend verification suites pass.
- A small developer-only local evaluation is documented using aggregate metrics only.
- Documentation consistently labels the feature experimental and university-only.

## 21. Suggested order for tomorrow

1. Run the compatibility/licence spike before changing dependencies.
2. Confirm SFace + OpenCV detector + MiniFASNet on one live and one replay image.
3. Pin the successful package set in an optional `vision` extra.
4. Implement and test template encryption.
5. Add migration `0010` and revocation clearing.
6. Implement the adapter with a fake engine first.
7. Wire settings/factory and run unit tests.
8. Add the real-model smoke test.
9. Run the complete existing CV API flow.
10. Run all quality gates and update documentation with actual versions, hashes, thresholds, and
    verification counts.
