"""Semantic validation for generated-app manifests.

Pydantic validates the wire shape; this module validates meaning: identifier
uniqueness, cross-references, route parameters, graph topology, component
hierarchy, layout/project agreement, and security-sensitive values. All errors
are collected and returned without echoing submitted values.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, cast

from app.application.contracts.generated_app import (
    ActionNode,
    AddLocalListItemPayload,
    AiAgentPayload,
    Appearance,
    CameraNode,
    ChangeTextPayload,
    ChartNode,
    ChartStaticDataSource,
    ChatInputPayload,
    ChatMessagePayload,
    ChatModelPayload,
    ChatNode,
    ChatOutputPayload,
    CheckboxNode,
    CollectionListViewSource,
    ColumnNode,
    ComponentBinding,
    ComponentExpression,
    ComponentNode,
    ConditionNode,
    ContainerNode,
    CvEnrollPayload,
    CvLivenessPayload,
    CvVerifyPayload,
    DataCollection,
    DataField,
    DeleteRecordPayload,
    DividerNode,
    DocumentLoadPayload,
    DocumentUploadPayload,
    DropdownNode,
    EmbeddingGeneratePayload,
    FileInputNode,
    GeneratedAppManifest,
    GeneratedItemFrame,
    GeneratedLayoutNode,
    GeneratedLayoutScreen,
    GeneratedRecordIdentity,
    GestureDetectorNode,
    GetRecordPayload,
    GetRecordsPayload,
    ImageNode,
    InputNode,
    InsertRecordPayload,
    ListItemExpression,
    ListViewNode,
    LiteralExpression,
    LlmGeneratePayload,
    LoadChartDataPayload,
    LoadListItemsPayload,
    LogicEdge,
    LogicGraph,
    MemoryPayload,
    NavigatePayload,
    NodeOutputExpression,
    Padding,
    ProgressNode,
    PromptTemplatePayload,
    QueryEmbeddingPayload,
    RadioNode,
    RagIndexPayload,
    RagQueryPayload,
    RagRemovePayload,
    RecordRouteParameter,
    RefreshCollectionPayload,
    RerankPayload,
    Responsive,
    RowNode,
    Screen,
    SendEmailPayload,
    SessionExpression,
    SetComponentValuePayload,
    SetThemePayload,
    SetVariablePayload,
    ShowMessagePayload,
    SliderNode,
    StaticFieldsListViewSource,
    StaticStringListViewSource,
    SwitchNode,
    TextNode,
    TextSplitPayload,
    TriggerNode,
    UpdateRecordPayload,
    ValueExpression,
    VariableExpression,
    VectorDeletePayload,
    VectorRetrievePayload,
    VectorStorePayload,
    VectorUpsertPayload,
)
from app.domain.errors import InvalidManifestError

_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$")
_ROUTE_PARAM_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")
_ROUTE_SEGMENT_PATTERN = re.compile(r"^[A-Za-z0-9._~-]+$")
_IDENTIFIER_KEY_PATTERN = re.compile(r"^[a-z][A-Za-z0-9]*$")
_EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_RESOURCE_PORTS = frozenset(
    {
        "documents",
        "text-splitter",
        "embeddings",
        "chat-model",
        "memory",
        "tool",
        "reranker",
        "prompt-template",
    }
)
_ASYNC_ACTION_TYPES = frozenset(
    {
        "get-records",
        "get-record",
        "load-chart-data",
        "load-list-items",
        "insert-record",
        "update-record",
        "delete-record",
        "send-email",
        "document-load",
        "document-upload",
        "embedding-generate",
        "vector-upsert",
        "vector-delete",
        "query-embedding",
        "vector-retrieve",
        "rerank",
        "llm-generate",
        "memory",
        "vector-store",
        "ai-agent",
        "cv-liveness",
        "cv-enroll",
        "cv-verify",
    }
)
_DATABASE_ACTION_TYPES = frozenset(
    {
        "get-records",
        "get-record",
        "insert-record",
        "update-record",
        "delete-record",
        "refresh-collection",
        "load-chart-data",
        "load-list-items",
    }
)
_RAG_ACTION_TYPES = frozenset(
    {
        "rag-index",
        "rag-query",
        "rag-remove",
        "document-load",
        "document-upload",
        "text-split",
        "embedding-generate",
        "vector-upsert",
        "vector-delete",
        "chat-input",
        "query-embedding",
        "vector-retrieve",
        "rerank",
        "prompt-template",
        "llm-generate",
        "chat-output",
        "memory",
        "vector-store",
        "chat-model",
        "ai-agent",
    }
)
_CV_ACTION_TYPES = frozenset({"cv-liveness", "cv-enroll", "cv-verify"})
_CAPABILITY_BINDINGS = {
    "authentication": ("backend", "auth.session"),
    "database": ("backend", "data.repository"),
    "email": ("backend", "email.delivery"),
    "rag": ("backend", "rag.knowledge-index"),
    "computer-vision": ("backend", "vision.biometrics"),
    "camera": ("browser", "browser.camera-permission"),
    "deployment": ("backend", "deployment.provider"),
}
_VALUE_COMPONENT_TYPES = (
    InputNode,
    CheckboxNode,
    SwitchNode,
    DropdownNode,
    SliderNode,
    RadioNode,
    ProgressNode,
    CameraNode,
    FileInputNode,
    ChatNode,
)
_CHILD_BEARING_TYPES = (ContainerNode, GestureDetectorNode, ColumnNode, RowNode, ListViewNode)
_UNSAFE_STYLE_MARKERS = ("javascript:", "vbscript:", "expression(", "url(", "<", ">", "\\")
_UNSAFE_MEDIA_PREFIXES = ("data:", "blob:", "javascript:", "vbscript:")
_UNSUPPORTED_CAPABILITIES = {
    "authentication": "Generated-app authentication is not part of the static export.",
    "computer-vision": "Computer Vision and biometric actions are not supported.",
    "email": "Server-side email delivery is not part of the static export.",
    "database": (
        "Collection records are excluded from the manifest, so "
        "collection-backed lists render empty states."
    ),
}


@dataclass(frozen=True, slots=True)
class ManifestLimits:
    max_screens: int
    max_routes: int
    max_nodes: int
    max_depth: int
    max_graphs: int
    max_logic_nodes: int
    max_edges: int


@dataclass(frozen=True, slots=True)
class ManifestValidationReport:
    warnings: tuple[str, ...]
    action_types: tuple[str, ...]
    capabilities: tuple[str, ...]
    collection_list_view_ids: tuple[str, ...]
    camera_node_ids: tuple[str, ...]
    has_logic: bool


@dataclass(frozen=True, slots=True)
class _ListContext:
    fields: frozenset[str]
    collection_id: str | None
    listview_id: str
    is_static: bool


class _Validator:
    def __init__(self, manifest: GeneratedAppManifest, limits: ManifestLimits) -> None:
        self.manifest = manifest
        self.limits = limits
        self.errors: list[dict[str, str]] = []
        self.warnings: list[str] = []
        self.action_types: set[str] = set()
        self.collection_list_view_ids: list[str] = []
        self.camera_node_ids: list[str] = []
        self.has_logic = False
        self.inferred_capabilities: set[str] = {"deployment"}

        self.collections: dict[str, DataCollection] = {}
        self.collection_fields: dict[str, set[str]] = {}
        self.collection_field_types: dict[str, dict[str, str]] = {}
        self.all_field_ids: set[str] = set()
        self.static_field_ids: set[str] = set()
        self.screens: dict[str, Screen] = {}
        self.screen_paths: set[str] = set()
        self.project_nodes: dict[str, ComponentNode] = {}
        self.node_screens: dict[str, str] = {}
        self.node_list_context: dict[str, _ListContext | None] = {}
        self.component_style_types: dict[str, str] = {}
        self.graphs: dict[str, LogicGraph] = {}
        self.graph_screens: dict[str, str] = {}
        self.logic_node_graphs: dict[str, str] = {}
        self.behavior_ids: set[str] = set()

    def error(self, path: str, message: str) -> None:
        self.errors.append({"path": path, "message": message})

    def finish(self) -> ManifestValidationReport:
        if self.errors:
            raise InvalidManifestError(
                details={
                    "issues": self.errors[:50],
                    "issueCount": len(self.errors),
                }
            )
        capabilities = tuple(
            sorted({requirement.capability for requirement in self.manifest.runtime.requirements})
        )
        for capability in capabilities:
            message = _UNSUPPORTED_CAPABILITIES.get(capability)
            if message is not None:
                self.warnings.append(message)
        return ManifestValidationReport(
            warnings=tuple(dict.fromkeys(self.warnings)),
            action_types=tuple(sorted(self.action_types)),
            capabilities=capabilities,
            collection_list_view_ids=tuple(self.collection_list_view_ids),
            camera_node_ids=tuple(self.camera_node_ids),
            has_logic=self.has_logic,
        )

    def validate(self) -> ManifestValidationReport:
        self._validate_envelope()
        self._collect_collections()
        self._collect_screens()
        self._collect_components()
        self._validate_component_references()
        self._validate_layout()
        self._validate_runtime_routes()
        self._validate_graphs()
        self._validate_runtime_requirements()
        return self.finish()

    # ------------------------------------------------------------------
    # Envelope and collections
    # ------------------------------------------------------------------

    def _validate_envelope(self) -> None:
        manifest = self.manifest
        if manifest.project.schemaVersion not in {13, 14}:
            self.error(
                "project.schemaVersion",
                "Only Project schema v13 or v14 is supported by manifest v2 export.",
            )
        if _differs(manifest.layout.layoutVersion, 2):
            self.error("layout.layoutVersion", "Only generated layout v2 is supported.")
        if _differs(manifest.appData.recordsIncluded, False):
            self.error(
                "appData.recordsIncluded", "App records must not be included in manifest v2."
            )
        if _differs(manifest.security.secretsIncluded, False):
            self.error("security.secretsIncluded", "Secrets must not be included.")
        if _differs(manifest.security.rawMediaIncluded, False):
            self.error("security.rawMediaIncluded", "Raw media must not be included.")
        if _differs(manifest.security.biometricTemplatesIncluded, False):
            self.error(
                "security.biometricTemplatesIncluded",
                "Biometric templates must not be included.",
            )
        breakpoints = manifest.runtime.responsiveBreakpoints
        if _differs(breakpoints.tabletMinWidth, 768) or _differs(
            breakpoints.desktopMinWidth,
            1024,
        ):
            self.error(
                "runtime.responsiveBreakpoints",
                "Manifest v2 requires tablet 768px and desktop 1024px breakpoints.",
            )
        if not manifest.project.id:
            self.error("project.id", "Project id is required.")
        if len(manifest.project.screens) > self.limits.max_screens:
            self.error(
                "project.screens",
                f"Project exceeds the {self.limits.max_screens} screen export limit.",
            )
        design_system = manifest.project.designSystem
        if design_system is not None:
            for palette_name, palette in (
                ("colors", design_system.colors),
                ("darkColors", design_system.darkColors),
            ):
                for field_name, color in palette.model_dump(mode="python").items():
                    self._validate_css_value(
                        color,
                        f"project.designSystem.{palette_name}.{field_name}",
                    )
            for font_name, font_family in design_system.typography.model_dump(
                mode="python"
            ).items():
                self._validate_css_value(
                    font_family,
                    f"project.designSystem.typography.{font_name}",
                )
            for index, style in enumerate(design_system.styles):
                style_path = f"project.designSystem.styles[{index}]"
                if style.id in self.component_style_types:
                    self.error(f"{style_path}.id", "Reusable style ids must be unique.")
                    continue
                self.component_style_types[style.id] = style.componentType
                self._validate_appearance(style.appearance, style_path)

    def _collect_collections(self) -> None:
        database = self.manifest.appData.database
        if database is not None or self.manifest.appData.collections:
            self.inferred_capabilities.add("database")
        if database is not None and database.projectId != self.manifest.project.id:
            self.error("appData.database.projectId", "Database does not belong to this project.")
        for index, collection in enumerate(self.manifest.appData.collections):
            path = f"appData.collections[{index}]"
            if collection.id in self.collections:
                self.error(f"{path}.id", "Collection id must be unique.")
                continue
            self.collections[collection.id] = collection
            if collection.projectId != self.manifest.project.id:
                self.error(f"{path}.projectId", "Collection does not belong to this project.")
            if database is not None and collection.databaseId != database.id:
                self.error(
                    f"{path}.databaseId", "Collection does not belong to the manifest database."
                )
            self._collect_collection_fields(collection, path)

    def _collect_collection_fields(self, collection: DataCollection, path: str) -> None:
        field_keys: set[str] = set()
        field_ids: set[str] = set()
        field_types: dict[str, str] = {}
        for field_index, field in enumerate(collection.fields):
            field_path = f"{path}.fields[{field_index}]"
            if field.id in self.all_field_ids:
                self.error(f"{field_path}.id", "Field id must be unique across the project.")
            self.all_field_ids.add(field.id)
            field_ids.add(field.id)
            field_types[field.id] = field.type
            if field.key in field_keys:
                self.error(f"{field_path}.key", "Field key must be unique within a collection.")
            field_keys.add(field.key)
            self._validate_field(field, field_path)
        self.collection_fields[collection.id] = field_ids
        self.collection_field_types[collection.id] = field_types
        if collection.identifier is not None:
            identifier = collection.identifier
            if not _IDENTIFIER_KEY_PATTERN.match(identifier.key):
                self.error(
                    f"{path}.identifier.key",
                    "Record identifier keys must start lowercase and use letters/digits.",
                )
            if identifier.key in field_keys:
                self.error(
                    f"{path}.identifier.key",
                    "Record identifier key must not collide with a collection field key.",
                )

    def _validate_field(self, field: DataField, path: str) -> None:
        if not _ID_PATTERN.match(field.id):
            self.error(f"{path}.id", "Field id contains unsupported characters.")
        if not _IDENTIFIER_KEY_PATTERN.match(field.key):
            self.error(f"{path}.key", "Field keys must start lowercase and use letters/digits.")

    # ------------------------------------------------------------------
    # Screens and components
    # ------------------------------------------------------------------

    def _collect_screens(self) -> None:
        for index, screen in enumerate(self.manifest.project.screens):
            path = f"project.screens[{index}]"
            if screen.id in self.screens:
                self.error(f"{path}.id", "Screen id must be unique.")
                continue
            self.screens[screen.id] = screen
            self._validate_path(screen, path)
            self._validate_appearance(screen.appearance, path)

    def _validate_path(self, screen: Screen, path: str) -> None:
        route_path = screen.path or "/"
        if route_path in self.screen_paths:
            self.error(f"{path}.path", "Screen paths must be unique.")
        self.screen_paths.add(route_path)
        if not route_path.startswith("/"):
            self.error(f"{path}.path", "Screen paths must start with '/'.")
            return
        if route_path != "/" and (route_path.endswith("/") or "//" in route_path):
            self.error(f"{path}.path", "Screen paths must not contain empty segments.")
        if any(marker in route_path for marker in ("?", "#", "\\", "..")):
            self.error(
                f"{path}.path", "Screen paths must not contain queries, fragments, or traversal."
            )
        if any(character.isspace() for character in route_path):
            self.error(f"{path}.path", "Screen paths must not contain whitespace.")
        path_parameters = _path_parameters(route_path)
        declared = screen.routeParameters or []
        declared_names = [parameter.name for parameter in declared]
        if path_parameters != declared_names:
            self.error(
                f"{path}.routeParameters",
                "Route parameters must exactly match the :parameters in the screen path.",
            )
        if len(set(declared_names)) != len(declared_names):
            self.error(f"{path}.routeParameters", "Route parameter names must be unique.")
        for parameter_index, parameter in enumerate(declared):
            self._validate_route_parameter(
                parameter,
                f"{path}.routeParameters[{parameter_index}]",
            )

    def _validate_route_parameter(self, parameter: RecordRouteParameter, path: str) -> None:
        if not _ROUTE_PARAM_PATTERN.match(parameter.name):
            self.error(f"{path}.name", "Route parameter names must be valid identifiers.")
        collection = self.collections.get(parameter.source.collectionId)
        if collection is None:
            self.error(f"{path}.source.collectionId", "Route parameter collection was not found.")
            return
        if collection.identifier is None:
            self.error(
                f"{path}.source.collectionId",
                "Route parameters require a collection record identifier.",
            )
            return
        if collection.identifier.key != parameter.source.identifierKey:
            self.error(
                f"{path}.source.identifierKey",
                "Route parameter identifier key does not match the collection identifier.",
            )

    def _collect_components(self) -> None:
        total = 0
        for screen in self.manifest.project.screens:
            for node in screen.nodes:
                total = self._collect_node(node, screen.id, 1, None, total)

    def _collect_node(
        self,
        node: ComponentNode,
        screen_id: str,
        depth: int,
        list_context: _ListContext | None,
        total: int,
    ) -> int:
        total += 1
        path = f"component:{node.id}"
        if node.id in self.project_nodes:
            self.error(path, "Component id must be unique across the project.")
            return total
        self.project_nodes[node.id] = node
        self.node_screens[node.id] = screen_id
        self.node_list_context[node.id] = list_context
        if depth > self.limits.max_depth:
            self.error(path, f"Component nesting exceeds the {self.limits.max_depth} level limit.")
            return total
        if total > self.limits.max_nodes:
            self.error(path, f"Project exceeds the {self.limits.max_nodes} component limit.")
            return total
        self._validate_geometry(node, path)
        self._validate_appearance(node.appearance, path)
        self._validate_responsive(node, path)
        if node.styleId is not None:
            style_type = self.component_style_types.get(node.styleId)
            if style_type is None:
                self.error(f"{path}.styleId", "Reusable component style was not found.")
            elif style_type != node.type:
                self.error(
                    f"{path}.styleId",
                    "Reusable component style type must match the component type.",
                )
        if isinstance(node, ImageNode):
            self._validate_image(node, path)
        if isinstance(node, TextNode) and node.props.dataBinding is not None:
            self._validate_field_reference(
                node.props.dataBinding.fieldId,
                list_context,
                f"{path}.props.dataBinding.fieldId",
            )
        if isinstance(node, DividerNode):
            self._validate_css_value(node.props.color, f"{path}.props.color")
        if isinstance(node, CameraNode):
            self.camera_node_ids.append(node.id)
            self.inferred_capabilities.add("camera")
        if isinstance(node, ChartNode):
            self._validate_chart(node, path)

        child_context = list_context
        if isinstance(node, ListViewNode):
            for name in (
                "itemAppearance",
                "itemSelectedAppearance",
                "itemPressedAppearance",
                "emptyStateAppearance",
            ):
                self._validate_appearance(getattr(node.props, name), f"{path}.props.{name}")
            self._validate_css_value(node.props.dividerColor, f"{path}.props.dividerColor")
            source_context = self._validate_list_view_source(node, path)
            if source_context is not None:
                child_context = source_context
                if source_context.collection_id is not None:
                    self.collection_list_view_ids.append(node.id)
                    self.inferred_capabilities.add("database")

        if isinstance(node, _CHILD_BEARING_TYPES):
            for child in node.children:
                total = self._collect_node(child, screen_id, depth + 1, child_context, total)
        return total

    def _validate_geometry(self, node: ComponentNode, path: str) -> None:
        for field_name in ("x", "y", "w", "h"):
            value = getattr(node, field_name)
            if not math.isfinite(value):
                self.error(f"{path}.{field_name}", "Geometry values must be finite.")
        if node.w <= 0 or node.h <= 0:
            self.error(path, "Component width and height must be positive.")

    def _validate_appearance(self, appearance: Appearance | None, path: str) -> None:
        if appearance is None:
            return
        for field_name in ("backgroundColor", "textColor", "borderColor"):
            value = getattr(appearance, field_name)
            self._validate_css_value(value, f"{path}.appearance.{field_name}")
        if appearance.borderSides is not None:
            for side_name in ("top", "right", "bottom", "left"):
                side = getattr(appearance.borderSides, side_name)
                if side is not None:
                    self._validate_css_value(
                        side.color,
                        f"{path}.appearance.borderSides.{side_name}.color",
                    )
        if appearance.dark is not None:
            for field_name in ("backgroundColor", "textColor", "borderColor"):
                self._validate_css_value(
                    getattr(appearance.dark, field_name),
                    f"{path}.appearance.dark.{field_name}",
                )
        for gradient_name, gradient in (
            ("gradient", appearance.gradient),
            ("dark.gradient", appearance.dark.gradient if appearance.dark else None),
        ):
            if gradient is not None:
                for index, stop in enumerate(gradient.stops):
                    self._validate_css_value(
                        stop.color,
                        f"{path}.appearance.{gradient_name}.stops[{index}].color",
                    )
        for shadows_name, shadows in (
            ("boxShadows", appearance.boxShadows),
            ("dark.boxShadows", appearance.dark.boxShadows if appearance.dark else None),
        ):
            for index, shadow in enumerate(shadows or []):
                self._validate_css_value(
                    shadow.color,
                    f"{path}.appearance.{shadows_name}[{index}].color",
                )

    def _validate_css_value(self, value: str | None, path: str) -> None:
        if value is None:
            return
        lowered = value.lower()
        if any(marker in lowered for marker in _UNSAFE_STYLE_MARKERS):
            self.error(path, "Appearance values contain unsupported CSS.")
        if any(ord(character) < 32 for character in value):
            self.error(path, "Appearance values must not contain control characters.")

    def _validate_responsive(self, node: ComponentNode, path: str) -> None:
        if node.responsive is None:
            return
        for breakpoint in ("tablet", "desktop"):
            override = getattr(node.responsive, breakpoint)
            if override is None:
                continue
            for field_name in ("x", "y", "w", "h"):
                value = getattr(override, field_name)
                if value is not None and not math.isfinite(value):
                    self.error(
                        f"{path}.responsive.{breakpoint}.{field_name}",
                        "Responsive geometry values must be finite.",
                    )
            if override.w is not None and override.w <= 0:
                self.error(
                    f"{path}.responsive.{breakpoint}.w", "Responsive width must be positive."
                )
            if override.h is not None and override.h <= 0:
                self.error(
                    f"{path}.responsive.{breakpoint}.h", "Responsive height must be positive."
                )
            self._validate_appearance(
                override.appearance,
                f"{path}.responsive.{breakpoint}",
            )

    def _validate_image(self, node: ImageNode, path: str) -> None:
        src = node.props.src.strip()
        if not src:
            return
        lowered = src.lower()
        if lowered.startswith(_UNSAFE_MEDIA_PREFIXES):
            self.error(
                f"{path}.props.src",
                "Inline or script media must not be included in a static export.",
            )
        if any(ord(character) < 32 for character in src):
            self.error(f"{path}.props.src", "Image sources must not contain control characters.")

    def _validate_chart(self, node: ChartNode, path: str) -> None:
        self._validate_static_chart(node.props.dataSource, path)

    def _validate_static_chart(self, source: ChartStaticDataSource, path: str) -> None:
        series_ids: set[str] = set()
        for index, series in enumerate(source.series):
            series_path = f"{path}.props.dataSource.series[{index}]"
            if series.id in series_ids:
                self.error(f"{series_path}.id", "Chart series ids must be unique.")
            series_ids.add(series.id)
            if len(series.values) != len(source.categories):
                self.error(
                    f"{series_path}.values",
                    "Each chart series needs one value per category.",
                )
            if any(not math.isfinite(value) for value in series.values):
                self.error(f"{series_path}.values", "Chart values must be finite numbers.")

    def _validate_list_view_source(
        self,
        node: ListViewNode,
        path: str,
    ) -> _ListContext | None:
        source = node.props.dataSource
        self._validate_padding(node.props.padding, f"{path}.props.padding")
        if isinstance(source, StaticStringListViewSource):
            return _ListContext(
                fields=frozenset({"value"}),
                collection_id=None,
                listview_id=node.id,
                is_static=True,
            )
        if isinstance(source, StaticFieldsListViewSource):
            field_ids = self._validate_static_fields(source, path)
            self.static_field_ids.update(field_ids)
            return _ListContext(
                fields=frozenset(field_ids),
                collection_id=None,
                listview_id=node.id,
                is_static=True,
            )
        self.error(
            f"{path}.props.dataSource",
            "ListView props must not bind directly to a collection; use Load List Items.",
        )
        collection = self.collections.get(source.collectionId)
        if collection is None:
            return None
        collection_fields = self.collection_fields.get(collection.id, set())
        self._validate_field_ids(
            source.displayFieldIds,
            collection_fields,
            f"{path}.props.dataSource.displayFieldIds",
        )
        if source.sortFieldId is not None:
            self._validate_field_ids(
                [source.sortFieldId],
                collection_fields,
                f"{path}.props.dataSource.sortFieldId",
            )
        if source.searchFieldId is not None:
            self._validate_field_ids(
                [source.searchFieldId],
                collection_fields,
                f"{path}.props.dataSource.searchFieldId",
            )
        return _ListContext(
            fields=frozenset(collection_fields),
            collection_id=collection.id,
            listview_id=node.id,
            is_static=False,
        )

    def _validate_static_fields(
        self,
        source: StaticFieldsListViewSource,
        path: str,
    ) -> set[str]:
        field_ids: set[str] = set()
        for field_index, field in enumerate(source.fields):
            field_path = f"{path}.props.dataSource.fields[{field_index}]"
            if field.id in field_ids:
                self.error(f"{field_path}.id", "Static ListView field ids must be unique.")
            field_ids.add(field.id)
        item_ids: set[str] = set()
        for item_index, item in enumerate(source.items):
            item_path = f"{path}.props.dataSource.items[{item_index}]"
            if item.id in item_ids:
                self.error(f"{item_path}.id", "Static ListView item ids must be unique.")
            item_ids.add(item.id)
            unknown_keys = set(item.values) - field_ids
            if unknown_keys:
                self.error(
                    f"{item_path}.values",
                    "Static item values reference fields that are not declared.",
                )
        return field_ids

    def _validate_field_ids(
        self,
        values: list[str],
        allowed: set[str],
        path: str,
    ) -> None:
        if len(set(values)) != len(values):
            self.error(path, "Field references must be unique.")
        for value in values:
            if value not in allowed:
                self.error(path, "Field reference was not found in the collection.")

    def _validate_padding(self, padding: Padding | float, path: str) -> None:
        if isinstance(padding, float):
            if not math.isfinite(padding) or padding < 0:
                self.error(path, "Padding must be a finite non-negative number.")
            return
        for field_name in ("top", "right", "bottom", "left"):
            value = getattr(padding, field_name)
            if not math.isfinite(value):
                self.error(f"{path}.{field_name}", "Padding must be finite.")

    def _validate_component_references(self) -> None:
        for node_id, node in self.project_nodes.items():
            path = f"component:{node_id}"
            context = self.node_list_context.get(node_id)
            for binding_index, binding in enumerate(node.bindings or []):
                self._validate_field_reference(
                    binding.value.fieldId,
                    context,
                    f"{path}.bindings[{binding_index}].value.fieldId",
                )
            if isinstance(node, ListViewNode):
                source = node.props.dataSource
                if (
                    isinstance(source, CollectionListViewSource)
                    and source.searchComponentId is not None
                ):
                    search_node = self.project_nodes.get(source.searchComponentId)
                    if search_node is None:
                        self.error(
                            f"{path}.props.dataSource.searchComponentId",
                            "Search component was not found.",
                        )
                    elif not isinstance(search_node, InputNode):
                        self.error(
                            f"{path}.props.dataSource.searchComponentId",
                            "Search component must be an input.",
                        )
                    elif self.node_screens.get(source.searchComponentId) != self.node_screens.get(
                        node_id
                    ):
                        self.error(
                            f"{path}.props.dataSource.searchComponentId",
                            "Search component must be on the same screen.",
                        )

    def _validate_field_reference(
        self,
        field_id: str,
        context: _ListContext | None,
        path: str,
    ) -> None:
        if field_id == "$id":
            return
        if context is not None and field_id in context.fields:
            return
        if context is None and field_id in self.all_field_ids:
            return
        if context is None and field_id in self.static_field_ids:
            return
        self.error(path, "List item binding field was not found in the enclosing ListView.")

    # ------------------------------------------------------------------
    # Layout and routes
    # ------------------------------------------------------------------

    def _validate_layout(self) -> None:
        layout = self.manifest.layout
        project_screens = self.manifest.project.screens
        if _model_value(layout.designSystem) != _model_value(self.manifest.project.designSystem):
            self.error("layout.designSystem", "Layout design system must match the project.")
        if len(layout.screens) != len(project_screens):
            self.error("layout.screens", "Layout screens must match project screens one-to-one.")
        seen_layout_ids: set[str] = set()
        for index, layout_screen in enumerate(layout.screens):
            path = f"layout.screens[{index}]"
            if index >= len(project_screens):
                continue
            screen = project_screens[index]
            if layout_screen.screenId != screen.id:
                self.error(
                    f"{path}.screenId", "Layout screen order and ids must match the project."
                )
            expected_path = screen.path or "/"
            if layout_screen.path != expected_path:
                self.error(f"{path}.path", "Layout path must match the project screen path.")
            if _layout_route_parameters(layout_screen) != _project_route_parameters(screen):
                self.error(
                    f"{path}.routeParameters", "Layout route parameters must match the project."
                )
            if _appearance_value(layout_screen.appearance) != _appearance_value(screen.appearance):
                self.error(f"{path}.appearance", "Layout screen appearance must match the project.")
            if layout_screen.viewportFill != screen.viewportFill:
                self.error(f"{path}.viewportFill", "Layout viewport fill must match the project.")
            if layout_screen.bottomAnchorNodeId != screen.bottomAnchorNodeId:
                self.error(
                    f"{path}.bottomAnchorNodeId", "Layout bottom anchor must match the project."
                )
            if len(layout_screen.nodes) != len(screen.nodes):
                self.error(f"{path}.nodes", "Layout nodes must match the project component tree.")
            for node_index, layout_node in enumerate(layout_screen.nodes):
                if node_index >= len(screen.nodes):
                    break
                self._compare_layout_node(
                    layout_node,
                    screen.nodes[node_index],
                    f"{path}.nodes[{node_index}]",
                    seen_layout_ids,
                )

    def _compare_layout_node(
        self,
        layout_node: GeneratedLayoutNode,
        project_node: ComponentNode,
        path: str,
        seen_ids: set[str],
    ) -> None:
        if layout_node.id in seen_ids:
            self.error(f"{path}.id", "Layout node id must be unique.")
        seen_ids.add(layout_node.id)
        if layout_node.id != project_node.id:
            self.error(f"{path}.id", "Layout node id must match the project node id.")
        if layout_node.type != project_node.type:
            self.error(f"{path}.type", "Layout node type must match the project node type.")
        for field_name in ("name", "isHidden", "isLocked", "styleId", "x", "y", "w", "h"):
            if getattr(layout_node, field_name) != getattr(project_node, field_name):
                self.error(f"{path}.{field_name}", "Layout value must match the project node.")
        if _appearance_value(layout_node.appearance) != _appearance_value(project_node.appearance):
            self.error(f"{path}.appearance", "Layout appearance must match the project node.")
        if _responsive_value(layout_node.responsive) != _responsive_value(project_node.responsive):
            self.error(
                f"{path}.responsive", "Layout responsive overrides must match the project node."
            )
        if _bindings_value(layout_node.bindings) != _bindings_value(project_node.bindings):
            self.error(f"{path}.bindings", "Layout bindings must match the project node.")
        project_props = project_node.props.model_dump(mode="json", exclude_none=True)
        if _normalize_json(layout_node.props) != project_props:
            self.error(f"{path}.props", "Layout props must match the project node props.")

        if isinstance(project_node, ListViewNode):
            if layout_node.children:
                self.error(f"{path}.children", "ListView layout nodes must use an itemFrame.")
            if layout_node.itemFrame is None:
                self.error(f"{path}.itemFrame", "ListView layout nodes require an itemFrame.")
            else:
                self._compare_item_frame(layout_node.itemFrame, project_node, path, seen_ids)
            return

        if isinstance(project_node, _CHILD_BEARING_TYPES):
            if layout_node.itemFrame is not None:
                self.error(f"{path}.itemFrame", "Only ListView nodes may declare an itemFrame.")
            if layout_node.children is None:
                self.error(f"{path}.children", "Child-bearing layout nodes require children.")
                return
            if len(layout_node.children) != len(project_node.children):
                self.error(
                    f"{path}.children", "Layout children must match the project component tree."
                )
            for child_index, child in enumerate(layout_node.children):
                if child_index >= len(project_node.children):
                    break
                self._compare_layout_node(
                    child,
                    project_node.children[child_index],
                    f"{path}.children[{child_index}]",
                    seen_ids,
                )
            return

        if layout_node.children or layout_node.itemFrame is not None:
            self.error(path, "Leaf layout nodes must not declare children or an itemFrame.")

    def _compare_item_frame(
        self,
        item_frame: GeneratedItemFrame,
        project_node: ListViewNode,
        path: str,
        seen_ids: set[str],
    ) -> None:
        frame_path = f"{path}.itemFrame"
        if item_frame.id in seen_ids:
            self.error(f"{frame_path}.id", "Item frame id must be unique.")
        seen_ids.add(item_frame.id)
        expected_id = f"{project_node.id}__item-frame"
        if item_frame.id != expected_id:
            self.error(f"{frame_path}.id", "Item frame id must be derived from the ListView id.")
        if _normalize_json(item_frame.padding) != _normalize_json(project_node.props.padding):
            self.error(
                f"{frame_path}.padding", "Item frame padding must match the ListView padding."
            )
        if item_frame.itemSpacing != (project_node.props.itemSpacing or 0):
            self.error(f"{frame_path}.itemSpacing", "Item frame spacing must match the ListView.")
        if item_frame.itemBorderRadius != (project_node.props.itemBorderRadius or 0):
            self.error(
                f"{frame_path}.itemBorderRadius", "Item frame radius must match the ListView."
            )
        if item_frame.showDividers != project_node.props.showDividers:
            self.error(f"{frame_path}.showDividers", "Item frame dividers must match the ListView.")
        expected_identity = self._expected_record_identity(project_node)
        if _record_identity_value(item_frame.recordIdentity) != expected_identity:
            self.error(
                f"{frame_path}.recordIdentity",
                "Item frame record identity must match the collection identifier.",
            )
        if len(item_frame.children) != len(project_node.children):
            self.error(
                f"{frame_path}.children", "Item frame children must match the ListView template."
            )
        for child_index, child in enumerate(item_frame.children):
            if child_index >= len(project_node.children):
                break
            self._compare_layout_node(
                child,
                project_node.children[child_index],
                f"{frame_path}.children[{child_index}]",
                seen_ids,
            )

    def _expected_record_identity(
        self,
        project_node: ListViewNode,
    ) -> tuple[str, str] | None:
        source = project_node.props.dataSource
        if not isinstance(source, CollectionListViewSource):
            return None
        collection = self.collections.get(source.collectionId)
        if collection is None or collection.identifier is None:
            return None
        return (collection.id, collection.identifier.key)

    def _validate_runtime_routes(self) -> None:
        routes = self.manifest.runtime.routes
        screens = self.manifest.project.screens
        if len(routes) != len(screens):
            self.error("runtime.routes", "Runtime routes must match project screens one-to-one.")
        if len(routes) > self.limits.max_routes:
            self.error(
                "runtime.routes", f"Project exceeds the {self.limits.max_routes} route limit."
            )
        seen_screen_ids: set[str] = set()
        seen_paths: set[str] = set()
        for index, route in enumerate(routes):
            path = f"runtime.routes[{index}]"
            if route.screenId in seen_screen_ids:
                self.error(f"{path}.screenId", "Runtime route screen ids must be unique.")
            seen_screen_ids.add(route.screenId)
            if route.path in seen_paths:
                self.error(f"{path}.path", "Runtime route paths must be unique.")
            seen_paths.add(route.path)
            if index >= len(screens):
                continue
            screen = screens[index]
            if route.screenId != screen.id:
                self.error(
                    f"{path}.screenId", "Runtime route order and ids must match the project."
                )
            if route.path != (screen.path or "/"):
                self.error(f"{path}.path", "Runtime route path must match the project screen path.")
            if _runtime_route_parameters(route) != _project_route_parameters(screen):
                self.error(f"{path}.parameters", "Runtime route parameters must match the project.")

    # ------------------------------------------------------------------
    # Logic graphs
    # ------------------------------------------------------------------

    def _validate_graphs(self) -> None:
        total_graphs = 0
        for screen in self.manifest.project.screens:
            screen_node_ids = _flatten_project_node_ids(screen.nodes)
            behavior_ids: set[str] = set()
            graph_ids: set[str] = set()
            for behavior in screen.behaviors:
                if behavior.id in self.behavior_ids:
                    self.error(f"screen:{screen.id}.behaviors", "Behavior id must be unique.")
                self.behavior_ids.add(behavior.id)
                behavior_ids.add(behavior.id)
                if behavior.graphId not in graph_ids:
                    # Graphs are collected below; defer the cross-reference check.
                    pass
                if behavior.targetNodeId not in screen_node_ids:
                    self.error(
                        f"screen:{screen.id}.behaviors.{behavior.id}.targetNodeId",
                        "Behavior target component was not found on the screen.",
                    )
            for graph in screen.logicGraphs:
                total_graphs += 1
                if graph.id in self.graphs:
                    self.error(f"screen:{screen.id}.logicGraphs", "Graph id must be unique.")
                    continue
                self.graphs[graph.id] = graph
                self.graph_screens[graph.id] = screen.id
                graph_ids.add(graph.id)
                self.has_logic = True
                if len(graph.nodes) > self.limits.max_logic_nodes:
                    self.error(
                        f"graph:{graph.id}.nodes",
                        f"Graph exceeds the {self.limits.max_logic_nodes} node limit.",
                    )
                if len(graph.edges) > self.limits.max_edges:
                    self.error(
                        f"graph:{graph.id}.edges",
                        f"Graph exceeds the {self.limits.max_edges} edge limit.",
                    )
                self._validate_graph(screen, graph, screen_node_ids)
            for behavior in screen.behaviors:
                if behavior.graphId not in graph_ids:
                    self.error(
                        f"screen:{screen.id}.behaviors.{behavior.id}.graphId",
                        "Behavior graph was not found on the screen.",
                    )
        if total_graphs > self.limits.max_graphs:
            self.error(
                "project.logicGraphs", f"Project exceeds the {self.limits.max_graphs} graph limit."
            )

    def _validate_runtime_requirements(self) -> None:
        declared: set[str] = set()
        known_sources = {
            self.manifest.project.id,
            *self.collections,
            *self.project_nodes,
            *self.graphs,
            *self.logic_node_graphs,
        }
        database = self.manifest.appData.database
        if database is not None:
            known_sources.add(database.id)
        for index, requirement in enumerate(self.manifest.runtime.requirements):
            path = f"runtime.requirements[{index}]"
            if requirement.capability in declared:
                self.error(f"{path}.capability", "Runtime capabilities must be unique.")
            declared.add(requirement.capability)
            expected_owner, expected_binding = _CAPABILITY_BINDINGS[requirement.capability]
            if requirement.configurationOwner != expected_owner:
                self.error(
                    f"{path}.configurationOwner",
                    "Runtime capability has an invalid configuration owner.",
                )
            if requirement.requiredBinding != expected_binding:
                self.error(
                    f"{path}.requiredBinding",
                    "Runtime capability has an invalid required binding.",
                )
            if not requirement.requiredBy:
                self.error(f"{path}.requiredBy", "Runtime capability requires at least one source.")
            if len(set(requirement.requiredBy)) != len(requirement.requiredBy):
                self.error(f"{path}.requiredBy", "Runtime capability sources must be unique.")
            if any(source not in known_sources for source in requirement.requiredBy):
                self.error(
                    f"{path}.requiredBy",
                    "Runtime capability references an unknown source.",
                )
        if declared != self.inferred_capabilities:
            self.error(
                "runtime.requirements",
                "Runtime capabilities must exactly match those inferred from the project.",
            )

    def _validate_graph(
        self,
        screen: Screen,
        graph: LogicGraph,
        screen_node_ids: set[str],
    ) -> None:
        graph_path = f"graph:{graph.id}"
        node_map: dict[str, TriggerNode | ConditionNode | ActionNode] = {}
        triggers: list[TriggerNode] = []
        for node in graph.nodes:
            if node.id in self.logic_node_graphs:
                self.error(f"{graph_path}.nodes.{node.id}", "Logic node id must be unique.")
                continue
            self.logic_node_graphs[node.id] = graph.id
            node_map[node.id] = node
            if isinstance(node, TriggerNode):
                triggers.append(node)
            elif isinstance(node, ConditionNode):
                self._validate_expression(node.left, graph, f"{graph_path}.nodes.{node.id}.left")
            elif isinstance(node, ActionNode):
                self.action_types.add(node.payload.type)
                self._infer_action_capabilities(node)
                self._validate_action_payload(
                    node.payload, graph, f"{graph_path}.nodes.{node.id}.payload"
                )
                for key, expression in (node.inputMappings or {}).items():
                    if not key.strip():
                        self.error(
                            f"{graph_path}.nodes.{node.id}.inputMappings",
                            "Input mapping keys must not be empty.",
                        )
                    self._validate_expression(
                        expression,
                        graph,
                        f"{graph_path}.nodes.{node.id}.inputMappings.{key}",
                    )
        if graph.sourceNodeId not in screen_node_ids:
            self.error(
                f"{graph_path}.sourceNodeId", "Graph source component was not found on the screen."
            )
        if len(triggers) != 1:
            self.error(f"{graph_path}.nodes", "A logic graph requires exactly one trigger node.")
        trigger = triggers[0] if len(triggers) == 1 else None
        for behavior in screen.behaviors:
            if behavior.graphId != graph.id:
                continue
            if trigger is not None and behavior.event != trigger.event:
                self.error(
                    f"screen:{screen.id}.behaviors.{behavior.id}.event",
                    "Behavior event must match the graph trigger event.",
                )
            if behavior.targetNodeId != graph.sourceNodeId:
                self.error(
                    f"screen:{screen.id}.behaviors.{behavior.id}.targetNodeId",
                    "Behavior target must match the graph source component.",
                )
        self._validate_edges(graph, node_map, trigger)

    def _infer_action_capabilities(self, node: ActionNode) -> None:
        action_type = node.payload.type
        if action_type in _DATABASE_ACTION_TYPES:
            self.inferred_capabilities.add("database")
        if (
            action_type == "navigate"
            and isinstance(node.payload, NavigatePayload)
            and node.payload.recordContext is not None
        ):
            self.inferred_capabilities.add("database")
        if action_type == "send-email":
            self.inferred_capabilities.add("email")
        if action_type in _RAG_ACTION_TYPES:
            self.inferred_capabilities.add("rag")
        if action_type in _CV_ACTION_TYPES:
            self.inferred_capabilities.add("computer-vision")

    def _validate_edges(
        self,
        graph: LogicGraph,
        node_map: dict[str, TriggerNode | ConditionNode | ActionNode],
        trigger: TriggerNode | None,
    ) -> None:
        graph_path = f"graph:{graph.id}"
        edge_ids: set[str] = set()
        incoming: dict[tuple[str, str], int] = {}
        outgoing: dict[tuple[str, str], int] = {}
        adjacency: dict[str, set[str]] = {node_id: set() for node_id in node_map}
        for edge_index, edge in enumerate(graph.edges):
            path = f"{graph_path}.edges[{edge_index}]"
            if edge.id is None:
                self.error(f"{path}.id", "Edge ids are required for manifest v2.")
            elif edge.id in edge_ids:
                self.error(f"{path}.id", "Edge id must be unique.")
            else:
                edge_ids.add(edge.id)
            if edge.fromNodeId not in node_map:
                self.error(f"{path}.fromNodeId", "Edge source node was not found in the graph.")
                continue
            if edge.toNodeId not in node_map:
                self.error(f"{path}.toNodeId", "Edge target node was not found in the graph.")
                continue
            if edge.fromNodeId == edge.toNodeId:
                self.error(path, "Self-referencing edges are not allowed.")
                continue
            from_port = edge.fromPort or "next"
            to_port = edge.toPort or "in"
            self._validate_edge_ports(edge, node_map, from_port, to_port, path)
            incoming_key = (edge.toNodeId, to_port)
            outgoing_key = (edge.fromNodeId, from_port)
            incoming[incoming_key] = incoming.get(incoming_key, 0) + 1
            outgoing[outgoing_key] = outgoing.get(outgoing_key, 0) + 1
            if incoming[incoming_key] > 1 and not (edge.kind == "resource" and to_port == "tool"):
                self.error(path, "A node input port accepts at most one incoming edge.")
            if outgoing[outgoing_key] > 1 and edge.kind != "resource":
                self.error(path, "A node output port accepts at most one outgoing edge.")
            adjacency.setdefault(edge.fromNodeId, set()).add(edge.toNodeId)
        if _has_cycle(adjacency):
            self.error(f"{graph_path}.edges", "Logic graphs must not contain cycles.")
        if trigger is not None:
            reachable = _reachable_from(trigger.id, adjacency)
            unreachable = sorted(set(node_map) - reachable)
            if unreachable:
                self.warnings.append(
                    f"Graph {graph.id} has {len(unreachable)} node(s) that are not "
                    "reachable from its trigger."
                )
        self._validate_node_output_order(graph, node_map, adjacency)

    def _validate_edge_ports(
        self,
        edge: LogicEdge,
        node_map: dict[str, TriggerNode | ConditionNode | ActionNode],
        from_port: str,
        to_port: str,
        path: str,
    ) -> None:
        from_node = node_map[edge.fromNodeId]
        to_node = node_map[edge.toNodeId]
        is_resource = from_port in _RESOURCE_PORTS or to_port in _RESOURCE_PORTS
        if is_resource:
            if edge.kind != "resource":
                self.error(path, "Resource ports require kind='resource'.")
            if from_port != to_port:
                self.error(path, "Resource edges must connect matching typed ports.")
            if not isinstance(from_node, ActionNode) or from_port not in _resource_outputs(
                from_node
            ):
                self.error(path, "Action does not expose the selected resource output.")
            if not isinstance(to_node, ActionNode) or to_port not in _resource_inputs(to_node):
                self.error(path, "Action does not accept the selected resource input.")
            return
        if edge.kind == "resource":
            self.error(path, "Control edges must not be marked as resource edges.")
        if to_port != "in":
            self.error(path, "Control edges must target the 'in' port.")
        if isinstance(to_node, TriggerNode):
            self.error(path, "Trigger nodes do not accept incoming edges.")
        if isinstance(from_node, TriggerNode) and from_port != "next":
            self.error(path, "Trigger nodes may only use the 'next' output port.")
        if isinstance(from_node, ConditionNode) and from_port not in {"true", "false"}:
            self.error(path, "Condition nodes may only use 'true' or 'false' output ports.")
        if isinstance(from_node, ActionNode):
            allowed = (
                {"success", "error"} if from_node.payload.type in _ASYNC_ACTION_TYPES else {"next"}
            )
            if from_port not in allowed:
                self.error(path, "Action output port does not match its execution type.")

    def _validate_node_output_order(
        self,
        graph: LogicGraph,
        node_map: dict[str, TriggerNode | ConditionNode | ActionNode],
        adjacency: dict[str, set[str]],
    ) -> None:
        for node in graph.nodes:
            if not isinstance(node, ActionNode):
                continue
            for mapping_index, expression in enumerate((node.inputMappings or {}).values()):
                if not isinstance(expression, NodeOutputExpression):
                    continue
                if expression.nodeId not in node_map:
                    self.error(
                        f"graph:{graph.id}.nodes.{node.id}.inputMappings[{mapping_index}]",
                        "Referenced node output was not found in the graph.",
                    )
                    continue
                if expression.nodeId == node.id:
                    self.error(
                        f"graph:{graph.id}.nodes.{node.id}.inputMappings[{mapping_index}]",
                        "A node cannot reference its own output.",
                    )
                    continue
                if node.id not in _reachable_from(expression.nodeId, adjacency):
                    self.error(
                        f"graph:{graph.id}.nodes.{node.id}.inputMappings[{mapping_index}]",
                        "Referenced node output must be upstream of the consuming node.",
                    )

    # ------------------------------------------------------------------
    # Actions and expressions
    # ------------------------------------------------------------------

    def _validate_action_payload(
        self,
        payload: Any,
        graph: LogicGraph,
        path: str,
    ) -> None:
        if isinstance(payload, ChangeTextPayload):
            target = self.project_nodes.get(payload.targetNodeId)
            if target is None:
                self.error(f"{path}.targetNodeId", "Target component was not found.")
            elif not isinstance(target, TextNode):
                self.error(f"{path}.targetNodeId", "Change Text requires a text component.")
            return
        if isinstance(payload, SetComponentValuePayload):
            target = self.project_nodes.get(payload.targetNodeId)
            if target is None:
                self.error(f"{path}.targetNodeId", "Target component was not found.")
            elif not isinstance(target, _VALUE_COMPONENT_TYPES):
                self.error(f"{path}.targetNodeId", "Target component does not accept a value.")
            return
        if isinstance(payload, AddLocalListItemPayload):
            target = self.project_nodes.get(payload.targetNodeId)
            if target is None:
                self.error(f"{path}.targetNodeId", "Target ListView was not found.")
            elif not isinstance(target, ListViewNode):
                self.error(f"{path}.targetNodeId", "Add Local List Item requires a ListView.")
            elif not isinstance(
                target.props.dataSource,
                (StaticStringListViewSource, StaticFieldsListViewSource),
            ):
                self.error(
                    f"{path}.targetNodeId", "Add Local List Item requires a static ListView."
                )
            else:
                self._validate_values_keys(
                    payload.values,
                    target,
                    f"{path}.values",
                )
            return
        if isinstance(payload, NavigatePayload):
            target_screen = self.screens.get(payload.targetScreenId)
            if target_screen is None:
                self.error(f"{path}.targetScreenId", "Target screen was not found.")
                return
            route_parameters = target_screen.routeParameters or []
            if payload.recordContext is not None:
                if payload.recordContext.collectionId not in self.collections:
                    self.error(f"{path}.recordContext.collectionId", "Collection was not found.")
                target_collections = {
                    parameter.source.collectionId for parameter in route_parameters
                }
                if (
                    target_collections
                    and payload.recordContext.collectionId not in target_collections
                ):
                    self.error(
                        f"{path}.recordContext.collectionId",
                        "Record context collection must match a target route parameter.",
                    )
            elif route_parameters:
                self.error(
                    f"{path}.recordContext",
                    "Navigation to a parameterized screen requires record context.",
                )
            return
        if isinstance(payload, GetRecordsPayload):
            self._require_collection(payload.collectionId, f"{path}.collectionId")
            return
        if isinstance(payload, GetRecordPayload):
            self._require_collection(payload.collectionId, f"{path}.collectionId")
            return
        if isinstance(payload, InsertRecordPayload):
            self._require_collection(payload.collectionId, f"{path}.collectionId")
            self._validate_record_values(payload.collectionId, payload.values, f"{path}.values")
            return
        if isinstance(payload, UpdateRecordPayload):
            self._require_collection(payload.collectionId, f"{path}.collectionId")
            self._validate_record_values(payload.collectionId, payload.values, f"{path}.values")
            return
        if isinstance(payload, DeleteRecordPayload):
            self._require_collection(payload.collectionId, f"{path}.collectionId")
            return
        if isinstance(payload, RefreshCollectionPayload):
            self._require_collection(payload.collectionId, f"{path}.collectionId")
            return
        if isinstance(payload, LoadChartDataPayload):
            target = self.project_nodes.get(payload.targetNodeId)
            if target is None:
                self.error(f"{path}.targetNodeId", "Target Chart was not found.")
            elif not isinstance(target, ChartNode):
                self.error(f"{path}.targetNodeId", "Load Chart Data requires a Chart target.")
            collection = self.collections.get(payload.collectionId)
            if collection is None:
                self.error(f"{path}.collectionId", "Collection was not found.")
                return
            field_types = self.collection_field_types.get(collection.id, {})
            if payload.categoryFieldId not in field_types:
                self.error(f"{path}.categoryFieldId", "Category field was not found.")
            series_ids: set[str] = set()
            value_field_ids: set[str] = set()
            for index, series in enumerate(payload.series):
                series_path = f"{path}.series[{index}]"
                if series.id in series_ids:
                    self.error(f"{series_path}.id", "Chart series ids must be unique.")
                series_ids.add(series.id)
                if series.valueFieldId in value_field_ids:
                    self.error(f"{series_path}.valueFieldId", "Chart value fields must be unique.")
                value_field_ids.add(series.valueFieldId)
                if series.valueFieldId not in field_types:
                    self.error(f"{series_path}.valueFieldId", "Value field was not found.")
                elif field_types[series.valueFieldId] != "number":
                    self.error(f"{series_path}.valueFieldId", "Chart value fields must be numeric.")
            return
        if isinstance(payload, LoadListItemsPayload):
            target = self.project_nodes.get(payload.targetNodeId)
            if target is None:
                self.error(f"{path}.targetNodeId", "Target ListView was not found.")
            elif not isinstance(target, ListViewNode):
                self.error(f"{path}.targetNodeId", "Load List Items requires a ListView target.")
            collection = self.collections.get(payload.collectionId)
            if collection is None:
                self.error(f"{path}.collectionId", "Collection was not found.")
                return
            field_types = self.collection_field_types.get(collection.id, {})
            for index, field in enumerate(payload.fields):
                if field.id not in field_types:
                    self.error(f"{path}.fields[{index}].id", "Field was not found.")
            for field_name in ("sortFieldId", "searchFieldId"):
                field_id = getattr(payload, field_name)
                if field_id is not None and field_id not in field_types:
                    self.error(f"{path}.{field_name}", "Query field was not found.")
            if payload.searchComponentId is not None:
                search_component = self.project_nodes.get(payload.searchComponentId)
                if search_component is None or not isinstance(search_component, InputNode):
                    self.error(f"{path}.searchComponentId", "Search component must be an input.")
            return
        if isinstance(payload, SendEmailPayload):
            if payload.to.strip() and not _EMAIL_PATTERN.match(payload.to.strip()):
                self.error(f"{path}.to", "Email recipient must be a valid address or blank.")
            return
        if isinstance(payload, DocumentLoadPayload):
            if payload.collectionId is not None:
                self._require_collection(payload.collectionId, f"{path}.collectionId")
                collection_fields = self.collection_fields.get(payload.collectionId, set())
                for field_name in ("contentFieldId", "titleFieldId", "documentIdFieldId"):
                    field_id = getattr(payload, field_name)
                    if field_id is not None and field_id not in collection_fields:
                        self.error(
                            f"{path}.{field_name}", "Referenced collection field was not found."
                        )
            if (
                payload.source == "collection"
                and payload.collectionId is not None
                and payload.contentFieldId is None
            ):
                self.error(
                    f"{path}.contentFieldId",
                    "A collection document source requires a content field.",
                )
            if payload.source == "url" and not payload.sourceReference.strip():
                self.error(
                    f"{path}.sourceReference", "A remote document source requires a reference."
                )
            return
        if isinstance(payload, DocumentUploadPayload):
            has_media_mapping = any(
                isinstance(candidate, ActionNode)
                and candidate.payload is payload
                and "mediaReference" in (candidate.inputMappings or {})
                for candidate in graph.nodes
            )
            if not payload.mediaReference.strip() and not has_media_mapping:
                self.error(
                    f"{path}.mediaReference",
                    "Document Upload requires a mapped File input value.",
                )
            return
        if isinstance(payload, TextSplitPayload):
            if payload.chunkOverlap >= payload.chunkSize:
                self.error(
                    f"{path}.chunkOverlap",
                    "Chunk overlap must be smaller than the chunk size.",
                )
            return
        if isinstance(payload, VectorStorePayload):
            if not payload.indexName.strip():
                self.error(f"{path}.indexName", "A vector store requires an index name.")
            if payload.operation == "delete" and not payload.documentId.strip():
                self.error(
                    f"{path}.documentId", "Deleting a vector document requires a document ID."
                )
            return
        if isinstance(payload, MemoryPayload):
            if payload.scope == "user":
                self.warnings.append(
                    "User-scoped conversation memory requires a signed-in application user."
                )
            return
        if isinstance(payload, AiAgentPayload):
            if not payload.instructions.strip():
                self.error(f"{path}.instructions", "AI Agent instructions are required.")
            return
        if isinstance(payload, ChatInputPayload):
            if payload.componentId is not None and payload.componentId not in self.project_nodes:
                self.error(f"{path}.componentId", "Chat input component was not found.")
            return
        if isinstance(payload, ChatOutputPayload):
            if payload.targetNodeId not in self.project_nodes:
                self.error(f"{path}.targetNodeId", "Chat output target component was not found.")
            if (
                payload.citationsNodeId is not None
                and payload.citationsNodeId not in self.project_nodes
            ):
                self.error(f"{path}.citationsNodeId", "Chat citations component was not found.")
            return
        if isinstance(payload, ChatMessagePayload):
            target = self.project_nodes.get(payload.targetNodeId)
            if not isinstance(target, ChatNode):
                self.error(f"{path}.targetNodeId", "Chat Message requires a Chat component target.")
            has_text_mapping = any(
                isinstance(candidate, ActionNode)
                and candidate.payload is payload
                and "text" in (candidate.inputMappings or {})
                for candidate in graph.nodes
            )
            if not payload.text.strip() and not has_text_mapping:
                self.error(f"{path}.text", "Chat Message requires text or a text mapping.")
            return
        # Remaining payloads need no further reference validation. Their Pydantic
        # contracts bound every field; browser-only actions do not execute here.
        if isinstance(
            payload,
            (
                ShowMessagePayload,
                SetThemePayload,
                SetVariablePayload,
                RagIndexPayload,
                RagQueryPayload,
                RagRemovePayload,
                EmbeddingGeneratePayload,
                VectorUpsertPayload,
                VectorDeletePayload,
                QueryEmbeddingPayload,
                VectorRetrievePayload,
                RerankPayload,
                PromptTemplatePayload,
                LlmGeneratePayload,
                ChatModelPayload,
                CvLivenessPayload,
                CvEnrollPayload,
                CvVerifyPayload,
            ),
        ):
            return

    def _require_collection(self, collection_id: str, path: str) -> None:
        if collection_id not in self.collections:
            self.error(path, "Collection was not found in the manifest.")

    def _validate_record_values(
        self,
        collection_id: str,
        values: dict[str, str],
        path: str,
    ) -> None:
        allowed = self.collection_fields.get(collection_id, set())
        for key in values:
            if key not in allowed:
                self.error(path, "Record values reference a field that is not in the collection.")

    def _validate_values_keys(
        self,
        values: dict[str, Any],
        target: ListViewNode,
        path: str,
    ) -> None:
        source = target.props.dataSource
        if isinstance(source, StaticStringListViewSource):
            allowed = {"value"}
        elif isinstance(source, StaticFieldsListViewSource):
            allowed = {field.id for field in source.fields}
        else:
            allowed = set()
        for key in values:
            if key not in allowed:
                self.error(path, "Local list item values reference a field that is not declared.")

    def _validate_expression(
        self,
        expression: ValueExpression,
        graph: LogicGraph,
        path: str,
    ) -> None:
        if isinstance(expression, ComponentExpression):
            target = self.project_nodes.get(expression.nodeId)
            if target is None:
                self.error(f"{path}.nodeId", "Expression component was not found.")
                return
            if expression.property == "text" and not isinstance(target, TextNode):
                self.error(f"{path}.property", "Text expressions require a text component.")
            if expression.property == "value" and not isinstance(target, _VALUE_COMPONENT_TYPES):
                self.error(
                    f"{path}.property", "Value expressions require a value-bearing component."
                )
            return
        if isinstance(expression, ListItemExpression):
            if (
                expression.fieldId != "$id"
                and expression.fieldId not in self.all_field_ids
                and expression.fieldId not in self.static_field_ids
            ):
                self.error(f"{path}.fieldId", "List item expression field was not found.")
            return
        if isinstance(expression, NodeOutputExpression):
            if expression.nodeId not in self.logic_node_graphs:
                self.error(f"{path}.nodeId", "Expression node was not found.")
            elif self.logic_node_graphs[expression.nodeId] != graph.id:
                self.error(f"{path}.nodeId", "Expression node belongs to a different graph.")
            return
        if isinstance(expression, SessionExpression):
            self.inferred_capabilities.add("authentication")
            self.warnings.append(
                "Session expressions are exported as metadata only; "
                "generated-app authentication is not available."
            )
            return
        if isinstance(expression, VariableExpression):
            if not expression.name.strip():
                self.error(f"{path}.name", "Variable names must not be empty.")
            return
        if isinstance(expression, LiteralExpression):
            return


def _resource_outputs(node: ActionNode) -> frozenset[str]:
    action_type = node.payload.type
    if action_type == "document-load":
        return frozenset({"documents"})
    if action_type == "text-split":
        return frozenset({"text-splitter"})
    if action_type == "embedding-generate":
        return frozenset({"embeddings"})
    if action_type == "chat-model":
        return frozenset({"chat-model"})
    if action_type == "memory":
        return frozenset({"memory"})
    if action_type == "rerank":
        return frozenset({"reranker"})
    if action_type == "prompt-template":
        return frozenset({"prompt-template"})
    if isinstance(node.payload, VectorStorePayload) and node.payload.operation == "retrieve-tool":
        return frozenset({"tool"})
    return frozenset()


def _resource_inputs(node: ActionNode) -> frozenset[str]:
    if node.payload.type == "document-load":
        return frozenset({"text-splitter"})
    if isinstance(node.payload, VectorStorePayload):
        if node.payload.operation == "upsert":
            return frozenset({"documents", "embeddings"})
        if node.payload.operation == "retrieve-tool":
            return frozenset({"embeddings", "reranker"})
    if node.payload.type == "ai-agent":
        return frozenset({"chat-model", "memory", "tool", "prompt-template"})
    return frozenset()


def _differs(value: object, expected: object) -> bool:
    """Compare runtime values without letting literal types hide checks from mypy."""
    return value != expected


def _path_parameters(path: str) -> list[str]:
    if path == "/":
        return []
    parameters: list[str] = []
    for segment in path.strip("/").split("/"):
        if segment.startswith(":"):
            parameters.append(segment[1:])
        elif not _ROUTE_SEGMENT_PATTERN.match(segment):
            parameters.append("")
    return parameters


def _project_route_parameters(screen: Screen) -> list[tuple[str, str, str]]:
    return [
        (parameter.name, parameter.source.collectionId, parameter.source.identifierKey)
        for parameter in (screen.routeParameters or [])
    ]


def _layout_route_parameters(screen: GeneratedLayoutScreen) -> list[tuple[str, str, str]]:
    return [
        (parameter.name, parameter.collectionId, parameter.identifierKey)
        for parameter in (screen.routeParameters or [])
    ]


def _runtime_route_parameters(route: Any) -> list[tuple[str, str, str]]:
    return [
        (parameter.name, parameter.collectionId, parameter.identifierKey)
        for parameter in (route.parameters or [])
    ]


def _appearance_value(appearance: Appearance | None) -> dict[str, Any] | None:
    if appearance is None:
        return None
    return appearance.model_dump(mode="json", exclude_none=True)


def _model_value(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    return cast(dict[str, Any], value.model_dump(mode="json", exclude_none=True))


def _responsive_value(responsive: Responsive | None) -> dict[str, Any] | None:
    if responsive is None:
        return None
    return responsive.model_dump(mode="json", exclude_none=True)


def _bindings_value(bindings: list[ComponentBinding] | None) -> list[dict[str, Any]] | None:
    if bindings is None:
        return None
    return [binding.model_dump(mode="json", exclude_none=True) for binding in bindings]


def _record_identity_value(identity: GeneratedRecordIdentity | None) -> tuple[str, str] | None:
    if identity is None:
        return None
    return (identity.collectionId, identity.key)


def _normalize_json(value: Any) -> Any:
    if isinstance(value, Padding):
        return value.model_dump(mode="json", exclude_none=True)
    if isinstance(value, dict):
        return {key: _normalize_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_normalize_json(item) for item in value]
    return value


def _flatten_project_node_ids(nodes: list[ComponentNode]) -> set[str]:
    result: set[str] = set()
    stack = list(nodes)
    while stack:
        node = stack.pop()
        result.add(node.id)
        if isinstance(node, _CHILD_BEARING_TYPES):
            stack.extend(node.children)
    return result


def _has_cycle(adjacency: dict[str, set[str]]) -> bool:
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node_id: str) -> bool:
        if node_id in visiting:
            return True
        if node_id in visited:
            return False
        visiting.add(node_id)
        for neighbour in adjacency.get(node_id, set()):
            if visit(neighbour):
                return True
        visiting.remove(node_id)
        visited.add(node_id)
        return False

    return any(visit(node_id) for node_id in adjacency)


def _reachable_from(start: str, adjacency: dict[str, set[str]]) -> set[str]:
    seen: set[str] = {start}
    stack = [start]
    while stack:
        current = stack.pop()
        for neighbour in adjacency.get(current, set()):
            if neighbour not in seen:
                seen.add(neighbour)
                stack.append(neighbour)
    return seen


def validate_manifest(
    manifest: GeneratedAppManifest,
    limits: ManifestLimits,
) -> ManifestValidationReport:
    return _Validator(manifest, limits).validate()
