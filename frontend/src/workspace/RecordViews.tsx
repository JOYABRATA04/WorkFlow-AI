import { CalendarDays, RefreshCw, Ticket as TicketIcon } from 'lucide-react'
import { useCallback, useState } from 'react'
import type { WorkspaceApi } from './api'
import { ToolDetails } from './ChatCards'
import { ArchiveError, Empty, PageIntro, pretty, showDate, showTime, Status, toolName, useResource } from './common'
import type { AdminRequests, LeaveRequest, Ticket } from './types'

function Refresh({ onClick }: { onClick: () => void }) {
  return <button type="button" className="button" onClick={onClick}><RefreshCw size={15} aria-hidden="true" /> Refresh</button>
}

function RequestLists({ leave, tickets }: {
  leave: (LeaveRequest | AdminRequests['leave_requests'][number])[]
  tickets: (Ticket | AdminRequests['tickets'][number])[]
}) {
  return <div className="record-grid">
    <section className="records-panel">
      <div className="panel-title"><CalendarDays size={18} aria-hidden="true" /><h2>Leave requests</h2></div>
      {leave.length === 0 ? <Empty>No leave requests yet.</Empty> : <ul className="record-list">{leave.map((row) => (
        <li key={row.id}>
          <div className="record-heading"><strong>{pretty(row.leave_type)} leave #{row.id}</strong><Status value={row.status} /></div>
          <p>{showDate(row.start_date)}{row.start_date !== row.end_date && ` – ${showDate(row.end_date)}`} · {row.total_days} working day(s)</p>
          {'employee_name' in row
            ? <p>{row.employee_name} · {row.employee_code}</p>
            : <p className="record-description">{row.reason}</p>}
        </li>
      ))}</ul>}
    </section>
    <section className="records-panel">
      <div className="panel-title"><TicketIcon size={18} aria-hidden="true" /><h2>Support tickets</h2></div>
      {tickets.length === 0 ? <Empty>No support tickets yet.</Empty> : <ul className="record-list">{tickets.map((row) => (
        <li key={row.id}>
          <div className="record-heading"><strong>#{row.id} {row.subject}</strong><Status value={row.status} /></div>
          <p>{pretty(row.category)} · {pretty(row.priority)} priority</p>
          {'employee_name' in row
            ? <p>{row.employee_name} · {row.employee_code}</p>
            : <p className="record-description">{row.description}</p>}
        </li>
      ))}</ul>}
    </section>
  </div>
}

export function MyRequests({ api }: { api: WorkspaceApi }) {
  const [revision, setRevision] = useState(0)
  const load = useCallback(async (signal: AbortSignal) => {
    const [balances, leave, tickets] = await Promise.all([api.balances(signal), api.leave(signal), api.tickets(signal)])
    return { balances, leave, tickets }
  }, [api])
  const result = useResource(load, revision)
  const refresh = () => setRevision((value) => value + 1)

  return <div className="content-page">
    <PageIntro title="My requests" action={<Refresh onClick={refresh} />}>Review your leave balances and submitted requests.</PageIntro>
    <ArchiveError result={result} onRetry={refresh} loading="Loading your requests…" />
    {result?.data && <>
      <section aria-label="Leave balances" className="balance-grid">
        {result.data.balances.map((row) => <article className="balance-card" key={row.leave_type}>
          <h2>{pretty(row.leave_type)} leave</h2>
          <p><strong>{row.available_days}</strong> days available</p>
          <small>{row.reserved_days} reserved · {row.used_days} used · {row.leave_year}</small>
        </article>)}
        {result.data.balances.length === 0 && <Empty>No leave balances are available for this year.</Empty>}
      </section>
      <RequestLists leave={result.data.leave} tickets={result.data.tickets} />
    </>}
  </div>
}

export function AllRequests({ api }: { api: WorkspaceApi }) {
  const [revision, setRevision] = useState(0)
  const result = useResource(api.adminRequests, revision)
  const refresh = () => setRevision((value) => value + 1)
  return <div className="content-page">
    <PageIntro title="All requests" action={<Refresh onClick={refresh} />}>Review recent leave requests and support tickets across the demo team.</PageIntro>
    <ArchiveError result={result} onRetry={refresh} loading="Loading team requests…" />
    {result?.data && <RequestLists leave={result.data.leave_requests} tickets={result.data.tickets} />}
  </div>
}

export function ActivityView({ api }: { api: WorkspaceApi }) {
  const [revision, setRevision] = useState(0)
  const result = useResource(api.adminActivity, revision)
  const refresh = () => setRevision((value) => value + 1)
  return <div className="content-page">
    <PageIntro title="Admin activity" action={<Refresh onClick={refresh} />}>Inspect recent tool calls and workflow outcomes by employee.</PageIntro>
    <ArchiveError result={result} onRetry={refresh} loading="Loading activity…" />
    {result?.data && <div className="activity-grid">
      <section className="records-panel">
        <div className="panel-title"><h2>Tool calls</h2></div>
        {result.data.tool_calls.length === 0 ? <Empty>No tool activity yet.</Empty> : <ul className="record-list">
          {result.data.tool_calls.map((call) => <li key={call.id}>
            <details className="admin-tool">
              <summary>
                <span><strong>{toolName(call.tool_name)}</strong><small>{call.employee_name} · {call.employee_code} · Chat #{call.conversation_id}</small></span>
                <Status value={call.status} />
              </summary>
              <p>{call.tool_name} · {showDate(call.created_at)}, {showTime(call.created_at)} IST</p>
              <ToolDetails call={call} />
            </details>
          </li>)}
        </ul>}
      </section>
      <section className="records-panel">
        <div className="panel-title"><h2>Workflow actions</h2></div>
        {result.data.actions.length === 0 ? <Empty>No workflow actions yet.</Empty> : <ul className="record-list">
          {result.data.actions.map((action) => <li key={action.id}>
            <div className="record-heading"><strong>{pretty(action.kind)} proposal</strong><Status value={action.status} /></div>
            <p>{action.employee_name} · {action.employee_code} · Chat #{action.conversation_id}</p>
            <p>{showDate(action.occurred_at)}, {showTime(action.occurred_at)} IST</p>
          </li>)}
        </ul>}
      </section>
    </div>}
  </div>
}
