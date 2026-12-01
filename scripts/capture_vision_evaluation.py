"""Capture local developer-only Phase 7 samples without browser storage."""

from __future__ import annotations

import argparse
import importlib
import re
from pathlib import Path
from typing import Any

_MARKER = ".novy-vision-evaluation"
_MARKER_CONTENT = "novy university vision evaluation media; safe to erase after aggregate report\n"
_PARTICIPANT_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,32}")
_CATEGORIES = ("genuine", "screen_replay")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Interactively capture pseudonymous university-only vision samples. Raw JPEGs remain "
            "only in the ignored local evaluation directory."
        )
    )
    parser.add_argument("--participant", required=True, help="Pseudonymous ID, for example p01.")
    parser.add_argument("--category", required=True, choices=_CATEGORIES)
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--camera", type=int, default=0)
    parser.add_argument("--dataset", type=Path, default=Path("vision_evaluation/samples"))
    args = parser.parse_args()
    if not _PARTICIPANT_PATTERN.fullmatch(args.participant):
        parser.error("Participant IDs must contain only letters, numbers, '_' or '-' (max 32).")
    if args.count < 1 or args.count > 20:
        parser.error("--count must be between 1 and 20.")

    dataset = args.dataset.expanduser().resolve()
    participant = dataset / args.participant
    for category in _CATEGORIES:
        (participant / category).mkdir(parents=True, exist_ok=True)
    marker = dataset / _MARKER
    marker.write_text(_MARKER_CONTENT, encoding="utf-8")
    target = participant / args.category

    cv2: Any = importlib.import_module("cv2")
    camera = cv2.VideoCapture(args.camera)
    if not camera.isOpened():
        raise RuntimeError("The selected local camera could not be opened.")

    existing = [
        int(path.stem)
        for path in target.glob("*.jpg")
        if path.stem.isdigit() and not path.is_symlink()
    ]
    next_index = max(existing, default=0) + 1
    captured = 0
    print(
        "Raw biometric evaluation images are being stored locally. "
        "Use a separate camera preview if needed; this headless capture waits for ENTER."
    )
    print(_category_instruction(args.category))
    try:
        for _ in range(15):
            camera.read()
        while captured < args.count:
            response = input(
                f"Position capture {captured + 1}/{args.count}, then press ENTER "
                "(or type q to stop): "
            )
            if response.strip().lower() == "q":
                break
            frame = None
            ok = False
            for _ in range(5):
                ok, frame = camera.read()
            if not ok or frame is None:
                raise RuntimeError("The local camera stopped returning frames.")
            path = target / f"{next_index + captured:04d}.jpg"
            if not cv2.imwrite(str(path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 95]):
                raise RuntimeError("A camera frame could not be written to the local dataset.")
            captured += 1
            print(f"Captured {captured}/{args.count}")
    finally:
        camera.release()

    print(f"Capture complete: {captured} image(s). Keep {dataset} private and uncommitted.")
    return 0 if captured == args.count else 1


def _category_instruction(category: str) -> str:
    if category == "genuine":
        return "Capture the live participant under varied lighting and small natural head angles."
    return "Point the camera at the test developer's photo displayed on a phone screen."


if __name__ == "__main__":
    raise SystemExit(main())
