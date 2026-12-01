import {
  useEffect,
  useId,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
} from 'react';
import {
  ArrowLeft,
  ArrowRight,
  Bell,
  BookOpen,
  Box,
  Calendar,
  Check,
  ChevronRight,
  CircleUser,
  Download,
  ExternalLink,
  Folder,
  GraduationCap,
  Grid2X2,
  Heart,
  Image,
  LayoutDashboard,
  LogOut,
  Mail,
  Menu,
  MessageSquare,
  Pencil,
  Play,
  Plus,
  Save,
  Search,
  Settings,
  Share,
  ShoppingCart,
  Trash,
  Upload,
  User,
  Users,
  Video,
  Volume2,
  Workflow,
  type LucideIcon,
} from 'lucide-react';
import {
  childGeometriesAtBreakpoint,
  geometryAtBreakpoint,
  isHiddenAtBreakpoint,
  listViewItemExtent,
} from './responsive';
import { resolveThemeAppearance, useAppTheme } from './theme';
import { useRuntime } from './RuntimeProvider';
import { ChartView } from './ChartView';
import { resolveContentSize } from './contentSizing';
import { bottomAnchorFrameStyle } from './layoutIntent';
import { layout } from '../generated/layout';
import {
  assessFaceCapture,
  FACE_ANALYSIS_INTERVAL_MS,
  FACE_STABLE_DURATION_MS,
  loadFaceLandmarker,
  measureFrameQuality,
  type FaceCaptureAssessment,
} from './guidedFaceCapture';
import type {
  Appearance,
  BindingTarget,
  Breakpoint,
  ButtonLayoutNode,
  CameraLayoutNode,
  ChatLayoutNode,
  CheckboxLayoutNode,
  DataValue,
  DividerLayoutNode,
  DropdownLayoutNode,
  FileInputLayoutNode,
  GeneratedLayoutNode,
  Geometry,
  IconName,
  AppIconName,
  FieldStyle,
  IconLayoutNode,
  ImageLayoutNode,
  InputLayoutNode,
  InputTextStyle,
  ListItemBinding,
  ListItemContext,
  ListViewLayoutNode,
  NodeBase,
  ProgressLayoutNode,
  RadioLayoutNode,
  SliderLayoutNode,
  SwitchLayoutNode,
  TextLayoutNode,
} from './types';

interface ComponentRendererProps {
  node: GeneratedLayoutNode;
  screenId: string;
  breakpoint: Breakpoint;
  item?: ListItemContext;
  geometryOverride?: Geometry;
  bottomAnchored?: boolean;
}

const ICONS: Readonly<Record<IconName, LucideIcon>> = {
  'arrow-left': ArrowLeft,
  'arrow-right': ArrowRight,
  calendar: Calendar,
  check: Check,
  'chevron-right': ChevronRight,
  download: Download,
  'external-link': ExternalLink,
  heart: Heart,
  mail: Mail,
  pencil: Pencil,
  play: Play,
  plus: Plus,
  save: Save,
  search: Search,
  share: Share,
  'shopping-cart': ShoppingCart,
  trash: Trash,
  upload: Upload,
  user: User,
};

const APP_ICONS: Readonly<Record<AppIconName, LucideIcon>> = {
  ...ICONS,
  bell: Bell,
  'book-open': BookOpen,
  box: Box,
  'circle-user': CircleUser,
  folder: Folder,
  'graduation-cap': GraduationCap,
  'grid-2x2': Grid2X2,
  image: Image,
  'layout-dashboard': LayoutDashboard,
  'log-out': LogOut,
  menu: Menu,
  'message-square': MessageSquare,
  settings: Settings,
  users: Users,
  video: Video,
  'volume-2': Volume2,
  workflow: Workflow,
};

const FONT_WEIGHTS: Readonly<Record<string, number>> = {
  normal: 400,
  medium: 500,
  semibold: 600,
  bold: 700,
};

function inputTextStyleCss(style: InputTextStyle | undefined): CSSProperties {
  if (!style) return {};
  return {
    fontFamily: style.fontFamily || undefined,
    fontSize: style.fontSize && style.fontSize > 0 ? `${style.fontSize}px` : undefined,
    fontWeight: style.fontWeight ? FONT_WEIGHTS[style.fontWeight] : undefined,
    lineHeight: style.lineHeight && style.lineHeight > 0 ? style.lineHeight : undefined,
    letterSpacing: typeof style.letterSpacing === 'number' ? `${style.letterSpacing}px` : undefined,
    textAlign: style.textAlign,
    fontStyle: style.fontStyle,
    textTransform: style.textTransform === 'none' ? undefined : style.textTransform,
  };
}

/**
 * Renders one layout node. The generated app is intentionally static: visual
 * state such as inputs and switches works locally, but workflow graphs are
 * exported as metadata and are not executed in this build.
 */
export function ComponentRenderer({
  node,
  screenId,
  breakpoint,
  item,
  geometryOverride,
  bottomAnchored = false,
}: ComponentRendererProps) {
  const theme = useAppTheme();
  const runtime = useRuntime();
  if (isHiddenAtBreakpoint(node, breakpoint)) return null;
  if (!resolveBoundBoolean(node, 'component.visible', item, true)) return null;

  const geometry = geometryOverride ?? geometryAtBreakpoint(node, breakpoint);
  const contentSize = resolveContentSize(geometry.w, geometry.h);
  const namedStyle = node.styleId ? layout.designSystem?.styles.find((style) => style.id === node.styleId) : undefined;
  const appearance = resolveThemeAppearance(
    mergeAppearances(namedStyle?.appearance, node.appearance, appearanceAtBreakpoint(node, breakpoint)),
    theme.theme,
  );
  const isFormControl =
    node.type === 'input'
    || node.type === 'dropdown'
    || node.type === 'checkbox'
    || node.type === 'switch'
    || node.type === 'chat';
  const frameStyle: CSSProperties = {
    left: geometry.x,
    ...bottomAnchorFrameStyle(geometry.y, bottomAnchored),
    width: geometry.w,
    height: geometry.h,
    ...appearanceStyle(isFormControl ? undefined : appearance),
    ...(appearance?.textColor ? { '--novy-component-text': appearance.textColor } as CSSProperties : {}),
  };
  const className = [
    'novy-node',
    appearance ? 'novy-node-appearance' : '',
    appearance?.backgroundColor || appearance?.gradient ? 'novy-node-background' : '',
    appearance?.borderRadius !== undefined ? 'novy-node-radius' : '',
  ]
    .filter(Boolean)
    .join(' ');
  const semanticLabel =
    node.type === 'gesture-detector' ? node.props.semanticLabel : undefined;
  const clickable = runtime.hasBehavior(screenId, node.id, 'click');

  const frame = (content: ReactNode): ReactNode => (
    <div
      aria-label={semanticLabel}
      className={className}
      data-content-size={contentSize.tier}
      data-node-type={node.type}
      data-node-id={node.id}
      onClick={clickable ? (event) => {
        event.stopPropagation();
        void runtime.trigger(screenId, node.id, 'click', item);
      } : undefined}
      onKeyDown={clickable && semanticLabel ? (event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          void runtime.trigger(screenId, node.id, 'click', item);
        }
      } : undefined}
      role={semanticLabel ? (clickable ? 'button' : 'group') : undefined}
      style={frameStyle}
      tabIndex={semanticLabel && clickable ? 0 : undefined}
    >
      {content}
    </div>
  );

  switch (node.type) {
    case 'button':
      return frame(<ButtonView node={node} item={item} />);
    case 'text':
      return frame(<TextView node={node} item={item} override={runtime.textOverrides[node.id]} styleOverride={{ ...namedStyle?.textStyle, ...node.props, ...textStyleAtBreakpoint(node, breakpoint) }} />);
    case 'icon':
      return frame(<IconView node={node} />);
    case 'input':
      return frame(<InputView item={item} node={node} screenId={screenId} appearance={appearance} />);
    case 'image':
      return frame(<ImageView node={node} item={item} />);
    case 'checkbox':
      return frame(<CheckboxView node={node} item={item} screenId={screenId} appearance={appearance} />);
    case 'radio':
      return frame(<RadioView node={node} screenId={screenId} />);
    case 'switch':
      return frame(<SwitchView node={node} item={item} screenId={screenId} appearance={appearance} />);
    case 'dropdown':
      return frame(<DropdownView item={item} node={node} screenId={screenId} appearance={appearance} />);
    case 'slider':
      return frame(<SliderView node={node} screenId={screenId} />);
    case 'progress':
      return frame(<ProgressView node={node} item={item} />);
    case 'divider':
      return frame(<DividerView node={node} />);
    case 'camera':
      return frame(<CameraView node={node} screenId={screenId} />);
    case 'file-input':
      return frame(<FileInputView node={node} screenId={screenId} />);
    case 'chat':
      return frame(<ChatView node={node} screenId={screenId} appearance={appearance} />);
    case 'chart':
      return frame(<ChartView height={geometry.h} node={node} width={geometry.w} />);
    case 'container':
    case 'gesture-detector':
    case 'column':
    case 'row': {
      const childGeometries = childGeometriesAtBreakpoint(node, breakpoint, geometry);
      const shellClass =
        node.type === 'container'
          ? 'novy-container-fill'
          : node.type === 'gesture-detector'
            ? 'novy-gesture-fill'
            : 'novy-linear-fill';
      return frame(
        <div className={shellClass}>
          {node.children.map((child) => (
            <ComponentRenderer
              breakpoint={breakpoint}
              geometryOverride={childGeometries.get(child.id)}
              item={item}
              key={child.id}
              node={child}
              screenId={screenId}
            />
          ))}
        </div>,
      );
    }
    case 'listview': {
      const childGeometries = childGeometriesAtBreakpoint(node, breakpoint, geometry);
      return frame(
        <ListViewContent
          breakpoint={breakpoint}
          childGeometries={childGeometries}
          node={node}
          screenId={screenId}
        />,
      );
    }
  }
}

function ButtonView({ node, item }: { node: ButtonLayoutNode; item?: ListItemContext }) {
  const label = resolveBoundText(node, 'button.label', item, node.props.label);
  const Icon = node.props.icon ? ICONS[node.props.icon] : null;
  const iconPosition = node.props.iconPosition ?? 'left';
  const iconOnly = Boolean(Icon && iconPosition === 'center');

  return (
    <button
      className={`novy-button novy-button-${node.props.variant}`}
      style={inputTextStyleCss(node.props.textStyle)}
      type="button"
    >
      <span className="novy-button-content">
        {Icon && iconPosition === 'left' ? <Icon aria-hidden="true" className="novy-icon" /> : null}
        {Icon && iconPosition === 'center' ? <Icon aria-hidden="true" className="novy-icon" /> : null}
        <span className={iconOnly ? 'novy-sr-only' : 'novy-truncate'}>{label}</span>
        {Icon && iconPosition === 'right' ? <Icon aria-hidden="true" className="novy-icon" /> : null}
      </span>
    </button>
  );
}

function TextView({ node, item, override, styleOverride }: { node: TextLayoutNode; item?: ListItemContext; override?: string; styleOverride?: Partial<TextLayoutNode['props']> }) {
  const text = override ?? resolveTextContent(node, item);
  const props = styleOverride ?? node.props;
  const customSize =
    typeof props.fontSize === 'number' && props.fontSize > 0
      ? props.fontSize
      : undefined;
  const style: CSSProperties = {
    fontFamily: props.fontFamily,
    fontSize: customSize ? `${customSize}px` : undefined,
    fontWeight: props.fontWeight ? FONT_WEIGHTS[props.fontWeight] : undefined,
    lineHeight: props.lineHeight ?? (customSize ? 1.25 : undefined),
    letterSpacing: typeof props.letterSpacing === 'number' ? `${props.letterSpacing}px` : undefined,
    textAlign: props.textAlign,
    fontStyle: props.fontStyle,
    textTransform: props.textTransform === 'none' ? undefined : props.textTransform,
    display: props.lineClamp ? '-webkit-box' : undefined,
    WebkitBoxOrient: props.lineClamp ? 'vertical' : undefined,
    WebkitLineClamp: props.lineClamp,
    overflow: props.lineClamp ? 'hidden' : undefined,
  };

  return (
    <p className={`novy-text novy-text-${node.props.level}`} style={style} title={text}>
      {text}
    </p>
  );
}

function IconView({ node }: { node: IconLayoutNode }) {
  const Icon = APP_ICONS[node.props.icon];
  return (
    <span className="novy-standalone-icon">
      <Icon
        aria-hidden={node.props.label.trim() ? undefined : 'true'}
        aria-label={node.props.label.trim() || undefined}
        role={node.props.label.trim() ? 'img' : undefined}
        strokeWidth={node.props.strokeWidth}
      />
    </span>
  );
}

function InputView({ node, screenId, item, appearance }: { node: InputLayoutNode; screenId: string; item?: ListItemContext; appearance?: Appearance }) {
  const inputId = useId();
  const runtime = useRuntime();
  const controlClass = `${fieldControlClass(node.props.fieldStyle)} novy-input`;
  const controlStyle = { ...fieldControlStyle(appearance, node.props.fieldStyle), ...inputTextStyleCss(node.props.textStyle) };
  const value = runtime.componentValues[node.id]
    ?? resolveBoundText(node, 'input.value', item, '');
  const change = (next: string): void => {
    runtime.setComponentValue(node.id, next);
    void runtime.trigger(screenId, node.id, 'change', item);
  };

  return (
    <div className="novy-field-stack">
      {node.props.showLabel !== false && node.props.label ? (
        <label
          className="novy-field-label"
          htmlFor={inputId}
          style={inputTextStyleCss(node.props.labelStyle)}
        >
          {node.props.label}
        </label>
      ) : null}
      {node.props.multiline ? (
        <textarea
          className={`${controlClass} novy-textarea`}
          id={inputId}
          onChange={(event) => change(event.target.value)}
          placeholder={node.props.placeholder}
          style={controlStyle}
          value={value}
        />
      ) : (
        <input
          className={controlClass}
          id={inputId}
          onChange={(event) => change(event.target.value)}
          placeholder={node.props.placeholder}
          style={controlStyle}
          type={node.props.inputType ?? 'text'}
          value={value}
        />
      )}
    </div>
  );
}

function ImageView({ node, item }: { node: ImageLayoutNode; item?: ListItemContext }) {
  const src = resolveBoundText(node, 'image.source', item, node.props.src);
  const alt = resolveBoundText(node, 'image.alt', item, node.props.alt);

  if (!src) {
    return <div className="novy-image-placeholder">Add an image</div>;
  }
  return (
    <img
      alt={alt}
      className={`novy-image ${node.props.fit === 'contain' ? 'is-contain' : 'is-cover'}`}
      src={src}
    />
  );
}

function CheckboxView({ node, item, screenId, appearance }: { node: CheckboxLayoutNode; item?: ListItemContext; screenId: string; appearance?: Appearance }) {
  const runtime = useRuntime();
  const bound = resolveBoundBoolean(node, 'checkbox.checked', item, node.props.checked);
  const stored = runtime.componentValues[node.id];
  const [checked, setChecked] = useState(stored === undefined ? bound : stored === 'true');

  useEffect(() => {
    if (stored === undefined) setChecked(bound);
  }, [bound, stored]);

  return (
    <label className={`novy-checkbox ${fieldControlClass(node.props.fieldStyle)}`} style={fieldControlStyle(appearance, node.props.fieldStyle)}>
      <input
        checked={checked}
        className="novy-checkbox-input"
        onChange={(event) => {
          setChecked(event.target.checked);
          runtime.setComponentValue(node.id, String(event.target.checked));
          void runtime.trigger(screenId, node.id, 'change', item);
        }}
        type="checkbox"
      />
      {node.props.label ? <span>{node.props.label}</span> : null}
    </label>
  );
}

function RadioView({ node, screenId }: { node: RadioLayoutNode; screenId: string }) {
  const name = useId();
  const runtime = useRuntime();
  const [selected, setSelected] = useState(node.props.selectedIndex);
  const options = node.props.options.length > 0 ? node.props.options : ['Option'];

  return (
    <div className="novy-radio-stack">
      {node.props.label ? <span className="novy-field-label">{node.props.label}</span> : null}
      <div className="novy-radio-options">
        {options.map((option, index) => (
          <label className="novy-radio-option" key={`${option}-${index}`}>
            <input
              checked={selected === index}
              className="novy-radio-input"
              name={name}
              onChange={() => {
                setSelected(index);
                runtime.setComponentValue(node.id, option);
                void runtime.trigger(screenId, node.id, 'change');
              }}
              type="radio"
            />
            <span>{option}</span>
          </label>
        ))}
      </div>
    </div>
  );
}

function SwitchView({ node, item, screenId, appearance }: { node: SwitchLayoutNode; item?: ListItemContext; screenId: string; appearance?: Appearance }) {
  const theme = useAppTheme();
  const runtime = useRuntime();
  const bound = resolveBoundBoolean(node, 'switch.checked', item, node.props.checked);
  const controlled = node.props.controlsTheme ? theme.theme === 'dark' : undefined;
  const [checked, setChecked] = useState(bound);
  const effective = controlled ?? checked;

  useEffect(() => {
    if (controlled === undefined) setChecked(bound);
  }, [bound, controlled]);

  const toggle = (): void => {
    const next = !effective;
    if (controlled === undefined) setChecked(next);
    if (node.props.controlsTheme) theme.setTheme(next ? 'dark' : 'light');
    runtime.setComponentValue(node.id, String(next));
    void runtime.trigger(screenId, node.id, 'change', item);
  };

  return (
    <div className={`novy-switch-row ${fieldControlClass(node.props.fieldStyle)}`} style={fieldControlStyle(appearance, node.props.fieldStyle)}>
      <span className="novy-switch-label">{node.props.label}</span>
      <button
        aria-checked={effective}
        aria-label={node.props.label || 'Switch'}
        className={`novy-switch ${effective ? 'is-on' : ''}`}
        onClick={toggle}
        role="switch"
        type="button"
      >
        <span className="novy-switch-thumb" />
      </button>
    </div>
  );
}

function DropdownView({ node, screenId, item, appearance }: { node: DropdownLayoutNode; screenId: string; item?: ListItemContext; appearance?: Appearance }) {
  const selectId = useId();
  const runtime = useRuntime();
  const stored = runtime.componentValues[node.id];
  const bound = resolveBoundText(node, 'dropdown.value', item, '');
  const initialIndex = stored === undefined
    ? node.props.options.indexOf(bound)
    : node.props.options.indexOf(stored);
  const [selectedIndex, setSelectedIndex] = useState(
    initialIndex >= 0 ? initialIndex : node.props.selectedIndex,
  );
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (stored !== undefined) return;
    const boundIndex = node.props.options.indexOf(bound);
    setSelectedIndex(boundIndex >= 0 ? boundIndex : node.props.selectedIndex);
  }, [bound, node.props.options, node.props.selectedIndex, stored]);

  if (node.props.presentation === 'menu') {
    return (
      <div className="novy-action-menu">
        <button
          aria-expanded={menuOpen}
          aria-haspopup="menu"
          aria-label={node.props.label || 'Actions'}
          className="novy-action-menu-trigger"
          onClick={() => setMenuOpen((open) => !open)}
          style={node.props.menuIconSize ? { fontSize: `${node.props.menuIconSize}px` } : undefined}
          type="button"
        >
          <span aria-hidden="true">⋯</span>
        </button>
        {menuOpen ? (
          <div
            className="novy-action-menu-options"
            role="menu"
            style={{
              ...(node.props.menuBackgroundColor ? { background: node.props.menuBackgroundColor } : {}),
              ...(node.props.menuTextColor ? { color: node.props.menuTextColor } : {}),
              ...(node.props.menuHoverColor ? { ['--novy-menu-hover' as string]: node.props.menuHoverColor } as CSSProperties : {}),
            }}
          >
            {node.props.options.map((option, index) => (
              <button
                className="novy-action-menu-option"
                key={`${option}-${index}`}
                onClick={() => {
                  setSelectedIndex(index);
                  setMenuOpen(false);
                  runtime.setComponentValue(node.id, option);
                  void runtime.trigger(screenId, node.id, 'change');
                }}
                role="menuitem"
                type="button"
              >
                {option}
              </button>
            ))}
          </div>
        ) : null}
      </div>
    );
  }

  return (
    <div className="novy-field-stack">
      {node.props.label ? (
        <label className="novy-field-label" htmlFor={selectId}>
          {node.props.label}
        </label>
      ) : null}
      <select
        className={`${fieldControlClass(node.props.fieldStyle)} novy-select`}
        id={selectId}
        style={fieldControlStyle(appearance, node.props.fieldStyle)}
        onChange={(event) => {
          const index = Number(event.target.value);
          setSelectedIndex(index);
          runtime.setComponentValue(node.id, node.props.options[index] ?? '');
          void runtime.trigger(screenId, node.id, 'change');
        }}
        value={selectedIndex}
      >
        <option value={-1}>{node.props.placeholder}</option>
        {node.props.options.map((option, index) => (
          <option key={`${option}-${index}`} value={index}>
            {option}
          </option>
        ))}
      </select>
    </div>
  );
}

function SliderView({ node, screenId }: { node: SliderLayoutNode; screenId: string }) {
  const runtime = useRuntime();
  const [value, setValue] = useState(node.props.value);

  return (
    <div className="novy-field-stack">
      {node.props.label ? (
        <span className="novy-field-label">
          {node.props.label}: {value}
        </span>
      ) : null}
      <input
        className="novy-slider"
        max={node.props.max}
        min={node.props.min}
        onChange={(event) => {
          const next = Number(event.target.value);
          setValue(next);
          runtime.setComponentValue(node.id, String(next));
          void runtime.trigger(screenId, node.id, 'change');
        }}
        step={node.props.step}
        type="range"
        value={value}
      />
    </div>
  );
}

function ProgressView({ node, item }: { node: ProgressLayoutNode; item?: ListItemContext }) {
  const value = Math.min(
    100,
    Math.max(0, resolveBoundNumber(node, 'progress.value', item, node.props.value)),
  );

  return (
    <div className="novy-field-stack">
      {node.props.label ? <span className="novy-field-label">{node.props.label}</span> : null}
      <div className="novy-progress">
        <div
          className={`novy-progress-fill ${node.props.indeterminate ? 'is-indeterminate' : ''}`}
          style={node.props.indeterminate ? undefined : { width: `${value}%` }}
        />
      </div>
    </div>
  );
}

function DividerView({ node }: { node: DividerLayoutNode }) {
  const lineStyle: CSSProperties = {
    ...(node.props.color ? { backgroundColor: node.props.color } : {}),
  };
  if (node.props.orientation === 'vertical') {
    return (
      <div className="novy-divider-vertical">
        <div className="novy-divider-line" style={{ ...lineStyle, width: node.props.thickness }} />
      </div>
    );
  }
  return (
    <div className="novy-divider-horizontal">
      <div className="novy-divider-line" style={{ ...lineStyle, height: node.props.thickness }} />
    </div>
  );
}

function CameraView({ node, screenId }: { node: CameraLayoutNode; screenId: string }) {
  const runtime = useRuntime();
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const animationFrameRef = useRef<number | null>(null);
  const qualityCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const captureStartedRef = useRef(false);
  const [status, setStatus] = useState<'idle' | 'requesting' | 'ready' | 'captured' | 'error'>(
    'idle',
  );
  const [error, setError] = useState('');
  const [captured, setCaptured] = useState<string | null>(null);
  const [guidance, setGuidance] = useState('Position one face inside the oval.');
  const [captureProgress, setCaptureProgress] = useState(0);
  const [faceReady, setFaceReady] = useState(false);

  useEffect(() => () => {
    stopGuidance(animationFrameRef);
    stopStream(streamRef.current);
  }, []);
  useEffect(() => () => {
    if (captured) URL.revokeObjectURL(captured);
  }, [captured]);

  async function enableCamera(): Promise<void> {
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('Camera access is unavailable in this browser.');
      setStatus('error');
      return;
    }
    setStatus('requesting');
    setError('');
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: node.props.facingMode },
        audio: false,
      });
      stopStream(streamRef.current);
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setStatus('ready');
      captureStartedRef.current = false;
      if (node.props.captureMode === 'guided-face' && videoRef.current) {
        void startGuidedCapture(videoRef.current);
      }
    } catch {
      setError('Camera permission was denied or the camera is unavailable.');
      setStatus('error');
    }
  }

  function capture(): void {
    if (captureStartedRef.current) return;
    captureStartedRef.current = true;
    stopGuidance(animationFrameRef);
    const video = videoRef.current;
    if (!video || video.videoWidth <= 0 || video.videoHeight <= 0) {
      captureStartedRef.current = false;
      return;
    }
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext('2d');
    if (!context) {
      captureStartedRef.current = false;
      return;
    }
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (!blob) {
        setError('The camera image could not be captured.');
        setStatus('error');
        captureStartedRef.current = false;
        return;
      }
      setCaptured(URL.createObjectURL(blob));
      runtime.registerMedia(node.id, blob);
      void runtime.trigger(screenId, node.id, 'change');
      setStatus('captured');
      stopStream(streamRef.current);
      streamRef.current = null;
    }, 'image/jpeg', 0.85);
  }

  function retake(): void {
    if (captured) URL.revokeObjectURL(captured);
    setCaptured(null);
    runtime.registerMedia(node.id, null);
    setCaptureProgress(0);
    setFaceReady(false);
    setGuidance('Position one face inside the oval.');
    void enableCamera();
  }

  async function startGuidedCapture(video: HTMLVideoElement): Promise<void> {
    setGuidance('Loading private on-device face guidance…');
    setCaptureProgress(0);
    setFaceReady(false);
    qualityCanvasRef.current ??= document.createElement('canvas');
    try {
      const landmarker = await loadFaceLandmarker();
      if (streamRef.current === null || captureStartedRef.current) return;
      let lastAnalysis = 0;
      let lastVideoTime = -1;
      let stableSince: number | null = null;
      let previous: FaceCaptureAssessment | null = null;
      const analyze = (now: number): void => {
        if (streamRef.current === null || captureStartedRef.current) return;
        if (video.readyState >= 2 && video.currentTime !== lastVideoTime
          && now - lastAnalysis >= FACE_ANALYSIS_INTERVAL_MS) {
          lastAnalysis = now;
          lastVideoTime = video.currentTime;
          try {
            const result = landmarker.detectForVideo(video, now);
            const assessment = assessFaceCapture(
              result.faceLandmarks,
              measureFrameQuality(video, qualityCanvasRef.current!, result.faceLandmarks[0]),
            );
            const moved = assessment.ready && previous?.ready
              && (Math.abs((assessment.centerX ?? 0) - (previous.centerX ?? 0)) > 0.018
                || Math.abs((assessment.centerY ?? 0) - (previous.centerY ?? 0)) > 0.018
                || Math.abs((assessment.faceWidth ?? 0) - (previous.faceWidth ?? 0)) > 0.025);
            setGuidance(assessment.message);
            setFaceReady(assessment.ready);
            if (!assessment.ready || moved) {
              stableSince = null;
              setCaptureProgress(0);
            } else {
              stableSince ??= now;
              const elapsed = now - stableSince;
              setCaptureProgress(Math.min(100, elapsed / FACE_STABLE_DURATION_MS * 100));
              if (elapsed >= FACE_STABLE_DURATION_MS) {
                capture();
                return;
              }
            }
            previous = assessment;
          } catch {
            setFaceReady(false);
            setGuidance('Automatic checks are unavailable. Use Capture now.');
            setCaptureProgress(0);
            return;
          }
        }
        animationFrameRef.current = requestAnimationFrame(analyze);
      };
      animationFrameRef.current = requestAnimationFrame(analyze);
    } catch {
      setFaceReady(false);
      setGuidance('Automatic checks are unavailable. Use Capture now.');
    }
  }

  if (status === 'idle' || status === 'error') {
    return (
      <div className="novy-camera-placeholder">
        <span className="novy-camera-title">{node.props.label || 'Camera'}</span>
        {error ? (
          <p className="novy-camera-error" role="alert">
            {error}
          </p>
        ) : null}
        <button className="novy-button novy-button-solid novy-camera-button" onClick={() => void enableCamera()} type="button">
          Enable camera
        </button>
      </div>
    );
  }

  return (
    <div className="novy-camera">
      {captured ? (
        <img alt="Captured camera preview" className="novy-camera-media" src={captured} />
      ) : (
        <video
          aria-label={node.props.label || 'Camera preview'}
          autoPlay
          className={`novy-camera-media ${node.props.facingMode === 'user' ? 'is-mirrored' : ''} ${status === 'ready' ? '' : 'is-hidden'}`}
          muted
          playsInline
          ref={videoRef}
        />
      )}
      {status === 'ready' && node.props.captureMode === 'guided-face' ? (
        <div className="novy-face-guide" aria-hidden="true">
          <div className={`novy-face-oval ${faceReady ? 'is-ready' : ''}`} />
          <div className="novy-face-progress">
            <div style={{ width: `${captureProgress}%` }} />
          </div>
        </div>
      ) : null}
      {status === 'ready' && node.props.captureMode === 'guided-face' ? (
        <p className="novy-face-guidance" aria-live="polite" role="status">
          {guidance}
        </p>
      ) : null}
      <div className="novy-camera-actions">
        {status === 'requesting' ? (
          <span role="status">Requesting camera…</span>
        ) : null}
        {status === 'ready' ? (
          <button className="novy-button novy-button-solid novy-camera-button" onClick={capture} type="button">
            {node.props.captureLabel || 'Capture'}
          </button>
        ) : null}
        {status === 'captured' ? (
          <button className="novy-button novy-button-outline novy-camera-button" onClick={retake} type="button">
            Retake
          </button>
        ) : null}
      </div>
    </div>
  );
}

function FileInputView({ node, screenId }: { node: FileInputLayoutNode; screenId: string }) {
  const runtime = useRuntime();
  const inputId = useId();
  const [filename, setFilename] = useState('');
  return (
    <label className="novy-file-input" htmlFor={inputId}>
      <span className="novy-file-input-title">{node.props.label}</span>
      <span className="novy-file-input-help">{filename || node.props.helperText}</span>
      <input
        accept={node.props.accept.join(',')}
        aria-label={node.props.label}
        id={inputId}
        onChange={(event) => {
          const file = event.target.files?.[0];
          if (!file) return;
          setFilename(file.name);
          runtime.registerMedia(node.id, file);
          void runtime.trigger(screenId, node.id, 'change');
        }}
        type="file"
      />
    </label>
  );
}

function ChatView({ node, screenId, appearance }: { node: ChatLayoutNode; screenId: string; appearance?: Appearance }) {
  const runtime = useRuntime();
  const [draft, setDraft] = useState('');
  const messages = runtime.localItemsByListView[node.id] ?? [];
  const isThinking = runtime.pendingChatNodeIds.has(node.id);
  const style = node.props.style;
  const tone = (token: string): string => ({
    surface: 'var(--novy-app-surface)',
    canvas: 'var(--novy-app-canvas)',
    primary: 'var(--novy-app-primary)',
    accent: 'var(--novy-app-accent)',
    muted: 'var(--novy-app-text-muted)',
    text: 'var(--novy-app-text)',
    'surface-elevated': 'var(--novy-app-surface-elevated)',
  }[token] ?? 'var(--novy-app-surface)');
  const radius = (token: NonNullable<typeof style>['bubbleRadius']): string => ({
    sharp: 'var(--novy-app-radius-sm)',
    soft: 'var(--novy-app-radius-md)',
    rounded: 'var(--novy-app-radius-lg)',
    pill: 'var(--novy-app-radius-pill)',
  }[token]);
  const spacing = (token: NonNullable<typeof style>['spacing']): string => ({
    compact: '6px',
    comfortable: '12px',
    spacious: '18px',
  }[token]);
  const textSize = (token: 'small' | 'medium' | 'large'): string => ({
    small: '12px',
    medium: '14px',
    large: '16px',
  }[token]);
  const textWeight = (token: 'regular' | 'semibold' | 'bold'): string => ({
    regular: '400',
    semibold: '600',
    bold: '700',
  }[token]);
  const align = (token: 'start' | 'center' | 'end'): 'left' | 'center' | 'right' => ({
    start: 'left',
    center: 'center',
    end: 'right',
  } as const)[token];
  const bubbleWidth = (token: 'compact' | 'normal' | 'wide'): string => ({
    compact: '65%',
    normal: '85%',
    wide: '100%',
  }[token]);
  const inputControl = style?.composerInput;
  const sendControl = style?.sendButton;
  const controlTextStyle = (
    text: NonNullable<NonNullable<typeof style>['composerInput']>['textStyle'],
  ): CSSProperties => ({
    fontFamily: text?.fontFamily || undefined,
    fontSize: text?.fontSize ? `${text.fontSize}px` : undefined,
    fontWeight: text?.fontWeight || undefined,
    lineHeight: text?.lineHeight || undefined,
    letterSpacing: text?.letterSpacing ? `${text.letterSpacing}px` : undefined,
    textAlign: text?.textAlign || undefined,
    fontStyle: text?.fontStyle || undefined,
    textTransform: text?.textTransform || undefined,
  });
  const transcriptEndRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    transcriptEndRef.current?.scrollIntoView?.({ block: 'nearest' });
  }, [isThinking, messages.length]);
  return (
    <div className="novy-chat" style={style ? {
      background: tone(style.composerTone),
      border: style.border === 'none' ? 'none' : undefined,
      borderColor: style.border === 'outlined' ? 'var(--novy-app-border)' : undefined,
      borderRadius: radius(style.bubbleRadius),
    } : undefined}>
      <div className="novy-chat-header" style={style ? {
        background: tone(style.headerTone),
        color: style.headerTone === 'primary' ? '#fff' : 'var(--novy-app-text)',
        padding: `${spacing(style.spacing)} 16px`,
        fontSize: textSize(style.headerTextSize),
        fontWeight: textWeight(style.headerTextWeight),
        textAlign: align(style.headerTextAlign),
      } : undefined}>{node.props.title}</div>
      <div aria-live="polite" className="novy-chat-messages" style={style ? { gap: spacing(style.spacing), padding: spacing(style.spacing) } : undefined}>
        {messages.length === 0 ? <p className="novy-chat-empty" style={style ? {
          fontSize: textSize(style.emptyTextSize),
          textAlign: align(style.emptyTextAlign),
        } : undefined}>{node.props.emptyText}</p> : null}
        {messages.map((message) => {
          const role = message.values.role === 'user' ? 'user' : 'assistant';
          return (
            <div className={`novy-chat-bubble novy-chat-bubble-${role}`} key={message.itemId} style={style ? {
              background: tone(role === 'user' ? style.userBubbleTone : style.assistantBubbleTone),
              borderRadius: radius(style.bubbleRadius),
              padding: spacing(style.spacing),
              maxWidth: bubbleWidth(style.bubbleMaxWidth),
              fontSize: textSize(style.bubbleTextSize),
              fontWeight: textWeight(style.bubbleTextWeight),
            } : undefined}>
              <p>{String(message.values.text ?? '')}</p>
              {node.props.showCitations && message.values.citations ? (
                <p className="novy-chat-citations" style={style ? { color: tone(style.citationsTone) } : undefined}>{String(message.values.citations)}</p>
              ) : null}
            </div>
          );
        })}
        {isThinking ? (
          <div
            aria-label="Assistant is thinking"
            className="novy-chat-bubble novy-chat-bubble-assistant novy-chat-thinking"
            role="status"
          >
            <span aria-hidden="true" className="novy-chat-thinking-dot" />
            <span aria-hidden="true" className="novy-chat-thinking-dot" />
            <span aria-hidden="true" className="novy-chat-thinking-dot" />
          </div>
        ) : null}
        <div aria-hidden="true" ref={transcriptEndRef} />
      </div>
      <form
        className="novy-chat-composer"
        onSubmit={(event) => {
          event.preventDefault();
          const question = draft.trim();
          if (!question) return;
          setDraft('');
          void runtime.submitChat(screenId, node.id, question);
        }}
      >
        <input
          aria-label={node.props.placeholder}
          className={fieldControlClass(node.props.fieldStyle)}
          disabled={isThinking}
          onChange={(event) => setDraft(event.target.value)}
          placeholder={node.props.placeholder}
          style={{
            ...fieldControlStyle(appearance, inputControl?.fieldStyle ?? node.props.fieldStyle),
            ...(inputControl?.appearance
              ? fieldControlStyle(inputControl.appearance, inputControl.fieldStyle)
              : {}),
            ...(style ? { fontSize: textSize(style.inputTextSize), fontWeight: textWeight(style.inputTextWeight) } : {}),
            ...controlTextStyle(inputControl?.textStyle),
            width: inputControl?.width ? `${inputControl.width}px` : undefined,
            height: inputControl?.height ? `${inputControl.height}px` : undefined,
          }}
          value={draft}
        />
        <button className="novy-button novy-button-solid" disabled={isThinking} style={style ? {
          ...(sendControl?.appearance
            ? appearanceStyle(sendControl.appearance)
            : {
              background: style.sendVariant === 'solid' ? 'var(--novy-app-primary)' : 'transparent',
              border: style.sendVariant === 'outline' ? '1px solid var(--novy-app-border)' : undefined,
              color: style.sendVariant === 'text' ? 'var(--novy-app-primary)' : '#fff',
            }),
          fontSize: textSize(style.sendTextSize),
          fontWeight: textWeight(style.sendTextWeight),
          ...controlTextStyle(sendControl?.textStyle),
          width: sendControl?.width ? `${sendControl.width}px` : undefined,
          height: sendControl?.height ? `${sendControl.height}px` : undefined,
        } : undefined} type="submit">{node.props.sendLabel}</button>
      </form>
    </div>
  );
}

function ListViewContent({
  node,
  breakpoint,
  childGeometries,
  screenId,
}: {
  node: ListViewLayoutNode;
  breakpoint: Breakpoint;
  childGeometries: ReadonlyMap<string, Geometry>;
  screenId: string;
}) {
  const theme = useAppTheme();
  const runtime = useRuntime();
  const [pressedItemId, setPressedItemId] = useState<string | null>(null);
  const records = resolveListViewRecords(
    node,
    runtime.listItemsByListView[node.id] ?? [],
    runtime.localItemsByListView[node.id] ?? [],
  );
  const vertical = node.props.scrollDirection === 'vertical';
  const spacing = Math.max(
    0,
    node.itemFrame?.itemSpacing ?? node.props.itemSpacing ?? 0,
  );
  const radius = Math.max(
    0,
    node.itemFrame?.itemBorderRadius ?? node.props.itemBorderRadius ?? 0,
  );
  const showDividers = node.itemFrame?.showDividers ?? node.props.showDividers;
  const itemExtent = listViewItemExtent(node, childGeometries, breakpoint);
  const itemAppearance = resolveThemeAppearance(node.props.itemAppearance, theme.theme);
  const selectedAppearance = resolveThemeAppearance(node.props.itemSelectedAppearance, theme.theme);
  const pressedAppearance = resolveThemeAppearance(node.props.itemPressedAppearance, theme.theme);
  const emptyAppearance = resolveThemeAppearance(node.props.emptyStateAppearance, theme.theme);
  const dividerStyle: CSSProperties = {
    ...(node.props.dividerColor ? { borderColor: node.props.dividerColor } : {}),
    ...(node.props.dividerThickness !== undefined
      ? { borderTopWidth: node.props.dividerThickness, borderLeftWidth: node.props.dividerThickness }
      : {}),
  };
  const listStyle: CSSProperties = {
    gap: spacing,
    ...(node.props.scrollbarVisibility === 'hidden'
      ? { scrollbarWidth: 'none' } as CSSProperties
      : {}),
  };
  const listClassName = [
    'novy-listview',
    vertical ? 'novy-listview-vertical' : 'novy-listview-horizontal',
    node.props.scrollbarVisibility === 'hidden' ? 'novy-listview-no-scrollbar' : '',
  ].filter(Boolean).join(' ');

  if (records.length === 0) {
    return (
      <div
        className="novy-listview-empty"
        style={{ ...appearanceStyle(emptyAppearance), ...node.props.emptyStateTextStyle }}
      >
        {node.props.emptyText || 'No items yet'}
      </div>
    );
  }

  return (
    <div className={listClassName} role="list" style={listStyle}>
      {records.map((record, index) => {
        const key = `${record.itemId}-${index}`;
        const selected = Boolean(
          node.props.selectionEnabled
          && runtime.selectedItemByListView[node.id] === record.itemId,
        );
        const rowStyle: CSSProperties = {
          width: vertical ? '100%' : itemExtent,
          height: vertical ? itemExtent : '100%',
          ...appearanceStyle(itemAppearance),
          ...(selected ? appearanceStyle(selectedAppearance) : {}),
          ...(pressedItemId === key ? appearanceStyle(pressedAppearance) : {}),
          ...(showDividers && index > 0 ? dividerStyle : {}),
          borderRadius: radius,
          overflow: radius > 0 ? 'hidden' : undefined,
        };
        return (
          <div
            className={`novy-listview-item ${
              showDividers && index > 0
                ? vertical
                  ? 'novy-listview-divider-top'
                  : 'novy-listview-divider-left'
                : ''
            }`}
            key={key}
            onClick={node.props.selectionEnabled
              ? () => runtime.selectListItem(node.id, record.itemId)
              : undefined}
            onPointerCancel={() => setPressedItemId(null)}
            onPointerDown={node.props.itemPressedAppearance
              ? () => setPressedItemId(key)
              : undefined}
            onPointerLeave={() => setPressedItemId(null)}
            onPointerUp={() => setPressedItemId(null)}
            role="listitem"
            style={rowStyle}
          >
            {node.itemFrame.children.length > 0 ? (
              node.itemFrame.children.map((child) => (
                <ComponentRenderer
                  breakpoint={breakpoint}
                  geometryOverride={childGeometries.get(child.id)}
                  item={record}
                  key={child.id}
                  node={child}
                  screenId={screenId}
                />
              ))
            ) : (
              <FallbackListItem index={index} node={node} record={record} />
            )}
          </div>
        );
      })}
    </div>
  );
}

function FallbackListItem({
  node,
  record,
  index,
}: {
  node: ListViewLayoutNode;
  record: ListItemContext;
  index: number;
}) {
  const source = node.props.dataSource;
  const fieldIds = 'fields' in source
    ? source.fields.map((field) => field.id)
    : ['value'];

  return (
    <div className="novy-listview-fallback">
      {fieldIds.length > 0 ? (
        fieldIds.map((fieldId) => (
          <span key={fieldId}>{String(record.values[fieldId] ?? '')}</span>
        ))
      ) : (
        <span>Item {index + 1}</span>
      )}
    </div>
  );
}

function resolveListViewRecords(
  node: ListViewLayoutNode,
  loadedItems: readonly ListItemContext[],
  localItems: readonly ListItemContext[],
): ListItemContext[] {
  if (loadedItems.length > 0) return [...loadedItems, ...localItems];
  const source = node.props.dataSource;
  if ('fields' in source) {
    return [...source.items.map((item) => ({ itemId: item.id, values: item.values })), ...localItems];
  }
  return [...source.items.map((value, index) => ({
    itemId: `${node.id}-${index}`,
    values: { value },
  })), ...localItems];
}

function resolveTextContent(node: TextLayoutNode, item?: ListItemContext): string {
  const base = readBoundValue(node, 'text.content', item);
  if (base !== undefined && base !== null) return String(base);
  const dataBinding = node.props.dataBinding;
  if (dataBinding && item) {
    const value = item.values[dataBinding.fieldId];
    if (value !== undefined && value !== null) return String(value);
  }
  return node.props.text;
}

function readBoundValue(
  node: NodeBase,
  target: BindingTarget,
  item?: ListItemContext,
): DataValue | undefined {
  if (!item) return undefined;
  const binding = findBinding(node, target);
  if (!binding) return undefined;
  return item.values[binding.fieldId];
}

function findBinding(node: NodeBase, target: BindingTarget): ListItemBinding | undefined {
  return node.bindings?.find((binding) => binding.target === target)?.value;
}

function resolveBoundText(
  node: NodeBase,
  target: BindingTarget,
  item: ListItemContext | undefined,
  fallback: string,
): string {
  const value = readBoundValue(node, target, item);
  if (typeof value === 'string' || typeof value === 'number' || typeof value === 'boolean') {
    return String(value);
  }
  return fallback;
}

function resolveBoundBoolean(
  node: NodeBase,
  target: BindingTarget,
  item: ListItemContext | undefined,
  fallback: boolean,
): boolean {
  const value = readBoundValue(node, target, item);
  return typeof value === 'boolean' ? value : fallback;
}

function resolveBoundNumber(
  node: NodeBase,
  target: BindingTarget,
  item: ListItemContext | undefined,
  fallback: number,
): number {
  const value = readBoundValue(node, target, item);
  return typeof value === 'number' && Number.isFinite(value) ? value : fallback;
}

function borderSideStyles(
  appearance: Appearance | undefined,
  borderStyle: 'solid' | 'dashed' | 'none' | undefined,
  hasVisibleBorder: boolean,
): CSSProperties {
  if (!appearance?.borderSides) return {};
  const sharedWidth = hasVisibleBorder
    ? appearance.borderWidth ?? 1
    : borderStyle === 'none' ? 0 : undefined;
  const sharedColor = hasVisibleBorder
    ? appearance.borderColor || 'var(--novy-hairline)'
    : undefined;
  const sideCss = (side: 'top' | 'right' | 'bottom' | 'left'): CSSProperties => {
    const custom = appearance.borderSides?.[side];
    if (!custom) return {};
    const cap = side[0].toUpperCase() + side.slice(1);
    const style = custom.style ?? borderStyle;
    if (style === 'none') {
      return { [`border${cap}Style`]: 'none', [`border${cap}Width`]: 0 } as CSSProperties;
    }
    const css: Record<string, string | number> = { [`border${cap}Style`]: style ?? 'solid' };
    if (custom.width !== undefined) css[`border${cap}Width`] = custom.width;
    else if (sharedWidth !== undefined) css[`border${cap}Width`] = sharedWidth;
    if (custom.color !== undefined) css[`border${cap}Color`] = custom.color;
    else if (sharedColor !== undefined) css[`border${cap}Color`] = sharedColor;
    return css as CSSProperties;
  };
  return {
    ...sideCss('top'),
    ...sideCss('right'),
    ...sideCss('bottom'),
    ...sideCss('left'),
  };
}

export function fieldControlStyle(
  appearance: Appearance | undefined,
  fieldStyle: FieldStyle | undefined,
): CSSProperties {
  const base = appearanceStyle(appearance);
  if (fieldStyle === 'underline') {
    return {
      ...base,
      background: 'transparent',
      backgroundImage: undefined,
      borderStyle: 'none',
      borderWidth: 0,
      borderBottomStyle: 'solid',
      borderBottomWidth: appearance?.borderSides?.bottom?.width ?? appearance?.borderWidth ?? 1,
      borderBottomColor: (
        appearance?.borderSides?.bottom?.color
        ?? appearance?.borderColor
        ?? 'var(--novy-hairline)'
      ),
      borderRadius: 0,
      paddingLeft: 0,
      paddingRight: 0,
    };
  }
  if (fieldStyle === 'filled') {
    return {
      ...base,
      borderStyle: 'none',
      borderWidth: 0,
      backgroundColor: appearance?.backgroundColor || 'var(--novy-surface-elevated)',
      backgroundImage: undefined,
    };
  }
  return base;
}

export function fieldControlClass(fieldStyle: FieldStyle | undefined): string {
  return `novy-field novy-field-${fieldStyle ?? 'outline'}`;
}

function appearanceStyle(appearance: Appearance | undefined): CSSProperties {
  if (!appearance) return {};
  const borderStyle =
    appearance.borderStyle === 'none'
      ? 'none'
      : appearance.borderStyle ?? (appearance.borderColor ? 'solid' : undefined);
  const hasVisibleBorder = borderStyle === 'solid' || borderStyle === 'dashed';
  return {
    backgroundColor: appearance.gradient ? undefined : appearance.backgroundColor || undefined,
    backgroundImage: appearance.gradient ? linearGradientCss(appearance.gradient) : undefined,
    color: appearance.textColor || undefined,
    borderColor: hasVisibleBorder
      ? appearance.borderColor || 'var(--novy-hairline)'
      : undefined,
    borderStyle,
    borderWidth: hasVisibleBorder ? appearance.borderWidth ?? 1 : appearance.borderStyle === 'none' ? 0 : undefined,
    ...borderSideStyles(appearance, borderStyle, hasVisibleBorder),
    borderRadius: appearance.borderRadius,
    opacity: appearance.opacity,
    boxShadow: appearance.boxShadows?.map((shadow) => `${shadow.inset ? 'inset ' : ''}${shadow.x}px ${shadow.y}px ${shadow.blur}px ${shadow.spread}px ${shadow.color}`).join(', ') || undefined,
    backdropFilter: appearance.backdropBlur ? `blur(${appearance.backdropBlur}px)` : undefined,
    overflow: appearance.clipContent === false ? 'visible' : appearance.clipContent || appearance.borderRadius ? 'hidden' : undefined,
  };
}

function mergeAppearances(...values: Array<Appearance | undefined>): Appearance | undefined {
  const present = values.filter((value): value is Appearance => Boolean(value));
  if (present.length === 0) return undefined;
  return present.reduce<Appearance>((merged, value) => ({
    ...merged,
    ...value,
    dark: merged.dark || value.dark ? { ...merged.dark, ...value.dark } : undefined,
  }), {});
}

function appearanceAtBreakpoint(node: GeneratedLayoutNode, breakpoint: Breakpoint): Appearance | undefined {
  if (breakpoint === 'mobile') return undefined;
  const tablet = node.responsive?.tablet?.appearance;
  return breakpoint === 'tablet' ? tablet : mergeAppearances(tablet, node.responsive?.desktop?.appearance);
}

function textStyleAtBreakpoint(node: TextLayoutNode, breakpoint: Breakpoint) {
  if (breakpoint === 'mobile') return undefined;
  const tablet = node.responsive?.tablet?.textStyle;
  return breakpoint === 'tablet' ? tablet : { ...tablet, ...node.responsive?.desktop?.textStyle };
}

function linearGradientCss(gradient: NonNullable<Appearance['gradient']>): string {
  return `linear-gradient(${gradient.angle}deg, ${gradient.stops.map((stop) => `${stop.color} ${stop.position}%`).join(', ')})`;
}

function stopStream(stream: MediaStream | null): void {
  stream?.getTracks().forEach((track) => track.stop());
}

function stopGuidance(animationFrameRef: { current: number | null }): void {
  if (animationFrameRef.current !== null) cancelAnimationFrame(animationFrameRef.current);
  animationFrameRef.current = null;
}
