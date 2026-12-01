"""Deterministic verification for compiled builder-assistant proposals.

The assistant never decides whether its own output is valid. Novy compiles the
semantic blueprint first, then checks the resulting Project document at every
supported responsive viewport before a proposal can be shown or accepted.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from app.application.assistant.compiler import CompiledBlueprint

ViewportId = Literal["mobile", "tablet", "desktop"]
StageId = Literal["contract", "responsive", "navigation", "workflows"]

_HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


@dataclass(frozen=True, slots=True)
class AssistantVerificationIssue:
    code: str
    message: str
    stage: StageId
    viewport: ViewportId | None = None
    screen_id: str | None = None
    component_id: str | None = None


@dataclass(frozen=True, slots=True)
class AssistantVerificationStage:
    id: StageId
    label: str
    passed: bool


@dataclass(frozen=True, slots=True)
class AssistantViewportResult:
    id: ViewportId
    width: int
    height: int
    passed: bool


@dataclass(frozen=True, slots=True)
class AssistantVerificationReport:
    passed: bool
    repair_attempts: int
    stages: tuple[AssistantVerificationStage, ...]
    viewports: tuple[AssistantViewportResult, ...]
    issues: tuple[AssistantVerificationIssue, ...]


_VIEWPORTS: tuple[tuple[ViewportId, int, int], ...] = (
    ("mobile", 390, 780),
    ("tablet", 768, 1024),
    ("desktop", 1200, 800),
)
_STAGES: tuple[tuple[StageId, str], ...] = (
    ("contract", "Project contract"),
    ("responsive", "Responsive layout"),
    ("navigation", "Routes and navigation"),
    ("workflows", "Workflow simulation"),
)


def verify_compiled_blueprint(
    compiled: CompiledBlueprint,
    *,
    repair_attempts: int = 0,
) -> AssistantVerificationReport:
    """Verify contract-derived structure, navigation, workflows, and layout."""
    document = compiled.document
    screens = document.get("screens")
    issues: list[AssistantVerificationIssue] = []
    if not isinstance(screens, list) or not screens:
        issues.append(
            AssistantVerificationIssue(
                code="assistant-project-empty",
                message="The compiled app has no screens.",
                stage="contract",
            )
        )
        screens = []

    project_type = str(document.get("projectType") or "app")
    for screen in screens:
        if not isinstance(screen, dict):
            continue
        _verify_screen_contract(screen, issues)
        _verify_responsive_screen(screen, issues, project_type=project_type)
        _verify_workflows(screen, issues)
    _verify_navigation(screens, issues)

    stages = tuple(
        AssistantVerificationStage(
            id=stage_id,
            label=label,
            passed=not any(issue.stage == stage_id for issue in issues),
        )
        for stage_id, label in _STAGES
    )
    viewports = tuple(
        AssistantViewportResult(
            id=viewport,
            width=width,
            height=height,
            passed=not any(
                issue.stage == "responsive" and issue.viewport == viewport for issue in issues
            ),
        )
        for viewport, width, height in _VIEWPORTS
    )
    return AssistantVerificationReport(
        passed=not issues,
        repair_attempts=repair_attempts,
        stages=stages,
        viewports=viewports,
        issues=tuple(issues),
    )


def _verify_screen_contract(
    screen: dict[str, Any],
    issues: list[AssistantVerificationIssue],
) -> None:
    """Check Project-document invariants the schema cannot express.

    The compiled document stores node ids and literal colors while the design
    intent speaks in component keys and tokens. A lowering bug surfaces here,
    before the builder can apply a proposal the editor will reject.
    """
    screen_id = str(screen.get("id") or "")
    raw_nodes = screen.get("nodes")
    nodes = (
        [node for node in raw_nodes if isinstance(node, dict)]
        if isinstance(raw_nodes, list)
        else []
    )
    flat_nodes = _walk_nodes(nodes)
    node_ids = {
        str(node.get("id")) for node in flat_nodes if isinstance(node.get("id"), str)
    }
    anchor = screen.get("bottomAnchorNodeId")
    if isinstance(anchor, str) and anchor not in node_ids:
        issues.append(
            AssistantVerificationIssue(
                code="assistant-bottom-anchor-missing",
                message="A screen's bottom anchor does not reference one of its components.",
                stage="contract",
                screen_id=screen_id,
                component_id=anchor,
            )
        )
    for node in flat_nodes:
        if node.get("type") != "listview":
            continue
        props = node.get("props")
        if not isinstance(props, dict):
            continue
        color = props.get("dividerColor")
        if color is None:
            continue
        if not isinstance(color, str) or not _HEX_COLOR.fullmatch(color):
            issues.append(
                AssistantVerificationIssue(
                    code="assistant-list-divider-color",
                    message="A ListView divider color is not a six-digit hex value.",
                    stage="contract",
                    screen_id=screen_id,
                    component_id=str(node.get("id") or ""),
                )
            )


def _walk_nodes(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flatten authored nodes, including nested layout containers."""
    flat: list[dict[str, Any]] = []
    pending = list(nodes)
    while pending:
        node = pending.pop()
        flat.append(node)
        children = node.get("children")
        if isinstance(children, list):
            pending.extend(child for child in children if isinstance(child, dict))
    return flat


def _verify_responsive_screen(
    screen: dict[str, Any],
    issues: list[AssistantVerificationIssue],
    *,
    project_type: str,
) -> None:
    screen_id = str(screen.get("id") or "")
    nodes = screen.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        issues.append(
            AssistantVerificationIssue(
                code="assistant-screen-empty",
                message="A generated screen has no visible content.",
                stage="responsive",
                screen_id=screen_id,
            )
        )
        return
    for viewport, width, height in _VIEWPORTS:
        effective = _effective_node_geometries(nodes, viewport)
        for node, geometry in effective:
            if (
                geometry["x"] < 0
                or geometry["y"] < 0
                or geometry["x"] + geometry["w"] > width + 0.01
                or (project_type != "website" and geometry["y"] + geometry["h"] > height + 0.01)
            ):
                issues.append(
                    AssistantVerificationIssue(
                        code="assistant-responsive-overflow",
                        message=(
                            f"Component extends outside the {viewport} viewport ({width}x{height})."
                        ),
                        stage="responsive",
                        viewport=viewport,
                        screen_id=screen_id,
                        component_id=str(node.get("id") or ""),
                    )
                )
        _verify_layout_intent(
            nodes,
            viewport=viewport,
            viewport_width=width,
            viewport_height=height,
            screen_id=screen_id,
            issues=issues,
        )
        if viewport != "mobile" and not any(
            isinstance(node, dict) and _has_breakpoint_design(node, viewport) for node in nodes
        ):
            issues.append(
                AssistantVerificationIssue(
                    code="assistant-responsive-breakpoint-missing",
                    message=f"The screen has no intentional {viewport} layout.",
                    stage="responsive",
                    viewport=viewport,
                    screen_id=screen_id,
                )
            )


def _verify_navigation(screens: list[Any], issues: list[AssistantVerificationIssue]) -> None:
    screen_ids = {
        str(screen.get("id"))
        for screen in screens
        if isinstance(screen, dict) and isinstance(screen.get("id"), str)
    }
    home = next(
        (screen for screen in screens if isinstance(screen, dict) and screen.get("path") == "/"),
        None,
    )
    if len(screen_ids) <= 1:
        return
    if home is None:
        issues.append(
            AssistantVerificationIssue(
                code="assistant-home-route-missing",
                message="A multi-screen app requires a home route.",
                stage="navigation",
            )
        )
        return
    outgoing: dict[str, set[str]] = {screen_id: set() for screen_id in screen_ids}
    for screen in screens:
        if not isinstance(screen, dict):
            continue
        source = str(screen.get("id") or "")
        for graph in screen.get("logicGraphs", []):
            if not isinstance(graph, dict):
                continue
            for node in graph.get("nodes", []):
                if not isinstance(node, dict):
                    continue
                payload = node.get("payload")
                if not isinstance(payload, dict) or payload.get("type") != "navigate":
                    continue
                target = payload.get("targetScreenId")
                if isinstance(target, str) and target in screen_ids:
                    outgoing.setdefault(source, set()).add(target)
    reachable: set[str] = set()
    pending = [str(home.get("id") or "")]
    while pending:
        current = pending.pop()
        if current in reachable:
            continue
        reachable.add(current)
        pending.extend(outgoing.get(current, set()) - reachable)
    for screen_id in sorted(screen_ids - reachable):
        issues.append(
            AssistantVerificationIssue(
                code="assistant-screen-unreachable",
                message="A generated screen cannot be reached from the home screen.",
                stage="navigation",
                screen_id=screen_id,
            )
        )


def _verify_workflows(screen: dict[str, Any], issues: list[AssistantVerificationIssue]) -> None:
    screen_id = str(screen.get("id") or "")
    graph_ids = {
        graph.get("id")
        for graph in screen.get("logicGraphs", [])
        if isinstance(graph, dict) and isinstance(graph.get("id"), str)
    }
    for behavior in screen.get("behaviors", []):
        if not isinstance(behavior, dict):
            continue
        if behavior.get("graphId") not in graph_ids:
            issues.append(
                AssistantVerificationIssue(
                    code="assistant-workflow-missing",
                    message="A generated interaction references a missing workflow.",
                    stage="workflows",
                    screen_id=screen_id,
                    component_id=str(behavior.get("targetNodeId") or ""),
                )
            )
    for graph in screen.get("logicGraphs", []):
        if not isinstance(graph, dict):
            continue
        nodes = [node for node in graph.get("nodes", []) if isinstance(node, dict)]
        trigger_ids = {
            str(node.get("id"))
            for node in nodes
            if node.get("kind") == "trigger" and isinstance(node.get("id"), str)
        }
        if len(trigger_ids) != 1:
            issues.append(
                AssistantVerificationIssue(
                    code="assistant-workflow-trigger-invalid",
                    message="A generated workflow does not have exactly one trigger.",
                    stage="workflows",
                    screen_id=screen_id,
                )
            )
            continue
        outgoing: dict[str, set[str]] = {}
        resource_parents: dict[str, set[str]] = {}
        edges = [edge for edge in graph.get("edges", []) if isinstance(edge, dict)]
        for edge in edges:
            source = edge.get("fromNodeId")
            target = edge.get("toNodeId")
            if not isinstance(source, str) or not isinstance(target, str):
                continue
            if edge.get("kind") == "resource":
                resource_parents.setdefault(target, set()).add(source)
                continue
            if edge.get("toPort", "in") != "in":
                continue
            outgoing.setdefault(source, set()).add(target)
        reachable: set[str] = set()
        pending = list(trigger_ids)
        while pending:
            current = pending.pop()
            if current in reachable:
                continue
            reachable.add(current)
            pending.extend(outgoing.get(current, set()) - reachable)
        # Resource-only nodes are attached to a consuming step rather than executed
        # in control flow, so they are reachable when their consumer is reachable.
        changed = True
        while changed:
            changed = False
            for target, parents in resource_parents.items():
                if target in reachable:
                    for parent in parents:
                        if parent not in reachable:
                            reachable.add(parent)
                            changed = True
        _verify_rag_resources(screen_id, nodes, edges, issues)
        unreachable = [
            str(node.get("id"))
            for node in nodes
            if isinstance(node.get("id"), str) and node.get("id") not in reachable
        ]
        if unreachable:
            issues.append(
                AssistantVerificationIssue(
                    code="assistant-workflow-node-unreachable",
                    message="A generated workflow contains steps that cannot run from its trigger.",
                    stage="workflows",
                    screen_id=screen_id,
                )
            )


def _verify_rag_resources(
    screen_id: str,
    nodes: list[dict[str, Any]],
    edges: list[dict[str, Any]],
    issues: list[AssistantVerificationIssue],
) -> None:
    """Guard the compiled RAG topology against missing attached resources."""
    attached: dict[str, set[str]] = {}
    for edge in edges:
        if edge.get("kind") != "resource":
            continue
        target = edge.get("toNodeId")
        port = edge.get("toPort")
        if isinstance(target, str) and isinstance(port, str):
            attached.setdefault(target, set()).add(port)
    profile_actions = {
        "embedding-generate",
        "chat-model",
        "vector-store",
        "rerank",
        "memory",
    }
    for node in nodes:
        payload = node.get("payload")
        if not isinstance(payload, dict):
            continue
        action_type = payload.get("type")
        node_id = str(node.get("id") or "")
        required_ports: set[str] = set()
        if action_type == "vector-store":
            operation = payload.get("operation")
            required_ports = (
                {"documents", "embeddings"} if operation == "upsert" else {"embeddings"}
            )
        elif action_type == "document-load" and payload.get("source") == "file-reference":
            required_ports = {"text-splitter"}
        elif action_type == "ai-agent":
            required_ports = {"chat-model", "tool", "prompt-template"}
        for port in sorted(required_ports - attached.get(node_id, set())):
            issues.append(
                AssistantVerificationIssue(
                    code="assistant-rag-resource-missing",
                    message=f"A {action_type} action is missing its attached '{port}' resource.",
                    stage="workflows",
                    screen_id=screen_id,
                    component_id=node_id,
                )
            )
        profile_id = payload.get("connectionProfileId")
        if (
            action_type in profile_actions
            and isinstance(profile_id, str)
            and not profile_id.strip()
        ):
            issues.append(
                AssistantVerificationIssue(
                    code="assistant-rag-profile-missing",
                    message=f"A {action_type} action has no explicitly selected profile.",
                    stage="workflows",
                    screen_id=screen_id,
                    component_id=node_id,
                )
            )


def _geometry_at(node: dict[str, Any], viewport: ViewportId) -> dict[str, float]:
    geometry = {name: float(node.get(name, 0)) for name in ("x", "y", "w", "h")}
    responsive = node.get("responsive")
    if not isinstance(responsive, dict) or viewport == "mobile":
        return geometry
    for breakpoint in ("tablet", "desktop"):
        override = responsive.get(breakpoint)
        if isinstance(override, dict):
            for name in geometry:
                value = override.get(name)
                if isinstance(value, int | float):
                    geometry[name] = float(value)
        if breakpoint == viewport:
            break
    return geometry


def _effective_node_geometries(
    nodes: list[Any],
    viewport: ViewportId,
) -> list[tuple[dict[str, Any], dict[str, float]]]:
    """Resolve nested linear-layout geometry using the renderer's alignment rules."""
    result: list[tuple[dict[str, Any], dict[str, float]]] = []

    def visit(node: dict[str, Any], geometry: dict[str, float]) -> None:
        if _hidden_at(node, viewport):
            return
        result.append((node, geometry))
        children = node.get("children")
        if not isinstance(children, list) or node.get("type") == "listview":
            return
        valid_children = [child for child in children if isinstance(child, dict)]
        if node.get("type") not in {"column", "row"}:
            for child in valid_children:
                child_geometry = _geometry_at(child, viewport)
                visit(
                    child,
                    {
                        **child_geometry,
                        "x": geometry["x"] + child_geometry["x"],
                        "y": geometry["y"] + child_geometry["y"],
                    },
                )
            return

        props_value = node.get("props")
        props: dict[str, Any] = props_value if isinstance(props_value, dict) else {}
        top, right, bottom, left = _padding_edges(props.get("padding"))
        gap = float(props.get("gap", 0))
        is_row = node.get("type") == "row"
        child_geometries = [_geometry_at(child, viewport) for child in valid_children]
        main_sizes = [item["w" if is_row else "h"] for item in child_geometries]
        available_main = geometry["w" if is_row else "h"] - (
            left + right if is_row else top + bottom
        )
        total_main = sum(main_sizes) + max(0, len(main_sizes) - 1) * gap
        free = max(0.0, available_main - total_main)
        alignment = str(props.get("mainAxisAlignment") or "start")
        offset, distributed_gap = _main_axis_distribution(alignment, free, gap, len(main_sizes))
        cursor = (left if is_row else top) + offset
        cross_alignment = str(props.get("crossAxisAlignment") or "stretch")
        available_cross = geometry["h" if is_row else "w"] - (
            top + bottom if is_row else left + right
        )
        for child, child_geometry in zip(valid_children, child_geometries, strict=True):
            cross_size = child_geometry["h" if is_row else "w"]
            if cross_alignment == "stretch":
                cross_size = max(0.0, available_cross)
                cross_offset = 0.0
            elif cross_alignment == "center":
                cross_offset = max(0.0, (available_cross - cross_size) / 2)
            elif cross_alignment == "end":
                cross_offset = max(0.0, available_cross - cross_size)
            else:
                cross_offset = 0.0
            if is_row:
                resolved = {
                    "x": geometry["x"] + cursor,
                    "y": geometry["y"] + top + cross_offset,
                    "w": child_geometry["w"],
                    "h": cross_size,
                }
            else:
                resolved = {
                    "x": geometry["x"] + left + cross_offset,
                    "y": geometry["y"] + cursor,
                    "w": cross_size,
                    "h": child_geometry["h"],
                }
            visit(child, resolved)
            cursor += child_geometry["w" if is_row else "h"] + distributed_gap

    for candidate in nodes:
        if isinstance(candidate, dict):
            visit(candidate, _geometry_at(candidate, viewport))
    return result


def _padding_edges(value: Any) -> tuple[float, float, float, float]:
    if isinstance(value, int | float):
        amount = float(value)
        return amount, amount, amount, amount
    if not isinstance(value, dict):
        return 0.0, 0.0, 0.0, 0.0
    return tuple(float(value.get(name, 0)) for name in ("top", "right", "bottom", "left"))  # type: ignore[return-value]


def _main_axis_distribution(
    alignment: str,
    free: float,
    base_gap: float,
    count: int,
) -> tuple[float, float]:
    if alignment == "center":
        return free / 2, base_gap
    if alignment == "end":
        return free, base_gap
    if alignment == "space-between" and count > 1:
        return 0.0, base_gap + (free / (count - 1))
    if alignment == "space-around" and count:
        extra = free / count
        return extra / 2, base_gap + extra
    if alignment == "space-evenly" and count:
        extra = free / (count + 1)
        return extra, base_gap + extra
    return 0.0, base_gap


def _verify_layout_intent(
    nodes: list[Any],
    *,
    viewport: ViewportId,
    viewport_width: int,
    viewport_height: int,
    screen_id: str,
    issues: list[AssistantVerificationIssue],
) -> None:
    for node in nodes:
        if not isinstance(node, dict):
            continue
        marker = str(node.get("name") or "")
        if not marker.startswith("Assistant layout ["):
            continue
        geometry = _geometry_at(node, viewport)
        if "h:center" in marker:
            center = geometry["x"] + (geometry["w"] / 2)
            if abs(center - (viewport_width / 2)) > 1:
                issues.append(
                    AssistantVerificationIssue(
                        code="assistant-layout-not-centered",
                        message=f"The authored layout is not horizontally centered at {viewport}.",
                        stage="responsive",
                        viewport=viewport,
                        screen_id=screen_id,
                        component_id=str(node.get("id") or ""),
                    )
                )
        if "v:center" in marker and geometry["h"] <= viewport_height - 48:
            center = geometry["y"] + (geometry["h"] / 2)
            if abs(center - (viewport_height / 2)) > 1:
                issues.append(
                    AssistantVerificationIssue(
                        code="assistant-layout-not-vertically-centered",
                        message=f"The authored layout is not vertically centered at {viewport}.",
                        stage="responsive",
                        viewport=viewport,
                        screen_id=screen_id,
                        component_id=str(node.get("id") or ""),
                    )
                )
        if "surface:plain" not in marker:
            appearance = node.get("appearance")
            if not isinstance(appearance, dict) or appearance.get("borderStyle") != "solid":
                issues.append(
                    AssistantVerificationIssue(
                        code="assistant-layout-surface-missing",
                        message="The requested layout surface is missing its deterministic border.",
                        stage="responsive",
                        viewport=viewport,
                        screen_id=screen_id,
                        component_id=str(node.get("id") or ""),
                    )
                )


def _hidden_at(node: dict[str, Any], viewport: ViewportId) -> bool:
    hidden = bool(node.get("isHidden", False))
    responsive = node.get("responsive")
    if not isinstance(responsive, dict) or viewport == "mobile":
        return hidden
    for breakpoint in ("tablet", "desktop"):
        override = responsive.get(breakpoint)
        if isinstance(override, dict) and isinstance(override.get("isHidden"), bool):
            hidden = override["isHidden"]
        if breakpoint == viewport:
            break
    return hidden


def _has_breakpoint_design(node: dict[str, Any], viewport: ViewportId) -> bool:
    responsive = node.get("responsive")
    if not isinstance(responsive, dict):
        return False
    override = responsive.get(viewport)
    return isinstance(override, dict) and any(
        name in override for name in ("x", "y", "w", "h", "isHidden")
    )
