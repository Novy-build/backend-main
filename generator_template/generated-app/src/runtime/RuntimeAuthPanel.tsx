import { useEffect, useRef, useState, type FormEvent } from 'react';
import {
  requestRuntimeCode,
  verifyRuntimeCode,
  type RuntimeUser,
} from './client';

interface RuntimeAuthPanelProps {
  open: boolean;
  reason: string;
  onClose: () => void;
  onSignedIn: (user: RuntimeUser) => void;
}

/**
 * Passwordless sign-in sheet owned by the generated-app runtime.
 *
 * Sign-in is a runtime capability, not an authored screen: any action that
 * resolves `user.*` or uses user-scoped data or memory
 * can request it. The sheet therefore lives outside the generated screens so
 * every project gets consistent behaviour without adding nodes.
 */
export function RuntimeAuthPanel({ open, reason, onClose, onSignedIn }: RuntimeAuthPanelProps) {
  const [email, setEmail] = useState('');
  const [code, setCode] = useState('');
  const [step, setStep] = useState<'email' | 'code'>('email');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const panelRef = useRef<HTMLElement>(null);
  const emailRef = useRef<HTMLInputElement>(null);
  const codeRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    const previouslyFocused = document.activeElement instanceof HTMLElement
      ? document.activeElement
      : null;
    setError(null);
    setNotice(null);
    setCode('');
    setStep('email');
    const frame = window.requestAnimationFrame(() => emailRef.current?.focus());
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key !== 'Tab' || !panelRef.current) return;
      const focusable = [...panelRef.current.querySelectorAll<HTMLElement>(
        'button:not([disabled]), input:not([disabled]), [href], [tabindex]:not([tabindex="-1"])',
      )];
      if (focusable.length === 0) return;
      const first = focusable[0]!;
      const last = focusable[focusable.length - 1]!;
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      window.cancelAnimationFrame(frame);
      document.removeEventListener('keydown', handleKeyDown);
      previouslyFocused?.focus();
    };
  }, [open]);

  useEffect(() => {
    if (open && step === 'code') {
      const frame = window.requestAnimationFrame(() => codeRef.current?.focus());
      return () => window.cancelAnimationFrame(frame);
    }
    return undefined;
  }, [open, step]);

  if (!open) return null;

  const sendCode = async (target: string) => {
    setBusy(true);
    setError(null);
    try {
      await requestRuntimeCode(target);
      setStep('code');
      setNotice(`We sent a six-digit code to ${target}. It expires in a few minutes.`);
    } catch (cause: unknown) {
      setError(cause instanceof Error ? cause.message : 'The sign-in code could not be sent.');
    } finally {
      setBusy(false);
    }
  };

  const submitEmail = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const target = email.trim();
    if (!target) {
      setError('Enter the email address for this app.');
      return;
    }
    await sendCode(target);
  };

  const submitCode = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!/^\d{6}$/.test(code.trim())) {
      setError('Enter the six-digit code from the email.');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const user = await verifyRuntimeCode(email.trim(), code.trim());
      setCode('');
      setNotice(null);
      onSignedIn(user);
    } catch (cause: unknown) {
      setError(cause instanceof Error ? cause.message : 'The code could not be verified.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="novy-auth-backdrop" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section
        aria-labelledby="novy-auth-title"
        aria-modal="true"
        className="novy-auth-panel"
        ref={panelRef}
        role="dialog"
      >
        <header className="novy-auth-header">
          <h2 id="novy-auth-title">Sign in to continue</h2>
          <button aria-label="Close sign-in" className="novy-auth-close" onClick={onClose} type="button">
            ×
          </button>
        </header>
        {reason ? <p className="novy-auth-reason">{reason}</p> : null}
        {step === 'email' ? (
          <form className="novy-auth-form" onSubmit={submitEmail}>
            <label htmlFor="novy-auth-email">Email address</label>
            <input
              aria-describedby={error ? 'novy-auth-email-error' : undefined}
              aria-invalid={Boolean(error)}
              autoComplete="email"
              id="novy-auth-email"
              inputMode="email"
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@example.com"
              ref={emailRef}
              required
              type="email"
              value={email}
            />
            {error ? <p className="novy-auth-error" id="novy-auth-email-error" role="alert">{error}</p> : null}
            <button className="novy-auth-submit" disabled={busy} type="submit">
              {busy ? 'Sending code…' : 'Email me a code'}
            </button>
            <p className="novy-auth-hint">
              This app uses passwordless sign-in. No password is stored or shared with the app.
            </p>
          </form>
        ) : (
          <form className="novy-auth-form" onSubmit={submitCode}>
            <label htmlFor="novy-auth-code">Six-digit code</label>
            <input
              aria-describedby={error ? 'novy-auth-code-notice novy-auth-code-error' : 'novy-auth-code-notice'}
              aria-invalid={Boolean(error)}
              autoComplete="one-time-code"
              id="novy-auth-code"
              inputMode="numeric"
              maxLength={6}
              onChange={(event) => setCode(event.target.value.replace(/\D/g, ''))}
              pattern="\d{6}"
              placeholder="000000"
              ref={codeRef}
              required
              type="text"
              value={code}
            />
            {notice ? <p className="novy-auth-notice" id="novy-auth-code-notice" role="status">{notice}</p> : null}
            {error ? <p className="novy-auth-error" id="novy-auth-code-error" role="alert">{error}</p> : null}
            <button className="novy-auth-submit" disabled={busy} type="submit">
              {busy ? 'Verifying…' : 'Sign in'}
            </button>
            <div className="novy-auth-links">
              <button
                disabled={busy}
                onClick={() => void sendCode(email.trim())}
                type="button"
              >
                Resend code
              </button>
              <button onClick={() => { setStep('email'); setError(null); setNotice(null); }} type="button">
                Use a different email
              </button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
}

interface RuntimeAccountBadgeProps {
  user: RuntimeUser;
  onSignOut: () => void;
}

export function RuntimeAccountBadge({ user, onSignOut }: RuntimeAccountBadgeProps) {
  return (
    <div className="novy-account-badge">
      <span title={user.isAnonymous ? 'Unlocked with face' : user.email}>
        {user.isAnonymous ? 'Unlocked with face' : user.email}
      </span>
      <button onClick={onSignOut} type="button">{user.isAnonymous ? 'Lock' : 'Sign out'}</button>
    </div>
  );
}
