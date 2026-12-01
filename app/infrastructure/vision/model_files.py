"""Verified local model-file manifest for experimental vision."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MANIFEST_PATH = Path(__file__).with_name("model_manifest.json")


@dataclass(frozen=True, slots=True)
class VisionModelArtifact:
    filename: str
    url: str
    license: str
    bytes: int
    sha256: str


def load_model_manifest() -> tuple[VisionModelArtifact, ...]:
    payload: Any = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("version") != 1:
        raise ValueError("The vision model manifest version is unsupported.")
    artifacts = payload.get("artifacts")
    if not isinstance(artifacts, list):
        raise ValueError("The vision model manifest is invalid.")
    return tuple(VisionModelArtifact(**item) for item in artifacts)


def weights_directory(model_home: Path) -> Path:
    return model_home.expanduser().resolve() / ".deepface" / "weights"


def verify_model_artifact(path: Path, artifact: VisionModelArtifact) -> bool:
    if not path.is_file() or path.stat().st_size != artifact.bytes:
        return False
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest() == artifact.sha256


def invalid_model_artifacts(model_home: Path) -> tuple[str, ...]:
    directory = weights_directory(model_home)
    return tuple(
        artifact.filename
        for artifact in load_model_manifest()
        if not verify_model_artifact(directory / artifact.filename, artifact)
    )
