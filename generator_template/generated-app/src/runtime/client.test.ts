import { afterEach, describe, expect, it, vi } from 'vitest';

function jsonResponse(payload: unknown): Response {
  return new Response(JSON.stringify(payload), {
    status: 200,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('runtime client', () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
    vi.resetModules();
  });

  it('sends configured extra request headers', async () => {
    vi.stubEnv('VITE_NOVY_RUNTIME_BASE_URL', 'https://api.novy.test');
    vi.stubEnv(
      'VITE_NOVY_RUNTIME_EXTRA_HEADERS',
      JSON.stringify({ 'ngrok-browser-warning': 'bypass' }),
    );
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ records: [] }));
    vi.stubGlobal('fetch', fetchMock);
    vi.resetModules();

    const { listRuntimeRecords } = await import('./client');
    await listRuntimeRecords('collection_1');

    const call = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    const headers = call[1].headers as Record<string, string>;
    expect(headers['ngrok-browser-warning']).toBe('bypass');
    expect(headers['Accept']).toBe('application/json');
  });

  it('ignores invalid extra header configuration', async () => {
    vi.stubEnv('VITE_NOVY_RUNTIME_BASE_URL', 'https://api.novy.test');
    vi.stubEnv('VITE_NOVY_RUNTIME_EXTRA_HEADERS', 'not-json');
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ records: [] }));
    vi.stubGlobal('fetch', fetchMock);
    vi.resetModules();

    const { listRuntimeRecords } = await import('./client');
    await listRuntimeRecords('collection_1');

    const call = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    const headers = call[1].headers as Record<string, string>;
    expect(Object.keys(headers)).toEqual(['Accept']);
  });
});
