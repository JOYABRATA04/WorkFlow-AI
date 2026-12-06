import { AlertCircle, CheckCircle2, LoaderCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { readableError } from './api'

export function pretty(value: string) {
  return value.replaceAll('_', ' ').replace(/^./, (character) => character.toUpperCase())
}

export const toolLabels: Record<string, string> = {
  search_knowledge_base: 'Searched knowledge base',
  get_employee_profile: 'Read employee profile',
  get_leave_balance: 'Checked leave balance',
  list_my_requests: 'Looked up open requests',
  draft_email: 'Prepared an email draft',
  create_leave_request: 'Prepared leave proposal',
  create_ticket: 'Prepared ticket proposal',
}

export function toolName(name: string) {
  return toolLabels[name] ?? pretty(name)
}

export function documentName(name: string) {
  return pretty(name.replace(/\.[^.]+$/, ''))
}

const dayFormat = new Intl.DateTimeFormat('en-IN', {
  day: 'numeric', month: 'short', year: 'numeric', timeZone: 'Asia/Kolkata',
})
const timeFormat = new Intl.DateTimeFormat('en-IN', {
  hour: 'numeric', minute: '2-digit', timeZone: 'Asia/Kolkata',
})

export function showDate(value: string) {
  return dayFormat.format(new Date(value))
}

export function showTime(value: string) {
  return timeFormat.format(new Date(value))
}

export function nextLeaveDate() {
  const parts = Object.fromEntries(dayInIndia.formatToParts(new Date()).map(({ type, value }) => [type, value]))
  const day = new Date(Date.UTC(Number(parts.year), Number(parts.month) - 1, Number(parts.day)))
  day.setUTCDate(day.getUTCDate() + 8)
  while (day.getUTCDay() === 0 || day.getUTCDay() === 6) day.setUTCDate(day.getUTCDate() + 1)
  return day.toISOString().slice(0, 10)
}

const dayInIndia = new Intl.DateTimeFormat('en-CA', {
  year: 'numeric', month: '2-digit', day: '2-digit', timeZone: 'Asia/Kolkata',
})

export function Loading({ children }: { children: ReactNode }) {
  return <div className="loading" role="status"><LoaderCircle className="spin" size={17} aria-hidden="true" />{children}</div>
}

export function Notice({ children, success = false }: { children: ReactNode; success?: boolean }) {
  const Icon = success ? CheckCircle2 : AlertCircle
  return <div className={`notice ${success ? 'notice-success' : 'notice-error'}`} role={success ? 'status' : 'alert'}>
    <Icon size={17} aria-hidden="true" /><div>{children}</div>
  </div>
}

export function Status({ value }: { value: string }) {
  return <span className={`status status-${value.replaceAll('_', '-')}`}><span aria-hidden="true" />{pretty(value)}</span>
}

export function PageIntro({ title, children, action }: { title: string; children?: ReactNode; action?: ReactNode }) {
  return <div className="page-intro">
    <div><h1>{title}</h1>{children && <p>{children}</p>}</div>
    {action}
  </div>
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty-panel">{children}</div>
}

interface Resource<T> {
  data?: T
  error?: string
}

export function useResource<T>(load: (signal: AbortSignal) => Promise<T>, revision = 0) {
  const [result, setResult] = useState<(Resource<T> & { revision: number; load: typeof load })>()
  useEffect(() => {
    const controller = new AbortController()
    void load(controller.signal).then((data) => {
      if (!controller.signal.aborted) setResult({ data, revision, load })
    }).catch((error) => {
      if (!controller.signal.aborted) setResult({ error: readableError(error), revision, load })
    })
    return () => controller.abort()
  }, [load, revision])
  return result?.revision === revision && result.load === load ? result : undefined
}

export function ArchiveError({ result, onRetry, loading }: {
  result?: Resource<unknown>
  onRetry: () => void
  loading: string
}) {
  if (!result) return <Loading>{loading}</Loading>
  if (result.error) return <Notice>{result.error} <button type="button" className="inline-action" onClick={onRetry}>Retry</button></Notice>
  return null
}
