"""Version locks for the staged builder-assistant design pipeline.

These constants describe contracts and benchmark baselines only. They do not
activate the experimental V2 pipeline; configuration defaults it off.
"""

from typing import Final

CURRENT_ASSISTANT_PIPELINE_VERSION: Final = 1
EXPERIMENTAL_ASSISTANT_PIPELINE_VERSION: Final = 2

REFERENCE_ANALYSIS_CONTRACT_VERSION: Final = 1
DESIGN_INTENT_CONTRACT_VERSION: Final = 1
CAPABILITY_CATALOG_CONTRACT_VERSION: Final = 1
FEASIBILITY_REPORT_CONTRACT_VERSION: Final = 1
APP_BLUEPRINT_V1_CONTRACT_VERSION: Final = 1
APP_BLUEPRINT_V2_CONTRACT_VERSION: Final = 2
VISUAL_CRITIQUE_CONTRACT_VERSION: Final = 1
BENCHMARK_RESULT_CONTRACT_VERSION: Final = 1

# Verified directly against the canonical frontend source on 2026-11-24.
BASELINE_PROJECT_SCHEMA_VERSION: Final = 14
BASELINE_GENERATED_MANIFEST_VERSION: Final = 2
BASELINE_GENERATED_LAYOUT_VERSION: Final = 2
