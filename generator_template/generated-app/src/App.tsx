import { useEffect } from 'react';
import { BrowserRouter, Route, Routes } from 'react-router';
import { layout } from './generated/layout';
import { project } from './generated/project';
import { RuntimeAccountBadge, RuntimeAuthPanel } from './runtime/RuntimeAuthPanel';
import { ScreenRenderer } from './runtime/ScreenRenderer';
import { RuntimeProvider, useRuntime } from './runtime/RuntimeProvider';
import { AppThemeProvider } from './runtime/theme';

export function App() {
  useEffect(() => {
    document.title = project.name;
  }, []);

  return (
    <AppThemeProvider
      defaultTheme={layout.designSystem?.defaultTheme ?? 'system'}
      storageKey={`novy.generated-app.${project.id}.theme.v1`}
    >
      <BrowserRouter>
        <RuntimeProvider>
        <Routes>
          {layout.screens.map((screen) => (
            <Route
              element={<ScreenRenderer screen={screen} />}
              key={screen.screenId}
              path={screen.path}
            />
          ))}
          <Route element={<NotFound />} path="*" />
        </Routes>
        <RuntimeToast />
        <RuntimeAccount />
        </RuntimeProvider>
      </BrowserRouter>
    </AppThemeProvider>
  );
}

function RuntimeAccount() {
  const runtime = useRuntime();
  return (
    <>
      {runtime.runtimeUser ? (
        <RuntimeAccountBadge
          onSignOut={() => { void runtime.signOut().catch(() => undefined); }}
          user={runtime.runtimeUser}
        />
      ) : null}
      <RuntimeAuthPanel
        onClose={runtime.closeAuthPrompt}
        onSignedIn={runtime.completeSignIn}
        open={runtime.authPrompt !== null}
        reason={runtime.authPrompt ?? ''}
      />
    </>
  );
}

function RuntimeToast() {
  const runtime = useRuntime();
  if (!runtime.toast) return null;
  return (
    <button className="novy-runtime-toast" onClick={runtime.dismissToast} role="status" type="button">
      {runtime.toast}
    </button>
  );
}

function NotFound() {
  return (
    <main className="novy-not-found">
      <h1>Page not found</h1>
      <p>This route is not part of the generated app.</p>
    </main>
  );
}
