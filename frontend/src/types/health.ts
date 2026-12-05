export interface ServiceStatus {
  status: 'running' | 'connected' | 'disconnected' | 'configured' | 'not_configured'
  schema_version?: string
  collection?: string
  document_count?: number
  model?: string
}

export interface HealthResponse {
  application: string
  version: string
  status: 'healthy' | 'degraded'
  services: Record<'backend' | 'mysql' | 'chromadb' | 'embeddings' | 'gemini', ServiceStatus>
}
