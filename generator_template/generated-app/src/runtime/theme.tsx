import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type PropsWithChildren,
} from 'react';
import type { Appearance, AppTheme, AppThemePreference } from './types';

const STORAGE_KEY = 'novy.generated-app.theme.v1';

interface ThemeController {
  theme: AppTheme;
  preference: AppThemePreference;
  setTheme: (theme: AppThemePreference) => void;
  toggleTheme: () => void;
}

const ThemeContext = createContext<ThemeController>({
  theme: 'light',
  preference: 'system',
  setTheme: () => undefined,
  toggleTheme: () => undefined,
});

export function AppThemeProvider({
  children,
  storageKey = STORAGE_KEY,
  defaultTheme = 'system',
}: PropsWithChildren<{ storageKey?: string; defaultTheme?: AppThemePreference }>) {
  const [preference, setPreference] = useState<AppThemePreference>(
    () => readThemePreference(storageKey, defaultTheme),
  );
  const [systemTheme, setSystemTheme] = useState<AppTheme>(readSystemTheme);
  const preferenceRef = useRef(preference);
  const systemThemeRef = useRef(systemTheme);
  const theme = resolveAppTheme(preference, systemTheme);

  useEffect(() => {
    if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return;
    const query = window.matchMedia('(prefers-color-scheme: dark)');
    const sync = (): void => {
      systemThemeRef.current = query.matches ? 'dark' : 'light';
      setSystemTheme(systemThemeRef.current);
    };
    sync();
    query.addEventListener?.('change', sync);
    return () => query.removeEventListener?.('change', sync);
  }, []);

  useEffect(() => {
    document.documentElement.style.colorScheme = theme;
  }, [theme]);

  const setTheme = useCallback((next: AppThemePreference): void => {
    preferenceRef.current = next;
    setPreference(next);
    try {
      window.localStorage.setItem(storageKey, next);
    } catch {
      // Storage can be blocked; the in-memory preference still works.
    }
  }, [storageKey]);
  const toggleTheme = useCallback((): void => {
    const current = resolveAppTheme(preferenceRef.current, systemThemeRef.current);
    setTheme(current === 'dark' ? 'light' : 'dark');
  }, [setTheme]);
  const value = useMemo<ThemeController>(() => ({
    preference,
    theme,
    setTheme,
    toggleTheme,
  }), [preference, setTheme, theme, toggleTheme]);

  return (
    <ThemeContext.Provider value={value}>
      <div className={`novy-app novy-app-theme-${theme}`}>{children}</div>
    </ThemeContext.Provider>
  );
}

export function resolveAppTheme(preference: AppThemePreference, systemTheme: AppTheme): AppTheme {
  return preference === 'system' ? systemTheme : preference;
}

function readSystemTheme(): AppTheme {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') return 'light';
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

function readThemePreference(
  storageKey: string,
  defaultTheme: AppThemePreference = 'system',
): AppThemePreference {
  if (typeof window === 'undefined') return defaultTheme;
  try {
    const stored = window.localStorage.getItem(storageKey);
    return stored === 'light' || stored === 'dark' || stored === 'system' ? stored : defaultTheme;
  } catch {
    return defaultTheme;
  }
}

export function useAppTheme(): ThemeController {
  return useContext(ThemeContext);
}

export function resolveThemeAppearance(
  appearance: Appearance | undefined,
  theme: AppTheme,
): Appearance | undefined {
  if (!appearance) return undefined;
  const { dark, ...base } = appearance;
  const resolved = theme === 'dark' && dark ? { ...base, ...dark } : base;
  return Object.keys(resolved).length > 0 ? resolved : undefined;
}
