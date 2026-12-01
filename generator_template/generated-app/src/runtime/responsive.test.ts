import { describe, expect, it } from 'vitest';
import { resolveCanvasMetrics } from './responsive';

describe('generated viewport canvas', () => {
  it('scales up on large desktops without clipping the authored design', () => {
    const metrics = resolveCanvasMetrics({ width: 1920, height: 1080 }, 'desktop');

    // 1200x800 design: width allows 1.6x, height limits it to 1.35x.
    expect(metrics.scale).toBeCloseTo(1.35, 2);
    expect(metrics.frameWidth).toBeCloseTo(1620, 0);
    expect(metrics.frameHeight).toBeCloseTo(1080, 0);
    expect(metrics.designHeight).toBe(800);
  });

  it('fills the full height of tall tablets', () => {
    const metrics = resolveCanvasMetrics({ width: 1024, height: 1366 }, 'desktop');

    expect(metrics.frameWidth).toBeCloseTo(1024, 0);
    expect(metrics.frameHeight).toBeGreaterThanOrEqual(1366);
    expect(metrics.designHeight).toBeGreaterThan(800);
  });

  it('keeps the design untouched when the viewport matches it', () => {
    const metrics = resolveCanvasMetrics({ width: 768, height: 1024 }, 'tablet');

    expect(metrics.scale).toBe(1);
    expect(metrics.frameWidth).toBe(768);
    expect(metrics.frameHeight).toBe(1024);
  });

  it('extends mobile canvases to the viewport height', () => {
    const metrics = resolveCanvasMetrics({ width: 390, height: 844 }, 'mobile');

    expect(metrics.scale).toBe(1);
    expect(metrics.frameWidth).toBe(390);
    expect(metrics.frameHeight).toBe(844);
  });

  it('keeps website content that extends below the design height visible', () => {
    const metrics = resolveCanvasMetrics({ width: 1024, height: 1366 }, 'desktop', 2_000);

    expect(metrics.designHeight).toBeGreaterThanOrEqual(2_000);
    expect(metrics.frameHeight).toBeGreaterThanOrEqual(2_000 * metrics.scale);
  });
});
