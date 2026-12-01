/** Wire types for the generated layout. Keep this file free of runtime code. */

export type Breakpoint = 'mobile' | 'tablet' | 'desktop';
export type AppTheme = 'light' | 'dark';
export type AppThemePreference = AppTheme | 'system';
export type DataValue = string | number | boolean | null;
export type RuntimeJsonValue = DataValue | RuntimeJsonValue[] | { [key: string]: RuntimeJsonValue };

export interface Padding {
  mode: 'all' | 'symmetric' | 'only';
  top: number;
  right: number;
  bottom: number;
  left: number;
}

export type PaddingValue = Padding | number;
export type FieldStyle = 'outline' | 'underline' | 'filled';
export type BorderStyle = 'solid' | 'dashed' | 'none';

export interface BorderSideAppearance {
  width?: number;
  style?: BorderStyle;
  color?: string;
}

export interface BorderSides {
  top?: BorderSideAppearance;
  right?: BorderSideAppearance;
  bottom?: BorderSideAppearance;
  left?: BorderSideAppearance;
}

export interface AppearanceDark {
  backgroundColor?: string;
  textColor?: string;
  borderColor?: string;
  gradient?: LinearGradientFill;
  boxShadows?: BoxShadowEffect[];
}

export interface GradientStop { color: string; position: number }
export interface LinearGradientFill { angle: number; stops: GradientStop[] }
export interface BoxShadowEffect {
  x: number;
  y: number;
  blur: number;
  spread: number;
  color: string;
  inset?: boolean;
}

export interface Appearance {
  backgroundColor?: string;
  textColor?: string;
  borderColor?: string;
  borderStyle?: BorderStyle;
  borderWidth?: number;
  borderSides?: BorderSides;
  borderRadius?: number;
  opacity?: number;
  gradient?: LinearGradientFill;
  boxShadows?: BoxShadowEffect[];
  backdropBlur?: number;
  clipContent?: boolean;
  dark?: AppearanceDark;
}

export interface ResponsiveOverride {
  x?: number;
  y?: number;
  w?: number;
  h?: number;
  isHidden?: boolean;
  appearance?: Appearance;
  textStyle?: Partial<Omit<TextProps, 'text' | 'level'>>;
}

export interface Responsive {
  tablet?: ResponsiveOverride;
  desktop?: ResponsiveOverride;
}

export type BindingTarget =
  | 'text.content'
  | 'image.source'
  | 'image.alt'
  | 'button.label'
  | 'input.value'
  | 'dropdown.value'
  | 'checkbox.checked'
  | 'switch.checked'
  | 'progress.value'
  | 'component.visible';

export interface ListItemBinding {
  source: 'list-item';
  fieldId: string;
}

export interface ComponentBinding {
  target: BindingTarget;
  value: ListItemBinding;
}

export interface Geometry {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface NodeBase {
  id: string;
  name?: string;
  isHidden?: boolean;
  isLocked?: boolean;
  styleId?: string;
  x: number;
  y: number;
  w: number;
  h: number;
  appearance?: Appearance;
  responsive?: Responsive;
  bindings?: ComponentBinding[];
}

export type IconName =
  | 'arrow-left'
  | 'arrow-right'
  | 'calendar'
  | 'check'
  | 'chevron-right'
  | 'download'
  | 'external-link'
  | 'heart'
  | 'mail'
  | 'pencil'
  | 'play'
  | 'plus'
  | 'save'
  | 'search'
  | 'share'
  | 'shopping-cart'
  | 'trash'
  | 'upload'
  | 'user';

export type AppIconName = IconName
  | 'bell'
  | 'book-open'
  | 'box'
  | 'circle-user'
  | 'folder'
  | 'graduation-cap'
  | 'grid-2x2'
  | 'image'
  | 'layout-dashboard'
  | 'log-out'
  | 'menu'
  | 'message-square'
  | 'settings'
  | 'users'
  | 'video'
  | 'volume-2'
  | 'workflow';

export interface ButtonProps {
  label: string;
  variant: 'solid' | 'outline' | 'text';
  icon?: IconName;
  iconPosition?: 'left' | 'center' | 'right';
  textStyle?: InputTextStyle;
}

export interface TextProps {
  text: string;
  level: 'display' | 'title' | 'body';
  fontFamily?: string;
  fontSize?: number;
  fontWeight?: 'normal' | 'medium' | 'semibold' | 'bold';
  lineHeight?: number;
  letterSpacing?: number;
  textAlign?: 'left' | 'center' | 'right' | 'justify';
  fontStyle?: 'normal' | 'italic';
  textTransform?: 'none' | 'uppercase' | 'lowercase' | 'capitalize';
  lineClamp?: number;
  dataBinding?: ListItemBinding;
}

export interface InputTextStyle {
  fontFamily?: string;
  fontSize?: number;
  fontWeight?: 'normal' | 'medium' | 'semibold' | 'bold';
  lineHeight?: number;
  letterSpacing?: number;
  textAlign?: 'left' | 'center' | 'right' | 'justify';
  fontStyle?: 'normal' | 'italic';
  textTransform?: 'none' | 'uppercase' | 'lowercase' | 'capitalize';
}

export interface InputProps {
  label: string;
  showLabel?: boolean;
  placeholder: string;
  inputType?: 'text' | 'email' | 'password' | 'number' | 'date';
  multiline?: boolean;
  fieldStyle?: FieldStyle;
  textStyle?: InputTextStyle;
  labelStyle?: InputTextStyle;
}

export interface ImageProps {
  src: string;
  alt: string;
  fit: 'cover' | 'contain';
}

export interface IconProps {
  icon: AppIconName;
  label: string;
  strokeWidth: number;
}

export type ContainerProps = Record<string, never>;

export interface GestureDetectorProps {
  semanticLabel: string;
}

export type MainAxisAlignment =
  | 'start'
  | 'center'
  | 'end'
  | 'space-between'
  | 'space-around'
  | 'space-evenly';

export type CrossAxisAlignment = 'start' | 'center' | 'end' | 'stretch';

export interface LinearLayoutProps {
  mainAxisAlignment: MainAxisAlignment;
  crossAxisAlignment: CrossAxisAlignment;
  gap: number;
  padding: PaddingValue;
}

export interface ListViewField {
  id: string;
  label: string;
  type: 'text' | 'number' | 'boolean' | 'date';
}

export interface ListViewItem {
  id: string;
  values: Record<string, DataValue>;
}

export interface StaticStringListViewSource {
  kind: 'static';
  items: string[];
}

export interface StaticFieldsListViewSource {
  kind: 'static';
  fields: ListViewField[];
  items: ListViewItem[];
}

export interface CollectionListViewSource {
  kind: 'collection';
  collectionId: string;
  displayFieldIds: string[];
  sortFieldId?: string;
  sortDirection?: 'asc' | 'desc';
  searchFieldId?: string;
  searchComponentId?: string;
}

export type ListViewDataSource =
  | StaticStringListViewSource
  | StaticFieldsListViewSource;

export interface ListViewProps {
  emptyText: string;
  showDividers: boolean;
  scrollDirection: 'vertical' | 'horizontal';
  crossAxisAlignment: CrossAxisAlignment;
  gap: number;
  padding: PaddingValue;
  itemSpacing?: number;
  itemBorderRadius?: number;
  itemAppearance?: Appearance;
  itemSelectedAppearance?: Appearance;
  itemPressedAppearance?: Appearance;
  selectionEnabled?: boolean;
  dividerColor?: string;
  dividerThickness?: number;
  emptyStateAppearance?: Appearance;
  emptyStateTextStyle?: InputTextStyle;
  scrollbarVisibility?: 'auto' | 'hidden';
  dataSource: ListViewDataSource;
}

export interface CheckboxProps {
  label: string;
  checked: boolean;
  fieldStyle?: FieldStyle;
}

export interface RadioProps {
  label: string;
  options: string[];
  selectedIndex: number;
}

export interface SwitchProps {
  label: string;
  checked: boolean;
  controlsTheme?: boolean;
  fieldStyle?: FieldStyle;
}

export interface DropdownProps {
  label: string;
  placeholder: string;
  options: string[];
  selectedIndex: number;
  presentation?: 'select' | 'menu';
  fieldStyle?: FieldStyle;
  menuIconSize?: number;
  menuBackgroundColor?: string;
  menuTextColor?: string;
  menuHoverColor?: string;
}

export interface SliderProps {
  label: string;
  min: number;
  max: number;
  step: number;
  value: number;
}

export interface ProgressProps {
  label: string;
  value: number;
  indeterminate: boolean;
}

export interface DividerProps {
  orientation: 'horizontal' | 'vertical';
  thickness: number;
  color?: string;
}

export interface CameraProps {
  label: string;
  facingMode: 'user' | 'environment';
  captureLabel: string;
  captureMode?: 'manual' | 'guided-face';
}

export interface FileInputProps {
  label: string;
  helperText: string;
  accept: string[];
}

export interface ChatControlStyle {
  kind: 'send' | 'input';
  width?: number;
  height?: number;
  appearance?: Appearance;
  textStyle?: InputTextStyle;
  variant?: 'solid' | 'outline' | 'text';
  fieldStyle?: FieldStyle;
}

export interface ChatStyle {
  headerTone: 'surface' | 'canvas' | 'primary' | 'muted';
  bubbleRadius: 'sharp' | 'soft' | 'rounded' | 'pill';
  userBubbleTone: 'primary' | 'accent' | 'surface' | 'canvas';
  assistantBubbleTone: 'surface' | 'canvas' | 'surface-elevated';
  composerTone: 'surface' | 'canvas' | 'surface-elevated';
  sendVariant: 'solid' | 'outline' | 'text';
  border: 'none' | 'subtle' | 'outlined';
  spacing: 'compact' | 'comfortable' | 'spacious';
  citationsTone: 'muted' | 'primary' | 'text';
  headerTextSize: 'small' | 'medium' | 'large';
  headerTextWeight: 'regular' | 'semibold' | 'bold';
  headerTextAlign: 'start' | 'center' | 'end';
  bubbleTextSize: 'small' | 'medium' | 'large';
  bubbleTextWeight: 'regular' | 'semibold' | 'bold';
  bubbleMaxWidth: 'compact' | 'normal' | 'wide';
  emptyTextSize: 'small' | 'medium' | 'large';
  emptyTextAlign: 'start' | 'center' | 'end';
  inputTextSize: 'small' | 'medium' | 'large';
  inputTextWeight: 'regular' | 'semibold' | 'bold';
  sendTextSize: 'small' | 'medium' | 'large';
  sendTextWeight: 'regular' | 'semibold' | 'bold';
  sendButton?: ChatControlStyle;
  composerInput?: ChatControlStyle;
}

export interface ChatProps {
  title: string;
  placeholder: string;
  sendLabel: string;
  emptyText: string;
  showCitations: boolean;
  fieldStyle?: FieldStyle;
  style?: ChatStyle;
}

export type ChartType = 'bar' | 'line' | 'pie';

export interface ChartStaticSeries {
  id: string;
  label: string;
  color?: string;
  values: number[];
}

export interface ChartDataSource {
  kind: 'static';
  categories: string[];
  series: ChartStaticSeries[];
}

export interface ChartProps {
  title: string;
  chartType: ChartType;
  dataSource: ChartDataSource;
  showLegend: boolean;
  showGrid: boolean;
  showValues: boolean;
  emptyText: string;
  palette: string[];
}

export interface ButtonLayoutNode extends NodeBase {
  type: 'button';
  props: ButtonProps;
}

export interface TextLayoutNode extends NodeBase {
  type: 'text';
  props: TextProps;
}

export interface IconLayoutNode extends NodeBase {
  type: 'icon';
  props: IconProps;
}

export interface InputLayoutNode extends NodeBase {
  type: 'input';
  props: InputProps;
}

export interface ImageLayoutNode extends NodeBase {
  type: 'image';
  props: ImageProps;
}

export interface ContainerLayoutNode extends NodeBase {
  type: 'container';
  props: ContainerProps;
  children: GeneratedLayoutNode[];
}

export interface GestureDetectorLayoutNode extends NodeBase {
  type: 'gesture-detector';
  props: GestureDetectorProps;
  children: GeneratedLayoutNode[];
}

export interface ColumnLayoutNode extends NodeBase {
  type: 'column';
  props: LinearLayoutProps;
  children: GeneratedLayoutNode[];
}

export interface RowLayoutNode extends NodeBase {
  type: 'row';
  props: LinearLayoutProps;
  children: GeneratedLayoutNode[];
}

export interface ListViewLayoutNode extends NodeBase {
  type: 'listview';
  props: ListViewProps;
  itemFrame: GeneratedItemFrame;
}

export interface CheckboxLayoutNode extends NodeBase {
  type: 'checkbox';
  props: CheckboxProps;
}

export interface RadioLayoutNode extends NodeBase {
  type: 'radio';
  props: RadioProps;
}

export interface SwitchLayoutNode extends NodeBase {
  type: 'switch';
  props: SwitchProps;
}

export interface DropdownLayoutNode extends NodeBase {
  type: 'dropdown';
  props: DropdownProps;
}

export interface SliderLayoutNode extends NodeBase {
  type: 'slider';
  props: SliderProps;
}

export interface ProgressLayoutNode extends NodeBase {
  type: 'progress';
  props: ProgressProps;
}

export interface DividerLayoutNode extends NodeBase {
  type: 'divider';
  props: DividerProps;
}

export interface CameraLayoutNode extends NodeBase {
  type: 'camera';
  props: CameraProps;
}

export interface FileInputLayoutNode extends NodeBase {
  type: 'file-input';
  props: FileInputProps;
}

export interface ChatLayoutNode extends NodeBase {
  type: 'chat';
  props: ChatProps;
}

export interface ChartLayoutNode extends NodeBase {
  type: 'chart';
  props: ChartProps;
}

export type GeneratedLayoutNode =
  | ButtonLayoutNode
  | TextLayoutNode
  | IconLayoutNode
  | InputLayoutNode
  | ImageLayoutNode
  | ContainerLayoutNode
  | GestureDetectorLayoutNode
  | ColumnLayoutNode
  | RowLayoutNode
  | ListViewLayoutNode
  | CheckboxLayoutNode
  | RadioLayoutNode
  | SwitchLayoutNode
  | DropdownLayoutNode
  | SliderLayoutNode
  | ProgressLayoutNode
  | DividerLayoutNode
  | CameraLayoutNode
  | FileInputLayoutNode
  | ChatLayoutNode
  | ChartLayoutNode;

export type ChildBearingLayoutNode =
  | ContainerLayoutNode
  | GestureDetectorLayoutNode
  | ColumnLayoutNode
  | RowLayoutNode
  | ListViewLayoutNode;

export interface GeneratedRecordIdentity {
  collectionId: string;
  key: string;
  source: 'record-id';
  generation: 'backend';
}

export interface GeneratedItemFrame {
  id: string;
  kind: 'container';
  role: 'repeated-item';
  constraints: {
    crossAxis: 'fill-listview';
    mainAxis: 'hug-content';
  };
  padding: PaddingValue;
  itemSpacing: number;
  itemBorderRadius: number;
  showDividers: boolean;
  recordIdentity?: GeneratedRecordIdentity;
  children: GeneratedLayoutNode[];
}

export interface GeneratedRouteParameter {
  name: string;
  source: 'record-id';
  collectionId: string;
  identifierKey: string;
}

export interface GeneratedScreen {
  screenId: string;
  path: string;
  routeParameters?: GeneratedRouteParameter[];
  appearance?: Appearance;
  viewportFill?: boolean;
  bottomAnchorNodeId?: string;
  nodes: GeneratedLayoutNode[];
}

export interface DesignColors {
  primary: string;
  accent: string;
  canvas: string;
  surface: string;
  surfaceElevated: string;
  text: string;
  textMuted: string;
  border: string;
  success: string;
  warning: string;
  danger: string;
}

export interface NamedComponentStyle {
  id: string;
  name: string;
  componentType: GeneratedLayoutNode['type'];
  appearance?: Appearance;
  textStyle?: Partial<Omit<TextProps, 'text' | 'level'>>;
}

export interface AppDesignSystem {
  colors: DesignColors;
  darkColors: DesignColors;
  typography: { bodyFontFamily: string; headingFontFamily: string };
  radii: { small: number; medium: number; large: number; pill: number };
  styles: NamedComponentStyle[];
  defaultTheme?: 'light' | 'dark' | 'system';
}

export interface GeneratedLayout {
  layoutVersion: 2;
  designSystem?: AppDesignSystem;
  screens: GeneratedScreen[];
}

export interface GeneratedRoute {
  screenId: string;
  path: string;
  parameters?: GeneratedRouteParameter[];
}

export interface ListItemContext {
  itemId: string;
  values: Record<string, DataValue>;
}

export interface RuntimeDataField {
  id: string;
  key: string;
  label: string;
  type: 'text' | 'number' | 'boolean' | 'date';
  required: boolean;
}

export interface RuntimeCollection {
  id: string;
  projectId: string;
  databaseId: string;
  name: string;
  fields: RuntimeDataField[];
  identifier?: { key: string; type: 'string'; generation: 'backend' };
  createdAt: string;
  updatedAt: string;
}

export interface RuntimeRecord {
  id: string;
  projectId: string;
  collectionId: string;
  values: Record<string, DataValue>;
  createdAt: string;
  updatedAt: string;
}

export interface GeneratedAppData {
  database: {
    id: string;
    projectId: string;
    name: string;
    createdAt: string;
    updatedAt: string;
  } | null;
  collections: RuntimeCollection[];
  recordsIncluded: false;
}

export type RuntimeEvent = 'click' | 'change' | 'load';
export type RuntimePort = 'next' | 'true' | 'false' | 'success' | 'error';

export type ValueExpression =
  | { source: 'literal'; value: string }
  | { source: 'component'; nodeId: string; property: 'value' | 'text' }
  | { source: 'list-item'; fieldId: string }
  | { source: 'session'; path: 'user.id' | 'user.name' | 'user.email' }
  | { source: 'variable'; name: string }
  | { source: 'node-output'; nodeId: string; path: string };

export interface RuntimeActionPayload {
  [key: string]: unknown;
  type: string;
  targetNodeId?: string;
  targetScreenId?: string;
  collectionId?: string;
  recordId?: string;
  recordContext?: { collectionId: string; recordId: string };
  text?: string;
  message?: string;
  name?: string;
  value?: string;
  theme?: AppThemePreference | 'toggle';
  placement?: 'append' | 'prepend';
  values?: Record<string, DataValue>;
  to?: string;
  subject?: string;
  body?: string;
  categoryFieldId?: string;
  series?: Array<{ id: string; label: string; valueFieldId: string; color?: string }>;
  fields?: Array<{ id: string; label: string; type: 'text' | 'number' | 'boolean' | 'date' }>;
}

export type RuntimeLogicNode =
  | { kind: 'trigger'; id: string; event: RuntimeEvent; position?: { x: number; y: number } }
  | {
      kind: 'condition';
      id: string;
      left: ValueExpression;
      operator: 'equals' | 'not-equals' | 'contains' | 'not-contains' | 'is-empty' | 'is-not-empty';
      compareValue: string;
      position?: { x: number; y: number };
    }
  | {
      kind: 'action';
      id: string;
      payload: RuntimeActionPayload;
      inputMappings?: Record<string, ValueExpression>;
      position?: { x: number; y: number };
    };

export interface RuntimeLogicGraph {
  id: string;
  name: string;
  sourceNodeId: string;
  purpose?: 'ui' | 'ingestion' | 'chat';
  nodes: RuntimeLogicNode[];
  edges: Array<{
    id?: string;
    fromNodeId: string;
    fromPort?: string;
    toNodeId: string;
    toPort?: string;
    kind?: 'control' | 'resource';
  }>;
}

export interface RuntimeProjectScreen {
  id: string;
  name: string;
  path?: string;
  routeParameters?: Array<{
    name: string;
    source: { kind: 'record-id'; collectionId: string; identifierKey: string };
  }>;
  appearance?: Appearance;
  viewportFill?: boolean;
  bottomAnchorNodeId?: string;
  nodes: unknown[];
  behaviors: Array<{
    id: string;
    name: string;
    event: RuntimeEvent;
    graphId: string;
    targetNodeId: string;
  }>;
  logicGraphs: RuntimeLogicGraph[];
}

export interface RuntimeProject {
  schemaVersion: number;
  id: string;
  name: string;
  projectType?: 'app' | 'website';
  createdAt: string;
  updatedAt: string;
  designSystem?: AppDesignSystem;
  screens: RuntimeProjectScreen[];
}

export function isChildBearingNode(node: GeneratedLayoutNode): node is ChildBearingLayoutNode {
  return (
    node.type === 'container' ||
    node.type === 'gesture-detector' ||
    node.type === 'column' ||
    node.type === 'row' ||
    node.type === 'listview'
  );
}
