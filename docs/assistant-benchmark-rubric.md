# Assistant benchmark: human review rubric and blind comparison protocol

This document defines the human evaluation protocol for the guarded Novy assistant design pipeline.
It is a specification, not live evaluation evidence; deterministic CI results come from
`scripts/evaluate_assistant_benchmark.py`.

## 1. Categories

The 16 required categories are declared once in `app/application/assistant/benchmark.py`. Every
category must have a deterministic fixture descriptor. Unsupported maps, 3D, and complex animation
must render as `unsupported-fidelity` with a safe alternative, never as a silent approximation.

## 2. Blind comparison protocol

1. Prepare an anonymized bundle per category: original reference, rendered capture, and compiled
   project document. Strip filenames, provider IDs, prompts, and project names.
2. Assign a random bundle ID. Reviewers never see which pipeline or fixture produced a bundle.
3. Two reviewers score each bundle independently against the rubric below. A third reviewer adjudicates
   any category score difference greater than 15 points or any disagreement on a blocking issue.
4. Store only the category scores, blocking-issue flags, and the adjudicated final label. Never store
   raw references, captures, OCR text, provider bodies, or project records in the results file.
5. A category passes human review when the median overall score is at least 85, no category median is
   below 70, and no blocking issue is confirmed.

## 3. Weighted rubric

| Category | Weight | What reviewers check |
|---|---:|---|
| Product completeness | 15% | All requested screens, entities, and actions exist and are reachable. |
| Composition and region structure | 20% | Hierarchy, grouping, and region proportions match the reference. |
| Alignment and spacing | 15% | Consistent baseline grid, padding, gaps, and alignment. |
| Typography and hierarchy | 15% | Font roles, sizes, weights, heading order, and accessible labels. |
| Component proportions/states | 10% | Controls, list rows, and state variants are proportioned and usable. |
| Color/surfaces/icon language | 10% | Semantic palette, dark theme, contrast, and consistent icon style. |
| Responsive strategy | 10% | Intentional mobile/tablet/desktop behavior, no clipping, bottom anchoring. |
| Reference fidelity | 5% | Overall visual match to the supplied reference. |

Blocking issues (regardless of score) are: missing reachable screens, broken responsive geometry,
contrast failure for compiled semantic colors, theme/reference contradiction, missing populated state
when seed records were declared, and claims of high fidelity without a completed visual review.

## 4. Threshold tuning

Weights follow the approved rubric. Initial thresholds are `overall >= 85` for visually reviewed
fixtures, `overall >= 80` for text-only fixtures, `category >= 70`, and zero blocking issues. Thresholds
are re-evaluated only from recorded deterministic fixture failures and adjudicated human results; a
single live provider run never changes them. Each change must be recorded in `CHANGELOG.md` with the
measured failure set that motivated it.
