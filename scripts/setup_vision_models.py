"""Provision the explicitly approved experimental vision model files."""

from __future__ import annotations

import argparse
import os
import sys
import urllib.request
from pathlib import Path

from app.infrastructure.vision.model_files import (
    VisionModelArtifact,
    load_model_manifest,
    verify_model_artifact,
    weights_directory,
)

_DOWNLOAD_ATTEMPTS = 3


def _download(artifact: VisionModelArtifact, target: Path) -> bool:
    temporary = target.with_suffix(target.suffix + ".download")
    for attempt in range(1, _DOWNLOAD_ATTEMPTS + 1):
        temporary.unlink(missing_ok=True)
        print(
            f"Downloading {artifact.filename} from {artifact.url} "
            f"(attempt {attempt}/{_DOWNLOAD_ATTEMPTS})"
        )
        try:
            urllib.request.urlretrieve(artifact.url, temporary)  # noqa: S310
            if not verify_model_artifact(temporary, artifact):
                raise ValueError("downloaded file did not match the approved size and SHA-256")
            temporary.replace(target)
            return True
        except Exception as exc:
            temporary.unlink(missing_ok=True)
            if attempt == _DOWNLOAD_ATTEMPTS:
                print(f"ERROR {artifact.filename}: {exc}", file=sys.stderr)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check or explicitly download the pinned local vision artifacts."
    )
    parser.add_argument(
        "--model-home",
        type=Path,
        default=Path(os.getenv("NOVY_VISION_MODEL_HOME", "models/vision")),
    )
    parser.add_argument(
        "--confirm",
        action="store_true",
        help="Download missing or invalid artifacts. Without this flag the command is read-only.",
    )
    args = parser.parse_args()
    destination = weights_directory(args.model_home)
    if args.confirm:
        destination.mkdir(parents=True, exist_ok=True)

    all_valid = True
    for artifact in load_model_manifest():
        target = destination / artifact.filename
        valid = verify_model_artifact(target, artifact)
        if not valid and args.confirm:
            _download(artifact, target)
            valid = verify_model_artifact(target, artifact)
        status = "OK" if valid else "MISSING/INVALID"
        print(
            f"{status} {artifact.filename} bytes={artifact.bytes} sha256={artifact.sha256} "
            f"license={artifact.license} source={artifact.url}"
        )
        all_valid = all_valid and valid

    if not all_valid and not args.confirm:
        print("Re-run with --confirm to download the pinned artifacts.", file=sys.stderr)
    return 0 if all_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
