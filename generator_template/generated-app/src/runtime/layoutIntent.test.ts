import { describe, expect, it } from 'vitest';
import { bottomAnchorFrameStyle, viewportFillStyle } from './layoutIntent';

describe('generated layout intent', () => {
  it('anchors a primary action to the bottom without mutating normal geometry', () => {
    expect(bottomAnchorFrameStyle(620, false)).toEqual({ top: 620 });
    expect(bottomAnchorFrameStyle(620, true)).toEqual({ top: 'auto', bottom: 24 });
  });

  it('uses real dynamic viewport height with a keyboard-safe fallback', () => {
    expect(viewportFillStyle(false, 500)).toEqual({});
    expect(viewportFillStyle(true, 500)).toEqual({
      '--novy-viewport-height': '500px',
      minHeight: 'var(--novy-viewport-height, 100dvh)',
    });
  });
});
