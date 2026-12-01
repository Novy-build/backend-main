"""Deterministic feasibility review against the active Novy capability catalog."""

from __future__ import annotations

import re

from app.application.contracts.assistant_design import (
    DesignIntentV1,
    DesignRegion,
    DesignScreen,
)
from app.application.contracts.assistant_feasibility import (
    CapabilityCatalogV1,
    FeasibilityIssue,
    FeasibilityMapping,
    FeasibilityReportV1,
)

_ANCHOR_PATTERN = re.compile(
    r"\b(sticky|fixed|pin(?:ned)?|anchor(?:ed)?|bottom[- ]anchored)\b", re.I
)
_MAP_PATTERN = re.compile(r"\b(map|geospatial|location pins?|directions?)\b", re.I)
_ANIMATION_PATTERN = re.compile(
    r"\b(animation|animated|motion|timeline|parallax|auto[- ]?play|carousel)\b", re.I
)
_MEDIA_PATTERN = re.compile(r"\b(video|audio|media player|playback|podcast)\b", re.I)
_THREE_D_PATTERN = re.compile(r"\b(3d|three[- ]dimensional|webgl|model viewer)\b", re.I)

_PENALTY = {
    ("composable", "minor"): 2,
    ("composable", "moderate"): 5,
    ("approximation", "minor"): 4,
    ("approximation", "moderate"): 10,
    ("approximation", "major"): 20,
    ("approximation", "critical"): 35,
    ("unsupported", "minor"): 10,
    ("unsupported", "moderate"): 20,
    ("unsupported", "major"): 35,
    ("unsupported", "critical"): 50,
}


def evaluate_feasibility(
    intent: DesignIntentV1,
    catalog: CapabilityCatalogV1,
    *,
    project_type: str,
) -> FeasibilityReportV1:
    mappings: list[FeasibilityMapping] = [
        _mapping(
            requirement_id="project-type",
            category="project",
            source_path="projectType",
            requirement=f"Generate a {project_type} project.",
            classification=(
                "direct" if project_type in catalog.supportedProjectTypes else "unsupported"
            ),
            severity=("none" if project_type in catalog.supportedProjectTypes else "critical"),
            impact=(
                "The active project contract supports this project type."
                if project_type in catalog.supportedProjectTypes
                else "The active project contract cannot represent this project type."
            ),
            capability=(project_type if project_type in catalog.supportedProjectTypes else None),
            blocking=project_type not in catalog.supportedProjectTypes,
            alternative=(
                None
                if project_type in catalog.supportedProjectTypes
                else "Choose a responsive web app or website project."
            ),
        )
    ]
    for screen_index, screen in enumerate(intent.screens):
        for region_index, region in enumerate(screen.regions):
            mappings.extend(
                _region_mappings(
                    intent,
                    screen,
                    region,
                    source_path=f"screens[{screen_index}].regions[{region_index}]",
                    depth=1,
                )
            )
        for rule_index, rule in enumerate(screen.responsiveRules):
            mappings.extend(
                _text_capability_mappings(
                    f"screen-{screen.key}-responsive-{rule_index}",
                    "responsive",
                    f"screens[{screen_index}].responsiveRules[{rule_index}]",
                    rule.behavior,
                    required=rule.priority == "required",
                    primary_text=f"{screen.primaryAction or ''} {intent.primaryGoal}",
                )
            )
    for index, navigation in enumerate(intent.navigation):
        mappings.append(
            _mapping(
                requirement_id=f"navigation-{index}",
                category="interaction",
                source_path=f"navigation[{index}]",
                requirement=navigation.intent,
                classification="direct",
                severity="none",
                impact="V1 supports explicit screen navigation and record-aware routes.",
                capability="navigate",
            )
        )
    for entity_index, entity in enumerate(intent.dataEntities):
        for field_index, field in enumerate(entity.fields):
            supported = field.valueType in catalog.data.fieldTypes
            mappings.append(
                _mapping(
                    requirement_id=f"data-{entity.key}-{field.key}",
                    category="data",
                    source_path=f"dataEntities[{entity_index}].fields[{field_index}]",
                    requirement=f"Store {field.meaning} as {field.valueType}.",
                    classification="direct" if supported else "unsupported",
                    severity="none" if supported else "major",
                    impact=(
                        "The active collection contract supports this field type."
                        if supported
                        else "The active collection contract cannot preserve this field type."
                    ),
                    capability=field.valueType if supported else None,
                    blocking=not supported and field.required,
                    alternative=(
                        None
                        if supported
                        else (
                            "Store a safe textual reference after an approved media capability "
                            "exists."
                        )
                    ),
                )
            )
    mappings.extend(_visual_mappings(intent, catalog))
    for index, rule in enumerate(intent.responsiveStrategy.rules):
        mappings.extend(
            _text_capability_mappings(
                f"global-responsive-{index}",
                "responsive",
                f"responsiveStrategy.rules[{index}]",
                rule.behavior,
                required=rule.priority == "required",
                primary_text=intent.primaryGoal,
            )
        )

    blocking_issues = [
        FeasibilityIssue(
            requirementId=mapping.requirementId,
            severity=("critical" if mapping.severity == "critical" else "major"),
            message=mapping.impact,
            safeAlternative=mapping.safeAlternative
            or "Remove or simplify the unsupported primary requirement.",
        )
        for mapping in mappings
        if mapping.blocking
    ]
    approximation_count = sum(
        mapping.classification in {"composable", "approximation"} for mapping in mappings
    )
    unsupported_count = sum(
        mapping.classification == "unsupported" for mapping in mappings
    )
    penalty = sum(
        _PENALTY.get((mapping.classification, mapping.severity), 0) for mapping in mappings
    )
    predicted_fidelity = max(0, 100 - min(100, penalty))
    status = (
        "blocked"
        if blocking_issues
        else "approximate"
        if approximation_count or unsupported_count
        else "feasible"
    )
    summary = _summary(
        status=status,
        fidelity=predicted_fidelity,
        approximations=approximation_count,
        unsupported=unsupported_count,
        blockers=len(blocking_issues),
    )
    alternatives = list(
        dict.fromkeys(
            mapping.safeAlternative
            for mapping in mappings
            if mapping.safeAlternative is not None
            and mapping.classification != "direct"
        )
    )
    return FeasibilityReportV1(
        version=1,
        status=status,
        summary=summary,
        predictedFidelity=predicted_fidelity,
        mappings=mappings,
        blockingIssues=blocking_issues,
        approximationCount=approximation_count,
        unsupportedCount=unsupported_count,
        recommendedSafeAlternative=(" ".join(alternatives[:3]) or None),
    )


def concise_feasibility_payload(report: FeasibilityReportV1) -> dict[str, object]:
    """Prompt payload retaining decisions without exposing an unbounded diagnostic document."""
    significant = [
        mapping.model_dump(mode="json")
        for mapping in report.mappings
        if mapping.classification != "direct"
    ]
    return {
        "version": report.version,
        "status": report.status,
        "summary": report.summary,
        "predictedFidelity": report.predictedFidelity,
        "mappings": significant[:100],
        "recommendedSafeAlternative": report.recommendedSafeAlternative,
    }


def _region_mappings(
    intent: DesignIntentV1,
    screen: DesignScreen,
    region: DesignRegion,
    *,
    source_path: str,
    depth: int,
) -> list[FeasibilityMapping]:
    mappings: list[FeasibilityMapping] = []
    identifier = f"region-{screen.key}-{region.key}"
    primary = depth == 1 and (
        intent.projectArchetype == "dashboard"
        or any(token in region.role.lower() for token in ("primary", "main", "dashboard"))
    )
    if region.layoutMode in {"stack", "row"}:
        capability = "column" if region.layoutMode == "stack" else "row"
        mappings.append(
            _mapping(
                requirement_id=f"{identifier}-layout",
                category="layout",
                source_path=f"{source_path}.layoutMode",
                requirement=f"Arrange {region.role} as {region.layoutMode}.",
                classification="direct",
                severity="none",
                impact=f"V1 directly supports a {capability} layout group.",
                capability=capability,
            )
        )
    elif region.layoutMode == "grid":
        simple = len(region.children) <= 4 and not primary
        mappings.append(
            _mapping(
                requirement_id=f"{identifier}-layout",
                category="layout",
                source_path=f"{source_path}.layoutMode",
                requirement=f"Arrange {region.role} as a grid.",
                classification="composable" if simple else "approximation",
                severity="minor" if simple else "major",
                impact=(
                    "A small grid can be composed from bounded rows and columns."
                    if simple
                    else (
                        "V1 has no grid primitive, so responsive tracks and proportions would "
                        "drift."
                    )
                ),
                capability="css-grid",
                blocking=not simple and primary,
                alternative=(
                    "Use a short stack of bounded rows or simplify the dashboard composition."
                ),
            )
        )
    else:
        capability = "overlay-layout" if region.layoutMode == "overlay" else "freeform-layout"
        mappings.append(
            _mapping(
                requirement_id=f"{identifier}-layout",
                category="layout",
                source_path=f"{source_path}.layoutMode",
                requirement=f"Arrange {region.role} as {region.layoutMode}.",
                classification="unsupported",
                severity="major" if region.layoutMode == "overlay" else "critical",
                impact=(
                    "V1 cannot preserve layered overlap across responsive viewports."
                    if region.layoutMode == "overlay"
                    else "V1 cannot preserve arbitrary freeform composition responsively."
                ),
                capability=capability,
                blocking=primary or region.layoutMode == "freeform",
                alternative="Convert the region to bounded rows, columns, and containers.",
            )
        )
    description = " ".join(
        [
            region.role,
            region.interactionIntent.outcome,
            screen.primaryAction or "",
            *[rule.behavior for rule in region.responsiveRules],
        ]
    )
    mappings.extend(
        _text_capability_mappings(
            identifier,
            "component",
            source_path,
            description,
            required=any(rule.priority == "required" for rule in region.responsiveRules),
            primary_text=intent.primaryGoal,
        )
    )
    mappings.append(
        _mapping(
            requirement_id=f"{identifier}-interaction",
            category="interaction",
            source_path=f"{source_path}.interactionIntent",
            requirement=(
                f"{region.interactionIntent.kind}: {region.interactionIntent.outcome}"
            ),
            classification="direct",
            severity="none",
            impact="The intent maps to navigation, form, data, or component-state workflows.",
            capability=region.interactionIntent.kind,
        )
    )
    for child_index, child in enumerate(region.children):
        mappings.extend(
            _region_mappings(
                intent,
                screen,
                child,
                source_path=f"{source_path}.children[{child_index}]",
                depth=depth + 1,
            )
        )
    return mappings


def _text_capability_mappings(
    identifier: str,
    category: str,
    source_path: str,
    text: str,
    *,
    required: bool,
    primary_text: str,
) -> list[FeasibilityMapping]:
    mappings: list[FeasibilityMapping] = []
    combined_primary = f"{text} {primary_text}"
    if _MAP_PATTERN.search(text):
        mappings.append(
            _mapping(
                requirement_id=f"{identifier}-map",
                category="component",
                source_path=source_path,
                requirement=text,
                classification="unsupported",
                severity="critical",
                impact="The active app contract has no interactive map or configured map provider.",
                capability="interactive-map",
                blocking=True,
                alternative="Use an address list until an explicit map provider is approved.",
            )
        )
    if _ANIMATION_PATTERN.search(text):
        essential = required or bool(_ANIMATION_PATTERN.search(primary_text))
        mappings.append(
            _mapping(
                requirement_id=f"{identifier}-animation",
                category="interaction",
                source_path=source_path,
                requirement=text,
                classification="unsupported",
                severity="major",
                impact="V1 cannot author the requested animation or motion timeline.",
                capability="animation",
                blocking=essential,
                alternative="Use static states and accessible runtime transitions.",
            )
        )
    if _ANCHOR_PATTERN.search(text):
        essential = required or any(
            token in combined_primary.lower() for token in ("primary action", "submit", "save")
        )
        mappings.append(
            _mapping(
                requirement_id=f"{identifier}-anchor",
                category="responsive",
                source_path=source_path,
                requirement=text,
                classification="approximation",
                severity="major",
                impact=(
                    "V1 cannot guarantee sticky or bottom-anchored positioning across viewports."
                ),
                capability="viewport-anchor",
                blocking=essential,
                alternative="Place the action at the end of normal responsive flow.",
            )
        )
    if _MEDIA_PATTERN.search(text):
        mappings.append(
            _mapping(
                requirement_id=f"{identifier}-media",
                category="component",
                source_path=source_path,
                requirement=text,
                classification="unsupported",
                severity="major",
                impact="The active assistant contract has no audio or video playback component.",
                capability="media-playback",
                blocking=required or bool(_MEDIA_PATTERN.search(primary_text)),
                alternative="Use a poster image and clearly labelled external media link.",
            )
        )
    if _THREE_D_PATTERN.search(text):
        mappings.append(
            _mapping(
                requirement_id=f"{identifier}-3d",
                category="component",
                source_path=source_path,
                requirement=text,
                classification="unsupported",
                severity="major",
                impact="The active assistant contract cannot author interactive 3D content.",
                capability="three-dimensional-content",
                blocking=required or bool(_THREE_D_PATTERN.search(primary_text)),
                alternative="Use a static image sequence until a 3D capability is approved.",
            )
        )
    return mappings


def _visual_mappings(
    intent: DesignIntentV1,
    catalog: CapabilityCatalogV1,
) -> list[FeasibilityMapping]:
    mappings = [
        _mapping(
            requirement_id="visual-semantic-palette",
            category="visual",
            source_path="visualSystem.lightPalette",
            requirement="Preserve the requested semantic light and dark colors.",
            classification="approximation",
            severity="moderate",
            impact="V1 lowers custom semantic colors to the closest allowlisted preset palette.",
            capability="preset-palette",
            alternative="Use the closest disclosed preset until V2 custom semantic colors ship.",
        ),
        _mapping(
            requirement_id="visual-default-theme",
            category="visual",
            source_path="visualSystem.defaultTheme",
            requirement=f"Use {intent.visualSystem.defaultTheme} as the default theme.",
            classification=("direct" if catalog.styling.explicitDefaultTheme else "approximation"),
            severity=("none" if catalog.styling.explicitDefaultTheme else "minor"),
            impact=(
                "The active contract supports an explicit default theme."
                if catalog.styling.explicitDefaultTheme
                else "V1 cannot preserve an explicit default-theme choice in the blueprint."
            ),
            capability="default-theme",
            alternative=(
                None
                if catalog.styling.explicitDefaultTheme
                else "Use runtime System behavior until the V2 theme contract is available."
            ),
        ),
    ]
    for role, typography in (
        ("body", intent.visualSystem.bodyTypography),
        ("heading", intent.visualSystem.headingTypography),
    ):
        proprietary = typography.requestedFamily is not None
        mappings.append(
            _mapping(
                requirement_id=f"visual-{role}-font",
                category="visual",
                source_path=f"visualSystem.{role}Typography",
                requirement=(
                    f"Use {typography.requestedFamily or typography.family} for {role} typography."
                ),
                classification="approximation" if proprietary else "direct",
                severity=(
                    "major"
                    if proprietary and typography.requiresExactFamily
                    else "moderate"
                    if proprietary
                    else "none"
                ),
                impact=(
                    "The requested font cannot be bundled; V1 will use the selected safe fallback."
                    if proprietary
                    else "The selected typography family maps to an allowlisted preset."
                ),
                capability="custom-font" if proprietary else typography.family,
                blocking=False,
                alternative=(
                    "Use the closest allowlisted or system font family." if proprietary else None
                ),
            )
        )
    return mappings


def _mapping(
    *,
    requirement_id: str,
    category: str,
    source_path: str,
    requirement: str,
    classification: str,
    severity: str,
    impact: str,
    capability: str | None,
    blocking: bool = False,
    alternative: str | None = None,
) -> FeasibilityMapping:
    return FeasibilityMapping(
        requirementId=requirement_id,
        category=category,
        sourcePath=source_path,
        requirement=requirement,
        classification=classification,
        severity=severity,
        impact=impact,
        catalogCapability=capability,
        blocking=blocking,
        safeAlternative=alternative,
    )


def _summary(
    *, status: str, fidelity: int, approximations: int, unsupported: int, blockers: int
) -> str:
    if status == "blocked":
        return (
            f"Novy found {blockers} blocking fidelity gap{'s' if blockers != 1 else ''}; "
            "no app proposal was generated."
        )
    if status == "approximate":
        disclosed = approximations + unsupported
        return (
            f"Novy can build this with {disclosed} disclosed "
            f"approximation{'s' if disclosed != 1 else ''}; predicted fidelity is {fidelity}%."
        )
    return "The requested product and composition map directly to active Novy capabilities."
