import { useEffect, useState, type CSSProperties } from 'react';
import { useParams } from 'react-router';
import { project } from '../generated/project';
import { layout } from '../generated/layout';
import { ComponentRenderer } from './ComponentRenderer';
import { useRuntime } from './RuntimeProvider';
import {
  DESIGN_SIZES,
  breakpointForWidth,
  geometryAtBreakpoint,
  resolveCanvasMetrics,
  useViewportSize,
} from './responsive';
import type { GeneratedScreen } from './types';
import { resolveThemeAppearance, useAppTheme } from './theme';
import { viewportFillStyle } from './layoutIntent';

/**
 * Renders one screen on a full-viewport app surface. The authored design
 * space stays fixed so absolute coordinates remain faithful; it is scaled to
 * the actual viewport width and extended to cover its height.
 */
export function ScreenRenderer({ screen }: { screen: GeneratedScreen }) {
  const runtime = useRuntime();
  const { ensureCollection, recordsByCollection, trigger } = runtime;
  const params = useParams();
  const viewport = useViewportSize();
  const visualHeight = useVisualViewportHeight();
  const theme = useAppTheme();
  const breakpoint = breakpointForWidth(viewport.width);
  const size = DESIGN_SIZES[breakpoint];
  const isWebsite = project.projectType === 'website';
  const contentBottom = screen.nodes.reduce((bottom, node) => {
    const geometry = geometryAtBreakpoint(node, breakpoint);
    return Math.max(bottom, geometry.y + geometry.h);
  }, size.height);
  const { scale, frameWidth, frameHeight, designHeight } = resolveCanvasMetrics(
    viewport,
    breakpoint,
    isWebsite ? contentBottom : 0,
  );
  const routeParameter = screen.routeParameters?.find((parameter) => params[parameter.name]);
  const routeRecordId = routeParameter ? params[routeParameter.name] : undefined;
  const routeRecord = routeParameter && routeRecordId
    ? recordsByCollection[routeParameter.collectionId]?.find((record) => record.id === routeRecordId)
    : undefined;
  const routeItem = routeRecord
    ? { itemId: routeRecord.id, values: routeRecord.values }
    : undefined;
  const designVariables = designSystemVariables(theme.theme === 'dark') as CSSProperties;
  const screenAppearance = resolveThemeAppearance(screen.appearance, theme.theme);

  useEffect(() => {
    if (routeParameter) void ensureCollection(routeParameter.collectionId).catch(() => undefined);
  }, [ensureCollection, routeParameter]);

  useEffect(() => {
    const sourceIds = project.screens
      .find((candidate) => candidate.id === screen.screenId)
      ?.behaviors.filter((behavior) => behavior.event === 'load')
      .map((behavior) => behavior.targetNodeId) ?? [];
    for (const sourceId of new Set(sourceIds)) {
      void trigger(screen.screenId, sourceId, 'load', routeItem);
    }
  }, [routeItem?.itemId, screen.screenId, trigger]);

  return (
    <main className="novy-stage">
      <div
        className={`novy-screen novy-screen-${breakpoint}`}
        data-project-type={isWebsite ? 'website' : 'app'}
        data-screen-id={screen.screenId}
        style={screenAppearanceStyle(screenAppearance)}
      >
        <div
          className="novy-screen-frame"
          style={{
            width: frameWidth,
            height: frameHeight,
          }}
        >
          <div
            className="novy-screen-content"
            data-project-type={isWebsite ? 'website' : 'app'}
            style={{
              width: size.width,
              height: designHeight,
              ...viewportFillStyle(screen.viewportFill === true, visualHeight),
              transform: scale === 1 ? undefined : `scale(${scale})`,
              ...designVariables,
              ...screenAppearanceStyle(screenAppearance),
              fontFamily: 'var(--novy-app-font-body, "Inter Variable", Inter, system-ui, sans-serif)',
            }}
          >
            {screen.nodes.map((node) => (
              <ComponentRenderer
                bottomAnchored={screen.viewportFill && node.id === screen.bottomAnchorNodeId}
                breakpoint={breakpoint}
                item={routeItem}
                key={node.id}
                node={node}
                screenId={screen.screenId}
              />
            ))}
          </div>
        </div>
      </div>
    </main>
  );
}

function designSystemVariables(dark: boolean): Record<string, string> {
  const design = layout.designSystem;
  if (!design) return {};
  const colors = dark ? design.darkColors : design.colors;
  return {
    '--novy-app-primary': colors.primary,
    '--novy-app-accent': colors.accent,
    '--novy-app-canvas': colors.canvas,
    '--novy-app-surface': colors.surface,
    '--novy-app-surface-elevated': colors.surfaceElevated,
    '--novy-app-text': colors.text,
    '--novy-app-text-muted': colors.textMuted,
    '--novy-app-border': colors.border,
    '--novy-app-success': colors.success,
    '--novy-app-warning': colors.warning,
    '--novy-app-danger': colors.danger,
    '--novy-brand': colors.primary,
    '--novy-canvas': colors.canvas,
    '--novy-surface': colors.surface,
    '--novy-surface-subtle': colors.surfaceElevated,
    '--novy-ink': colors.text,
    '--novy-ink-muted': colors.textMuted,
    '--novy-hairline': colors.border,
    '--novy-app-font-body': design.typography.bodyFontFamily,
    '--novy-app-font-heading': design.typography.headingFontFamily,
    '--novy-app-radius-sm': `${design.radii.small}px`,
    '--novy-app-radius-md': `${design.radii.medium}px`,
    '--novy-app-radius-lg': `${design.radii.large}px`,
    '--novy-app-radius-pill': `${design.radii.pill}px`,
  };
}

function useVisualViewportHeight(): number {
  const [height, setHeight] = useState(() =>
    typeof window === 'undefined' ? 780 : window.visualViewport?.height ?? window.innerHeight,
  );
  useEffect(() => {
    if (typeof window === 'undefined') return;
    const update = (): void => {
      setHeight(window.visualViewport?.height ?? window.innerHeight);
    };
    update();
    window.visualViewport?.addEventListener('resize', update);
    window.addEventListener('resize', update);
    return () => {
      window.visualViewport?.removeEventListener('resize', update);
      window.removeEventListener('resize', update);
    };
  }, []);
  return height;
}

function screenAppearanceStyle(appearance: GeneratedScreen['appearance']): CSSProperties {
  return {
    backgroundColor: appearance?.gradient ? undefined : appearance?.backgroundColor || 'var(--novy-app-canvas, var(--novy-surface))',
    backgroundImage: appearance?.gradient
      ? `linear-gradient(${appearance.gradient.angle}deg, ${appearance.gradient.stops.map((stop) => `${stop.color} ${stop.position}%`).join(', ')})`
      : undefined,
  };
}
