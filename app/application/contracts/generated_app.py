"""Versioned generated-app manifest contracts (manifest v2, layout v2).

These models describe the frontend handoff document exactly as it is serialized
by ``novy-web``. They are deliberately strict: every request is untrusted input,
so unknown fields and unsupported component or action variants are rejected
instead of being silently forwarded to the generator.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_ID_LENGTH = 200
MAX_NAME_LENGTH = 200
MAX_TEXT_LENGTH = 20_000
MAX_OPTIONS = 200
MAX_COLLECTION_FIELDS = 200
MAX_STATIC_ITEMS = 1_000
MAX_LIST_VALUE_KEYS = 100
MAX_MAPPINGS = 100
MAX_METADATA_KEYS = 100
MAX_REQUIREMENT_SOURCES = 500
MAX_CHART_CATEGORIES = 24
MAX_CHART_SERIES = 6
MAX_CHART_PALETTE = 12
CHART_COLOR_PATTERN = r"^#[0-9a-fA-F]{6}$"


class ContractModel(BaseModel):
    """Base for wire contracts: unknown fields are a compatibility failure."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


Id = Annotated[str, Field(min_length=1, max_length=MAX_ID_LENGTH)]
Name = Annotated[str, Field(min_length=1, max_length=MAX_NAME_LENGTH)]
OptionalText = Annotated[str, Field(max_length=MAX_TEXT_LENGTH)]

FieldStyle = Literal["outline", "underline", "filled"]
BorderStyle = Literal["solid", "dashed", "none"]


class Padding(ContractModel):
    mode: Literal["all", "symmetric", "only"]
    top: float = Field(ge=0, le=100_000)
    right: float = Field(ge=0, le=100_000)
    bottom: float = Field(ge=0, le=100_000)
    left: float = Field(ge=0, le=100_000)


class GradientStop(ContractModel):
    color: OptionalText
    position: float = Field(ge=0, le=100)


class LinearGradientFill(ContractModel):
    angle: float = Field(ge=-3600, le=3600)
    stops: list[GradientStop] = Field(min_length=2, max_length=8)


class BoxShadowEffect(ContractModel):
    x: float = Field(ge=-10_000, le=10_000)
    y: float = Field(ge=-10_000, le=10_000)
    blur: float = Field(ge=0, le=500)
    spread: float = Field(ge=-500, le=500)
    color: OptionalText
    inset: bool | None = None


class AppearanceDark(ContractModel):
    backgroundColor: OptionalText | None = None
    textColor: OptionalText | None = None
    borderColor: OptionalText | None = None
    gradient: LinearGradientFill | None = None
    boxShadows: list[BoxShadowEffect] | None = Field(default=None, max_length=4)


class BorderSideAppearance(ContractModel):
    width: float | None = Field(default=None, ge=0, le=1_000)
    style: BorderStyle | None = None
    color: OptionalText | None = None


class BorderSides(ContractModel):
    top: BorderSideAppearance | None = None
    right: BorderSideAppearance | None = None
    bottom: BorderSideAppearance | None = None
    left: BorderSideAppearance | None = None


class Appearance(ContractModel):
    backgroundColor: OptionalText | None = None
    textColor: OptionalText | None = None
    borderColor: OptionalText | None = None
    borderStyle: BorderStyle | None = None
    borderWidth: float | None = Field(default=None, ge=0, le=1_000)
    borderSides: BorderSides | None = None
    borderRadius: float | None = Field(default=None, ge=0, le=100_000)
    opacity: float | None = Field(default=None, ge=0, le=1)
    gradient: LinearGradientFill | None = None
    boxShadows: list[BoxShadowEffect] | None = Field(default=None, max_length=4)
    backdropBlur: float | None = Field(default=None, ge=0, le=40)
    clipContent: bool | None = None
    dark: AppearanceDark | None = None


class ResponsiveTextStyle(ContractModel):
    fontFamily: OptionalText | None = None
    fontSize: float | None = Field(default=None, gt=0, le=1_000)
    fontWeight: Literal["normal", "medium", "semibold", "bold"] | None = None
    lineHeight: float | None = Field(default=None, gt=0, le=20)
    letterSpacing: float | None = Field(default=None, ge=-100, le=100)
    textAlign: Literal["left", "center", "right", "justify"] | None = None
    fontStyle: Literal["normal", "italic"] | None = None
    textTransform: Literal["none", "uppercase", "lowercase", "capitalize"] | None = None
    lineClamp: int | None = Field(default=None, ge=1, le=100)


class ResponsiveOverride(ContractModel):
    x: float | None = None
    y: float | None = None
    w: float | None = Field(default=None, gt=0, le=100_000)
    h: float | None = Field(default=None, gt=0, le=100_000)
    isHidden: bool | None = None
    appearance: Appearance | None = None
    textStyle: ResponsiveTextStyle | None = None


class Responsive(ContractModel):
    tablet: ResponsiveOverride | None = None
    desktop: ResponsiveOverride | None = None


class ListItemBinding(ContractModel):
    source: Literal["list-item"]
    fieldId: Id


class ComponentBinding(ContractModel):
    target: Literal[
        "text.content",
        "image.source",
        "image.alt",
        "button.label",
        "input.value",
        "dropdown.value",
        "checkbox.checked",
        "switch.checked",
        "progress.value",
        "component.visible",
    ]
    value: ListItemBinding


class InputTextStyle(ContractModel):
    fontFamily: OptionalText | None = None
    fontSize: float | None = Field(default=None, gt=0, le=1_000)
    fontWeight: Literal["normal", "medium", "semibold", "bold"] | None = None
    lineHeight: float | None = Field(default=None, gt=0, le=20)
    letterSpacing: float | None = Field(default=None, ge=-100, le=100)
    textAlign: Literal["left", "center", "right", "justify"] | None = None
    fontStyle: Literal["normal", "italic"] | None = None
    textTransform: Literal["none", "uppercase", "lowercase", "capitalize"] | None = None


class ButtonProps(ContractModel):
    label: OptionalText
    variant: Literal["solid", "outline", "text"]
    icon: (
        Literal[
            "arrow-left",
            "arrow-right",
            "calendar",
            "check",
            "chevron-right",
            "download",
            "external-link",
            "heart",
            "mail",
            "pencil",
            "play",
            "plus",
            "save",
            "search",
            "share",
            "shopping-cart",
            "trash",
            "upload",
            "user",
        ]
        | None
    ) = None
    iconPosition: Literal["left", "center", "right"] | None = None
    textStyle: InputTextStyle | None = None


class TextDataBinding(ContractModel):
    source: Literal["list-item"]
    fieldId: Id


class TextProps(ContractModel):
    text: OptionalText
    level: Literal["display", "title", "body"]
    fontFamily: OptionalText | None = None
    fontSize: float | None = Field(default=None, gt=0, le=1_000)
    fontWeight: Literal["normal", "medium", "semibold", "bold"] | None = None
    lineHeight: float | None = Field(default=None, gt=0, le=20)
    letterSpacing: float | None = Field(default=None, ge=-100, le=100)
    textAlign: Literal["left", "center", "right", "justify"] | None = None
    fontStyle: Literal["normal", "italic"] | None = None
    textTransform: Literal["none", "uppercase", "lowercase", "capitalize"] | None = None
    lineClamp: int | None = Field(default=None, ge=1, le=100)
    dataBinding: TextDataBinding | None = None


class InputProps(ContractModel):
    label: OptionalText
    labelStyle: InputTextStyle | None = None
    showLabel: bool | None = None
    placeholder: OptionalText
    inputType: Literal["text", "email", "password", "number", "date"] | None = None
    multiline: bool | None = None
    fieldStyle: FieldStyle | None = None
    textStyle: InputTextStyle | None = None


class ImageProps(ContractModel):
    src: OptionalText
    alt: OptionalText
    fit: Literal["cover", "contain"]


AppIconName = Literal[
    "arrow-left",
    "arrow-right",
    "calendar",
    "check",
    "chevron-right",
    "download",
    "external-link",
    "heart",
    "mail",
    "pencil",
    "play",
    "plus",
    "save",
    "search",
    "share",
    "shopping-cart",
    "trash",
    "upload",
    "user",
    "bell",
    "book-open",
    "box",
    "circle-user",
    "folder",
    "graduation-cap",
    "grid-2x2",
    "image",
    "layout-dashboard",
    "log-out",
    "menu",
    "message-square",
    "settings",
    "users",
    "video",
    "volume-2",
    "workflow",
]


class IconProps(ContractModel):
    icon: AppIconName
    label: OptionalText
    strokeWidth: float = Field(ge=0.5, le=4)


class ContainerProps(ContractModel):
    pass


class GestureDetectorProps(ContractModel):
    semanticLabel: OptionalText


class LinearLayoutProps(ContractModel):
    mainAxisAlignment: Literal[
        "start",
        "center",
        "end",
        "space-between",
        "space-around",
        "space-evenly",
    ]
    crossAxisAlignment: Literal["start", "center", "end", "stretch"]
    gap: float = Field(ge=0, le=100_000)
    padding: Padding | float


class ListViewField(ContractModel):
    id: Id
    label: OptionalText
    type: Literal["text", "number", "boolean", "date"]


class ListViewItem(ContractModel):
    id: Id
    values: dict[str, str | int | float | bool | None]


class StaticStringListViewSource(ContractModel):
    kind: Literal["static"]
    items: list[OptionalText] = Field(max_length=MAX_STATIC_ITEMS)


class StaticFieldsListViewSource(ContractModel):
    kind: Literal["static"]
    fields: list[ListViewField] = Field(max_length=MAX_COLLECTION_FIELDS)
    items: list[ListViewItem] = Field(max_length=MAX_STATIC_ITEMS)


class CollectionListViewSource(ContractModel):
    kind: Literal["collection"]
    collectionId: Id
    displayFieldIds: list[Id] = Field(max_length=MAX_COLLECTION_FIELDS)
    sortFieldId: Id | None = None
    sortDirection: Literal["asc", "desc"] | None = None
    searchFieldId: Id | None = None
    searchComponentId: Id | None = None


ListViewDataSource = Annotated[
    StaticStringListViewSource | StaticFieldsListViewSource | CollectionListViewSource,
    Field(union_mode="left_to_right"),
]


class ListViewProps(ContractModel):
    emptyText: OptionalText
    showDividers: bool
    scrollDirection: Literal["vertical", "horizontal"]
    crossAxisAlignment: Literal["start", "center", "end", "stretch"]
    gap: float = Field(ge=0, le=100_000)
    padding: Padding | float
    itemSpacing: float | None = Field(default=None, ge=0, le=100_000)
    itemBorderRadius: float | None = Field(default=None, ge=0, le=100_000)
    itemAppearance: Appearance | None = None
    itemSelectedAppearance: Appearance | None = None
    itemPressedAppearance: Appearance | None = None
    selectionEnabled: bool | None = None
    dividerColor: OptionalText | None = None
    dividerThickness: float | None = Field(default=None, ge=0, le=1_000)
    emptyStateAppearance: Appearance | None = None
    emptyStateTextStyle: ResponsiveTextStyle | None = None
    scrollbarVisibility: Literal["auto", "hidden"] | None = None
    dataSource: ListViewDataSource


class CheckboxProps(ContractModel):
    label: OptionalText
    checked: bool
    fieldStyle: FieldStyle | None = None


class RadioProps(ContractModel):
    label: OptionalText
    options: list[OptionalText] = Field(max_length=MAX_OPTIONS)
    selectedIndex: int = Field(ge=-1, le=MAX_OPTIONS)


class SwitchProps(ContractModel):
    label: OptionalText
    checked: bool
    controlsTheme: bool | None = None
    fieldStyle: FieldStyle | None = None


class DropdownProps(ContractModel):
    label: OptionalText
    placeholder: OptionalText
    options: list[OptionalText] = Field(max_length=MAX_OPTIONS)
    selectedIndex: int = Field(ge=-1, le=MAX_OPTIONS)
    presentation: Literal["select", "menu"] | None = None
    fieldStyle: FieldStyle | None = None
    menuIconSize: int | None = Field(default=None, ge=12, le=48)
    menuBackgroundColor: OptionalText | None = None
    menuTextColor: OptionalText | None = None
    menuHoverColor: OptionalText | None = None


class SliderProps(ContractModel):
    label: OptionalText
    min: float
    max: float
    step: float = Field(gt=0)
    value: float


class ProgressProps(ContractModel):
    label: OptionalText
    value: float
    indeterminate: bool


class DividerProps(ContractModel):
    orientation: Literal["horizontal", "vertical"]
    thickness: float = Field(ge=0, le=10_000)
    color: OptionalText | None = None


class CameraProps(ContractModel):
    label: OptionalText
    facingMode: Literal["user", "environment"]
    captureLabel: OptionalText
    captureMode: Literal["manual", "guided-face"] | None = None


class FileInputProps(ContractModel):
    label: OptionalText
    helperText: OptionalText
    accept: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(max_length=20)


class ChatControlStylePayload(ContractModel):
    """Full widget-style controls for a generated chat composer control."""

    kind: Literal["send", "input"]
    width: float | None = Field(default=None, ge=24, le=1_000)
    height: float | None = Field(default=None, ge=24, le=1_000)
    appearance: Appearance | None = None
    textStyle: InputTextStyle | None = None
    variant: Literal["solid", "outline", "text"] | None = None
    fieldStyle: FieldStyle | None = None


class ChatStylePayload(ContractModel):
    """Token-only visual direction for a generated chat widget."""

    headerTone: Literal["surface", "canvas", "primary", "muted"]
    bubbleRadius: Literal["sharp", "soft", "rounded", "pill"]
    userBubbleTone: Literal["primary", "accent", "surface", "canvas"]
    assistantBubbleTone: Literal["surface", "canvas", "surface-elevated"]
    composerTone: Literal["surface", "canvas", "surface-elevated"]
    sendVariant: Literal["solid", "outline", "text"]
    border: Literal["none", "subtle", "outlined"]
    spacing: Literal["compact", "comfortable", "spacious"]
    citationsTone: Literal["muted", "primary", "text"]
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
    sendButton: ChatControlStylePayload | None = None
    composerInput: ChatControlStylePayload | None = None


class ChatProps(ContractModel):
    title: OptionalText
    placeholder: OptionalText
    sendLabel: OptionalText
    emptyText: OptionalText
    showCitations: bool
    fieldStyle: FieldStyle | None = None
    style: ChatStylePayload | None = None


ChartColor = Annotated[str, Field(pattern=CHART_COLOR_PATTERN)]


class ChartStaticSeries(ContractModel):
    id: Id
    label: Name
    color: ChartColor | None = None
    values: list[float] = Field(max_length=MAX_CHART_CATEGORIES)


class ChartStaticDataSource(ContractModel):
    kind: Literal["static"]
    categories: list[OptionalText] = Field(max_length=MAX_CHART_CATEGORIES)
    series: list[ChartStaticSeries] = Field(max_length=MAX_CHART_SERIES)


class ChartCollectionSeries(ContractModel):
    id: Id
    label: Name
    valueFieldId: Id
    color: ChartColor | None = None


class ChartProps(ContractModel):
    title: OptionalText
    chartType: Literal["bar", "line", "pie"]
    dataSource: ChartStaticDataSource
    showLegend: bool
    showGrid: bool
    showValues: bool
    emptyText: OptionalText
    palette: list[ChartColor] = Field(max_length=MAX_CHART_PALETTE)


class NodeBase(ContractModel):
    id: Id
    name: Name | None = None
    isHidden: bool | None = None
    isLocked: bool | None = None
    styleId: Id | None = None
    x: float
    y: float
    w: float = Field(gt=0, le=100_000)
    h: float = Field(gt=0, le=100_000)
    appearance: Appearance | None = None
    responsive: Responsive | None = None
    bindings: list[ComponentBinding] | None = None


class ButtonNode(NodeBase):
    type: Literal["button"]
    props: ButtonProps


class TextNode(NodeBase):
    type: Literal["text"]
    props: TextProps


class IconNode(NodeBase):
    type: Literal["icon"]
    props: IconProps


class InputNode(NodeBase):
    type: Literal["input"]
    props: InputProps


class ImageNode(NodeBase):
    type: Literal["image"]
    props: ImageProps


class ContainerNode(NodeBase):
    type: Literal["container"]
    props: ContainerProps
    children: list[ComponentNode]


class GestureDetectorNode(NodeBase):
    type: Literal["gesture-detector"]
    props: GestureDetectorProps
    children: list[ComponentNode]


class ColumnNode(NodeBase):
    type: Literal["column"]
    props: LinearLayoutProps
    children: list[ComponentNode]


class RowNode(NodeBase):
    type: Literal["row"]
    props: LinearLayoutProps
    children: list[ComponentNode]


class ListViewNode(NodeBase):
    type: Literal["listview"]
    props: ListViewProps
    children: list[ComponentNode]


class CheckboxNode(NodeBase):
    type: Literal["checkbox"]
    props: CheckboxProps


class RadioNode(NodeBase):
    type: Literal["radio"]
    props: RadioProps


class SwitchNode(NodeBase):
    type: Literal["switch"]
    props: SwitchProps


class DropdownNode(NodeBase):
    type: Literal["dropdown"]
    props: DropdownProps


class SliderNode(NodeBase):
    type: Literal["slider"]
    props: SliderProps


class ProgressNode(NodeBase):
    type: Literal["progress"]
    props: ProgressProps


class DividerNode(NodeBase):
    type: Literal["divider"]
    props: DividerProps


class CameraNode(NodeBase):
    type: Literal["camera"]
    props: CameraProps


class FileInputNode(NodeBase):
    type: Literal["file-input"]
    props: FileInputProps


class ChatNode(NodeBase):
    type: Literal["chat"]
    props: ChatProps


class ChartNode(NodeBase):
    type: Literal["chart"]
    props: ChartProps


ComponentNode = Annotated[
    ButtonNode
    | TextNode
    | IconNode
    | InputNode
    | ImageNode
    | ContainerNode
    | GestureDetectorNode
    | ColumnNode
    | RowNode
    | ListViewNode
    | CheckboxNode
    | RadioNode
    | SwitchNode
    | DropdownNode
    | SliderNode
    | ProgressNode
    | DividerNode
    | CameraNode
    | FileInputNode
    | ChatNode
    | ChartNode,
    Field(discriminator="type"),
]


class RecordRouteParameterSource(ContractModel):
    kind: Literal["record-id"]
    collectionId: Id
    identifierKey: Id


class RecordRouteParameter(ContractModel):
    name: Id
    source: RecordRouteParameterSource


class Behavior(ContractModel):
    id: Id
    name: Name
    event: Literal["click", "change", "load"]
    graphId: Id
    targetNodeId: Id


class LiteralExpression(ContractModel):
    source: Literal["literal"]
    value: OptionalText


class ComponentExpression(ContractModel):
    source: Literal["component"]
    nodeId: Id
    property: Literal["value", "text"]


class ListItemExpression(ContractModel):
    source: Literal["list-item"]
    fieldId: Id


class SessionExpression(ContractModel):
    source: Literal["session"]
    path: Literal["user.id", "user.name", "user.email"]


class VariableExpression(ContractModel):
    source: Literal["variable"]
    name: Id


class NodeOutputExpression(ContractModel):
    source: Literal["node-output"]
    nodeId: Id
    path: Annotated[str, Field(min_length=1, max_length=MAX_NAME_LENGTH)]


ValueExpression = Annotated[
    LiteralExpression
    | ComponentExpression
    | ListItemExpression
    | SessionExpression
    | VariableExpression
    | NodeOutputExpression,
    Field(discriminator="source"),
]


class ChangeTextPayload(ContractModel):
    type: Literal["change-text"]
    targetNodeId: Id
    text: OptionalText


class ShowMessagePayload(ContractModel):
    type: Literal["show-message"]
    message: OptionalText


class RecordContext(ContractModel):
    collectionId: Id
    recordId: OptionalText


class NavigatePayload(ContractModel):
    type: Literal["navigate"]
    targetScreenId: Id
    recordContext: RecordContext | None = None


class GetRecordsPayload(ContractModel):
    type: Literal["get-records"]
    collectionId: Id


class GetRecordPayload(ContractModel):
    type: Literal["get-record"]
    collectionId: Id
    recordId: OptionalText


class InsertRecordPayload(ContractModel):
    type: Literal["insert-record"]
    collectionId: Id
    values: dict[str, str] = Field(max_length=MAX_LIST_VALUE_KEYS)


class UpdateRecordPayload(ContractModel):
    type: Literal["update-record"]
    collectionId: Id
    recordId: OptionalText
    values: dict[str, str] = Field(max_length=MAX_LIST_VALUE_KEYS)


class DeleteRecordPayload(ContractModel):
    type: Literal["delete-record"]
    collectionId: Id
    recordId: OptionalText
    confirm: bool | None = None


class SendEmailPayload(ContractModel):
    type: Literal["send-email"]
    to: OptionalText
    subject: OptionalText
    body: OptionalText


class RefreshCollectionPayload(ContractModel):
    type: Literal["refresh-collection"]
    collectionId: Id


class LoadChartDataPayload(ContractModel):
    type: Literal["load-chart-data"]
    targetNodeId: Id
    collectionId: Id
    categoryFieldId: Id
    series: list[ChartCollectionSeries] = Field(min_length=1, max_length=MAX_CHART_SERIES)


class LoadListItemsPayload(ContractModel):
    type: Literal["load-list-items"]
    targetNodeId: Id
    collectionId: Id
    fields: list[ListViewField] = Field(max_length=MAX_COLLECTION_FIELDS)
    sortFieldId: Id | None = None
    sortDirection: Literal["asc", "desc"] | None = None
    searchFieldId: Id | None = None
    searchComponentId: Id | None = None


class DocumentUploadPayload(ContractModel):
    type: Literal["document-upload"]
    mediaReference: OptionalText


class ChatMessagePayload(ContractModel):
    type: Literal["chat-message"]
    targetNodeId: Id
    role: Literal["user", "assistant"]
    text: OptionalText


class SetVariablePayload(ContractModel):
    type: Literal["set-variable"]
    name: Id
    value: OptionalText


class SetThemePayload(ContractModel):
    type: Literal["set-theme"]
    theme: Literal["light", "dark", "system", "toggle"]


class SetComponentValuePayload(ContractModel):
    type: Literal["set-component-value"]
    targetNodeId: Id
    value: OptionalText


class AddLocalListItemPayload(ContractModel):
    type: Literal["add-local-list-item"]
    targetNodeId: Id
    placement: Literal["append", "prepend"]
    values: dict[str, str | int | float | bool | None] = Field(max_length=MAX_LIST_VALUE_KEYS)


class RagIndexPayload(ContractModel):
    type: Literal["rag-index"]
    knowledgeBaseId: Id | None = None
    documentId: OptionalText
    title: OptionalText
    content: OptionalText


class RagQueryPayload(ContractModel):
    type: Literal["rag-query"]
    knowledgeBaseId: Id | None = None
    query: OptionalText
    topK: int | None = Field(default=None, ge=1, le=100)


class RagRemovePayload(ContractModel):
    type: Literal["rag-remove"]
    knowledgeBaseId: Id | None = None
    documentId: OptionalText


class DocumentLoadPayload(ContractModel):
    type: Literal["document-load"]
    source: Literal["inline", "url", "collection", "file-reference", "previous-output"]
    sourceReference: OptionalText
    collectionId: Id | None = None
    documentId: OptionalText
    title: OptionalText
    text: OptionalText
    contentFieldId: Id | None = None
    titleFieldId: Id | None = None
    documentIdFieldId: Id | None = None
    metadata: dict[str, str] = Field(default_factory=dict, max_length=MAX_METADATA_KEYS)


class TextSplitPayload(ContractModel):
    type: Literal["text-split"]
    strategy: Literal["recursive-character", "token"]
    chunkSize: int = Field(ge=1, le=100_000)
    chunkOverlap: int = Field(ge=0, le=100_000)
    separators: list[str] = Field(max_length=100)


class EmbeddingGeneratePayload(ContractModel):
    type: Literal["embedding-generate"]
    connectionProfileId: OptionalText
    model: OptionalText
    batchSize: int = Field(ge=1, le=10_000)


class VectorUpsertPayload(ContractModel):
    type: Literal["vector-upsert"]
    connectionProfileId: OptionalText
    indexName: OptionalText
    namespace: OptionalText
    conflictMode: Literal["upsert", "replace"]


class VectorDeletePayload(ContractModel):
    type: Literal["vector-delete"]
    connectionProfileId: OptionalText
    indexName: OptionalText
    namespace: OptionalText
    documentId: OptionalText


class ChatInputPayload(ContractModel):
    type: Literal["chat-input"]
    componentId: Id | None = None
    staticQuestion: OptionalText


class QueryEmbeddingPayload(ContractModel):
    type: Literal["query-embedding"]
    connectionProfileId: OptionalText
    model: OptionalText


class VectorRetrievePayload(ContractModel):
    type: Literal["vector-retrieve"]
    connectionProfileId: OptionalText
    indexName: OptionalText
    namespace: OptionalText
    topK: int = Field(ge=1, le=100)
    minimumScore: float = Field(ge=0, le=1)
    metadataFilter: dict[str, str] = Field(default_factory=dict, max_length=MAX_METADATA_KEYS)


class RerankPayload(ContractModel):
    type: Literal["rerank"]
    connectionProfileId: OptionalText
    model: OptionalText
    topN: int = Field(ge=1, le=100)
    minimumScore: float = Field(ge=0, le=1)


class PromptTemplatePayload(ContractModel):
    type: Literal["prompt-template"]
    template: OptionalText
    contextSeparator: OptionalText
    emptyContextBehavior: Literal["answer-without-context", "return-empty"]


class LlmGeneratePayload(ContractModel):
    type: Literal["llm-generate"]
    connectionProfileId: OptionalText
    model: OptionalText
    systemPrompt: OptionalText
    temperature: float = Field(ge=0, le=2)
    maxTokens: int = Field(ge=1, le=100_000)


class ChatOutputPayload(ContractModel):
    type: Literal["chat-output"]
    targetNodeId: Id
    citationsNodeId: Id | None = None


class MemoryPayload(ContractModel):
    type: Literal["memory"]
    operation: Literal["load", "append", "clear"]
    connectionProfileId: OptionalText
    scope: Literal["session", "user", "conversation"]
    windowSize: int = Field(ge=0, le=10_000)


class VectorStorePayload(ContractModel):
    type: Literal["vector-store"]
    operation: Literal["upsert", "delete", "retrieve-tool"]
    connectionProfileId: OptionalText
    indexName: OptionalText
    namespace: OptionalText
    documentInputMode: Literal["previous-output", "document-loader"]
    conflictMode: Literal["upsert", "replace"]
    documentId: OptionalText
    topK: int = Field(ge=1, le=100)
    minimumScore: float = Field(ge=0, le=1)


class ChatModelPayload(ContractModel):
    type: Literal["chat-model"]
    connectionProfileId: OptionalText
    model: OptionalText
    temperature: float = Field(ge=0, le=2)
    maxTokens: int = Field(ge=1, le=100_000)


class AiAgentPayload(ContractModel):
    type: Literal["ai-agent"]
    instructions: OptionalText
    maxIterations: int = Field(ge=1, le=100)
    returnIntermediateSteps: bool


class CvLivenessPayload(ContractModel):
    type: Literal["cv-liveness"]
    mediaReference: OptionalText


class CvEnrollPayload(ContractModel):
    type: Literal["cv-enroll"]
    mediaReference: OptionalText
    userId: OptionalText
    consent: bool


class CvVerifyPayload(ContractModel):
    type: Literal["cv-verify"]
    mediaReference: OptionalText
    userId: OptionalText | None = None
    credentialId: OptionalText | None = None
    threshold: float | None = Field(default=None, ge=0, le=1)


ActionPayload = Annotated[
    ChangeTextPayload
    | ShowMessagePayload
    | NavigatePayload
    | GetRecordsPayload
    | GetRecordPayload
    | InsertRecordPayload
    | UpdateRecordPayload
    | DeleteRecordPayload
    | SendEmailPayload
    | RefreshCollectionPayload
    | LoadChartDataPayload
    | LoadListItemsPayload
    | DocumentUploadPayload
    | ChatMessagePayload
    | SetVariablePayload
    | SetThemePayload
    | SetComponentValuePayload
    | AddLocalListItemPayload
    | RagIndexPayload
    | RagQueryPayload
    | RagRemovePayload
    | DocumentLoadPayload
    | TextSplitPayload
    | EmbeddingGeneratePayload
    | VectorUpsertPayload
    | VectorDeletePayload
    | ChatInputPayload
    | QueryEmbeddingPayload
    | VectorRetrievePayload
    | RerankPayload
    | PromptTemplatePayload
    | LlmGeneratePayload
    | ChatOutputPayload
    | MemoryPayload
    | VectorStorePayload
    | ChatModelPayload
    | AiAgentPayload
    | CvLivenessPayload
    | CvEnrollPayload
    | CvVerifyPayload,
    Field(discriminator="type"),
]


class TriggerNode(ContractModel):
    kind: Literal["trigger"]
    id: Id
    event: Literal["click", "change", "load"]
    position: LogicPosition | None = None


class ConditionNode(ContractModel):
    kind: Literal["condition"]
    id: Id
    position: LogicPosition | None = None
    left: ValueExpression
    operator: Literal[
        "equals",
        "not-equals",
        "contains",
        "not-contains",
        "is-empty",
        "is-not-empty",
    ]
    compareValue: OptionalText


class ActionNode(ContractModel):
    kind: Literal["action"]
    id: Id
    payload: ActionPayload
    inputMappings: dict[str, ValueExpression] | None = Field(default=None, max_length=MAX_MAPPINGS)
    position: LogicPosition | None = None


class LogicPosition(ContractModel):
    x: float
    y: float


LogicNode = Annotated[TriggerNode | ConditionNode | ActionNode, Field(discriminator="kind")]


class LogicEdge(ContractModel):
    id: Id | None = None
    fromNodeId: Id
    fromPort: (
        Literal[
            "next",
            "true",
            "false",
            "success",
            "error",
            "documents",
            "text-splitter",
            "embeddings",
            "chat-model",
            "memory",
            "tool",
            "reranker",
            "prompt-template",
        ]
        | None
    ) = None
    toNodeId: Id
    toPort: (
        Literal[
            "in",
            "documents",
            "text-splitter",
            "embeddings",
            "chat-model",
            "memory",
            "tool",
            "reranker",
            "prompt-template",
        ]
        | None
    ) = None
    kind: Literal["control", "resource"] | None = None


class LogicGraph(ContractModel):
    id: Id
    name: Name
    sourceNodeId: Id
    purpose: Literal["ui", "ingestion", "chat"] | None = None
    nodes: list[LogicNode]
    edges: list[LogicEdge]


class DesignColors(ContractModel):
    primary: OptionalText
    accent: OptionalText
    canvas: OptionalText
    surface: OptionalText
    surfaceElevated: OptionalText
    text: OptionalText
    textMuted: OptionalText
    border: OptionalText
    success: OptionalText
    warning: OptionalText
    danger: OptionalText


class DesignTypography(ContractModel):
    bodyFontFamily: OptionalText
    headingFontFamily: OptionalText


class DesignRadii(ContractModel):
    small: float = Field(ge=0, le=100_000)
    medium: float = Field(ge=0, le=100_000)
    large: float = Field(ge=0, le=100_000)
    pill: float = Field(ge=0, le=100_000)


class NamedComponentStyle(ContractModel):
    id: Id
    name: Name
    componentType: Literal[
        "button",
        "text",
        "icon",
        "input",
        "image",
        "container",
        "gesture-detector",
        "column",
        "row",
        "listview",
        "checkbox",
        "radio",
        "switch",
        "dropdown",
        "slider",
        "progress",
        "divider",
        "camera",
        "file-input",
        "chat",
        "chart",
    ]
    appearance: Appearance | None = None
    textStyle: ResponsiveTextStyle | None = None


class AppDesignSystem(ContractModel):
    colors: DesignColors
    darkColors: DesignColors
    typography: DesignTypography
    radii: DesignRadii
    styles: list[NamedComponentStyle] = Field(max_length=500)
    defaultTheme: Literal["light", "dark", "system"] | None = None


class Screen(ContractModel):
    id: Id
    name: Name
    path: Annotated[str, Field(min_length=1, max_length=500)] | None = None
    routeParameters: list[RecordRouteParameter] | None = None
    appearance: Appearance | None = None
    viewportFill: bool | None = None
    bottomAnchorNodeId: str | None = None
    nodes: list[ComponentNode]
    behaviors: list[Behavior]
    logicGraphs: list[LogicGraph]


class Project(ContractModel):
    schemaVersion: int
    id: Id
    name: Name
    projectType: Literal["app", "website"] = "app"
    createdAt: datetime
    updatedAt: datetime
    designSystem: AppDesignSystem | None = None
    screens: list[Screen]


class DataField(ContractModel):
    id: Id
    key: Id
    label: OptionalText
    type: Literal["text", "number", "boolean", "date"]
    required: bool


class RecordIdentifier(ContractModel):
    key: Id
    type: Literal["string"]
    generation: Literal["backend"]


class DataCollection(ContractModel):
    id: Id
    projectId: Id
    databaseId: Id
    name: Name
    fields: list[DataField] = Field(max_length=MAX_COLLECTION_FIELDS)
    identifier: RecordIdentifier | None = None
    createdAt: datetime
    updatedAt: datetime


class ProjectDatabase(ContractModel):
    id: Id
    projectId: Id
    name: Name
    createdAt: datetime
    updatedAt: datetime


class GeneratedAppData(ContractModel):
    database: ProjectDatabase | None = None
    collections: list[DataCollection]
    recordsIncluded: Literal[False]


class GeneratedRouteParameter(ContractModel):
    name: Id
    source: Literal["record-id"]
    collectionId: Id
    identifierKey: Id


class RuntimeRoute(ContractModel):
    screenId: Id
    path: Annotated[str, Field(min_length=1, max_length=500)]
    parameters: list[GeneratedRouteParameter] | None = None


class ResponsiveBreakpoints(ContractModel):
    tabletMinWidth: Literal[768]
    desktopMinWidth: Literal[1024]


class RuntimeRequirements(ContractModel):
    capability: Literal[
        "authentication",
        "database",
        "email",
        "rag",
        "computer-vision",
        "camera",
        "deployment",
    ]
    configurationOwner: Literal["backend", "browser"]
    requiredBinding: Name
    requiredBy: list[Id] = Field(max_length=MAX_REQUIREMENT_SOURCES)


class Runtime(ContractModel):
    requirements: list[RuntimeRequirements]
    routes: list[RuntimeRoute]
    responsiveBreakpoints: ResponsiveBreakpoints


class Security(ContractModel):
    secretsIncluded: Literal[False]
    rawMediaIncluded: Literal[False]
    biometricTemplatesIncluded: Literal[False]


class ItemFrameConstraints(ContractModel):
    crossAxis: Literal["fill-listview"]
    mainAxis: Literal["hug-content"]


class GeneratedRecordIdentity(ContractModel):
    collectionId: Id
    key: Id
    source: Literal["record-id"]
    generation: Literal["backend"]


class GeneratedItemFrame(ContractModel):
    id: Id
    kind: Literal["container"]
    role: Literal["repeated-item"]
    constraints: ItemFrameConstraints
    padding: Padding | float
    itemSpacing: float = Field(ge=0, le=100_000)
    itemBorderRadius: float = Field(ge=0, le=100_000)
    showDividers: bool
    recordIdentity: GeneratedRecordIdentity | None = None
    children: list[GeneratedLayoutNode]


class GeneratedLayoutNode(ContractModel):
    id: Id
    type: Literal[
        "button",
        "text",
        "icon",
        "input",
        "image",
        "container",
        "gesture-detector",
        "column",
        "row",
        "listview",
        "checkbox",
        "radio",
        "switch",
        "dropdown",
        "slider",
        "progress",
        "divider",
        "camera",
        "file-input",
        "chat",
        "chart",
    ]
    name: Name | None = None
    isHidden: bool | None = None
    isLocked: bool | None = None
    styleId: Id | None = None
    x: float
    y: float
    w: float = Field(gt=0, le=100_000)
    h: float = Field(gt=0, le=100_000)
    appearance: Appearance | None = None
    responsive: Responsive | None = None
    bindings: list[ComponentBinding] | None = None
    props: dict[str, Any]
    children: list[GeneratedLayoutNode] | None = None
    itemFrame: GeneratedItemFrame | None = None


class GeneratedLayoutScreen(ContractModel):
    screenId: Id
    path: Annotated[str, Field(min_length=1, max_length=500)]
    routeParameters: list[GeneratedRouteParameter] | None = None
    appearance: Appearance | None = None
    viewportFill: bool | None = None
    bottomAnchorNodeId: str | None = None
    nodes: list[GeneratedLayoutNode]


class GeneratedLayout(ContractModel):
    layoutVersion: Literal[2]
    designSystem: AppDesignSystem | None = None
    screens: list[GeneratedLayoutScreen]


class GeneratedAppManifest(ContractModel):
    manifestVersion: Literal[2]
    generatedAt: datetime
    project: Project
    layout: GeneratedLayout
    appData: GeneratedAppData
    runtime: Runtime
    security: Security


GeneratedAppManifest.model_rebuild()
