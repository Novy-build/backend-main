"""Strict, versioned contracts for model-generated app blueprints.

The model never emits Project v13 or a generated-app manifest. It emits this
small semantic vocabulary; Novy resolves references, IDs, layout, and graph
topology deterministically.
"""

from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.application.contracts.generated_app import Appearance, AppIconName, InputTextStyle

KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
ROUTE_SEGMENT_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")
Key = Annotated[str, Field(pattern=KEY_PATTERN.pattern)]
RouteSegmentName = Annotated[str, Field(pattern=ROUTE_SEGMENT_PATTERN.pattern)]
ShortText = Annotated[str, Field(min_length=1, max_length=200)]
LongText = Annotated[str, Field(min_length=1, max_length=2_000)]


class BlueprintModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ComponentBase(BlueprintModel):
    key: Key
    name: ShortText | None = None


SurfaceTone = Literal["surface", "canvas", "surface-elevated", "transparent"]
ColorTone = Literal["border", "text", "text-muted", "primary", "transparent"]
RadiusTone = Literal["none", "small", "medium", "large", "pill"]


class BlueprintAppearance(BlueprintModel):
    """Token-only appearance selected from the compiled design system."""

    background: SurfaceTone | None = None
    text: ColorTone | None = None
    border: Literal["border", "none"] | None = None
    radius: RadiusTone | None = None


class TextComponent(ComponentBase):
    type: Literal["text"]
    text: LongText
    level: Literal["display", "title", "body"] = "body"
    lineClamp: int | None = Field(default=None, ge=1, le=100)


class ButtonComponent(ComponentBase):
    type: Literal["button"]
    label: ShortText
    variant: Literal["solid", "outline", "text"] = "solid"
    textStyle: InputTextStyle | None = None
    icon: (
        Literal[
            "arrow-left", "arrow-right", "chevron-right", "check", "plus", "save", "search", "trash"
        ]
        | None
    ) = None
    iconPosition: Literal["left", "center", "right"] | None = None


class InputComponent(ComponentBase):
    type: Literal["input"]
    label: ShortText
    placeholder: ShortText = "Enter value"
    inputType: Literal["text", "email", "password", "number", "date"] = "text"
    multiline: bool = False
    recordFieldKey: Key | None = None
    fieldStyle: Literal["outline", "underline", "filled"] | None = None
    labelStyle: InputTextStyle | None = None


class ImageComponent(ComponentBase):
    type: Literal["image"]
    src: Annotated[str, Field(max_length=2_000)] = ""
    alt: ShortText
    fit: Literal["cover", "contain"] = "cover"


class BlueprintListItem(BlueprintModel):
    """One repeated row of a collection-backed list.

    ``fieldKey`` selects the collection field shown in the row. When
    ``onSelectScreenKey`` is set, activating the row opens that screen with the
    repeated record attached.
    """

    key: Key
    name: ShortText | None = None
    fieldKey: Key
    onSelectScreenKey: Key | None = None


class ListComponent(ComponentBase):
    type: Literal["list"]
    collectionKey: Key
    displayFieldKeys: list[Key] = Field(min_length=1, max_length=10)
    emptyText: ShortText = "No items yet"
    items: list[BlueprintListItem] = Field(default_factory=list, max_length=20)
    itemStyle: BlueprintAppearance | None = None
    selectedItemStyle: BlueprintAppearance | None = None
    pressedItemStyle: BlueprintAppearance | None = None
    dividerColor: ColorTone | None = None
    dividerThickness: float | None = Field(default=None, ge=0, le=50)
    selectionEnabled: bool | None = None
    emptySurface: SurfaceTone | None = None
    emptyTextStyle: InputTextStyle | None = None
    scrollbarHidden: bool | None = None


class CheckboxComponent(ComponentBase):
    type: Literal["checkbox"]
    label: ShortText
    checked: bool = False
    fieldStyle: Literal["outline", "underline", "filled"] | None = None


class DropdownComponent(ComponentBase):
    type: Literal["dropdown"]
    label: ShortText
    placeholder: ShortText = "Select an option"
    options: list[ShortText] = Field(min_length=1, max_length=50)
    recordFieldKey: Key | None = None
    fieldStyle: Literal["outline", "underline", "filled"] | None = None


class SwitchComponent(ComponentBase):
    type: Literal["switch"]
    label: ShortText
    checked: bool = False
    fieldStyle: Literal["outline", "underline", "filled"] | None = None


class DividerComponent(ComponentBase):
    type: Literal["divider"]
    color: ColorTone | None = None


class IconComponent(ComponentBase):
    """Decorative or labelled icon from the allowlisted Lucide vocabulary."""

    type: Literal["icon"]
    icon: AppIconName
    label: ShortText = ""
    strokeWidth: float = Field(default=2, ge=0.5, le=4)
    color: ColorTone | None = None


class FileInputComponent(ComponentBase):
    """A browser-only file picker used as the source of a document-ingestion workflow."""

    type: Literal["file-input"]
    label: ShortText
    helperText: ShortText = "Text, Markdown, HTML, or PDF up to 5 MB"
    accept: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(
        default_factory=lambda: [
            "text/plain",
            "text/markdown",
            "text/html",
            "application/pdf",
        ],
        max_length=20,
    )


class ChatControlStyle(BlueprintModel):
    """Full widget-style controls for the chat composer's internal controls."""

    kind: Literal["send", "input"]
    width: float | None = Field(default=None, ge=24, le=1_000)
    height: float | None = Field(default=None, ge=24, le=1_000)
    appearance: Appearance | None = None
    textStyle: InputTextStyle | None = None
    variant: Literal["solid", "outline", "text"] | None = None
    fieldStyle: Literal["outline", "underline", "filled"] | None = None


class ChatStyle(BlueprintModel):
    """Token-only visual direction for a chat widget.

    No raw colors or CSS are allowed; every value resolves through the compiled
    design system in both editor previews and generated applications.
    """

    headerTone: Literal["surface", "canvas", "primary", "muted"] = "surface"
    bubbleRadius: Literal["sharp", "soft", "rounded", "pill"] = "soft"
    userBubbleTone: Literal["primary", "accent", "surface", "canvas"] = "primary"
    assistantBubbleTone: Literal["surface", "canvas", "surface-elevated"] = "surface"
    composerTone: Literal["surface", "canvas", "surface-elevated"] = "surface"
    sendVariant: Literal["solid", "outline", "text"] = "solid"
    border: Literal["none", "subtle", "outlined"] = "subtle"
    spacing: Literal["compact", "comfortable", "spacious"] = "comfortable"
    citationsTone: Literal["muted", "primary", "text"] = "muted"
    headerTextSize: Literal["small", "medium", "large"] = "medium"
    headerTextWeight: Literal["regular", "semibold", "bold"] = "bold"
    headerTextAlign: Literal["start", "center", "end"] = "start"
    bubbleTextSize: Literal["small", "medium", "large"] = "medium"
    bubbleTextWeight: Literal["regular", "semibold", "bold"] = "regular"
    bubbleMaxWidth: Literal["compact", "normal", "wide"] = "normal"
    emptyTextSize: Literal["small", "medium", "large"] = "small"
    emptyTextAlign: Literal["start", "center", "end"] = "center"
    inputTextSize: Literal["small", "medium", "large"] = "medium"
    inputTextWeight: Literal["regular", "semibold", "bold"] = "regular"
    sendTextSize: Literal["small", "medium", "large"] = "medium"
    sendTextWeight: Literal["regular", "semibold", "bold"] = "semibold"
    sendButton: ChatControlStyle = Field(default_factory=lambda: ChatControlStyle(kind="send"))
    composerInput: ChatControlStyle = Field(default_factory=lambda: ChatControlStyle(kind="input"))


class ChatComponent(ComponentBase):
    """A conversational surface wired to a grounded document-answer workflow."""

    type: Literal["chat"]
    title: ShortText
    placeholder: ShortText = "Ask a question…"
    sendLabel: ShortText = "Send"
    emptyText: ShortText = "Ask your first question."
    showCitations: bool = True
    fieldStyle: Literal["outline", "underline", "filled"] | None = None
    style: ChatStyle = Field(default_factory=ChatStyle)


BlueprintComponent = Annotated[
    TextComponent
    | ButtonComponent
    | InputComponent
    | ImageComponent
    | ListComponent
    | CheckboxComponent
    | DropdownComponent
    | SwitchComponent
    | DividerComponent
    | IconComponent
    | FileInputComponent
    | ChatComponent,
    Field(discriminator="type"),
]


class LiteralValue(BlueprintModel):
    source: Literal["literal"]
    value: Annotated[str, Field(max_length=2_000)]


class ComponentValue(BlueprintModel):
    source: Literal["component"]
    componentKey: Key
    property: Literal["value", "text"] = "value"


class ListItemValue(BlueprintModel):
    """A value taken from the repeated record of the enclosing list."""

    source: Literal["list-item"]
    fieldKey: Key | None = None


BlueprintValue = Annotated[
    LiteralValue | ComponentValue | ListItemValue,
    Field(discriminator="source"),
]


class BlueprintRecordContext(BlueprintModel):
    """Binds a navigation target to the record of the enclosing list."""

    collectionKey: Key


class ShowMessageAction(BlueprintModel):
    type: Literal["show-message"]
    message: LongText


class NavigateAction(BlueprintModel):
    type: Literal["navigate"]
    targetScreenKey: Key
    recordContext: BlueprintRecordContext | None = None


class ChangeTextAction(BlueprintModel):
    type: Literal["change-text"]
    targetComponentKey: Key
    text: LongText


class SetComponentValueAction(BlueprintModel):
    type: Literal["set-component-value"]
    targetComponentKey: Key
    value: Annotated[str, Field(max_length=2_000)] = ""


class InsertRecordAction(BlueprintModel):
    type: Literal["insert-record"]
    collectionKey: Key
    values: dict[Key, BlueprintValue] = Field(min_length=1, max_length=50)


class UpdateRecordAction(BlueprintModel):
    type: Literal["update-record"]
    collectionKey: Key
    values: dict[Key, BlueprintValue] = Field(min_length=1, max_length=50)


class DeleteRecordAction(BlueprintModel):
    type: Literal["delete-record"]
    collectionKey: Key
    confirm: bool = False


class RefreshCollectionAction(BlueprintModel):
    type: Literal["refresh-collection"]
    collectionKey: Key


class IngestDocumentAction(BlueprintModel):
    """Upload and index a document picked in the referenced file-input component.

    Novy expands this into the canonical ingestion graph (upload, loader, splitter,
    embeddings, vector upsert) with resource edges resolved deterministically.
    """

    type: Literal["ingest-document"]
    fileInputKey: Key
    indexName: Annotated[str, Field(min_length=1, max_length=100)] = "assistant-documents"


class AnswerWithDocumentsAction(BlueprintModel):
    """Answer chat questions grounded in the indexed documents.

    Novy expands this into the canonical retrieval graph (chat input, vector tool,
    reranker, prompt, chat model, agent, chat output) with resource edges.
    """

    type: Literal["answer-with-documents"]
    chatKey: Key
    indexName: Annotated[str, Field(min_length=1, max_length=100)] = "assistant-documents"
    instructions: LongText = (
        "Answer only from the uploaded documents. If the answer is not present, say so. "
        "Cite the relevant source."
    )


class ChatMessageAction(BlueprintModel):
    """Append a local message to a chat component without calling a provider."""

    type: Literal["chat-message"]
    chatKey: Key
    role: Literal["user", "assistant"] = "assistant"
    text: LongText


BlueprintRagAction = IngestDocumentAction | AnswerWithDocumentsAction | ChatMessageAction

BlueprintAction = Annotated[
    ShowMessageAction
    | NavigateAction
    | ChangeTextAction
    | SetComponentValueAction
    | InsertRecordAction
    | UpdateRecordAction
    | DeleteRecordAction
    | RefreshCollectionAction
    | IngestDocumentAction
    | AnswerWithDocumentsAction
    | ChatMessageAction,
    Field(discriminator="type"),
]


class WorkflowCondition(BlueprintModel):
    componentKey: Key
    operator: Literal[
        "equals",
        "not-equals",
        "contains",
        "not-contains",
        "is-empty",
        "is-not-empty",
    ]
    value: Annotated[str, Field(max_length=500)] = ""


class BlueprintWorkflow(BlueprintModel):
    key: Key
    name: ShortText
    triggerComponentKey: Key
    event: Literal["click", "change", "load"]
    condition: WorkflowCondition | None = None
    conditions: list[WorkflowCondition] = Field(default_factory=list, max_length=10)
    actions: list[BlueprintAction] = Field(min_length=1, max_length=25)


class BlueprintRouteParameter(BlueprintModel):
    """Maps a dynamic path segment to the record identifier of a collection."""

    name: RouteSegmentName
    collectionKey: Key


class BlueprintRecordField(BlueprintModel):
    """A read-only field of the record opened on a record-aware screen."""

    key: Key
    name: ShortText | None = None
    fieldKey: Key


class BlueprintLayoutGroup(BlueprintModel):
    """One flat layout-group declaration.

    Groups reference parents by key instead of recursively embedding children. This
    keeps structured-output schemas bounded while still allowing Novy to compile a
    nested column/row/container tree deterministically.
    """

    kind: Literal["group"]
    key: Key
    layout: Literal["column", "row", "container"] = "column"
    parentKey: Key | None = None
    order: int = Field(default=0, ge=0, le=200)
    mainAxisAlignment: Literal[
        "start",
        "center",
        "end",
        "space-between",
        "space-around",
        "space-evenly",
    ] = "start"
    crossAxisAlignment: Literal["start", "center", "end", "stretch"] = "stretch"
    gap: Literal["none", "compact", "comfortable", "spacious"] = "comfortable"
    padding: Literal["none", "compact", "comfortable", "spacious"] = "comfortable"
    surface: Literal["plain", "subtle", "outlined", "elevated"] = "plain"
    width: Literal["content", "wide", "full"] = "content"


class BlueprintLayoutComponent(BlueprintModel):
    """Place one semantic component inside a declared layout group."""

    kind: Literal["component"]
    key: Key
    componentKey: Key
    parentKey: Key | None = None
    order: int = Field(default=0, ge=0, le=200)
    width: Literal["content", "stretch"] = "stretch"


BlueprintLayoutItem = Annotated[
    BlueprintLayoutGroup | BlueprintLayoutComponent,
    Field(discriminator="kind"),
]


class BlueprintDesignChange(BlueprintModel):
    """A single targeted design edit applied to one existing component."""

    type: Literal[
        "center-horizontal",
        "center-vertical",
        "surface",
        "border",
        "field-style",
        "chat-style",
    ]
    targetComponentKey: Key
    value: Annotated[str, Field(min_length=1, max_length=100)]


class BlueprintScreen(BlueprintModel):
    key: Key
    name: ShortText
    path: Annotated[str, Field(min_length=1, max_length=200)]
    components: list[BlueprintComponent] = Field(min_length=1, max_length=100)
    workflows: list[BlueprintWorkflow] = Field(default_factory=list, max_length=50)
    routeParameters: list[BlueprintRouteParameter] = Field(default_factory=list, max_length=4)
    recordFields: list[BlueprintRecordField] = Field(default_factory=list, max_length=20)
    layout: list[BlueprintLayoutItem] = Field(default_factory=list, max_length=200)


class BlueprintField(BlueprintModel):
    key: Key
    label: ShortText
    type: Literal["text", "number", "boolean", "date"]
    required: bool = False


class BlueprintCollection(BlueprintModel):
    key: Key
    name: ShortText
    fields: list[BlueprintField] = Field(min_length=1, max_length=50)


class BlueprintDesign(BlueprintModel):
    """A safe visual direction compiled into Project v14 design tokens.

    Models select from a deliberately small vocabulary instead of emitting CSS,
    colors, font declarations, or effects directly. The deterministic compiler
    remains the authority for every concrete design-system value.
    """

    style: Literal["product", "marketing", "editorial", "developer"] = "product"
    palette: Literal[
        "indigo",
        "ocean",
        "emerald",
        "amber",
        "rose",
        "violet",
        "slate",
        "monochrome",
    ] = "indigo"
    typography: Literal["modern-sans", "editorial-serif", "technical-mono"] = "modern-sans"
    radius: Literal["sharp", "soft", "rounded", "pill"] = "soft"
    density: Literal["compact", "comfortable", "spacious"] = "comfortable"
    fieldStyle: Literal["outline", "underline", "filled"] = "outline"
    horizontalAlignment: Literal["start", "center"] = "start"
    verticalAlignment: Literal["start", "center"] = "start"
    surface: Literal["plain", "subtle", "outlined", "elevated"] = "plain"


class BlueprintRagProfiles(BlueprintModel):
    """Explicit generated-app RAG profile selections by capability role.

    These are provider-neutral ids resolved against the configured profile registry.
    The model may only choose from ids supplied in the generation context; no API key,
    endpoint, or model secret is ever part of a blueprint.
    """

    embedding: Key | None = None
    chat: Key | None = None
    vector: Key | None = None
    memory: Key | None = None
    reranking: Key | None = None


class AppBlueprintV1(BlueprintModel):
    version: Literal[1]
    summary: LongText
    screens: list[BlueprintScreen] = Field(min_length=1, max_length=20)
    collections: list[BlueprintCollection] = Field(default_factory=list, max_length=20)
    design: BlueprintDesign = Field(default_factory=BlueprintDesign)
    designChanges: list[BlueprintDesignChange] = Field(
        default_factory=list,
        max_length=25,
    )
    ragProfiles: BlueprintRagProfiles = Field(default_factory=BlueprintRagProfiles)

    @model_validator(mode="after")
    def validate_references(self) -> AppBlueprintV1:
        _require_unique([screen.key for screen in self.screens], "screen keys")
        _require_unique([screen.path for screen in self.screens], "screen paths")
        _require_unique([collection.key for collection in self.collections], "collection keys")
        screen_keys = {screen.key for screen in self.screens}
        collection_map = {collection.key: collection for collection in self.collections}

        for collection in self.collections:
            _require_unique(
                [field.key for field in collection.fields], f"{collection.key} field keys"
            )

        for screen in self.screens:
            if not screen.path.startswith("/"):
                raise ValueError(f"Screen path {screen.path!r} must start with '/'.")
            _require_unique(
                [component.key for component in screen.components],
                f"{screen.key} component keys",
            )
            _require_unique(
                [workflow.key for workflow in screen.workflows],
                f"{screen.key} workflow keys",
            )
            components = {component.key: component for component in screen.components}
            self._validate_screen_layout(screen, set(components))
            route_collections = [
                collection_map[parameter.collectionKey]
                for parameter in screen.routeParameters
                if parameter.collectionKey in collection_map
            ]
            for component in screen.components:
                if isinstance(component, ListComponent):
                    referenced_collection = collection_map.get(component.collectionKey)
                    if referenced_collection is None:
                        raise ValueError(f"List {component.key!r} references a missing collection.")
                    field_keys = {field.key for field in referenced_collection.fields}
                    if not set(component.displayFieldKeys) <= field_keys:
                        raise ValueError(f"List {component.key!r} references a missing field.")
                    _require_unique(
                        [item.key for item in component.items],
                        f"{component.key} list item keys",
                    )
                    for item in component.items:
                        if item.fieldKey not in field_keys:
                            raise ValueError(
                                f"List {component.key!r} item {item.key!r} references a "
                                "missing field."
                            )
                        if (
                            item.onSelectScreenKey is not None
                            and item.onSelectScreenKey not in screen_keys
                        ):
                            raise ValueError(
                                f"List {component.key!r} item {item.key!r} has a missing "
                                "target screen."
                            )
                record_field_key = getattr(component, "recordFieldKey", None)
                if record_field_key is not None:
                    if not route_collections:
                        raise ValueError(
                            f"Component {component.key!r} binds a record field on a screen "
                            "without a route parameter."
                        )
                    if not any(
                        any(field.key == record_field_key for field in collection.fields)
                        for collection in route_collections
                    ):
                        raise ValueError(
                            f"Component {component.key!r} binds a missing record field."
                        )
            _require_unique(
                [parameter.name for parameter in screen.routeParameters],
                f"{screen.key} route parameter names",
            )
            for parameter in screen.routeParameters:
                if parameter.collectionKey not in collection_map:
                    raise ValueError(
                        f"Screen {screen.key!r} route parameter references a missing collection."
                    )
                if not _path_has_segment(screen.path, parameter.name):
                    raise ValueError(
                        f"Screen {screen.key!r} route parameter is not present in its path."
                    )
            _require_unique(
                [field.key for field in screen.recordFields],
                f"{screen.key} record field keys",
            )
            route_collection_keys = {
                parameter.collectionKey for parameter in screen.routeParameters
            }
            for record_field in screen.recordFields:
                if not route_collection_keys:
                    raise ValueError(
                        f"Screen {screen.key!r} has record fields but no route parameter, "
                        "so it cannot open a stored record."
                    )
                matching = [
                    collection_map[collection_key]
                    for collection_key in route_collection_keys
                    if collection_key in collection_map
                    and any(
                        field.key == record_field.fieldKey
                        for field in collection_map[collection_key].fields
                    )
                ]
                if not matching:
                    raise ValueError(
                        f"Screen {screen.key!r} record field {record_field.key!r} "
                        "references a missing collection field."
                    )
            for workflow in screen.workflows:
                if workflow.triggerComponentKey not in components:
                    raise ValueError(f"Workflow {workflow.key!r} has a missing trigger component.")
                if workflow.condition and workflow.condition.componentKey not in components:
                    raise ValueError(
                        f"Workflow {workflow.key!r} has a missing condition component."
                    )
                for condition in workflow.conditions:
                    if condition.componentKey not in components:
                        raise ValueError(
                            f"Workflow {workflow.key!r} has a missing condition component."
                        )
                for action in workflow.actions:
                    if (
                        isinstance(action, NavigateAction)
                        and action.targetScreenKey not in screen_keys
                    ):
                        raise ValueError(f"Workflow {workflow.key!r} has a missing target screen.")
                    if (
                        isinstance(action, NavigateAction)
                        and action.recordContext is not None
                        and action.recordContext.collectionKey not in collection_map
                    ):
                        raise ValueError(
                            f"Workflow {workflow.key!r} references a missing record collection."
                        )
                    if (
                        isinstance(action, (ChangeTextAction, SetComponentValueAction))
                        and action.targetComponentKey not in components
                    ):
                        raise ValueError(
                            f"Workflow {workflow.key!r} has a missing target component."
                        )
                    if isinstance(
                        action,
                        (
                            InsertRecordAction,
                            UpdateRecordAction,
                            DeleteRecordAction,
                            RefreshCollectionAction,
                        ),
                    ):
                        referenced_collection = collection_map.get(action.collectionKey)
                        if referenced_collection is None:
                            raise ValueError(
                                f"Workflow {workflow.key!r} references a missing collection."
                            )
                        if isinstance(action, (InsertRecordAction, UpdateRecordAction)):
                            field_keys = {field.key for field in referenced_collection.fields}
                            if not set(action.values) <= field_keys:
                                raise ValueError(
                                    f"Workflow {workflow.key!r} maps a missing collection field."
                                )
                            for value in action.values.values():
                                if (
                                    isinstance(value, ComponentValue)
                                    and value.componentKey not in components
                                ):
                                    raise ValueError(
                                        f"Workflow {workflow.key!r} maps a missing component."
                                    )
        all_components = {
            component.key: component for screen in self.screens for component in screen.components
        }
        for change in self.designChanges:
            change_component = all_components.get(change.targetComponentKey)
            if change_component is None:
                raise ValueError(
                    f"Design change targets missing component {change.targetComponentKey!r}."
                )
            self._validate_design_change(change, change_component)
        self._validate_rag_references()
        return self

    @staticmethod
    def _validate_design_change(
        change: BlueprintDesignChange, component: BlueprintComponent
    ) -> None:
        allowed_values = {
            "center-horizontal": {"start", "center", "end"},
            "center-vertical": {"start", "center", "end"},
            "surface": {"plain", "subtle", "outlined", "elevated"},
            "border": {"none", "subtle", "strong"},
            "field-style": {"outline", "underline", "filled"},
            "chat-style": {"surface", "canvas", "primary", "muted", "outlined"},
        }
        if change.value not in allowed_values[change.type]:
            raise ValueError(
                f"Design change {change.type!r} has an unsupported value {change.value!r}."
            )
        if change.type == "chat-style" and not isinstance(component, ChatComponent):
            raise ValueError("chat-style can only target a chat component.")
        if change.type == "field-style" and not isinstance(
            component,
            (InputComponent, DropdownComponent, CheckboxComponent, SwitchComponent, ChatComponent),
        ):
            raise ValueError("field-style can only target a form control or chat component.")

    @staticmethod
    def _validate_screen_layout(screen: BlueprintScreen, component_keys: set[str]) -> None:
        """Validate the flat layout graph without recursive schema definitions."""
        if not screen.layout:
            return
        _require_unique([item.key for item in screen.layout], f"{screen.key} layout keys")
        groups = {
            item.key: item for item in screen.layout if isinstance(item, BlueprintLayoutGroup)
        }
        placements = [item for item in screen.layout if isinstance(item, BlueprintLayoutComponent)]
        _require_unique(
            [item.componentKey for item in placements],
            f"{screen.key} layout component references",
        )
        placed = {item.componentKey for item in placements}
        if placed != component_keys:
            missing = sorted(component_keys - placed)
            unknown = sorted(placed - component_keys)
            details: list[str] = []
            if missing:
                details.append("missing " + ", ".join(missing))
            if unknown:
                details.append("unknown " + ", ".join(unknown))
            raise ValueError(
                f"Screen {screen.key!r} layout must place every component exactly once "
                f"({'; '.join(details)})."
            )
        for item in screen.layout:
            if item.parentKey is not None and item.parentKey not in groups:
                raise ValueError(
                    f"Screen {screen.key!r} layout item {item.key!r} has a missing group parent."
                )
            if item.parentKey == item.key:
                raise ValueError(
                    f"Screen {screen.key!r} layout item {item.key!r} cannot parent itself."
                )
        roots = [item for item in screen.layout if item.parentKey is None]
        if not roots:
            raise ValueError(f"Screen {screen.key!r} layout has no root item.")
        if not any(isinstance(item, BlueprintLayoutGroup) for item in roots):
            raise ValueError(f"Screen {screen.key!r} layout needs a root group.")
        for item in screen.layout:
            depth = 0
            current = item.parentKey
            seen = {item.key}
            while current is not None:
                if current in seen:
                    raise ValueError(f"Screen {screen.key!r} layout contains a parent cycle.")
                seen.add(current)
                depth += 1
                if depth > 3:
                    raise ValueError(
                        f"Screen {screen.key!r} layout exceeds the three-level nesting limit."
                    )
                current = groups[current].parentKey

    def _validate_rag_references(self) -> None:
        """Bind RAG composite actions to real widgets and explicit profile roles."""
        component_types = {
            (screen.key, component.key): component.type
            for screen in self.screens
            for component in screen.components
        }
        requires_ingest = False
        requires_answers = False
        for screen in self.screens:
            for workflow in screen.workflows:
                for action in workflow.actions:
                    if isinstance(action, IngestDocumentAction):
                        requires_ingest = True
                        key = (screen.key, action.fileInputKey)
                        if component_types.get(key) != "file-input":
                            raise ValueError(
                                f"Workflow {workflow.key!r} ingest-document action references "
                                "a missing file-input component."
                            )
                    if isinstance(action, (AnswerWithDocumentsAction, ChatMessageAction)):
                        requires_answers = True
                        key = (screen.key, action.chatKey)
                        if component_types.get(key) != "chat":
                            raise ValueError(
                                f"Workflow {workflow.key!r} references a missing chat component."
                            )
        profiles = self.ragProfiles
        if requires_ingest and (profiles.embedding is None or profiles.vector is None):
            raise ValueError(
                "Document ingestion requires explicit ragProfiles.embedding and "
                "ragProfiles.vector selections."
            )
        if requires_answers and (
            profiles.embedding is None or profiles.vector is None or profiles.chat is None
        ):
            raise ValueError(
                "Document chat requires explicit ragProfiles.embedding, ragProfiles.vector, "
                "and ragProfiles.chat selections."
            )


class AssistantConversationTurn(BlueprintModel):
    role: Literal["user", "assistant"]
    content: Annotated[str, Field(min_length=1, max_length=2_000)]


class AssistantHelpDraftV1(BlueprintModel):
    answer: Annotated[str, Field(min_length=1, max_length=12_000)]
    citations: list[Annotated[str, Field(pattern=r"^S[1-9][0-9]*$")]] = Field(
        default_factory=list,
        max_length=12,
    )
    insufficientContext: bool = False


def _require_unique(values: list[str], label: str) -> None:
    if len(values) != len(set(values)):
        raise ValueError(f"Blueprint {label} must be unique.")


def _path_has_segment(path: str, name: str) -> bool:
    """Whether a path declares ``:name`` as a whole dynamic segment."""
    return name in re.findall(r":([A-Za-z][A-Za-z0-9]*)", path)
