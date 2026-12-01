import { describe, expect, it } from 'vitest';
import { resolveContentSize } from './contentSizing';

describe('generated content sizing', () => {
  it('uses the same compact, small, and regular thresholds as the editor', () => {
    expect(resolveContentSize(160, 200).tier).toBe('compact');
    expect(resolveContentSize(240, 100).tier).toBe('small');
    expect(resolveContentSize(360, 260).tier).toBe('regular');
  });
});
