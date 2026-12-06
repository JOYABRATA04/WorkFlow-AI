import { FileText, RefreshCw, UploadCloud } from 'lucide-react'
import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import type { WorkspaceApi } from './api'
import { readableError } from './api'
import { ArchiveError, documentName, Empty, Loading, Notice, PageIntro, showDate, Status, useResource } from './common'
import type { KnowledgeDocument } from './types'

export default function DocumentsView({ api }: { api: WorkspaceApi }) {
  const [revision, setRevision] = useState(0)
  const documents = useResource(api.documents, revision)
  const [file, setFile] = useState<File | null>(null)
  const [replacement, setReplacement] = useState<KnowledgeDocument | null>(null)
  const [deletion, setDeletion] = useState<KnowledgeDocument | null>(null)
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState<{ text: string; success: boolean }>()
  const fileInput = useRef<HTMLInputElement>(null)
  const refresh = () => setRevision((value) => value + 1)

  function resetFile() {
    setFile(null)
    if (fileInput.current) fileInput.current.value = ''
  }

  async function upload(event: FormEvent) {
    event.preventDefault()
    if (!file || saving) return
    if (file.size > 5 * 1024 * 1024) {
      setMessage({ text: 'Choose a document no larger than 5 MiB.', success: false })
      return
    }
    setSaving(true)
    setMessage(undefined)
    try {
      const result = await api.saveDocument(file, replacement?.id)
      setMessage({ text: `${result.name} is indexed and ready to search.`, success: true })
      setReplacement(null)
      resetFile()
    } catch (error) {
      setMessage({ text: readableError(error), success: false })
    } finally {
      setSaving(false)
      refresh()
    }
  }

  async function remove() {
    if (!deletion || saving) return
    setSaving(true)
    setMessage(undefined)
    try {
      await api.removeDocument(deletion.id)
      setMessage({ text: `${deletion.name} was removed from search.`, success: true })
      setDeletion(null)
      if (replacement?.id === deletion.id) {
        setReplacement(null)
        resetFile()
      }
    } catch (error) {
      setMessage({ text: readableError(error), success: false })
    } finally {
      setSaving(false)
      refresh()
    }
  }

  return <div className="content-page">
    <PageIntro title="Knowledge documents" action={<button type="button" className="button" onClick={refresh}><RefreshCw size={15} aria-hidden="true" /> Refresh</button>}>
      Upload and manage the policies available to the assistant.
    </PageIntro>
    <form className="upload-panel" onSubmit={(event) => void upload(event)}>
      <div className="upload-heading">
        <span className="prompt-icon"><UploadCloud size={23} aria-hidden="true" /></span>
        <div><h2>{replacement ? `Replace ${replacement.name}` : 'Upload a policy'}</h2><p>PDF, DOCX, TXT, or Markdown up to 5 MiB.</p></div>
      </div>
      <div className="upload-controls">
        <label className="sr-only" htmlFor="policy-file">Policy file</label>
        <input id="policy-file" ref={fileInput} type="file" accept=".pdf,.docx,.txt,.md,.markdown"
          disabled={saving} onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
        {replacement && <button type="button" className="button" disabled={saving} onClick={() => { setReplacement(null); resetFile() }}>Cancel replacement</button>}
        <button className="button button-primary" type="submit" disabled={!file || saving}>{replacement ? 'Index replacement' : 'Upload document'}</button>
      </div>
      {saving && <Loading>Updating the knowledge base…</Loading>}
    </form>
    {message && <Notice success={message.success}>{message.text}</Notice>}
    {deletion && <section className="delete-panel" role="alertdialog" aria-label="Remove document">
      <p>Remove <strong>{deletion.name}</strong> from search?</p>
      <button type="button" className="button" disabled={saving} onClick={() => setDeletion(null)}>Keep document</button>
      <button type="button" className="button button-danger" disabled={saving} onClick={() => void remove()}>Remove document</button>
    </section>}
    <ArchiveError result={documents} onRetry={refresh} loading="Loading indexed documents…" />
    {documents?.data && <section className="records-panel">
      <div className="panel-title"><h2>Document library</h2><span className="panel-count">{documents.data.length}</span></div>
      {documents.data.length === 0 ? <Empty>No documents uploaded yet.</Empty> : <ul className="record-list document-list">
        {documents.data.map((entry) => <li key={entry.id}>
          <span className="prompt-icon"><FileText size={18} aria-hidden="true" /></span>
          <div className="document-copy">
            <div className="record-heading"><strong>{documentName(entry.name)}</strong><Status value={entry.latest_version.status} /></div>
            <p>{entry.latest_version.filename} · {showDate(entry.latest_version.uploaded_at)}</p>
            {entry.active_version && <p>{entry.active_version.chunk_count} searchable passages · Active version {entry.active_version.id}</p>}
            {entry.latest_version.error && <p className="error-text">{entry.latest_version.error}</p>}
          </div>
          <div className="document-controls">
            <button type="button" className="button" disabled={saving} onClick={() => {
              setReplacement(entry); setDeletion(null); resetFile(); fileInput.current?.focus()
            }}>Replace<span className="sr-only"> {entry.name}</span></button>
            <button type="button" className="button" disabled={saving} onClick={() => setDeletion(entry)}>
              Remove<span className="sr-only"> {entry.name}</span>
            </button>
          </div>
        </li>)}
      </ul>}
    </section>}
  </div>
}
