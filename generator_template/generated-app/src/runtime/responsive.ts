import { useEffect, useState } from 'react';
import type {
  Breakpoint,
  ChildBearingLayoutNode,
  GeneratedLayoutNode,
  Geometry,
  ListViewLayoutNode,
  NodeBase,
  PaddingValue,
} from './types';

export interface EdgeInsets {
  top: number;
  right: number;
  bottom: number;
  left: number;
}

export interface ScreenSize {
  width: number;
  height: number;
}

export interface CanvasMetrics {
  scale: number;
  frameWidth: number;
  frameHeight: number;
  designHeight: number;
}

export const DESIGN_SIZES: Readonly<Record<Breakpoint, ScreenSize>> = {
  mobile: { width: 390, height: 780 },
  tablet: { width: 768, height: 1024 },
  desktop: { width: 1200, height: 800 },
};

const MIN_CANVAS_SCALE = 0.4;

/**
 * Maps the authored design space onto the real viewport. The canvas scales up
 * on large displays (no 1x cap) but never beyond what the viewport height can
 * show without clipping authored content; its background then fills the whole
 * viewport so no editor-like empty band remains.
 */
export function resolveCanvasMetrics(
  viewport: ScreenSize,
  breakpoint: Breakpoint,
  authoredBottom = 0,
): CanvasMetrics {
  const design = DESIGN_SIZES[breakpoint];
  const width = Number.isFinite(viewport.width) ? Math.max(1, viewport.width) : design.width;
  const height = Number.isFinite(viewport.height) ? Math.max(1, viewport.height) : design.height;
  const scale = Math.max(
    MIN_CANVAS_SCALE,
    Math.min(width / design.width, height / design.height),
  );
  const designHeight = Math.max(
    design.height,
    Number.isFinite(authoredBottom) ? authoredBottom : 0,
    Math.ceil(height / scale),
  );
  return {
    scale,
    frameWidth: design.width * scale,
    frameHeight: designHeight * scale,
    designHeight,
  };
}

export const TABLET_MIN_WIDTH = 768;
export const DESKTOP_MIN_WIDTH = 1024;

export function breakpointForWidth(width: number): Breakpoint {
  if (width >= DESKTOP_MIN_WIDTH) return 'desktop';
  if (width >= TABLET_MIN_WIDTH) return 'tablet';
  return 'mobile';
}

export function resolveEdgeInsets(padding: PaddingValue | undefined): EdgeInsets {
  if (typeof padding === 'number') {
    const value = Number.isFinite(padding) && padding > 0 ? padding : 0;
    return { top: value, right: value, bottom: value, left: value };
  }
  if (!padding) {
    return { top: 0, right: 0, bottom: 0, left: 0 };
  }
  return {
    top: finiteOrZero(padding.top),
    right: finiteOrZero(padding.right),
    bottom: finiteOrZero(padding.bottom),
    left: finiteOrZero(padding.left),
  };
}

export function geometryAtBreakpoint(node: NodeBase, breakpoint: Breakpoint): Geometry {
  const base = { x: node.x, y: node.y, w: node.w, h: node.h };
  if (breakpoint === 'mobile') return base;

  const tabletOverride = node.responsive?.tablet ?? {};
  const tablet = {
    x: tabletOverride.x ?? base.x,
    y: tabletOverride.y ?? base.y,
    w: tabletOverride.w ?? base.w,
    h: tabletOverride.h ?? base.h,
  };
  if (breakpoint === 'tablet') return tablet;

  const desktopOverride = node.responsive?.desktop ?? {};
  return {
    x: desktopOverride.x ?? tablet.x,
    y: desktopOverride.y ?? tablet.y,
    w: desktopOverride.w ?? tablet.w,
    h: desktopOverride.h ?? tablet.h,
  };
}

export function isHiddenAtBreakpoint(node: NodeBase, breakpoint: Breakpoint): boolean {
  const mobileHidden = node.isHidden === true;
  if (breakpoint === 'mobile') return mobileHidden;

  const tabletResolved = node.responsive?.tablet?.isHidden ?? mobileHidden;
  if (breakpoint === 'tablet') return tabletResolved;

  return node.responsive?.desktop?.isHidden ?? tabletResolved;
}

export function childGeometriesAtBreakpoint(
  parent: ChildBearingLayoutNode,
  breakpoint: Breakpoint,
  parentGeometryOverride?: Geometry,
): ReadonlyMap<string, Geometry> {
  if (
    parent.type === 'container' ||
    parent.type === 'gesture-detector'
  ) {
    return new Map(
      parent.children.map((child) => [child.id, geometryAtBreakpoint(child, breakpoint)]),
    );
  }
  if (parent.type === 'listview') {
    return new Map(
      parent.itemFrame.children.map((child) => [
        child.id,
        geometryAtBreakpoint(child, breakpoint),
      ]),
    );
  }

  const parentGeometry = parentGeometryOverride ?? geometryAtBreakpoint(parent, breakpoint);
  const direction = parent.type === 'row' ? 'horizontal' : 'vertical';
  const padding = resolveEdgeInsets(parent.props.padding);
  const mainStart = direction === 'vertical' ? padding.top : padding.left;
  const mainEnd = direction === 'vertical' ? padding.bottom : padding.right;
  const crossStart = direction === 'vertical' ? padding.left : padding.top;
  const crossEnd = direction === 'vertical' ? padding.right : padding.bottom;
  const baseGap = Math.max(0, parent.props.gap);
  const visibleChildren = parent.children.filter(
    (child) => !isHiddenAtBreakpoint(child, breakpoint),
  );
  const mainSize = direction === 'vertical' ? parentGeometry.h : parentGeometry.w;
  const crossSize = direction === 'vertical' ? parentGeometry.w : parentGeometry.h;
  const childMainSizes = visibleChildren.map((child) => {
    const geometry = geometryAtBreakpoint(child, breakpoint);
    return direction === 'vertical' ? geometry.h : geometry.w;
  });
  const occupied =
    childMainSizes.reduce((total, size) => total + size, 0) +
    baseGap * Math.max(0, visibleChildren.length - 1);
  const remaining = Math.max(0, mainSize - mainStart - mainEnd - occupied);
  const mainAlignment = parent.props.mainAxisAlignment;
  let mainOffset = 0;
  let gap = baseGap;
  if (mainAlignment === 'center') mainOffset = remaining / 2;
  if (mainAlignment === 'end') mainOffset = remaining;
  if (mainAlignment === 'space-between' && visibleChildren.length > 1) {
    gap += remaining / (visibleChildren.length - 1);
  }
  if (mainAlignment === 'space-around' && visibleChildren.length > 0) {
    const distributed = remaining / visibleChildren.length;
    mainOffset = distributed / 2;
    gap += distributed;
  }
  if (mainAlignment === 'space-evenly' && visibleChildren.length > 0) {
    const distributed = remaining / (visibleChildren.length + 1);
    mainOffset = distributed;
    gap += distributed;
  }

  const resolved = new Map<string, Geometry>();
  let cursor = mainStart + mainOffset;
  for (const child of parent.children) {
    const geometry = geometryAtBreakpoint(child, breakpoint);
    if (isHiddenAtBreakpoint(child, breakpoint)) {
      resolved.set(child.id, geometry);
      continue;
    }
    const childCross = direction === 'vertical' ? geometry.w : geometry.h;
    const availableCross = Math.max(0, crossSize - crossStart - crossEnd);
    let crossOffset = crossStart;
    if (parent.props.crossAxisAlignment === 'center') {
      crossOffset += Math.max(0, availableCross - childCross) / 2;
    }
    if (parent.props.crossAxisAlignment === 'end') {
      crossOffset += Math.max(0, availableCross - childCross);
    }
    const stretchedCross =
      parent.props.crossAxisAlignment === 'stretch' ? availableCross : childCross;
    resolved.set(
      child.id,
      direction === 'vertical'
        ? { x: crossOffset, y: cursor, w: stretchedCross, h: geometry.h }
        : { x: cursor, y: crossOffset, w: geometry.w, h: stretchedCross },
    );
    cursor += (direction === 'vertical' ? geometry.h : geometry.w) + gap;
  }
  return resolved;
}

export function listViewItemExtent(
  node: ListViewLayoutNode,
  geometries: ReadonlyMap<string, Geometry>,
  breakpoint: Breakpoint,
): number {
  const children = node.itemFrame.children;
  if (children.length === 0) return 44;
  const horizontal = node.props.scrollDirection === 'horizontal';
  const padding = resolveEdgeInsets(node.props.padding);
  const contentStart = horizontal ? padding.left : padding.top;
  const contentEnd = horizontal ? padding.right : padding.bottom;
  return Math.max(
    1,
    contentStart + contentEnd,
    ...children.map((child) => {
      const geometry = geometries.get(child.id) ?? geometryAtBreakpoint(child, breakpoint);
      const childEnd = horizontal ? geometry.x + geometry.w : geometry.y + geometry.h;
      return childEnd + contentEnd;
    }),
  );
}

export function useViewportSize(): ScreenSize {
  const [size, setSize] = useState<ScreenSize>(readViewportSize);

  useEffect(() => {
    const onResize = (): void => setSize(readViewportSize());
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  return size;
}

export function useViewportWidth(): number {
  return useViewportSize().width;
}

function readViewportSize(): ScreenSize {
  if (typeof window === 'undefined') return { ...DESIGN_SIZES.mobile };
  return { width: window.innerWidth, height: window.innerHeight };
}

export function isChildNode(node: GeneratedLayoutNode): boolean {
  return (
    node.type === 'container' ||
    node.type === 'gesture-detector' ||
    node.type === 'column' ||
    node.type === 'row' ||
    node.type === 'listview'
  );
}

function finiteOrZero(value: number | undefined): number {
  return typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : 0;
}
