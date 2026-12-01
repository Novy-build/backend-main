"""Deterministic universal quality gates for compiled assistant proposals.

These gates complement :mod:`verification`: they never call a model, never read
fixture names, and never depend on task-specific vocabulary. They derive only
from the validated blueprint, its deterministic compilation, the existing
verification report, feasibility, and an optional visual critique.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal, cast

from app.application.assistant.compiler import CompiledBlueprint
from app.application.assistant.verification import AssistantVerificationReport
from app.application.contracts.assistant_visual import VisualCritiqueV1

QualityCategory = Literal[
    "productCompleteness",
    "composition",
    "alignmentAndSpacing",
    "typographyAndHierarchy",
    "componentProportionsAndStates",
    "colorSurfacesAndIcons",
    "responsiveStrategy",
    "referenceFidelity",
]
QualitySeverity = Literal["info", "minor", "major", "critical"]
QualityLabel = Literal[
    "verified-high-fidelity",
    "verified-responsive",
    "review-incomplete",
    "unsupported-fidelity",
    "failed",
]

# Weights from the approved rubric (AI_ENHANCEMENTS 14.2). Kept as explicit
# constants so evaluation results can be compared without hidden tuning.
CATEGORY_WEIGHTS: dict[QualityCategory, float] = {
    "productCompleteness": 0.15,
    "composition": 0.20,
    "alignmentAndSpacing": 0.15,
    "typographyAndHierarchy": 0.15,
    "componentProportionsAndStates": 0.10,
    "colorSurfacesAndIcons": 0.10,
    "responsiveStrategy": 0.10,
    "referenceFidelity": 0.05,
}
SEVERITY_DEDUCTIONS: dict[QualitySeverity, int] = {
    "info": 1,
    "minor": 6,
    "major": 18,
    "critical": 40,
}
BLOCKING_SEVERITIES = frozenset({"critical"})
HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
MAX_SCREEN_COMPONENTS = 100
MAX_NESTING_DEPTH = 8
MIN_FONT_SIZE = 12
MIN_CONTRAST_RATIO = 4.5


@dataclass(frozen=True, slots=True)
class QualityGateIssue:
    code: str
    category: QualityCategory
    severity: QualitySeverity
    message: str
    screen_id: str | None = None
    component_id: str | None = None


@dataclass(frozen=True, slots=True)
class QualityGateReport:
    passed: bool
    label: QualityLabel
    overallScore: int
    categoryScores: dict[QualityCategory, int]
    issues: tuple[QualityGateIssue, ...]

    def public_payload(self) -> dict[str, Any]:
        """Return aggregate, content-free metadata for responses and telemetry."""
        return {
            "passed": self.passed,
            "label": self.label,
            "overallScore": self.overallScore,
            "categoryScores": dict(self.categoryScores),
            "issueCounts": {
                "total": len(self.issues),
                "critical": sum(1 for item in self.issues if item.severity == "critical"),
                "major": sum(1 for item in self.issues if item.severity == "major"),
            },
        }


def evaluate_quality_gates(
    compiled: CompiledBlueprint,
    *,
    verification: AssistantVerificationReport,
    blueprint: Any | None = None,
    feasibility: Any | None = None,
    critique: VisualCritiqueV1 | None = None,
    quality_mode: str = "standard",
    visual_review_status: str | None = None,
) -> QualityGateReport:
    """Run all universal gates and produce a bounded, stable quality report."""
    issues: list[QualityGateIssue] = []
    document = compiled.document
    screens = [item for item in document.get("screens", []) if isinstance(item, dict)]
    design_system = document.get("designSystem")
    design_system = design_system if isinstance(design_system, dict) else {}

    _contract_gates(screens, compiled, issues)
    _layout_gates(screens, issues)
    _usability_gates(screens, issues)
    _accessibility_gates(screens, design_system, issues)
    _color_gates(design_system, issues)
    _responsive_gates(verification, screens, issues)

    unsupported = bool(getattr(feasibility, "status", None) == "blocked")
    if unsupported:
        issues.append(
            QualityGateIssue(
                code="assistant-quality-unsupported",
                category="productCompleteness",
                severity="critical",
                message="The requested design has blocking capability gaps.",
            )
        )
    if not verification.passed:
        issues.append(
            QualityGateIssue(
                code="assistant-quality-verification-failed",
                category="composition",
                severity="critical",
                message="The compiled proposal failed deterministic verification.",
            )
        )
    if critique is not None and critique.status == "mismatch":
        issues.append(
            QualityGateIssue(
                code="assistant-quality-visual-mismatch",
                category="referenceFidelity",
                severity="major",
                message="The rendered draft does not match the supplied reference.",
            )
        )

    review_required = quality_mode == "high-fidelity"
    review_complete = visual_review_status in {"reviewed", "continued-unreviewed"}
    if review_required and not review_complete:
        issues.append(
            QualityGateIssue(
                code="assistant-quality-review-incomplete",
                category="referenceFidelity",
                severity="major",
                message="The high-fidelity draft has not completed visual review.",
            )
        )

    category_scores = _score_categories(issues, critique)
    overall = round(
        sum(category_scores[key] * CATEGORY_WEIGHTS[key] for key in CATEGORY_WEIGHTS)
    )
    blocked = any(item.severity in BLOCKING_SEVERITIES for item in issues)
    label = _label(
        blocked=blocked,
        unsupported=unsupported,
        review_required=review_required,
        review_complete=review_complete,
        critique=critique,
    )
    return QualityGateReport(
        passed=not blocked,
        label=label,
        overallScore=0 if blocked else overall,
        categoryScores=category_scores,
        issues=tuple(issues),
    )


def _contract_gates(
    screens: list[dict[str, Any]],
    compiled: CompiledBlueprint,
    issues: list[QualityGateIssue],
) -> None:
    if not screens:
        issues.append(
            QualityGateIssue(
                code="assistant-quality-no-screens",
                category="productCompleteness",
                severity="critical",
                message="The proposal has no screens.",
            )
        )
    for collection in compiled.collections:
        if not collection.fields:
            issues.append(
                QualityGateIssue(
                    code="assistant-quality-empty-collection",
                    category="productCompleteness",
                    severity="major",
                    message=f"Collection {collection.name!r} has no fields.",
                )
            )


def _layout_gates(screens: list[dict[str, Any]], issues: list[QualityGateIssue]) -> None:
    for screen in screens:
        screen_id = str(screen.get("id") or "")
        nodes = [node for node in screen.get("nodes", []) if isinstance(node, dict)]
        if len(nodes) > MAX_SCREEN_COMPONENTS:
            issues.append(
                QualityGateIssue(
                    code="assistant-quality-too-many-components",
                    category="composition",
                    severity="major",
                    message="A screen exceeds the supported component count.",
                    screen_id=screen_id,
                )
            )
        ids = [str(node.get("id") or "") for node in nodes]
        if len(ids) != len(set(ids)):
            issues.append(
                QualityGateIssue(
                    code="assistant-quality-duplicate-component",
                    category="composition",
                    severity="critical",
                    message="A screen contains duplicate component ids.",
                    screen_id=screen_id,
                )
            )
        for node in nodes:
            node_id = str(node.get("id") or "")
            try:
                width = float(node.get("w", 0))
                height = float(node.get("h", 0))
            except (TypeError, ValueError):
                width, height = 0.0, 0.0
            if width <= 0 or height <= 0:
                issues.append(
                    QualityGateIssue(
                        code="assistant-quality-empty-geometry",
                        category="componentProportionsAndStates",
                        severity="major",
                        message="A component has no usable size.",
                        screen_id=screen_id,
                        component_id=node_id,
                    )
                )


def _usability_gates(screens: list[dict[str, Any]], issues: list[QualityGateIssue]) -> None:
    for screen in screens:
        screen_id = str(screen.get("id") or "")
        nodes = [node for node in screen.get("nodes", []) if isinstance(node, dict)]
        input_types = {"input", "dropdown", "checkbox", "switch"}
        inputs = [node for node in nodes if node.get("type") in input_types]
        buttons = [node for node in nodes if node.get("type") == "button"]
        if inputs and not buttons and not screen.get("behaviors"):
            issues.append(
                QualityGateIssue(
                    code="assistant-quality-form-without-action",
                    category="productCompleteness",
                    severity="major",
                    message="A screen collects input without a submit action.",
                    screen_id=screen_id,
                )
            )


def _accessibility_gates(
    screens: list[dict[str, Any]],
    design_system: dict[str, Any],
    issues: list[QualityGateIssue],
) -> None:
    for screen in screens:
        screen_id = str(screen.get("id") or "")
        for node in screen.get("nodes", []):
            if not isinstance(node, dict):
                continue
            node_id = str(node.get("id") or "")
            node_type = node.get("type")
            raw_props = node.get("props")
            props: dict[str, Any] = raw_props if isinstance(raw_props, dict) else {}
            if node_type == "button":
                label = props.get("label")
                semantic = props.get("semanticLabel") or props.get("ariaLabel")
                if not (isinstance(label, str) and label.strip()) and not (
                    isinstance(semantic, str) and semantic.strip()
                ):
                    issues.append(
                        QualityGateIssue(
                            code="assistant-quality-unlabelled-action",
                            category="typographyAndHierarchy",
                            severity="minor",
                            message="An action has no accessible label.",
                            screen_id=screen_id,
                            component_id=node_id,
                        )
                    )
            if node_type == "gesture-detector":
                semantic = props.get("semanticLabel")
                if not (isinstance(semantic, str) and semantic.strip()):
                    issues.append(
                        QualityGateIssue(
                            code="assistant-quality-unlabelled-gesture",
                            category="typographyAndHierarchy",
                            severity="minor",
                            message="A gesture target has no semantic label.",
                            screen_id=screen_id,
                            component_id=node_id,
                        )
                    )
            font_size = props.get("fontSize")
            if isinstance(font_size, (int, float)) and font_size < MIN_FONT_SIZE:
                issues.append(
                    QualityGateIssue(
                        code="assistant-quality-small-text",
                        category="typographyAndHierarchy",
                        severity="minor",
                        message="Text is smaller than the minimum supported size.",
                        screen_id=screen_id,
                        component_id=node_id,
                    )
                )


def _color_gates(design_system: dict[str, Any], issues: list[QualityGateIssue]) -> None:
    light = design_system.get("colors")
    dark = design_system.get("darkColors")
    if not isinstance(light, dict) or not isinstance(dark, dict):
        issues.append(
            QualityGateIssue(
                code="assistant-quality-theme-missing",
                category="colorSurfacesAndIcons",
                severity="major",
                message="The compiled design system is missing semantic theme colors.",
            )
        )
        return
    if set(light) != set(dark):
        issues.append(
            QualityGateIssue(
                code="assistant-quality-theme-mismatch",
                category="colorSurfacesAndIcons",
                severity="minor",
                message="Light and dark themes declare different semantic colors.",
            )
        )
    for palette_name, palette in (("light", light), ("dark", dark)):
        for key in ("text", "textMuted"):
            foreground = palette.get(key)
            background = palette.get("canvas")
            if not _is_hex(foreground) or not _is_hex(background):
                continue
            if _contrast_ratio(str(foreground), str(background)) < MIN_CONTRAST_RATIO:
                issues.append(
                    QualityGateIssue(
                        code="assistant-quality-low-contrast",
                        category="colorSurfacesAndIcons",
                        severity="critical",
                        message=f"The {palette_name} {key} color has insufficient contrast.",
                    )
                )


def _responsive_gates(
    verification: AssistantVerificationReport,
    screens: list[dict[str, Any]],
    issues: list[QualityGateIssue],
) -> None:
    for issue in verification.issues:
        if issue.stage not in {"responsive", "navigation", "workflows"}:
            continue
        category = cast("QualityCategory", {
            "responsive": "responsiveStrategy",
            "navigation": "composition",
            "workflows": "productCompleteness",
        }[issue.stage])
        severity: QualitySeverity = (
            "critical" if issue.code == "assistant-project-empty" else "major"
        )
        issues.append(
            QualityGateIssue(
                code=issue.code,
                category=category,
                severity=severity,
                message=issue.message,
                screen_id=issue.screen_id,
                component_id=issue.component_id,
            )
        )
    if not screens:
        issues.append(
            QualityGateIssue(
                code="assistant-quality-no-viewport-target",
                category="responsiveStrategy",
                severity="critical",
                message="No screen is available for viewport verification.",
            )
        )


def _score_categories(
    issues: list[QualityGateIssue], critique: VisualCritiqueV1 | None
) -> dict[QualityCategory, int]:
    scores: dict[QualityCategory, int] = {}
    for category in CATEGORY_WEIGHTS:
        deduction = sum(
            SEVERITY_DEDUCTIONS[item.severity] for item in issues if item.category == category
        )
        score = max(0, 100 - deduction)
        if category == "referenceFidelity" and critique is not None:
            score = min(score, critique.overallScore)
        scores[category] = score
    return scores


def _label(
    *,
    blocked: bool,
    unsupported: bool,
    review_required: bool,
    review_complete: bool,
    critique: VisualCritiqueV1 | None,
) -> QualityLabel:
    if unsupported:
        return "unsupported-fidelity"
    if blocked:
        return "failed"
    if review_required:
        if not review_complete or critique is None:
            return "review-incomplete"
        return "verified-high-fidelity"
    return "verified-responsive"


def _is_hex(value: object) -> bool:
    return isinstance(value, str) and bool(HEX_COLOR.fullmatch(value))


def _luminance(color: str) -> float:
    channels = [int(color[index:index + 2], 16) / 255 for index in (1, 3, 5)]
    linear = [
        value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(foreground: str, background: str) -> float:
    first, second = _luminance(foreground), _luminance(background)
    lighter, darker = max(first, second), min(first, second)
    return (lighter + 0.05) / (darker + 0.05)
