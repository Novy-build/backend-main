# Assistant design benchmark fixtures

These fixtures lock the pre-V2 assistant baseline. Production code must not branch on fixture names,
task-manager concepts, hashes, or image content.

## Layout

- `references/` contains approved visual references and provenance metadata.
- `v1/` contains a deterministic semantic `AppBlueprintV1`, its compiler context, and its canonical
  compiled Project v14 output.
- `phase2/` contains the strict recorded `ReferenceAnalysisV1` for the approved task board. It
  classifies the board as three screens and explicitly separates board labels and device chrome from
  application content.

The V1 baseline is intentionally recorded rather than regenerated through a live model. Provider
output is nondeterministic and may require credentials or incur cost; the deterministic compiler is
the stable comparison boundary.

Raw prompts, Base64 media, provider responses, OCR text, and user project records must never be
written to benchmark result files. Only the strict aggregate result contract may be persisted.

The universal benchmark categories are declared in `app/application/assistant/benchmark.py`, not in
this fixture directory. Evaluation can be run deterministically with
`python scripts/evaluate_assistant_benchmark.py`; live provider evaluation requires an explicit
`NOVY_ASSISTANT_BENCHMARK_LIVE=1` opt-in and never writes prompts or responses to disk.
