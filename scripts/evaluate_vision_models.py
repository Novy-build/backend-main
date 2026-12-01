"""Run Phase 7 locally and write only an aggregate, non-biometric report."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path

from app.infrastructure.vision.deepface import InstalledDeepFaceEngine
from app.tools.vision_evaluation import (
    build_aggregate_report,
    collect_observations,
    discover_samples,
)

_MARKER = ".novy-vision-evaluation"
_MARKER_CONTENT = "novy university vision evaluation media; safe to erase after aggregate report\n"
_ERASE_CONFIRMATION = "DELETE-LOCAL-VISION-MEDIA"


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate local developer face samples. Only aggregate rates and latency are written; "
            "images and embeddings are never included in the report."
        )
    )
    parser.add_argument("--dataset", type=Path, default=Path("vision_evaluation/samples"))
    parser.add_argument(
        "--output", type=Path, default=Path("vision_evaluation/aggregate-results.json")
    )
    parser.add_argument(
        "--model-home",
        type=Path,
        default=Path(os.getenv("NOVY_VISION_MODEL_HOME", "models/vision")),
    )
    parser.add_argument("--baseline-liveness-threshold", type=float, default=0.8)
    parser.add_argument("--baseline-recognition-threshold", type=float, default=0.55)
    parser.add_argument("--erase-media-after", action="store_true")
    parser.add_argument(
        "--confirm-erase",
        default="",
        help=f"Required with --erase-media-after: {_ERASE_CONFIRMATION}",
    )
    args = parser.parse_args()
    for name, threshold in (
        ("baseline liveness", args.baseline_liveness_threshold),
        ("baseline recognition", args.baseline_recognition_threshold),
    ):
        if not 0 <= threshold <= 1:
            parser.error(f"The {name} threshold must be between 0 and 1.")
    if args.erase_media_after and args.confirm_erase != _ERASE_CONFIRMATION:
        parser.error(f"Media erasure requires --confirm-erase {_ERASE_CONFIRMATION}")

    requested_dataset = args.dataset.expanduser().absolute()
    if requested_dataset.is_symlink():
        parser.error("The evaluation dataset must not be a symbolic link.")
    dataset = requested_dataset.resolve()
    output = args.output.expanduser().resolve()
    if args.erase_media_after and output.is_relative_to(dataset):
        parser.error("The aggregate output must be outside the dataset when erasure is enabled.")

    samples = discover_samples(dataset)
    print(
        f"Evaluating {len(samples)} local images from "
        f"{len({sample.participant_id for sample in samples})} pseudonymous participants."
    )
    engine = InstalledDeepFaceEngine(
        model_home=args.model_home,
        detector="opencv",
        max_media_bytes=5_242_880,
        max_image_pixels=12_000_000,
        min_face_ratio=0.05,
        min_detector_confidence=0.5,
    )
    observations = collect_observations(
        samples,
        engine,
        progress=lambda completed, total: print(f"Processed {completed}/{total}"),
    )
    report = build_aggregate_report(
        observations,
        baseline_liveness_threshold=args.baseline_liveness_threshold,
        baseline_recognition_threshold=args.baseline_recognition_threshold,
    )
    report["generatedAt"] = datetime.now(UTC).isoformat()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(output)
    print(f"Aggregate-only report written to {output}")
    print(json.dumps(report, indent=2, sort_keys=True))

    if args.erase_media_after:
        _erase_dataset(dataset)
        print("The marked local evaluation media directory was erased after reporting.")
    else:
        print(
            "Raw evaluation media still exists locally. After reviewing the aggregate report, "
            f"rerun with --erase-media-after --confirm-erase {_ERASE_CONFIRMATION}."
        )
    return 0


def _erase_dataset(dataset: Path) -> None:
    marker = dataset / _MARKER
    if (
        not marker.is_file()
        or marker.is_symlink()
        or marker.read_text(encoding="utf-8") != _MARKER_CONTENT
    ):
        raise ValueError("Refusing to erase an evaluation directory without the Novy marker file.")
    if dataset == Path.cwd().resolve() or dataset.parent == dataset:
        raise ValueError("Refusing to erase an unsafe evaluation directory.")
    shutil.rmtree(dataset)


if __name__ == "__main__":
    raise SystemExit(main())
