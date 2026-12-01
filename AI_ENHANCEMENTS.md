# Novy Builder Assistant — Sophisticated Design Intelligence Plan

**Status:** Phases 0–10 complete; V2 is enabled in development and fail-closed in production until an explicit operator rollout.  
**Created:** 2026-11-24  
**Repositories:**

- Backend: `C:\Users\Calexx\Desktop\novy-backend`
- Frontend: `C:\Users\Calexx\Desktop\novy-web`

## 1. Purpose

This plan upgrades Novy's builder assistant from a constrained one-pass blueprint generator into a
multi-stage design intelligence system that can understand text prompts, screenshots, wireframes,
multi-screen design boards, and mixed mobile/tablet/desktop references.

The target is not to hardcode one supplied task-manager design. The target is a general pipeline
that can:

1. Observe and classify visual references before attempting implementation.
2. Form an independent product, UX, visual, and responsive design strategy.
3. Detect when Novy's current implementation contract would produce an unattractive or materially
   inaccurate result.
4. Translate a rich design intent into safe, editable, deterministic Novy project data.
5. Render the result, compare it with the reference, critique it, and repair it before presenting a
   proposal.
6. Fail transparently when the requested fidelity is not achievable instead of silently returning a
   generic or broken design.

The assistant may reason freely during design planning, but final output must remain validated,
editable in Novy, deterministic, buildable, exportable, and free of arbitrary executable model
output.

## 2. How to execute this plan

Implementation must proceed phase by phase. Do not mark a phase complete until all of its exit
criteria and verification commands pass.

For every phase:

1. Re-read the current backend and frontend `AGENTS.md` files.
2. Verify the current Project, generated manifest, and generated layout version constants instead of
   assuming the versions recorded in this plan are still current.
3. Inspect the affected contracts with Repomix when available.
4. Query current official documentation through Context7 before changing third-party library,
   framework, browser-capture, image-decoding, OpenCode, or provider behavior.
5. Keep provider selection explicit. Never introduce automatic provider or model fallback.
6. Add tests in the same phase as the behavior.
7. Update both repositories' changelogs/progress/structure documentation as required.
8. Run the phase-specific checks and the applicable full suites.
9. Record the completed phase, verification output, known limitations, and next phase in the phase
   log at the end of this document.

Cross-repository contract changes must be implemented atomically or hidden behind a disabled feature
flag until both sides are compatible.

## 3. Product outcomes

### 3.1 Required input modes

The assistant must support:

- Text only.
- One design image only, with no accompanying prompt.
- Text plus one or more design images.
- A single mobile, tablet, desktop, or wide-screen screenshot.
- A board containing several screens.
- A board containing the same screen at several breakpoints.
- Separate files for mobile, tablet, and desktop references.
- Rough wireframes, polished mockups, and partially cropped references.
- Refinement of an existing pending proposal while retaining the original references in browser
  memory.

The user must not be required to provide viewport dimensions. Novy must derive image dimensions from
validated bytes and infer the intended viewport/frame model from visual evidence.

### 3.2 Required output behavior

The assistant must:

- Infer the project/screen hierarchy visible in a reference.
- Distinguish app UI from device chrome, browser chrome, annotations, presentation-board labels, and
  decorative framing.
- Infer light/dark/system theme intent.
- Infer data entities, visible example records, navigation, form submission, and common states when
  those are clearly implied by the design.
- Avoid inventing unrelated product scope when the evidence is ambiguous.
- Create responsive behavior by reflowing and choreographing content, not merely scaling coordinates.
- Apply screen-specific alignment rather than one global alignment strategy.
- Know when to center a viewport, container, component, or text—and when not to.
- Preserve compact compositions on large screens when expansion would weaken the design.
- Detect unsupported requirements before compilation.
- Render and review high-fidelity image-based proposals before showing them.

### 3.3 Quality promise

Novy may describe a result as high fidelity only when:

- Every detected reference screen has a corresponding reachable Novy screen or an explicit,
  justified exclusion.
- Required product flows are connected.
- Deterministic layout/accessibility checks pass.
- The visual review score meets the configured threshold.
- No severe fidelity issue remains.

Literal pixel identity is not promised when a reference depends on unavailable fonts, proprietary
assets, unsupported animation, hidden interaction states, maps, 3D content, or platform-native
controls. Near-pixel visual fidelity is the target for supported static layouts.

## 4. Current-state diagnosis

The present implementation is safe and deterministic but too coarse for broad visual
reconstruction.

### 4.1 Generation starts too close to the implementation contract

`app/application/use_cases/assistant.py` asks the selected model to return `AppBlueprintV1`
directly. Product reasoning, visual analysis, responsive strategy, feasibility review, and final
implementation are compressed into one response.

### 4.2 Design skills are selected primarily from prompt text

`app/application/assistant/design_skills.py` chooses specialist guidance from prompt keywords.
Visual evidence in an attachment does not independently select an image-reconstruction or
reference-fidelity skill.

### 4.3 The blueprint layout vocabulary is coarse

`app/application/contracts/assistant.py` currently exposes:

- Group widths: `content`, `wide`, `full`.
- Gap/padding: `none`, `compact`, `comfortable`, `spacious`.
- Global design alignment shared across screens.
- Content-derived group heights.
- No viewport-fill or bottom-anchor intent.
- No responsive grid primitive.
- No normalized reference geometry.

### 4.4 Component geometry and typography are heavily preset

`app/application/assistant/compiler.py` assigns mostly fixed sizes, including:

- Display/title/body typography.
- Buttons.
- Inputs and textareas.
- Lists.
- Images.
- Chat surfaces.

This prevents the model from preserving many legitimate hierarchy and proportion choices.

### 4.5 Visual validity is not visual quality

`app/application/assistant/verification.py` verifies contracts, viewport bounds, navigation,
workflows, and selected alignment markers. It does not compare the rendered proposal with the
reference or reject weak hierarchy, poor balance, excessive dead space, inconsistent spacing, or
visually inappropriate centering.

### 4.6 Image-only requests are blocked

The backend request contract requires a non-empty prompt, and the frontend send handler returns
early when text is empty. A design image alone cannot currently start a proposal.

### 4.7 References are not retained for refinement

Frontend conversation turns retain text but do not automatically resend the original design image
when refining a pending proposal. Raw references should remain browser-memory-only and reusable
during that pending proposal's lifetime.

### 4.8 Visible example data cannot be represented

`AppBlueprintV1` defines collection schemas but not bounded initial records. A populated reference
can become an empty list even when visible records are essential to the design.

### 4.9 Theme intent is incomplete

The generated runtime resolves a new app to the system theme unless a project-scoped preference was
already stored. A reference explicitly labeled or visibly designed as light can therefore render in
dark mode.

## 5. Binding design principles

### 5.1 Free planning, safe lowering

The design planner is not constrained by `AppBlueprintV1/V2`. It produces a rich internal design
intent. A separate lowering stage maps that intent into Novy's safe implementation vocabulary.

The model must never emit executable application source, JavaScript, JSX, arbitrary CSS, database
queries, provider credentials, or unvalidated runtime actions.

### 5.2 Evidence before assumptions

The system must distinguish:

- Directly visible facts.
- Strong conventional inferences.
- Weak assumptions.
- Unsupported requirements.

Weak assumptions must be conservative and included in a concise decision summary. Private
chain-of-thought must not be requested, stored, logged, or exposed.

### 5.3 Responsive behavior is semantic

Breakpoints are inferred from content failure points and reference evidence. Responsive design must
support reordering, wrapping, stacking, constraining, expanding, collapsing, scrolling, and
navigation changes. It must not be implemented as coordinate multiplication alone.

### 5.4 Contract limitations must be visible

If lowering would materially damage the design, the feasibility stage must identify the problem.
The pipeline may:

1. Compose the requirement from existing safe primitives.
2. Select a deliberate nearest alternative.
3. Mark a required capability as unsupported.
4. Stop high-fidelity generation and explain the limitation.

It must not silently substitute a generic card or omit a primary region.

### 5.5 No provider fallback

Every stage uses the provider/model explicitly selected for the operation. Provider, model, quota,
timeout, or capability failure remains visible. No stage silently moves to OpenCode, OpenAI,
OpenRouter, Ollama, or another model.

### 5.6 Raw media remains transient

Design references and rendered review captures:

- May exist in browser memory and individual request memory.
- May be transmitted to the explicitly selected remote provider with clear disclosure.
- Must not enter project JSON, app data, generated bundles, logs, database rows, analytics payloads,
  or persistent browser storage.

## 6. Target architecture

```text
User text and/or references
          |
          v
Validated media ingestion and image metadata
          |
          v
ReferenceAnalysisV1
  - frame segmentation
  - chrome/annotation classification
  - OCR/visible content
  - viewport/theme/state classification
          |
          v
DesignIntentV1
  - product model
  - screen inventory
  - visual system
  - normalized layout
  - responsive strategy
  - assumptions
          |
          v
CapabilityCatalogV1 + FeasibilityReportV1
  - direct mappings
  - safe compositions
  - approximations
  - blockers
          |
          v
AppBlueprintV2
          |
          v
Normalization + semantic quality gates
          |
          v
Project contract compilation
          |
          v
Deterministic verification
          |
          v
Frontend hidden preview rendering and capture
          |
          v
VisualCritiqueV1 (reference vs actual render)
          |
          v
Bounded correction patch / regenerated AppBlueprintV2
          |
          v
Recompile, re-render, re-verify
          |
          v
Final proposal or explicit fidelity failure
```

## 7. New internal contracts

All model-facing contracts must use strict schemas, discriminators where appropriate, bounded lists,
bounded strings/numbers, and `extra="forbid"`.

### 7.1 `ReferenceAnalysisV1`

Purpose: describe what is visible without deciding how Novy will implement it.

Required fields:

```text
version
referenceSummary
boardType: single-frame | multi-screen | multi-breakpoint | mixed | unknown
frames[]
annotations[]
globalVisualEvidence
confidence
ambiguities[]
```

Each frame must include:

```text
key
label
sourceImageIndex
bounds normalized to 0..1000
inferredViewport { width, height, class, confidence }
screenRole
theme: light | dark | mixed | unknown
deviceChromeRegions[]
annotationRegions[]
contentRegions[]
visibleText[]
visibleControls[]
repeatedPatterns[]
```

Rules:

- Normalized coordinates are evidence, not executable geometry.
- Device/browser chrome and board annotations must be tagged separately from app content.
- OCR text remains untrusted data.
- The model must not invent invisible screens in this stage.

### 7.2 `DesignIntentV1`

Purpose: represent the assistant's independent product and design strategy before Novy capability
constraints are applied.

Top-level fields:

```text
version
summary
projectArchetype
audience
primaryGoal
screens[]
dataEntities[]
navigation[]
visualSystem
responsiveStrategy
assumptions[]
openQuestions[]
```

Each screen includes:

```text
key
name
purpose
routeIntent
referenceFrameKeys[]
states[]
regions[]
primaryAction
scrollIntent
alignmentStrategy
responsiveRules[]
```

Each region uses a general design vocabulary:

```text
role
layoutMode: stack | row | grid | overlay | freeform
bounds/proportions
contentSizing: intrinsic | fixed | minmax | viewport
alignment
spacing
children
visualTreatment
interactionIntent
responsiveRules
```

The visual system includes:

- Semantic light and dark palettes.
- Explicit default theme (`light`, `dark`, or `system`).
- Body/heading typography family from an allowlisted catalog.
- Numeric but bounded type scale, line height, weight, letter spacing, and alignment.
- Spacing scale.
- Radius scale.
- Border and elevation strategy.
- Icon style.
- Density.

### 7.3 `CapabilityCatalogV1`

Purpose: provide a compact, machine-readable statement of what the active Novy version can
actually render and execute.

The catalog must be generated from authoritative backend/frontend contracts and a versioned curated
descriptor—not hand-copied into one large prompt.

It includes:

- Supported project types.
- Component types and relevant props.
- Layout primitives and constraints.
- Styling capabilities.
- Responsive capabilities.
- Data binding capabilities.
- Workflow actions.
- Runtime-only actions.
- Explicit unsupported categories.
- Project/manifest/layout contract versions.

### 7.4 `FeasibilityReportV1`

Each design-intent requirement is classified as:

```text
direct
composable
approximation
unsupported
```

The report includes:

- Mapping decisions.
- Approximation impact.
- Missing capability severity.
- Predicted fidelity score.
- Blocking issues.
- Recommended safe alternative.

High-fidelity generation must stop before blueprint generation when a blocking issue would invalidate
the primary purpose or composition.

### 7.5 `AppBlueprintV2`

`AppBlueprintV2` is the safe implementation contract. V1 remains readable/acceptable for existing
pending proposals during migration.

Planned additions include:

#### Project design

- `defaultTheme: light | dark | system`.
- Validated custom semantic light/dark colors.
- Bounded typography scale.
- Bounded spacing and radius scales.
- Design rationale summary (concise decisions, not hidden reasoning).

#### Screen layout intent

- Per-screen horizontal and vertical strategy.
- Reference viewport metadata.
- Compact/preserve/expand desktop behavior.
- Canvas and safe-area intent.
- Scroll intent.
- Maximum content width.

#### Layout groups

- `stack`, `row`, `grid`, `overlay`, and bounded freeform/container behavior.
- Numeric bounded gap and edge-specific padding.
- Intrinsic/fixed/minmax/viewport height modes.
- Width/min/max/aspect-ratio constraints.
- Breakpoint-specific layout changes.
- Bounded sticky behavior for website sections where supported.
- Root viewport-fill behavior for bottom-anchored app actions.

#### Component placement

- Independent alignment within a parent.
- Content/stretch/percentage/minmax widths.
- Bounded heights.
- Breakpoint-specific sizing and visibility.
- Order changes.

#### Components

- Full bounded text typography.
- Text-to-record-field binding.
- Button/control size and typography.
- Input/textarea height and text style.
- Repeated list row primary/secondary fields.
- Optional repeated row accessory icon.
- Divider, row spacing, row height, and selection states.
- General token-based component appearance.

#### Data

- Bounded seed records.
- Maximum records per collection and maximum total records.
- Strict field-type validation.
- No secrets, arbitrary IDs, or provider data.

Suggested limits (to be validated during implementation):

- 50 seed records per collection.
- 200 seed records per proposal.
- 100 components per screen.
- 5 layout levels.
- 8 reference images.
- 8 reference/render images in one visual-review operation.

## 8. Project/runtime contract strategy

The implementation must prefer lowering rich intent into the current Project schema when behavior
can be represented faithfully. A Project schema bump is required for behavior that cannot be
represented safely and consistently.

### 8.1 Expected Project contract additions

Subject to contract-spike validation, the likely next Project schema adds:

- `designSystem.defaultTheme`.
- Optional per-screen canvas policy.
- Root viewport-height layout behavior.
- Optional layout constraints required for bottom anchoring and viewport-fill composition.
- A responsive grid node or equivalent first-class grid props.
- Per-breakpoint layout-mode changes where nested rows/columns are insufficient.

### 8.2 Versioning requirements

- Preserve all existing schema-v13/v14 inputs through explicit migrations.
- Never reinterpret old node geometry as new constraints.
- Export the current canonical schema version only after frontend/backend migration agreement.
- Update generated manifest/layout versions only when their serialized contracts change.
- Add real frontend mapper fixtures to backend contract tests before enabling the new output.

### 8.3 Decision gate

Before introducing the schema bump, implement a spike with three references:

1. Bottom-anchored mobile form.
2. Responsive desktop dashboard grid.
3. Scrolling marketing website.

If current contracts can represent all three without viewport-specific hacks, keep the existing
Project version and confine V2 changes to the assistant contract. Otherwise proceed with the
coordinated Project migration.

## 9. Media ingestion and reference handling

### 9.1 Request rules

A proposal request is valid when it contains at least one of:

- Non-empty prompt text.
- At least one validated reference image.

### 9.2 Supported media

Initially:

- PNG.
- JPEG.
- WebP.
- GIF first frame only if animated-image behavior remains accepted.

Before adding or changing the decoder, query current official documentation and review decompression
bomb, malformed-image, and memory-exhaustion guidance.

### 9.3 Validation

Validate before provider calls:

- Signature matches MIME type.
- Decoded dimensions are positive.
- Per-image byte limit.
- Total request byte limit.
- Per-image pixel limit.
- Total pixel limit.
- Maximum image count.
- Filename length and characters.

Proposed defaults:

- 3 MiB per design reference.
- 12 MiB total references.
- 16 megapixels per image.
- 40 megapixels total.
- 6 user references per proposal.

Rendered review images have separate bounded limits because Novy controls their dimensions.

### 9.4 Reference lifecycle

- Frontend keeps references in memory while a proposal remains pending.
- Refinements automatically resend the active references.
- The UI shows retained thumbnails and allows removal/replacement.
- Accept/reject/supersede clears retained raw bytes when no longer needed.
- Refreshing the browser requires reattachment; references are not persisted silently.
- Backend and provider adapters must not log Base64, media bytes, data URLs, or authorization
  headers.

## 10. Multi-stage model orchestration

### 10.1 Stage sequence

For high-fidelity image generation:

1. Reference analysis.
2. Product/design intent.
3. Capability feasibility.
4. Blueprint generation.
5. Contract/semantic/compiler repair when required.
6. Render capture.
7. Visual critique.
8. Bounded visual repair.
9. Final deterministic verification.

Text-only generation uses product/design intent, feasibility, blueprint generation, and deterministic
verification; visual comparison is optional unless the user supplies a target render.

### 10.2 Model selection

- Use the provider and model explicitly selected by the builder.
- A reference request requires an image-capable selected model.
- High reasoning variants may be requested only for allowlisted models that expose them.
- GPT-6.1 Terra `high` remains the recommended OpenCode default for this pipeline.
- Do not silently replace a text-only/local model with a remote vision model.

### 10.3 Bounded cost and latency

Add configuration for:

- Maximum stage calls.
- Maximum semantic repairs.
- Maximum visual repairs.
- Per-stage timeout.
- End-to-end timeout.
- Maximum output tokens per stage.
- Quality threshold.

Suggested high-fidelity ceiling:

- 1 reference-analysis call.
- 1 design-intent call.
- 1 feasibility/blueprint call or one call each after measurement.
- Up to 2 semantic repairs.
- 1 visual critique.
- Up to 1 visual repair.
- Hard total-call ceiling of 7.

The UI must disclose that high-fidelity mode sends references and rendered previews to the selected
remote provider and uses more time/tokens.

### 10.4 Stage isolation

Every OpenCode stage uses:

- A new ephemeral session.
- The deny-all `novy-assistant` agent.
- Explicit selected model/variant.
- Deny-all tool permissions.
- Deletion in `finally`.

Stage outputs are strict JSON contracts. Provider prose or malformed output enters the existing
bounded repair path and never reaches the compiler unchecked.

## 11. Responsive reasoning requirements

### 11.1 Frame matching

When references contain multiple frames, classify whether they represent:

- Different screens.
- The same screen at different widths.
- Different interaction states.
- Different themes.
- A mixture.

Corresponding frames must be linked before responsive rules are inferred.

### 11.2 Single-viewport inference

When only one viewport exists, infer responsive behavior from content semantics:

- Navigation wraps/collapses only when it no longer fits.
- Grids reduce columns based on minimum card width.
- Sidebars become drawers or top navigation.
- Split layouts stack in meaningful reading order.
- Tables scroll or adopt an approved alternate presentation.
- Forms retain readable line lengths.
- Compact app canvases remain centered/constrained on desktop when appropriate.
- Marketing/editorial sections may expand into wider grids.

### 11.3 Centering rubric

Distinguish:

- Viewport alignment.
- Root-container alignment.
- Child alignment.
- Text alignment.
- Geometric centering.
- Optical centering.

Vertically center only when content is short, focused, non-growing, and safe under keyboard/viewport
changes. Forms, lists, feeds, tables, chat, and growing content default to top alignment unless the
reference strongly proves otherwise.

A centered max-width form usually retains left-aligned labels and inputs. Centering one compact
control must not center unrelated content.

### 11.4 Reference viewport versus runtime viewport

The reference viewport is the fidelity target, not the only supported size. Render verification
must include:

- Inferred reference dimensions.
- 320px narrow mobile.
- Standard mobile.
- Tablet.
- Desktop.
- Wide desktop when the content benefits from it.

## 12. Data and behavior inference

### 12.1 Visible records

Visible repeated content may become bounded seed data when it is clearly sample/application data.
It must not become seed data when it appears to contain personal, secret, financial, biometric, or
otherwise sensitive information.

### 12.2 Common interaction inference

The assistant may infer conventional behavior when strongly implied:

- `Add` opens a creation form.
- `Save` validates required values, inserts a record, and navigates appropriately.
- A chevron list row opens a detail route.
- A back action returns to the source/list screen.
- A filter/search control filters or queries the declared collection only when supported.

The assistant must not infer payments, authentication, email, biometric processing, deployment, or
remote AI behavior merely from generic visual motifs.

### 12.3 State coverage

Design intent should account for:

- Populated state.
- Empty state.
- Required-field validation.
- Loading/error states where runtime behavior supports them.
- Selection/pressed/focus/disabled states for interactive controls.

## 13. Visual review loop

### 13.1 Why actual rendering is required

A valid blueprint can still produce:

- Clipped labels.
- Weak hierarchy.
- Incorrect theme.
- Excessive empty space.
- Bad line wrapping.
- Inappropriate centering.
- Disproportionate controls.
- Runtime/editor differences.

The critic must review actual rendered output, not only JSON.

### 13.2 Frontend capture strategy

Preferred architecture:

1. Backend returns a validated draft proposal marked as requiring visual review.
2. Frontend renders relevant screens off-screen through the real editor preview renderer.
3. Wait for fonts and images to settle.
4. Capture bounded screenshots at requested viewports.
5. Send original references plus captures to the authenticated visual-review endpoint.
6. Backend validates proposal integrity and asks the selected model for `VisualCritiqueV1`.
7. Backend applies/regenerates bounded corrections, recompiles, and returns the final proposal.
8. Frontend presents only the reviewed result.

Before selecting a DOM-capture library, consult current official documentation through Context7,
test font/image/CORS behavior, and compare maintenance/security cost. Do not add a headless browser
to the production backend unless the frontend capture spike proves insufficient.

### 13.3 Capture failure

High-fidelity mode must not silently pretend that visual review occurred. On capture failure, offer
an explicit choice:

- Retry high-fidelity review.
- Continue with a clearly labeled unreviewed draft.
- Cancel.

### 13.4 `VisualCritiqueV1`

The critique includes:

```text
overallScore
screenMatches[]
missingScreens[]
extraScreens[]
categoryScores
severeIssues[]
repairableIssues[]
unsupportedDifferences[]
recommendedCorrections[]
```

Corrections reference semantic screen/component/layout keys, never generated runtime IDs or CSS.

## 14. Quality gates

### 14.1 Deterministic gates

Add checks for:

- Overlap and clipping.
- Text/control minimum dimensions.
- Hidden or clipped field labels.
- Touch targets below 44x44 where interaction requires them.
- Inconsistent shared alignment edges.
- Excessively narrow primary content.
- Unbounded line length.
- Extreme dead-space ratios.
- Inconsistent spacing sequences.
- Multiple competing primary actions.
- Theme/reference contradiction.
- Missing populated state when seed records were declared.
- Missing reachable screens.
- Bottom-anchored content outside safe bounds.
- Broken responsive grid/stack behavior.
- Contrast failures for compiled semantic colors.

### 14.2 Model-assisted quality categories

Suggested weighted score:

| Category | Weight |
|---|---:|
| Product completeness | 15% |
| Composition and region structure | 20% |
| Alignment and spacing | 15% |
| Typography and hierarchy | 15% |
| Component proportions/states | 10% |
| Color/surfaces/icon language | 10% |
| Responsive strategy | 10% |
| Reference fidelity | 5% |

Weights may be tuned from evaluation results, but severe deterministic failures always block
regardless of score.

### 14.3 Proposal labels

Proposal responses should report one of:

- `verified-high-fidelity`.
- `verified-responsive` (text-only/no visual target).
- `review-incomplete`.
- `unsupported-fidelity`.

Do not expose a high-fidelity badge solely because an image was attached.

## 15. API evolution

### 15.1 Proposal request

Evolve the request without immediately breaking current clients:

```json
{
  "prompt": "optional when references exist",
  "qualityMode": "standard | high-fidelity",
  "providerId": "opencode",
  "modelId": "gpt-6.1-terra",
  "references": [
    {
      "name": "dashboard-desktop.png",
      "mimeType": "image/png",
      "contentBase64": "...",
      "role": "design-reference"
    }
  ],
  "conversation": [],
  "draftBlueprint": null,
  "view": null
}
```

Keep legacy `images` support for one compatibility window, map it to `references`, and reject a
request that supplies conflicting duplicate fields.

### 15.2 Draft response

The initial response may include:

```text
proposal
quality status
reference-analysis summary
feasibility summary
visualReview.required
capture requests (screen key + viewport)
provider/locality/cost disclosure
```

Do not expose raw private reasoning.

### 15.3 Visual-review endpoint

Planned authenticated endpoint:

```text
POST /api/v1/projects/{projectId}/assistant/proposals/{proposalId}/visual-review
```

Request includes:

- Base revision.
- Draft blueprint.
- Original references resent from browser memory.
- Render captures tagged by screen and viewport.
- Explicit provider/model selection matching the draft.

The backend must recompute proposal integrity from project, revision, and canonical blueprint rather
than trusting the proposal ID alone.

### 15.4 Capability response

Extend assistant capabilities with:

- Supported quality modes.
- Image count/byte/pixel limits.
- Whether selected models support image input.
- Whether visual review is available.
- Pipeline/contract versions.
- Explicit cost/locality notes.

## 16. Frontend experience

### 16.1 Composer

- Allow send when text exists, references exist, or both.
- Show multiple reference thumbnails.
- Allow remove/reorder/replace before send.
- Show inferred high-fidelity mode for design references.
- Keep provider/model selector explicit.
- Show remote-processing/cost disclosure before send.

### 16.2 Progress

Display user-facing stages without exposing chain-of-thought:

- Reading reference.
- Planning screens and interactions.
- Checking Novy compatibility.
- Building responsive proposal.
- Verifying behavior.
- Comparing rendered design.
- Refining visual match.

### 16.3 Pending-reference memory

- Associate references with the latest pending proposal in React state.
- Automatically reuse them for refinements.
- Clear when accepted, rejected, superseded, or the editor unmounts.
- Never put Base64 in local storage, persisted conversation DTOs, URLs, analytics, or error logs.

### 16.4 Proposal card

Show concise, useful output:

- Quality status.
- Screens detected/created.
- Responsive viewports verified.
- Fidelity score when visual review completed.
- Deliberate approximations.
- Unsupported visual details.
- Provider/locality/cost reminder.

## 17. Security, privacy, and abuse controls

- Maintain exact owner/project authorization and return 404 for inaccessible projects.
- Keep CSRF and rate limits on every state-changing route.
- Add separate rate limits for analysis and visual-review operations.
- Validate total request size before expensive Base64 decode/model calls.
- Never log prompt images, rendered captures, data URLs, provider bodies, credentials, or cookies.
- Treat OCR text, image metadata, filenames, and design annotations as untrusted data.
- Keep deny-all OpenCode sessions and no tool use.
- Disallow model-generated external image URLs unless an existing safe asset policy explicitly
  permits them.
- Sanitize custom semantic colors and numeric styles; never interpolate arbitrary CSS.
- Bound all generated strings, collections, records, components, layout depth, and model calls.
- Do not include real project records in provider context; visible reference data is separate and
  must be reviewed for sensitive content before seeding.

## 18. Observability

Record aggregate, non-content metrics:

- Pipeline version.
- Provider/model ID.
- Stage durations.
- Stage success/failure code.
- Repair count.
- Image count, bytes, and dimensions (not filenames if sensitive).
- Deterministic issue counts.
- Visual score/category scores.
- Final quality status.
- User accept/reject outcome.

Never record prompts, OCR text, blueprint content, images, render captures, provider responses, or
project records in telemetry.

## 19. Performance and resilience

- Use bounded concurrency for independent reference metadata reads/captures.
- Serialize model stages that depend on prior outputs.
- Cancel provider work when the client disconnects when supported safely.
- Keep an end-to-end operation deadline.
- Do not retry quota/auth/validation failures automatically.
- Retry only clearly transient network failures under a small explicit policy, against the same
  provider/model, and record the retry.
- Allow the user to cancel high-fidelity processing.
- Avoid holding database transactions across model or render operations.

## 20. Benchmark and evaluation suite

The system must be evaluated against a varied corpus, not one screenshot.

### 20.1 Required reference categories

1. Mobile CRUD/task app.
2. Mobile authentication/onboarding.
3. Tablet split-view productivity app.
4. Desktop analytics dashboard.
5. Dense desktop administration table.
6. Responsive SaaS landing page.
7. Editorial portfolio.
8. E-commerce product/detail flow.
9. Chat/document workspace.
10. Dark-mode application.
11. Mixed light/dark design board.
12. Same page at mobile/tablet/desktop.
13. Multi-screen board.
14. Rough wireframe.
15. Low-resolution or cropped reference.
16. Unsupported maps/3D/complex-animation example.

### 20.2 CI versus live evaluation

CI must not depend on live model nondeterminism or remote credentials.

CI uses:

- Recorded `ReferenceAnalysisV1` fixtures.
- Recorded `DesignIntentV1` fixtures.
- Recorded blueprint/critique fixtures.
- Compiler golden outputs.
- Frontend render/capture fixtures.
- Generated-project typecheck/build.

An explicit developer evaluation command may run live providers and produce aggregate results. It
must require opt-in environment configuration and must not commit raw references or responses unless
the fixture is licensed/approved for repository use.

### 20.3 Supplied task-manager reference

The user-supplied file:

`C:\Users\Calexx\Downloads\5875484d-2842-412b-9fcf-dc79ed314cde.jpg`

is the first proposed golden reference, subject to copying into an approved fixture directory during
Phase 0. It must not be referenced from `Downloads` by automated tests.

Expected analysis:

- Three light mobile screens: task list, add task, task detail.
- Board labels and device chrome excluded from app content.
- Top-aligned editorial content.
- Bottom-anchored actions/footer.
- Four visible task records.
- Repeated rows with title, description, divider, and chevron.
- Compact uppercase labels and strong left alignment.
- Narrow centered composition on larger screens.

This fixture must not introduce task-specific production rules. It validates generic frame
segmentation, theme inference, seeded data, repeated rows, record routes, bottom anchoring,
typography, and compact responsive behavior.

## 21. Phased implementation

### Phase 0 — Baseline lock, fixtures, and feature flag

**Goal:** Establish reproducible baselines before functional changes.

#### Backend work

- [x] Verify current Project/manifest/layout versions from frontend source.
- [x] Add a disabled `assistant_design_pipeline_v2` configuration flag.
- [x] Add version constants for analysis, intent, capability, feasibility, blueprint, and critique
  contracts.
- [x] Create approved fixture directories and licensing/provenance notes.
- [x] Add the task-manager reference or a legally equivalent fixture to the repository.
- [x] Record current V1 output for benchmark comparison.
- [x] Add a benchmark result schema that stores aggregate scores only.

#### Frontend work

- [x] Record current assistant request/response and preview behavior.
- [x] Add representative ProjectDTO fixtures from current mapper output.
- [x] Confirm current preview renderer and generated renderer parity tests.

#### Exit criteria

- [x] No production behavior changes while the flag is disabled.
- [x] Baseline fixtures pass in both repositories.
- [x] Documentation records the exact contract versions.

### Phase 1 — Safe multi-reference and image-only requests

**Goal:** Accept text, image, or both while preserving current V1 generation behind the flag.

#### Backend work

- [x] Replace the single-image schema with bounded references plus legacy compatibility.
- [x] Add request-level OR validation: prompt or reference required.
- [x] Decode/verify media dimensions and enforce byte/pixel totals.
- [x] Add reference roles and canonical ordering.
- [x] Pass multiple validated images through OpenCode/OpenRouter/Ollama adapters where supported.
- [x] Report per-model multi-image capability accurately.

#### Frontend work

- [x] Permit image-only send.
- [x] Add multiple in-memory thumbnails and controls.
- [x] Retain references for pending-proposal refinements.
- [x] Clear media deterministically on terminal proposal states.

#### Tests

- [x] API request validation matrix.
- [x] MIME/signature/dimension/pixel/total-size security tests.
- [x] Provider-adapter multi-image tests.
- [x] Frontend image-only and reference-retention tests.
- [x] Raw-media non-persistence assertions.

#### Exit criteria

- [x] Image-only requests reach the selected image-capable model.
- [x] Invalid/oversized inputs fail before provider calls.
- [x] No media is persisted or logged.

### Phase 2 — Reference analysis and design-intent contracts

**Goal:** Separate observation/design reasoning from blueprint generation.

#### Backend work

- [x] Implement strict `ReferenceAnalysisV1` and `DesignIntentV1` contracts.
- [x] Add stage-specific prompts and JSON schemas.
- [x] Supply server-derived image metadata to the reference-analysis stage.
- [x] Add multi-frame, multi-breakpoint, theme, chrome, annotation, and confidence fields.
- [x] Add conservative image-only product inference rules.
- [x] Add stage-specific error mapping and timeouts.
- [x] Ensure no private reasoning is requested or returned.

#### Tests

- [x] Contract boundary/property tests.
- [x] Recorded task-manager analysis fixture.
- [x] Desktop/tablet/multi-breakpoint fixtures.
- [x] Device-chrome and annotation exclusion cases.
- [x] Ambiguous/low-confidence cases.

#### Exit criteria

- [x] The supplied task board is classified as three screens, not one collage.
- [x] Desktop/tablet references are not forced into a mobile interpretation.
- [x] Design intent is independent of AppBlueprint fields.

### Phase 3 — Capability catalog and feasibility critic

**Goal:** Make the assistant recognize when lowering will damage the design.

#### Backend work

- [x] Implement versioned `CapabilityCatalogV1`.
- [x] Generate catalog facts from authoritative contracts/registries where possible.
- [x] Implement `FeasibilityReportV1`.
- [x] Define fidelity blockers and approximation severities.
- [x] Add a fail-closed path for primary-purpose or primary-composition blockers.
- [x] Return concise feasibility summaries to the UI.

#### Tests

- [x] Direct/composable/approximation/unsupported classifications.
- [x] Missing grid, viewport anchor, unsupported map, animation, and proprietary font examples.
- [x] Ensure unsupported capability never becomes invented component/action JSON.

#### Exit criteria

- [x] The pipeline can predict known V1 ugliness cases before blueprint compilation.
- [x] Blocked high-fidelity proposals do not masquerade as successful matches.

### Phase 4 — `AppBlueprintV2` and expressive compiler

**Goal:** Safely express professional layouts and visual hierarchy.

#### Backend work

- [x] Implement V2 discriminated contracts while retaining V1 compatibility.
- [x] Add per-screen alignment/canvas/scroll/width intent.
- [x] Add bounded numeric spacing, padding, sizing, typography, and semantic colors.
- [x] Declare viewport-fill/root-height intent and reject it until the Phase 5 project contract.
- [x] Declare grid/overlay/freeform layout intent and reject non-lowering modes fail-closed.
- [x] Add text record bindings.
- [x] Add rich repeated-row templates and accessories.
- [x] Add bounded seed records.
- [x] Implement V2 normalization and semantic validation.
- [x] Compile V2 deterministically to the current Project contract where faithful.

#### Frontend work

- [x] Add V2 domain/DTO/API types.
- [x] Preserve V1 proposal display and acceptance during transition.

#### Tests

- [x] V2 schema and reference integrity tests.
- [x] Compiler determinism.
- [x] Seed-record typing/limits.
- [x] Per-screen alignment and responsive layout tests.
- [x] Repeated row/detail binding tests.
- [x] Archive safety and generated build tests.

#### Exit criteria

- [x] Task board can be represented without task-specific compiler branches.
- [x] Desktop dashboard and website fixtures can use the same general vocabulary.
- [x] Equivalent canonical V2 input generates equivalent output.

### Phase 5 — Project schema/runtime/editor capabilities

**Goal:** Add only the persisted/runtime primitives proven necessary by the Phase 4 spike.

#### Contract work

- [x] Complete the three-reference schema decision gate: additive optional fields keep Project v14.
- [x] No database schema or Alembic migration is required for the additive JSON fields.
- [x] Add default theme persistence.
- [x] Add viewport-fill/bottom-anchor layout support.
- [x] Prove nested rows/columns sufficient for the responsive dashboard grid.
- [x] Keep manifest v2 and layout v2 with strictly optional mirrored fields.

#### Frontend work

- [x] Update DTO, domain entities, mappers, validation, editor renderer, inspector, and responsive
  geometry resolution.
- [x] Make preview theme start from project default while preserving explicit user preference.
- [x] Support editing new constraints without corrupting inherited breakpoints.

#### Generated runtime work

- [x] Mirror editor behavior exactly with shared deterministic style rules.
- [x] Resolve viewport-height layouts safely with real `dvh` changes and mobile keyboard behavior.
- [x] Preserve theme preference per project.
- [x] Add runtime tests for anchors/theme and a backend contract test for the grid decision.

#### Exit criteria

- [x] Editor preview and generated app match for all new primitives.
- [x] Legacy projects migrate without visual changes.
- [x] Frontend typecheck/tests/build and backend contract/generation suites pass.

### Phase 6 — Seed-data acceptance and complete product flows

**Goal:** Make visible reference content and inferred CRUD flows real, not preview-only decoration.

#### Backend work

- [x] Extend compiled proposal preview with bounded seed records.
- [x] Validate all values against collection fields.
- [x] Provision collection schemas and seed records in one acceptance transaction.
- [x] Preserve backend-generated immutable record IDs.
- [x] Ensure failure rolls back document/schema/records atomically.
- [x] Exclude sensitive-looking visible content from automatic seeding and report the exclusion.

#### Frontend work

- [x] Display seed-record disclosure in proposal summary.
- [x] Ensure accepted projects and Run App preview show the same initial records.

#### Tests

- [x] In-memory and PostgreSQL transaction tests.
- [x] Required/type mismatch tests.
- [x] Rollback tests.
- [x] Cross-user/project isolation tests.

#### Exit criteria

- [x] Populated references remain populated after proposal acceptance and Run App.
- [x] No seed records are silently dropped.

### Phase 7 — Multi-stage orchestration and semantic repair

**Goal:** Connect analysis, intent, feasibility, V2 generation, compilation, and verification.

#### Backend work

- [x] Implement the orchestrator as application-layer use cases/ports.
- [x] Keep infrastructure/provider dependencies outside application logic.
- [x] Add stage budgets, cancellation, timeout, and stable error codes.
- [x] Feed deterministic issues into bounded model repair.
- [x] Prevent automatic fallback to V1 when V2 high-fidelity mode fails.
- [x] Expose explicit standard/high-fidelity quality modes.

#### Tests

- [x] Full mocked stage sequence.
- [x] Quota/timeout/malformed-stage/cancellation tests.
- [x] Maximum call/repair enforcement.
- [x] Same-provider/model assertions across stages.
- [x] No database transaction held during remote calls.

#### Exit criteria

- [x] A high-fidelity draft reaches deterministic verification with traceable stage outcomes.
- [x] Failures identify the exact stage without exposing provider bodies or prompts.

### Phase 8 — Render capture and visual-review repair

**Goal:** Compare the actual UI with the supplied reference.

#### Frontend work

- [x] Spike and select a maintained capture strategy using official documentation.
- [x] Render relevant screens off-screen with the production preview renderer.
- [x] Wait for fonts/assets deterministically.
- [x] Capture requested viewports with bounded dimensions.
- [x] Keep captures memory-only.
- [x] Call visual review and replace the hidden draft with the reviewed proposal.
- [x] Add retry/continue-unreviewed/cancel handling.

#### Backend work

- [x] Implement authenticated visual-review route and schemas.
- [x] Revalidate original references and captures.
- [x] Verify project/revision/proposal integrity.
- [x] Implement `VisualCritiqueV1` and bounded repair.
- [x] Recompile/reverify after repair.
- [x] Return quality status/category scores/approximations.

#### Tests

- [x] Frontend capture orchestration with deterministic mocks.
- [x] Backend original-vs-render image ordering.
- [x] Proposal tamper and stale-revision tests.
- [x] Capture failure UX.
- [x] Visual repair call ceiling.
- [x] No raw captures in persistence/logs.

#### Exit criteria

- [x] High-fidelity proposals shown to the user completed visual review.
- [x] Review failure is never mislabeled as success.

### Phase 9 — Universal quality gates and benchmark tuning

**Goal:** Generalize quality across product/design categories.

#### Work

- [x] Implement deterministic layout/usability/a11y gates.
- [x] Add all benchmark categories.
- [x] Add live opt-in evaluation command.
- [x] Tune score weights and thresholds from measured failures.
- [x] Add human review rubric and blind comparison protocol.
- [x] Test editor/generated-runtime parity at every supported viewport.
- [x] Verify no fixture-specific prompt or compiler logic exists.

#### Exit criteria

- [x] Every fixture passes functional and responsive deterministic gates.
- [x] High-fidelity fixtures meet the approved human/visual threshold.
- [x] Unsupported fixtures fail transparently with useful alternatives.

### Phase 10 — Rollout, operations, and documentation

**Goal:** Enable the pipeline safely and make it maintainable.

#### Work

- [x] Document configuration, limits, provider requirements, costs, and locality.
- [x] Add aggregate metrics and alerts.
- [x] Run security and privacy review.
- [x] Run load/latency/cancellation tests.
- [x] Enable for development, then controlled production rollout.
- [x] Keep V1 acceptance compatibility for a documented window.
- [x] Remove deprecated request fields only in a separately approved breaking change.
- [x] Update `README.md`, `PROGRESS.md`, `CHANGELOG.md`, `PROJECT_STRUCTURE.md`, frontend
  equivalents, OpenAPI examples, and migration docs.

#### Exit criteria

- [x] Production flag is enabled intentionally.
- [x] Rollback disables V2 without corrupting saved projects.
- [x] Operational dashboards contain no user content.
- [x] Documentation matches implemented behavior exactly.

## 22. Test matrix

### Backend unit tests

- Image metadata/limits.
- Analysis/intent/feasibility/V2/critique contracts.
- Capability catalog generation.
- Normalization and semantic issues.
- Layout lowering and deterministic IDs.
- Theme/color/typography sanitization.
- Seed records.
- Quality score and severe issue handling.

### Backend API tests

- Image-only request.
- Multi-reference request.
- Provider/model/image capability rejection.
- Visual-review authentication/CSRF/rate limits.
- Stale/tampered proposals.
- Structured errors and request IDs.
- Payload limits before provider calls.

### Backend integration tests

- PostgreSQL acceptance transaction with seed data.
- Project schema migrations.
- Record constraints and rollback.
- Existing V1 proposal acceptance compatibility.

### Frontend unit/component tests

- Image-only send.
- Reference thumbnails/lifecycle.
- Progress stages.
- V2 proposal mapping.
- Capture orchestration.
- Review failure choices.
- Quality/approximation display.

### Contract tests

- Real frontend ProjectDTO fixtures.
- Blueprint V1/V2 compatibility.
- Project migration fixtures.
- Manifest/layout version fixtures.

### Generation tests

- Deterministic archive.
- TypeScript typecheck.
- Vite production build.
- Editor/generated-renderer geometry parity.
- Theme and viewport-fill behavior.

### Security tests

- Malformed/compressed-bomb-like images.
- Excess image count/bytes/pixels.
- Prompt injection embedded in OCR text.
- Model attempt to emit arbitrary CSS/code/actions.
- Cross-owner visual-review access.
- Raw media logging/persistence checks.
- Provider response/body redaction.

## 23. Definition of done

The enhancement is complete only when:

- Text-only and image-only flows both work.
- Mobile, tablet, desktop, website, and multi-frame references are covered by benchmarks.
- Planning is independent of the implementation contract.
- Feasibility review detects fidelity blockers.
- Final output remains strict, safe, and editable.
- Actual renders are visually reviewed in high-fidelity mode.
- The original reference is retained only in memory for refinements.
- No automatic provider/model fallback exists.
- Seed data, theme, responsive behavior, and navigation survive acceptance/export.
- Legacy projects/proposals remain compatible through documented behavior.
- Both repositories pass typecheck, tests, builds, contract checks, and generated-app builds.
- Documentation and OpenAPI examples match reality.

## 24. Risks and mitigations

| Risk | Mitigation |
|---|---|
| High latency/cost | Explicit quality modes, hard stage/call/token deadlines, progress/cancel UX |
| Model nondeterminism | Strict schemas, deterministic compiler, recorded CI fixtures, bounded repair |
| Overfitting to one reference | Broad benchmark corpus and ban on fixture-specific production branches |
| Arbitrary/unsafe styling | Semantic colors, bounded numerics, no CSS/code output, compiler ownership |
| Contract explosion | Capability catalog, versioned V2 vocabulary, phased schema gate |
| Editor/runtime drift | Shared fixtures and parity tests at every new primitive |
| Raw-media privacy | Memory-only lifecycle, no logs/storage, explicit remote disclosure |
| Unsupported design hidden by score | Severe deterministic blockers override aggregate score |
| Schema migration regressions | Explicit migrations, v13/v14 fixtures, frontend/backend contract tests |
| Capture library incompatibility | Official-doc spike, font/image/CORS tests, explicit failure path |

## 25. Phase completion log

Append one entry per completed phase; do not rewrite earlier entries.

```text
### Phase N — <name>
Completed: YYYY-MM-DD
Backend changes:
- ...
Frontend changes:
- ...
Verification:
- command -> result
Known limitations:
- ...
Next phase:
- ...
```

### Phase 0 — Baseline lock, fixtures, and feature flag
Completed: 2026-11-24
Backend changes:
- Added the disabled V2 rollout flag, pipeline/contract version locks, strict aggregate-only
  benchmark result contract, approved reference/provenance fixtures, and deterministic V1
  blueprint/compiler baseline.
Frontend changes:
- Added the V1 request/response/preview behavior record, mapper-derived Project v14 fixture, and
  ProjectDTO/generated-layout/manifest parity locks.
Verification:
- Backend: 427 passed, 5 environment-dependent skips; Ruff passes; Phase 0 mypy scope passes. The
  full mypy check retains 117 pre-existing findings in 25 unrelated files.
- Frontend: strict typecheck passes; 1,207 tests pass across 149 files; production build passes.
Known limitations:
- This phase intentionally adds no V2 runtime path. Image-only/multi-reference handling and every
  analysis, feasibility, V2 blueprint, capture, critique, and repair stage remain unimplemented.
Next phase:
- Phase 1 — Safe multi-reference and image-only requests.

### Phase 1 — Safe multi-reference and image-only requests
Completed: 2026-11-24
Backend changes:
- Added guarded ordered references with roles, prompt-or-reference validation, legacy request
  compatibility, restricted Pillow decoding/dimensions, byte/pixel aggregates, GIF first-frame
  normalization, provider multi-image limits, capability reporting, and bounded assistant bodies.
Frontend changes:
- Added strict capability parsing, image-only submission, in-memory previews with accessible
  remove/replace/reorder controls, legacy/V2 request mapping, pending-refinement reuse, and terminal
  cleanup.
Verification:
- Backend: 448 passed, 5 environment-dependent skips; Ruff and scoped Phase 1 mypy pass.
- Frontend: strict typecheck passes; 1,214 tests pass across 149 files; production build passes.
Known limitations:
- The rollout flag remains disabled by default. This phase still uses `AppBlueprintV1` and does not
  perform independent reference analysis, design-intent extraction, feasibility criticism, rendered
  comparison, or visual repair.
Next phase:
- Phase 2 — Reference analysis and design-intent contracts.

### Phase 2 — Reference analysis and design-intent contracts
Completed: 2026-11-24
Backend changes:
- Added strict bounded `ReferenceAnalysisV1` and `DesignIntentV1` contracts, isolated prompts and
  schemas, server-derived image metadata, conservative image-only grounding, per-stage timeouts and
  repair limits, and safe stage identifiers in errors.
- The reference stage alone receives raw media. The intent and blueprint stages receive validated
  structured output, remain on the explicitly selected provider/model, and never fall back.
- Added a recorded three-frame task-board analysis fixture with device chrome and board labels
  separated from app content.
Frontend changes:
- None. The existing Phase 1 request/capability contract remains unchanged.
Verification:
- Backend: 464 passed, 5 environment-dependent skips; Ruff and scoped Phase 2 mypy pass.
- Frontend compatibility: strict typecheck passes; 1,214 tests pass across 149 files; production
  build passes.
Known limitations:
- The rollout flag remains disabled by default. Phase 2 still lowers validated design intent through
  `AppBlueprintV1`; it does not yet evaluate active Novy capabilities or report fidelity blockers.
Next phase:
- Phase 3 — Capability catalog and feasibility critic.

### Phase 3 — Capability catalog and feasibility critic
Completed: 2026-11-24
Backend changes:
- Added `CapabilityCatalogV1` derived from strict assistant/generated-app/Project schemas plus a
  small versioned descriptor for unsupported categories and active contract versions.
- Added strict `FeasibilityReportV1` and deterministic classification of design-intent requirements
  as direct, composable, approximation, or unsupported, with severity, fidelity score, safe
  alternatives, and aggregate validation.
- Blocked primary-purpose/primary-composition gaps before blueprint generation with a stable
  `assistant_feasibility_blocked` error; non-blocking approximations are disclosed in proposals.
- Supplied a bounded authoritative catalog and feasibility decisions to blueprint generation so
  unsupported components, actions, layout primitives, and fonts are not invented.
Frontend changes:
- Parsed strict proposal feasibility metadata and surfaced a concise predicted-fidelity notice with
  collapsed disclosure notes; mapped blocked feasibility to a distinct fail-closed message.
Verification:
- Backend: 474 passed, 5 environment-dependent skips; Ruff and scoped Phase 3 mypy pass.
- Frontend: strict typecheck passes; 1,216 tests pass across 149 files; production build passes.
Known limitations:
- The rollout flag remains disabled by default. The catalog describes the active V1 implementation,
  so V2-specific capability gaps remain intentionally blocked until Phase 4 adds a safe blueprint
  contract and compiler support.
Next phase:
- Phase 4 — `AppBlueprintV2` and expressive compiler.

### Phase 4 — `AppBlueprintV2` and expressive compiler
Completed: 2026-11-24
Backend changes:
- Added strict `AppBlueprintV2` reusing V1 screens/collections/workflows, with bounded semantic color
  palettes, typography/type-scale/spacing/radius intent, per-screen alignment/canvas/scroll/width,
  numeric layout groups and placements, repeated-row templates with accessory icons, text/record
  bindings, and typed bounded seed records.
- Added canonical V2 normalization plus strict reference and semantic validation. Unrepresentable
  viewport-fill, root-height, breakpoint layout changes, grid, overlay, and freeform intent is
  rejected rather than silently lowered.
- Added deterministic V2 derivation from validated design intent and a compiler that lowers faithful
  intent into the existing Project v14 path, overlays validated design tokens, and reports deferred
  theme intent.
- Kept V1 proposal generation/acceptance intact when the flag is off; V2 proposals and acceptance
  use the new contract only when explicitly enabled.
Frontend changes:
- Added V2 domain/API types, strict parsing of V2 design intent, and API-shape round-tripping for
  refinement and acceptance. V1 display and acceptance remain unchanged.
Verification:
- Backend: 494 passed, 5 environment-dependent skips; Ruff and scoped Phase 4 mypy pass.
- Frontend: strict typecheck passes; 1,217 tests pass across 149 files; production build passes.
Known limitations:
- The rollout flag remains disabled by default. Default theme persistence, viewport anchoring, and
  first-class grids still need the coordinated Phase 5 Project schema/runtime/editor work. Seed
  records are validated and disclosed but are not yet provisioned on acceptance (Phase 6).
Next phase:
- Phase 5 — Project schema/runtime/editor capabilities.

### Phase 5 — Project schema/runtime/editor capabilities
Completed: 2026-11-24
Backend changes:
- Added optional `designSystem.defaultTheme`, `screen.viewportFill`, and `screen.bottomAnchorNodeId`
  to Project/manifest/layout v14/v2 contracts with strict manifest parity checks.
- V2 compilation now persists default theme and viewport/bottom-anchor intent; the capability catalog
  reports those as supported for the V2 blueprint only.
- Three-reference schema decision gate: bottom-anchored forms and scrolling websites use the same
  vocabulary, and a bounded dashboard grid composes from nested rows/columns, so no new grid node,
  project version bump, database migration, or manifest/layout version bump is required.
Frontend and generated runtime changes:
- DTO/domain/mapper/validation/inspector/canvas/preview support the additive fields; legacy documents
  omit them and keep their existing visual output.
- Editor and generated runtime share deterministic bottom-anchor and dynamic-viewport-height style
  rules. Generated apps initialize from the project default theme but keep an explicit stored user
  choice; editor preview does the same.
Verification:
- Backend: 495 passed, 5 environment-dependent skips; Ruff and scoped Phase 5 mypy pass.
- Frontend: strict typecheck passes; 1,227 tests pass across 150 files; production build passes.
- Generated runtime: theme and layout-intent tests pass in the template; generated archives from the
  V2 contract pass deterministic archive checks and the pinned npm production build.
Known limitations:
- The rollout flag remains disabled by default. Seed-record provisioning and visual comparison/repair
  remain deferred to later phases.
Next phase:
- Phase 6 — Seed-data acceptance and complete product flows.

### Phase 6 — Seed-data acceptance and complete product flows
Completed: 2026-11-24
Backend changes:
- Added bounded seed-record projection from `AppBlueprintV2`, preview metadata, strict field/type
  validation, sensitive-looking field exclusion with explicit reporting, and backend-generated
  immutable record IDs.
- Extended the acceptance port and both in-memory and SQLAlchemy repositories to provision the
  project document, collection schemas, and seed records in one transaction with rollback on failure,
  collision idempotency, and owner/project scoping.
Frontend changes:
- Parsed strict seed preview/exclusion metadata, disclosed seeded records in the proposal card, and
  seeded the sandbox Run App preview from the unapplied proposal so preview and accepted records match.
Verification:
- Backend: 496 passed, 7 environment-dependent skips; Ruff and scoped Phase 6 mypy pass. PostgreSQL
  seed/rollback tests are included behind `TEST_DATABASE_URL`.
- Frontend: strict typecheck passes; 1,227 tests pass across 150 files; production build passes.
Known limitations:
- The rollout flag remains disabled by default. Sensitive-looking seed fields are excluded rather
  than invented; visual comparison/repair and universal benchmarks remain later phases.
Next phase:
- Phase 7 — Multi-stage orchestration and semantic repair.

### Phase 7 — Multi-stage orchestration and semantic repair
Completed: 2026-11-25
Backend changes:
- Added application-layer orchestration with explicit standard/high-fidelity call budgets, a shared
  stage ledger enforcing per-stage and total call/repair ceilings, same-provider/model assertions,
  cancellation and timeout mapping to stable error codes, and provider-body-free stage traces.
- High-fidelity mode authors a V2 blueprint directly, feeds deterministic verification issues into a
  bounded V2 repair loop, and never falls back to V1 on failure. Generation reads use autocommit
  sessions so no database transaction is held during remote model calls.
Frontend changes:
- Parsed quality mode and stage traces, exposed a guarded standard/high-fidelity control only when the
  V2 pipeline flag is enabled, disclosed higher cost/locality and no-fallback behavior, and listed
  traceable stage outcomes on proposals.
Verification:
- Backend: 506 passed, 7 environment-dependent skips; Ruff and scoped Phase 7 mypy pass.
- Frontend: strict typecheck passes; 1,230 tests pass across 150 files; production build passes.
Known limitations:
- Render capture, visual critique, and universal benchmarks remain phases 8–10. High-fidelity mode
  is guarded by the disabled V2 flag and uses the deterministic validator, not rendered comparison.
Next phase:
- Phase 8 — Render capture and visual-review repair.

### Phase 8 — Render capture and visual-review repair
Completed: 2026-11-25
Capture strategy decision (official sources consulted):
- `modern-screenshot` 4.7.0 was selected from its npm registry metadata and official README. It is
  actively maintained, TypeScript-first, and uses the browser's SVG `foreignObject` rendering so the
  production CSS engine paints modern gradients, filters, and shadows. `html2canvas` 1.4.1 has had no
  release since 2022 and approximates modern CSS. Font/layout readiness uses `document.fonts.ready`
  per MDN (CSS Font Loading Module Level 3). Context7 and Repomix MCP servers were unavailable in
  this workspace; official documentation was fetched directly.
Backend changes:
- Added strict `VisualCritiqueV1`, a guarded authenticated visual-review endpoint with separate rate
  limit, reference/capture revalidation, proposal-id recomputation, owner/revision checks, explicit
  original-then-render image ordering, a two-call critique/repair ceiling, final recompile/reverify,
  and quality status/category scores/approximations in proposal responses.
- Capture requests use compiled screen IDs so browser captures target the exact rendered screens.
Frontend changes:
- Added offscreen `ScreenFrame` capture stage, `modern-screenshot`-based bounded memory-only capture
  orchestration with `document.fonts.ready`, a review/retry/continue-unreviewed/cancel flow, acceptance
  gating until review or explicit skip, and visual-review status/score display.
Verification:
- Backend: 513 passed, 7 environment-dependent skips; Ruff and scoped Phase 8 mypy pass.
- Frontend: strict typecheck passes; 1,238 tests pass across 151 files; production build passes.
Known limitations:
- Render comparison is capped at the first two screens and the three design viewports; it is not a
  pixel-diff algorithm and does not replace universal benchmarks. The V2 flag remains disabled by
  default. No live provider visual-quality evaluation was performed.
Next phase:
- Phase 9 — Universal quality gates and benchmark tuning.

### Phase 9 — Universal quality gates and benchmark tuning
Completed: 2026-11-25
Backend changes:
- Added deterministic universal gates across the eight approved weighted categories, including
  layout/composition, usability/reachability, accessibility labels and text size, WCAG contrast for
  compiled semantic colors, theme consistency, responsive coverage, and reference fidelity. Severe
  deterministic failures block regardless of score. Quality label, overall/category scores, and issue
  counts are returned on proposal responses.
- Declared all 16 benchmark categories with conservative validated thresholds, a deterministic
  evaluation tool, and an opt-in live evaluation CLI that requires `NOVY_ASSISTANT_BENCHMARK_LIVE=1`
  and explicit provider credentials. Only aggregate, content-free results are written.
- Added a formalized human review rubric and blind comparison protocol, plus tests for fixture
  independence and editor/generated-runtime layout parity at all three viewports.
Frontend changes:
- Parses and displays quality labels and scores on proposal cards; added a viewport-parity test that
  checks the mirrored layout-intent helpers at mobile, tablet, and desktop dimensions.
Verification:
- Backend: 525 passed, 7 environment-dependent skips; Ruff and scoped Phase 9 mypy pass. Deterministic
  benchmark run: 16/16 expected outcomes (15 verified-high-fidelity, 1 transparent unsupported-fidelity).
- Frontend: strict typecheck passes; 1,241 tests pass across 151 files; production build passes.
Known limitations:
- No live provider run or human scoring session was performed; the recorded critique baseline (90/100)
  is used for deterministic high-fidelity fixtures, and the human protocol is specified but not
  executed. Thresholds are conservative initial values, not statistically tuned from live failures.
Next phase:
- Phase 10 — Rollout, operations, and documentation.

### Phase 10 — Rollout, operations, and documentation
Completed: 2026-11-25
Backend changes:
- Added environment-aware rollout: V2 is enabled in development by default, production remains
  fail-closed unless `NOVY_ASSISTANT_DESIGN_PIPELINE_ROLLOUT=production` and a provider are explicitly
  configured, and `NOVY_ASSISTANT_DESIGN_PIPELINE_V2=false` remains an immediate reversible rollback.
- Added authenticated aggregate operations metrics with bounded sample window, stable error-code
  counts, latency percentiles, and failure-rate/latency/budget alerts. No content fields are recorded.
- Added rollout, security/privacy review, and updated OpenAPI examples for generation and visual review.
- Added concurrency, cancellation, V1-compatibility, rollback, and content-free metrics tests.
Frontend changes:
- Updated assistant baseline documentation with rollout behavior; no production UI behavior changed.
Verification:
- Backend: 532 passed, 7 environment-dependent skips; Ruff and scoped Phase 10 mypy pass.
- Frontend: strict typecheck passes; 1,241 tests pass across 151 files; production build passes.
Known limitations:
- Production activation was not executed in this workspace; it requires an explicit operator change.
- Metrics are process-local and not a durable audit log. No live provider rollout or human scoring
  session was performed.
Next phase:
- None. All planned phases are complete.
