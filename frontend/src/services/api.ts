import type { HealthResponse } from '../types/health'

export const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api/v1').replace(/\/$/, '')

export async function getHealth(signal: AbortSignal): Promise<HealthResponse> {
  const response = await fetch(`${apiBase}/health`, {
    headers: { Accept: 'application/json' },
    signal,
  })
  if (!response.ok && response.status !== 503) {
    throw new Error(`Health endpoint returned HTTP ${response.status}.`)
  }
  const health: HealthResponse = await response.json()
  if (!health.services || !['healthy', 'degraded'].includes(health.status)) {
    throw new Error('The health endpoint returned an unexpected response.')
  }
  return health
}
