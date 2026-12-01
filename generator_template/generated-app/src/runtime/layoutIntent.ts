import type { CSSProperties } from 'react';

/** Shared, deterministic resolution for Phase 5 layout intent in the generated runtime. */
export function bottomAnchorFrameStyle(y: number, anchored: boolean): CSSProperties {
  return anchored
    ? { top: 'auto', bottom: 24 }
    : { top: y };
}

export function viewportFillStyle(enabled: boolean, visualHeight: number): CSSProperties {
  if (!enabled) return {};
  return {
    '--novy-viewport-height': `${visualHeight}px`,
    minHeight: 'var(--novy-viewport-height, 100dvh)',
  } as CSSProperties;
}
