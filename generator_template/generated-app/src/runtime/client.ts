import { runtimeConfig } from '../generated/runtime';
import type { RuntimeJsonValue, RuntimeRecord } from './types';

const configuredBase = (import.meta.env.VITE_NOVY_RUNTIME_BASE_URL as string | undefined)?.trim();
const baseUrl = (configuredBase ?? '').replace(/\/$/, '');
const extraHeaders = readExtraHeaders(
  import.meta.env.VITE_NOVY_RUNTIME_EXTRA_HEADERS as string | undefined,
);
let runtimeCsrfToken = '';

export class RuntimeApiError extends Error {
  constructor(
    public readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = 'RuntimeApiError';
  }
}

export async function listRuntimeRecords(collectionId: string): Promise<RuntimeRecord[]> {
  const response = await fetch(
    `${baseUrl}/runtime/v1/apps/${encodeURIComponent(runtimeConfig.appId)}/collections/${encodeURIComponent(collectionId)}/records`,
    { headers: { Accept: 'application/json', ...extraHeaders }, credentials: 'omit' },
  );
  const payload = await readPayload(response);
  if (!response.ok) throw apiError(payload);
  return isRecord(payload) && Array.isArray(payload.records)
    ? payload.records.filter(isRuntimeRecord)
    : [];
}

export async function executeRuntimeAction(
  actionId: string,
  inputs: Readonly<Record<string, RuntimeJsonValue>>,
): Promise<{ branch: 'success'; output: Record<string, unknown> }> {
  const response = await fetch(
    `${baseUrl}/runtime/v1/apps/${encodeURIComponent(runtimeConfig.appId)}/actions/${encodeURIComponent(actionId)}/execute`,
    {
      method: 'POST',
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        ...extraHeaders,
      },
      credentials: 'omit',
      body: JSON.stringify({ executionId: crypto.randomUUID(), inputs }),
    },
  );
  const payload = await readPayload(response);
  if (!response.ok) throw apiError(payload);
  const output = isRecord(payload) && isRecord(payload.output) ? payload.output : {};
  return { branch: 'success', output };
}

export async function executeVisionAction(
  actionId: string,
  inputs: Readonly<Record<string, RuntimeJsonValue>>,
  media: Blob,
): Promise<{ branch: 'success'; output: Record<string, unknown> }> {
  const challengeResponse = await fetch(
    `${baseUrl}/runtime/v1/apps/${encodeURIComponent(runtimeConfig.appId)}/vision/challenges`,
    {
      method: 'POST',
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        ...csrfHeader(),
        ...extraHeaders,
      },
      credentials: 'include',
      body: JSON.stringify({ actionId, inputs }),
    },
  );
  const challengePayload = await readPayload(challengeResponse);
  if (!challengeResponse.ok) throw apiError(challengePayload);
  const challengeId = isRecord(challengePayload) && typeof challengePayload.challengeId === 'string'
    ? challengePayload.challengeId
    : '';
  if (!challengeId) throw new RuntimeApiError('vision_challenge_invalid', 'The camera challenge is unavailable.');

  const body = new FormData();
  body.set('executionId', crypto.randomUUID());
  body.set('challengeId', challengeId);
  body.set('inputs', JSON.stringify(inputs));
  body.set('media', media, media.type.startsWith('video/') ? 'capture.webm' : 'capture.jpg');
  const response = await fetch(
    `${baseUrl}/runtime/v1/apps/${encodeURIComponent(runtimeConfig.appId)}/actions/${encodeURIComponent(actionId)}/execute-media`,
    {
      method: 'POST',
      headers: { Accept: 'application/json', ...csrfHeader(), ...extraHeaders },
      credentials: 'include',
      body,
    },
  );
  const payload = await readPayload(response);
  if (!response.ok) throw apiError(payload);
  const output = isRecord(payload) && isRecord(payload.output) ? payload.output : {};
  return { branch: 'success', output };
}

export async function executeDocumentUploadAction(
  actionId: string,
  inputs: Readonly<Record<string, RuntimeJsonValue>>,
  media: Blob,
): Promise<{ branch: 'success'; output: Record<string, unknown> }> {
  const body = new FormData();
  body.set('executionId', crypto.randomUUID());
  body.set('inputs', JSON.stringify(inputs));
  const filename = media instanceof File && media.name ? media.name : 'document';
  body.set('file', media, filename);
  const response = await fetch(
    `${baseUrl}/runtime/v1/apps/${encodeURIComponent(runtimeConfig.appId)}/actions/${encodeURIComponent(actionId)}/execute-upload`,
    {
      method: 'POST',
      headers: { Accept: 'application/json', ...extraHeaders },
      credentials: 'omit',
      body,
    },
  );
  const payload = await readPayload(response);
  if (!response.ok) throw apiError(payload);
  const output = isRecord(payload) && isRecord(payload.output) ? payload.output : {};
  return { branch: 'success', output };
}

export interface RuntimeUser {
  id: string;
  email: string;
  isAnonymous: boolean;
}

export async function requestRuntimeCode(email: string): Promise<void> {
  const response = await fetch(
    `${baseUrl}/runtime/v1/apps/${encodeURIComponent(runtimeConfig.appId)}/auth/code`,
    {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', ...extraHeaders },
      credentials: 'include',
      body: JSON.stringify({ email }),
    },
  );
  const payload = await readPayload(response);
  if (!response.ok) throw apiError(payload);
}

export async function verifyRuntimeCode(email: string, code: string): Promise<RuntimeUser> {
  const response = await fetch(
    `${baseUrl}/runtime/v1/apps/${encodeURIComponent(runtimeConfig.appId)}/auth/code/verify`,
    {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', ...extraHeaders },
      credentials: 'include',
      body: JSON.stringify({ email, code }),
    },
  );
  const payload = await readPayload(response);
  if (!response.ok) throw apiError(payload);
  return readRuntimeAuth(payload);
}

export async function getRuntimeSession(): Promise<RuntimeUser | null> {
  const response = await fetch(
    `${baseUrl}/runtime/v1/apps/${encodeURIComponent(runtimeConfig.appId)}/auth/session`,
    { headers: { Accept: 'application/json', ...extraHeaders }, credentials: 'include' },
  );
  if (response.status === 401) return null;
  const payload = await readPayload(response);
  if (!response.ok) throw apiError(payload);
  return readRuntimeAuth(payload);
}

export async function logoutRuntimeSession(): Promise<void> {
  const response = await fetch(
    `${baseUrl}/runtime/v1/apps/${encodeURIComponent(runtimeConfig.appId)}/auth/logout`,
    {
      method: 'POST',
      headers: { Accept: 'application/json', ...csrfHeader(), ...extraHeaders },
      credentials: 'include',
    },
  );
  if (!response.ok) throw apiError(await readPayload(response));
  runtimeCsrfToken = '';
}

export async function revokeVisionCredential(): Promise<void> {
  const response = await fetch(
    `${baseUrl}/runtime/v1/apps/${encodeURIComponent(runtimeConfig.appId)}/vision/credential`,
    {
      method: 'DELETE',
      headers: { Accept: 'application/json', ...csrfHeader(), ...extraHeaders },
      credentials: 'include',
    },
  );
  if (!response.ok) throw apiError(await readPayload(response));
}

async function readPayload(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function apiError(payload: unknown): RuntimeApiError {
  const error = isRecord(payload) && isRecord(payload.error) ? payload.error : {};
  return new RuntimeApiError(
    typeof error.code === 'string' ? error.code : 'runtime_request_failed',
    typeof error.message === 'string' ? error.message : 'The action could not be completed.',
  );
}

function isRuntimeRecord(value: unknown): value is RuntimeRecord {
  return isRecord(value) && typeof value.id === 'string' && typeof value.collectionId === 'string' && isRecord(value.values);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function csrfHeader(): Record<string, string> {
  return runtimeCsrfToken ? { 'X-CSRF-Token': runtimeCsrfToken } : {};
}

function readRuntimeAuth(payload: unknown): RuntimeUser {
  const user = isRecord(payload) && isRecord(payload.user) ? payload.user : null;
  const csrfToken = isRecord(payload) && typeof payload.csrfToken === 'string'
    ? payload.csrfToken
    : '';
  if (!user || typeof user.id !== 'string' || typeof user.email !== 'string' || !csrfToken) {
    throw new RuntimeApiError('invalid_runtime_session', 'The app session could not be created.');
  }
  runtimeCsrfToken = csrfToken;
  return { id: user.id, email: user.email, isAnonymous: user.isAnonymous === true };
}

/**
 * Reads optional extra request headers from build-time configuration. Hosted
 * development tunnels can require a bypass header that the Novy runtime must
 * forward. Invalid or unsafe values are ignored instead of breaking requests.
 */
function readExtraHeaders(raw: string | undefined): Record<string, string> {
  const value = raw?.trim();
  if (!value) return {};
  try {
    const parsed: unknown = JSON.parse(value);
    if (!isRecord(parsed)) return {};
    const headers: Record<string, string> = {};
    for (const [name, headerValue] of Object.entries(parsed)) {
      if (/^[A-Za-z0-9-]+$/.test(name) && typeof headerValue === 'string') {
        headers[name] = headerValue;
      }
    }
    return headers;
  } catch {
    return {};
  }
}
