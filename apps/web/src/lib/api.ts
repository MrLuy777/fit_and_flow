import type { ApiResponse } from '../types/api';

export class ApiClientError extends Error {
  constructor(
    public readonly code: string,
    message: string
  ) {
    super(message);
    this.name = 'ApiClientError';
  }
}

export async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...init?.headers,
    },
  });

  const body = (await res.json()) as ApiResponse<T>;
  if (!res.ok || !body.ok) {
    const err = body.ok ? { code: 'HTTP_ERROR', message: `HTTP ${res.status}` } : body.error;
    throw new ApiClientError(err.code, err.message);
  }

  return body.data;
}

export async function apiUpload<T>(path: string, formData: FormData): Promise<T> {
  const res = await fetch(path, {
    method: 'POST',
    body: formData,
  });

  const body = (await res.json()) as ApiResponse<T>;
  if (!res.ok || !body.ok) {
    const err = body.ok ? { code: 'HTTP_ERROR', message: `HTTP ${res.status}` } : body.error;
    throw new ApiClientError(err.code, err.message);
  }

  return body.data;
}
