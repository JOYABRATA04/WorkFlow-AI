import { ArrowUpRight, BookOpen, ClipboardCheck, ListChecks, Mail } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { WorkspaceApi } from './api'
import { readableError } from './api'
import { documentName, Loading, Notice, pretty, showDate, showTime, Status, toolName } from './common'
import type { Action, Citation, EmailDraft, ToolCall } from './types'

export function RichText({ text }: { text: string }) {
  return <div className="rich-text">{text.split(/(\*\*[^*]+\*\*|\[\d+:\d+\])/g).map((fragment, index) => {
    if (fragment.startsWith('**') && fragment.endsWith('**')) return <strong key={index}>{fragment.slice(2, -2)}</strong>
    if (/^\[\d+:\d+\]$/.test(fragment)) return <span className="citation-marker" key={index}>{fragment.slice(1, -1)}</span>
    return fragment
  })}</div>
}

export function SourceCards({ sources }: { sources: Citation[] }) {
  if (!sources.length) return null
  return <section className="answer-block" aria-label="Sources">
    <h3 className="block-title"><BookOpen size={15} aria-hidden="true" /> Sources</h3>
    <div className="source-list">{sources.map((source) => {
      const location = [
        source.page_number != null ? `Page ${source.page_number}` : source.section,
        source.line_start != null
          ? source.line_start === source.line_end ? `Line ${source.line_start}` : `Lines ${source.line_start}–${source.line_end}`
          : null,
      ].filter(Boolean).join(' · ')
      return <details className="source-card" key={source.id}>
        <summary>
          <span className="source-id">{source.id}</span>
          <span><strong>{documentName(source.document_name)}</strong><small>{location || source.filename}</small></span>
          <ArrowUpRight size={15} className="summary-arrow" aria-hidden="true" />
        </summary>
        <div className="source-passage"><RichText text={source.passage} /><small>{source.filename}</small></div>
      </details>
    })}</div>
  </section>
}

export function ToolDetails({ call }: { call: ToolCall }) {
  return <div className="tool-details">
    <div><strong>Input</strong><pre>{Object.keys(call.arguments).length ? JSON.stringify(call.arguments, null, 2) : 'No logged inputs'}</pre></div>
    <div><strong>Output</strong><pre>{JSON.stringify(call.output, null, 2)}</pre></div>
  </div>
}

export function ToolTimeline({ calls }: { calls: ToolCall[] }) {
  if (!calls.length) return null
  return <details className="tool-timeline">
    <summary><ListChecks size={16} aria-hidden="true" /> Tool activity <span>{calls.length} {calls.length === 1 ? 'step' : 'steps'}</span></summary>
    <ol>{calls.map((call) => <li key={call.id}>
      <details className="tool-step">
        <summary><strong>{toolName(call.tool_name)}</strong><Status value={call.status} /></summary>
        <ToolDetails call={call} />
      </details>
    </li>)}</ol>
  </details>
}

export function DraftCard({ draft }: { draft: EmailDraft }) {
  return <details className="draft-card">
    <summary><Mail size={16} aria-hidden="true" /> <strong>Email draft</strong> <span className="draft-unsent">Unsent</span></summary>
    <div className="draft-body">
      <dl><dt>To</dt><dd>{draft.recipient_name} &lt;{draft.recipient_email}&gt;</dd><dt>Subject</dt><dd>{draft.subject}</dd></dl>
      <p>{draft.body}</p>
    </div>
  </details>
}

export function ConfirmationCard({ action, api, onUpdate }: {
  action: Action
  api: WorkspaceApi
  onUpdate: (action: Action) => void
}) {
  const [decision, setDecision] = useState<'confirm' | 'cancel' | null>(null)
  const [error, setError] = useState('')
  const [expired, setExpired] = useState(false)
  const [controller, setController] = useState<AbortController | null>(null)

  useEffect(() => {
    if (action.status !== 'pending') return
    const timer = window.setTimeout(() => setExpired(true), Math.max(0, Date.parse(action.expires_at) - Date.now()))
    return () => window.clearTimeout(timer)
  }, [action.expires_at, action.status])
  useEffect(() => () => controller?.abort(), [controller])

  async function submit(nextDecision: 'confirm' | 'cancel') {
    const request = new AbortController()
    setController(request)
    setDecision(nextDecision)
    setError('')
    try {
      const result = await api.decide(action.id, nextDecision, request.signal)
      if (!request.signal.aborted) onUpdate(result)
    } catch (requestError) {
      if (request.signal.aborted) return
      setError(readableError(requestError))
      try {
        const current = await api.action(action.id, request.signal)
        if (!request.signal.aborted) onUpdate(current)
      } catch {
        // Keep the decision error visible if the status refresh is unavailable.
      }
    } finally {
      if (!request.signal.aborted) setDecision(null)
    }
  }

  const status = action.status === 'pending' && expired ? 'expired' : action.status
  const leave = action.proposal.kind === 'leave' ? action.proposal : null
  const ticket = action.proposal.kind === 'ticket' ? action.proposal : null
  const result = action.result
  return <section className="confirmation-card" aria-label={leave ? 'Leave proposal' : 'Ticket proposal'}>
    <div className="card-heading">
      <span className="card-icon"><ClipboardCheck size={18} aria-hidden="true" /></span>
      <div><h3>{leave ? 'Leave proposal' : 'Ticket proposal'}</h3><p>{status === 'pending' ? 'Review the details before submitting.' : 'Workflow status'}</p></div>
      <Status value={status} />
    </div>
    {leave && <dl className="proposal-fields">
      <div><dt>Type</dt><dd>{pretty(leave.payload.leave_type)} leave</dd></div>
      <div><dt>Dates</dt><dd>{showDate(leave.payload.start_date)}{leave.payload.end_date !== leave.payload.start_date && ` – ${showDate(leave.payload.end_date)}`}</dd></div>
      <div><dt>Duration</dt><dd>{leave.working_days} {leave.working_days === 1 ? 'working day' : 'working days'}</dd></div>
      <div className="wide-field"><dt>Reason</dt><dd>{leave.payload.reason}</dd></div>
    </dl>}
    {ticket && <dl className="proposal-fields">
      <div><dt>Category</dt><dd>{pretty(ticket.payload.category)}</dd></div>
      <div><dt>Priority</dt><dd>{pretty(ticket.payload.priority)}</dd></div>
      <div className="wide-field"><dt>Subject</dt><dd>{ticket.payload.subject}</dd></div>
      <div className="wide-field"><dt>Description</dt><dd>{ticket.payload.description}</dd></div>
    </dl>}
    {status === 'pending' && <div className="card-actions">
      <span className="expiry">Expires at {showTime(action.expires_at)} IST</span>
      <button className="button" type="button" disabled={decision !== null} onClick={() => void submit('cancel')}>Cancel</button>
      <button className="button button-primary" type="button" disabled={decision !== null} onClick={() => void submit('confirm')}>
        {leave ? 'Confirm leave' : 'Confirm ticket'}
      </button>
    </div>}
    {decision && <Loading>{decision === 'confirm' ? 'Confirming proposal…' : 'Cancelling proposal…'}</Loading>}
    {(error || action.error) && <Notice>{error || action.error}</Notice>}
    {result && <div className="confirmation-result">
      <Notice success>{result.kind === 'leave'
        ? `Leave request #${result.leave_request.id} submitted. ${result.leave_request.total_days} working day(s) reserved.`
        : `Ticket #${result.ticket.id} opened.`}</Notice>
      {result.email_draft && <DraftCard draft={result.email_draft} />}
    </div>}
  </section>
}
