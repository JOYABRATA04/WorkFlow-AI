import { useEffect, useState } from 'react'
import { Activity, Boxes, Cpu, Database, RefreshCw, Server, Sparkles, Workflow } from 'lucide-react'
import ServiceCard from '../components/ServiceCard'
import { getHealth } from '../services/api'
import type { HealthResponse } from '../types/health'

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse>()
  const [error, setError] = useState(false)
  const [request, setRequest] = useState(0)
  const [finishedRequest, setFinishedRequest] = useState(-1)
  const loading = request !== finishedRequest

  useEffect(() => {
    const controller = new AbortController()
    void getHealth(AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]))
      .then((result) => {
        if (controller.signal.aborted) return
        setHealth(result)
        setError(false)
      })
      .catch(() => {
        if (controller.signal.aborted) return
        setHealth(undefined)
        setError(true)
      })
      .finally(() => {
        if (!controller.signal.aborted) setFinishedRequest(request)
      })
    return () => controller.abort()
  }, [request])

  const services = health?.services
  const mysql = services?.mysql
  const chroma = services?.chromadb
  const rows = [
    { title: 'FastAPI', description: 'Backend API', icon: Server,
      status: services?.backend.status },
    { title: 'MySQL', description: 'Relational database', icon: Database,
      status: mysql?.status, detail: mysql?.schema_version && `Schema ${mysql.schema_version}` },
    { title: 'ChromaDB', description: 'Local vector store', icon: Boxes,
      status: chroma?.status, detail: chroma?.collection && `${chroma.collection} · ${chroma.document_count} vectors` },
    { title: 'MiniLM', description: 'Local embeddings', icon: Cpu,
      status: services?.embeddings.status, detail: services?.embeddings.model },
    { title: 'Gemini', description: 'Language model API', icon: Sparkles,
      status: services?.gemini.status, detail: services?.gemini.model },
  ]

  let summary = 'Checking local services…'
  if (!loading) {
    summary = error ? 'Backend unavailable'
      : health?.status === 'healthy' ? 'Storage services ready'
      : 'A storage service needs attention'
  }

  return (
    <>
      <header className="app-header">
        <div className="header-inner">
          <span className="brand-icon"><Workflow size={20} aria-hidden="true" /></span>
          <span>WorkFlow AI</span>
        </div>
      </header>
      <main>
        <div className="page-heading">
          <div>
            <h1>Service health</h1>
            <p>Check the services required for local development.</p>
          </div>
          <button type="button" onClick={() => setRequest(request + 1)} disabled={loading}>
            <RefreshCw size={16} className={loading ? 'spin' : undefined} aria-hidden="true" />
            Refresh
          </button>
        </div>
        <div className={`summary ${health?.status === 'healthy' && !loading ? 'summary--ready' : ''}`} role="status">
          <Activity size={20} aria-hidden="true" />
          <div>
            <h2>{summary}</h2>
            {error && !loading && <p>Start FastAPI on port 8000, then refresh.</p>}
          </div>
        </div>
        <ul className="services" aria-label="Service status" aria-busy={loading}>
          {rows.map((row) => <ServiceCard key={row.title} {...row} status={row.status ?? 'unchecked'} />)}
        </ul>
        <p className="note">Use the terminal smoke checks to verify MiniLM inference and Gemini API access.</p>
      </main>
    </>
  )
}
