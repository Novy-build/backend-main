# Novy Website Projects — Backend Implementation Plan

**Status:** Implemented. This document records the backend half of the website-project work in
`novy-backend`.

**Last reviewed:** 2026-11-14

**Companion document:** `C:\Users\Calexx\Desktop\novy-web\docs\website-projects-plan.md`
The frontend half owns the project-type picker, the section library, and the long-page editor
canvas. The backend half owns persistence, the wire contract, and the generated-app template.

**Owner:** backend (`novy-backend`) · **Coordination:** `novy-web` ProjectDTO + manifest.

---

## 1. Goal

Support Novy's new **Website** project type end to end on the backend:

1. **Persist** the project type (`'app' | 'website'`) on a project.
2. **Accept and return** it on every project endpoint without breaking strict request/response
   validation.
3. **Export** website projects correctly, so the generated React app renders a website page as a
   long scrolling page instead of a clipped fixed viewport.

The backend must not grow a "website" concept beyond this: a website project is still a project
whose screens contain components and still goes through the same autosave, export, and runtime
paths. Website support originally shipped in Project schema v13; current output is schema v14 and
strict v13 compatibility remains supported.

## 2. Why the backend has to change at all

`novy-backend` treats every request body as untrusted and validates it with Pydantic models whose
config is `extra="forbid"`:

- `app/presentation/schemas/projects.py:19` — `StrictModel` with `extra="forbid"`.
- `app/application/contracts/generated_app.py:28` — `ContractModel` with `extra="forbid"`.

Consequences for this feature:

| Frontend change | Backend consequence |
| --- | --- |
| `TemplateDTO.projectType` is sent on `POST /api/v1/projects` | `TemplatePayload` must accept it, or the create request fails with 422 |
| `ProjectDTO.projectType` is returned by the project endpoints | `ProjectResponse` / `ProjectSummaryResponse` must declare it |
| `ProjectDTO.projectType` is embedded in the export manifest and the import payload | The strict `Project` contract must accept it, or manifest validation and project import fail |

Additionally, `app/application/projects/validation.py:27` pins
`SUPPORTED_PROJECT_SCHEMA_VERSION = 13`, and
`app/application/generation/validation.py:308` rejects any manifest whose
`project.schemaVersion != 13`. **The project schema version must stay at 13** — `projectType` is
project metadata, not document content, so the screens document shape is unchanged and the
autosave payload stays `{ schemaVersion, screens }`.

## 3. Locked scope decisions

| Decision | Choice |
| --- | --- |
| Where the type lives | A dedicated `projects.project_type` **column**. The document blob is not the source of truth. |
| Schema version | Unchanged at **13**. |
| Backward compatibility | Every existing project without a type reads back as `'app'`. |
| Request strictness | `projectType` is **optional** on responses and requests so an older frontend keeps working against the new backend. |
| Generated app | Website projects render as scrolling pages in the exported React app. |
| Scope | No website-specific tables, no separate website entity, no website-specific routes. |

## 4. Wire contract

```jsonc
// POST /api/v1/projects  (request — the type rides inside the template)
{
  "name": "Acme landing site",
  "template": {
    "id": "template_site_landing",
    "name": "Landing page",
    "description": "...",
    "projectType": "website",          // NEW — required on the template
    "screens": [ /* ScreenDTO[] */ ],
    "data": null
  }
}

// GET /api/v1/projects/{id}  (response)
{
  "schemaVersion": 13,
  "id": "...",
  "name": "Acme landing site",
  "projectType": "website",            // NEW
  "createdAt": "...",
  "updatedAt": "...",
  "screens": [ /* ScreenDTO[] */ ],
  "revision": 3
}

// GET /api/v1/projects  (response — summary)
{
  "projects": [{
    "id": "...", "name": "...",
    "projectType": "website",          // NEW
    "createdAt": "...", "updatedAt": "...",
    "screenCount": 1, "previewScreen": { }
  }]
}
```

Rules:

- `projectType` on a **template** is required and must be one of `"app"` / `"website"`.
- `projectType` on **responses** is always present. The backend always sends a concrete value, so
  the frontend never has to guess.
- `projectType` on **import** payloads is optional and defaults to `"app"`.
- `projectType` inside the exported **manifest** is optional and defaults to `"app"`.

## 5. Work items

### B1 — Persist the project type

**`migrations/0005_project_type.py`** (new)

```python
def upgrade() -> None:
    op.add_column(
        "projects",
        sa.Column("project_type", sa.String(length=16), nullable=False, server_default="app"),
    )


def downgrade() -> None:
    op.drop_column("projects", "project_type")
```

- Follow the existing migration style in `migrations/0002_projects.py`.
- Use `server_default="app"` so the migration is safe on existing rows and on older databases.
- The column is **not** nullable; every existing row becomes `'app'`.

**`app/infrastructure/persistence/models.py`** — `ProjectModel`:

```python
project_type: Mapped[str] = mapped_column(
    String(16),
    nullable=False,
    default="app",
    server_default="app",
)
```

**`app/domain/entities/project.py`** — `Project` dataclass gains `project_type: str`.

**`app/infrastructure/persistence/project_repository.py`**

- `create(...)` accepts and stores `project_type`.
- `_to_entity(model)` maps `model.project_type`.
- `update_document(...)` must **preserve** the existing project type.

**`app/infrastructure/persistence/in_memory_projects.py`** — mirror the same field so the in-memory
store used by tests and local development behaves identically.

**`app/application/use_cases/projects.py`**

- `create_project` — read `template.projectType` and set it on the new project.
- `duplicate_project` — copy the source project's type.
- `import_project` — read `projectType` from the raw imported payload (default `"app"`) and store
  it; also keep it in the canonical document so the round-trip is lossless.

**`app/application/projects/validation.py`**

- `save_document` rebuilds the document as `{ "schemaVersion": ..., "screens": ... }`. Merge the
  existing stored document instead of replacing it, so `projectType` in the blob stays consistent
  with the column:

  ```python
  document = {
      **existing_document,
      "schemaVersion": command.schema_version,
      "screens": command.screens,
  }
  ```

  The column remains the source of truth either way — this only keeps the blob tidy.

### B2 — Accept the type on the template payload

**`app/application/contracts/project.py`**

```python
class TemplatePayload(ContractModel):
    id: Id
    name: Name
    description: OptionalText
    projectType: Literal["app", "website"] = "app"  # NEW
    screens: list[Screen] = Field(max_length=MAX_SCREENS)
    data: TemplateDataBlueprint | None = None
```

Defaulting to `"app"` keeps an older frontend (which does not send the field) working against the
new backend.

### B3 — Return the type on every project response

**`app/presentation/schemas/projects.py`**

```python
class ProjectResponse(BaseModel):
    schemaVersion: int
    id: str
    name: str
    projectType: Literal["app", "website"]  # NEW
    createdAt: datetime
    updatedAt: datetime
    screens: list[dict[str, Any]]
    revision: int


class ProjectSummaryResponse(BaseModel):
    id: str
    name: str
    projectType: Literal["app", "website"]  # NEW
    createdAt: datetime
    updatedAt: datetime
    screenCount: int
    previewScreen: dict[str, Any] | None
```

**`app/presentation/routes/projects.py`**

- `_project_response(project)` — add `projectType=project.project_type`.
- `_summary(project)` — add `projectType=project.project_type`.

Both read the **column**, not the document blob.

### B4 — Accept the type in the strict `Project` contract

**`app/application/contracts/generated_app.py`**

```python
class Project(ContractModel):
    schemaVersion: int
    id: Id
    name: Name
    projectType: Literal["app", "website"] | None = None  # NEW
    createdAt: datetime
    updatedAt: datetime
    screens: list[Screen]
```

This one contract is used in three places, and all three need it:

1. `app/application/projects/validation.py:139` — `Project.model_validate(payload)` during project
   validation. Without the field, the frontend's `ProjectDTO` (which now carries `projectType`)
   fails with a 422-shaped validation error.
2. `app/application/contracts/project.py:114` — `ProjectImportCommand.project`.
3. `app/application/generation/validation.py` — the export manifest.

`model_dump(mode="json")` will now include `projectType` (possibly `None`) in canonical documents.
That is expected and harmless.

**`app/application/generation/validation.py`** — no change is required. The existing
`manifest.project.schemaVersion != 13` check stays valid, and the contract change above is enough
for the manifest to validate. Confirm this with a manifest fixture that carries
`"projectType": "website"`.

### B5 — Generated-app template renders website pages as scrolling pages

The exported app currently renders every screen at a fixed design size:

- `generator_template/generated-app/src/runtime/responsive.ts:24` — `DESIGN_SIZES`
  (mobile `390×780`, tablet `768×1024`, desktop `1200×800`).
- `generator_template/generated-app/src/runtime/ScreenRenderer.tsx:52` —
  `style={{ width: size.width * scale, height: size.height * scale }}` and
  `height: size.height` on the content box.
- `generator_template/generated-app/src/styles.css:78` — `.novy-screen { overflow: hidden; }` and
  `.novy-screen-content { position: absolute; overflow: hidden; }`.

A website page is taller than one viewport, so these must become height-elastic for website
projects.

**`generator_template/generated-app/src/runtime/types.ts`**

```ts
export interface RuntimeProject {
  schemaVersion: number;
  id: string;
  name: string;
  projectType?: 'app' | 'website';   // NEW
  createdAt: string;
  updatedAt: string;
  screens: RuntimeProjectScreen[];
}
```

The generated `src/generated/project.ts` is produced by
`app/infrastructure/generation/react_vite.py:85` with `project.model_dump(mode="json",
exclude_none=True)`, so `projectType` reaches the generated project **without any generator
change**.

**`generator_template/generated-app/src/runtime/ScreenRenderer.tsx`**

```ts
const isWebsite = project.projectType === 'website';
```

- Website mode: the frame uses `minHeight: size.height * scale` and no fixed `height`; the content
  box uses `minHeight: size.height` and `height: 'auto'`.
- App mode: keep the current fixed `height` values **exactly**.

**`generator_template/generated-app/src/styles.css`**

Add website modifiers that relax the clipping and the absolute positioning:

```css
.novy-screen-website { overflow: visible; }
.novy-screen-content-website { position: relative; height: auto; overflow: visible; }
```

The stage already scrolls (`min-height: 100dvh` on `.novy-stage` / `.novy-screen`), so a taller
page will scroll naturally.

**Regression guard:** an app project exported today must produce a byte-identical archive apart
from the new `projectType` key. The generation tests must assert that.

## 6. Files touched

| File | Change |
| --- | --- |
| `migrations/0005_project_type.py` | **new** — add/drop `projects.project_type` |
| `app/domain/entities/project.py` | `project_type` field |
| `app/application/contracts/project.py` | `TemplatePayload.projectType` |
| `app/application/contracts/generated_app.py` | `Project.projectType` |
| `app/application/dto/project.py` | no change (the type arrives via the template) |
| `app/application/use_cases/projects.py` | create / duplicate / import set the type |
| `app/application/projects/validation.py` | preserve the type in the stored document |
| `app/presentation/schemas/projects.py` | `projectType` on both response models |
| `app/presentation/routes/projects.py` | `_project_response` / `_summary` return the type |
| `app/infrastructure/persistence/models.py` | `project_type` column |
| `app/infrastructure/persistence/project_repository.py` | create / entity mapping / document merge |
| `app/infrastructure/persistence/in_memory_projects.py` | mirror the field |
| `generator_template/generated-app/src/runtime/types.ts` | `RuntimeProject.projectType` |
| `generator_template/generated-app/src/runtime/ScreenRenderer.tsx` | website page rendering |
| `generator_template/generated-app/src/styles.css` | website modifiers |

## 7. Testing

Per `AGENTS.md` §11, every change needs coverage across the relevant categories.

| Category | Coverage |
| --- | --- |
| Migration | `projects.project_type` exists, is `NOT NULL`, and defaults to `'app'` for pre-existing rows; downgrade drops it |
| Use case | create with a website template persists `'website'`; create with an app template persists `'app'`; a template without the field still creates an `'app'` project |
| Use case | duplicate copies the source project's type |
| Use case | import preserves the type from the payload and defaults to `'app'` when absent |
| Repository | the SQL and in-memory stores round-trip the column; `update_document` does not clear it |
| API | `GET /projects` and `GET /projects/{id}` return `projectType`; `POST /projects` accepts a template with `projectType`; the OpenAPI schema documents the field |
| API | a request whose template carries an unknown `projectType` value is rejected with the standard error envelope |
| Contract | a manifest fixture with `"projectType": "website"` validates against the strict `Project` contract |
| Contract | an imported project payload with `projectType` validates |
| Generation | an exported website project renders a scrolling page: the generated `ScreenRenderer` output contains the website modifiers |
| Generation | an exported app project keeps the fixed-viewport rendering |
| Generation | the exported archive still typechecks (`tsc`) and builds (`vite build`), and the generated app's own Vitest suite passes |
| Security | `projectType` cannot be used to bypass ownership or validation rules; it carries no authority |

Run the full backend suite (`pytest`) before completion, and the generated-app
`vitest` / `tsc` / `build` gates for any template change.

## 8. Acceptance criteria

1. `POST /api/v1/projects` with a website template creates a project whose stored
   `project_type` is `'website'`.
2. `GET /api/v1/projects` and `GET /api/v1/projects/{id}` return `projectType` on every entry.
3. Duplicating and importing preserve the type; a missing type reads back as `'app'`.
4. Every project created before this change still loads, still validates, and still exports.
5. The strict `Project` contract accepts the frontend's `ProjectDTO` with `projectType`, so
   export and import do not regress with the new frontend.
6. An exported website project renders a long scrolling page in the generated React app.
7. An exported app project renders exactly as it does today.
8. The generated app still typechecks, builds, and passes its own test suite.
9. No change to `SUPPORTED_PROJECT_SCHEMA_VERSION` (still 13) and no change to the autosave request
   body (`{ schemaVersion, screens }`).

## 9. Risks

| Risk | Mitigation |
| --- | --- |
| **Strict validation rejects the new frontend payload.** | `extra="forbid"` means any unmodelled field is a hard 422. The `Project` contract change (B4) is the single place that covers manifest + import + project validation. Verify with a real frontend ProjectDTO fixture. |
| **The document blob and the column disagree.** | The column is the source of truth; `_project_response` / `_summary` read the column. `save_document` merges rather than replaces so the blob stays consistent. |
| **Autosave silently clears the type.** | `update_document` must not touch `project_type`. Covered by a repository test. |
| **Export drift.** The generated `project.ts` gains a key; the generated app's `RuntimeProject` must declare it or the export stops typechecking. Covered by the generation gates. |
| **Old frontend against new backend.** | Every new request field is optional or defaulted; an older frontend that omits `projectType` still creates `'app'` projects. |
| **Migration on a live database.** | Use a non-null column with a server default so the migration never rewrites rows. |

## 10. Documentation obligations

Per `AGENTS.md` §12, in the **same task** as the change:

- `CHANGELOG.md` — append an **Unreleased** entry describing the new field, the migration, and the
  generated-app change.
- `PROGRESS.md` — record website-project support as an implemented capability and keep the
  "planned/deferred" list accurate. Website projects are an **explicit scope extension** beyond
  the PD6 baseline (which covers web applications only) — state that plainly.
- `PROJECT_STRUCTURE.md` — add `migrations/0005_project_type.py` and update the
  `contracts/` description if it mentions the active Project schema shape.
- `BACKEND_PLAN.md` — update only if the delivery ordering or acceptance criteria change. Adding
  website support is an extension of the existing project/export milestones, so a short note is
  appropriate; do not mark unfinished work as complete.

## 11. Implementation order and gates

| Step | Content | Gate |
| --- | --- | --- |
| 1 | B1 migration + model + entity + repositories | `pytest` green; migration upgrade/downgrade tested |
| 2 | B2, B3, B4 contract and response changes | `pytest` green; API + contract tests pass |
| 3 | B5 generated-app template change | `pytest` green; generated-app `vitest` / `tsc` / `build` green |
| 4 | Documentation updates | `git diff --check` clean |

Verify the frontend repository at `C:\Users\Calexx\Desktop\novy-web` at the integration milestone
(`npm run typecheck`, `npm test -- --run`, `npm run build`) as required by `AGENTS.md` §11.
