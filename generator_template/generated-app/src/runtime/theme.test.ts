import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AppThemeProvider, resolveAppTheme } from './theme';

afterEach(() => vi.unstubAllGlobals());

describe('generated app theme', () => {
  it('resolves explicit and system preferences', () => {
    expect(resolveAppTheme('light', 'dark')).toBe('light');
    expect(resolveAppTheme('dark', 'light')).toBe('dark');
    expect(resolveAppTheme('system', 'dark')).toBe('dark');
  });

  it('restores a project-scoped preference before the first render', () => {
    const getItem = vi.fn((key: string) => key === 'project_one' ? 'dark' : null);
    vi.stubGlobal('window', {
      localStorage: { getItem },
      matchMedia: () => ({ matches: false }),
    });

    expect(renderToStaticMarkup(createElement(AppThemeProvider, { storageKey: 'project_one' }))).toContain('novy-app-theme-dark');
    expect(renderToStaticMarkup(createElement(AppThemeProvider, { storageKey: 'project_two' }))).toContain('novy-app-theme-light');
    expect(getItem).toHaveBeenCalledWith('project_one');
  });

  it('uses the project default theme when no explicit preference is stored', () => {
    vi.stubGlobal('window', {
      localStorage: { getItem: () => null },
      matchMedia: () => ({ matches: false }),
    });

    expect(renderToStaticMarkup(createElement(AppThemeProvider, {
      defaultTheme: 'dark',
      storageKey: 'project_default',
    }))).toContain('novy-app-theme-dark');
  });

  it('keeps an explicit stored preference over the project default', () => {
    vi.stubGlobal('window', {
      localStorage: { getItem: () => 'light' },
      matchMedia: () => ({ matches: true }),
    });

    expect(renderToStaticMarkup(createElement(AppThemeProvider, {
      defaultTheme: 'dark',
      storageKey: 'project_explicit',
    }))).toContain('novy-app-theme-light');
  });

  it('defaults to the system theme when browser storage is blocked', () => {
    vi.stubGlobal('window', {
      localStorage: { getItem: () => { throw new Error('Storage unavailable'); } },
      matchMedia: () => ({ matches: true }),
    });

    expect(renderToStaticMarkup(createElement(AppThemeProvider))).toContain('novy-app-theme-dark');
  });
});
