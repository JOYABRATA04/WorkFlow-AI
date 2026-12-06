import { Activity, ChevronDown, ClipboardList, Files, LogOut, Menu, MessageSquare, Plus, X, Workflow } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import HomePage from './pages/HomePage'
import { demoEmployees, login, logout, readableError, restore, workspaceApi } from './workspace/api'
import ChatView from './workspace/ChatView'
import { Loading, Notice, useResource } from './workspace/common'
import DocumentsView from './workspace/DocumentsView'
import { ActivityView, AllRequests, MyRequests } from './workspace/RecordViews'
import type { EmployeeChoice, Session } from './workspace/types'

const storageKey = 'workflow-ai-session'
const pages = {
  assistant: { title: 'Assistant', icon: MessageSquare },
  requests: { title: 'My requests', icon: ClipboardList },
  documents: { title: 'Documents', icon: Files },
  team: { title: 'All requests', icon: ClipboardList },
  activity: { title: 'Activity logs', icon: Activity },
  health: { title: 'System status', icon: Activity },
}
type Page = keyof typeof pages

function storedSession(): Session | null {
  try {
    const data = JSON.parse(sessionStorage.getItem(storageKey) ?? 'null')
    return data?.access_token && Number.isFinite(Date.parse(data.expires_at)) && Date.parse(data.expires_at) > Date.now()
      ? data : null
  } catch {
    return null
  }
}

function Brand() {
  return <div className="brand"><span className="brand-symbol"><Workflow size={21} aria-hidden="true" /></span><span>WorkFlow<span> AI</span></span></div>
}

function EmployeeSelect({ people, code, onChange, disabled }: {
  people: EmployeeChoice[]
  code: string
  onChange: (code: string) => void
  disabled: boolean
}) {
  return <div className="employee-select">
    <label className="sr-only" htmlFor="employee-switcher">Switch employee</label>
    <select id="employee-switcher" aria-label="Switch employee" value={code} disabled={disabled || people.length === 0}
      onChange={(event) => onChange(event.target.value)}>
      <option value="" disabled>Choose an employee</option>
      {people.map((employee) => (
        <option key={employee.employee_code} value={employee.employee_code}>{employee.name} · {employee.department}</option>
      ))}
    </select>
    <ChevronDown size={15} aria-hidden="true" />
  </div>
}

function Workspace({ session, people, onSwitch, onSignOut, onExpired }: {
  session: Session
  people: EmployeeChoice[]
  onSwitch: (code: string) => void
  onSignOut: () => void
  onExpired: (token: string) => void
}) {
  const { employee, access_token: token } = session
  const api = useMemo(() => workspaceApi(token, () => onExpired(token)), [token, onExpired])
  const [page, setPage] = useState<Page>('assistant')
  const [conversationId, setConversationId] = useState<number | null>(null)
  const [chatReset, setChatReset] = useState(0)
  const [revision, setRevision] = useState(0)
  const [menu, setMenu] = useState(false)
  const history = useResource(api.conversations, revision)
  const refreshHistory = () => setRevision((value) => value + 1)

  function navigate(next: Page) {
    setPage(next)
    setMenu(false)
  }

  function openConversation(id: number) {
    setConversationId(id)
    navigate('assistant')
  }

  function newConversation() {
    setConversationId(null)
    setChatReset((value) => value + 1)
    navigate('assistant')
  }

  function navItem(id: Page) {
    const { icon: Icon, title } = pages[id]
    return <button key={id} type="button" className={`nav-item ${page === id ? 'nav-active' : ''}`}
      aria-current={page === id ? 'page' : undefined} onClick={() => navigate(id)}>
      <Icon size={17} aria-hidden="true" />{title}
    </button>
  }

  return <div className="workspace-shell">
    <aside className={`sidebar ${menu ? 'sidebar-open' : ''}`} id="workspace-sidebar">
      <div className="sidebar-brand"><Brand />
        <button type="button" className="mobile-close icon-button" aria-label="Close menu" onClick={() => setMenu(false)}><X size={19} aria-hidden="true" /></button>
      </div>
      <button type="button" className="new-chat" onClick={newConversation}><Plus size={19} aria-hidden="true" /> New conversation</button>
      <nav aria-label="Workspace navigation" className="navigation">
        {navItem('assistant')}
        {navItem('requests')}
        {employee.role === 'admin' && <>
          <h2>Administration</h2>
          {(['documents', 'team', 'activity'] as const).map(navItem)}
        </>}
      </nav>
      <section className="sidebar-history" aria-label="Conversation history">
        <h2>Recent conversations</h2>
        {!history && <p>Loading…</p>}
        {history?.error && <button type="button" className="nav-retry" onClick={refreshHistory}>Retry history</button>}
        {history?.data?.length === 0 && <p>No conversations yet</p>}
        {history?.data?.map((conversation) => <button className="history-item" key={conversation.id} type="button"
          title={conversation.title} aria-current={page === 'assistant' && conversationId === conversation.id ? 'true' : undefined}
          onClick={() => openConversation(conversation.id)}>
          <MessageSquare size={14} aria-hidden="true" /><span>{conversation.title}</span>
        </button>)}
      </section>
      <div className="sidebar-footer">
        {navItem('health')}
        <button type="button" className="nav-item" onClick={onSignOut}><LogOut size={16} aria-hidden="true" />Sign out</button>
      </div>
    </aside>
    <div className="workspace-body">
      <header className="workspace-header">
        <div className="header-location">
          <button type="button" className="mobile-menu icon-button" aria-label="Open menu" aria-expanded={menu}
            aria-controls="workspace-sidebar" onClick={() => setMenu((value) => !value)}><Menu size={20} aria-hidden="true" /></button>
          <span className="header-root">Workspace</span><span className="header-separator" aria-hidden="true">/</span><strong>{pages[page].title}</strong>
        </div>
        <div className="header-profile">
          <span className="profile-initial" aria-hidden="true">{employee.name.slice(0, 1)}</span>
          <EmployeeSelect people={people} code={employee.employee_code} onChange={onSwitch} disabled={false} />
        </div>
      </header>
      <main className={`workspace-main ${page === 'assistant' ? 'workspace-chat' : ''}`}>
        {page === 'assistant' && <ChatView key={conversationId ?? `new-${chatReset}`} api={api} employee={employee}
          conversationId={conversationId} onOpen={openConversation} onActivity={refreshHistory} />}
        {page === 'requests' && <MyRequests api={api} />}
        {page === 'documents' && employee.role === 'admin' && <DocumentsView api={api} />}
        {page === 'team' && employee.role === 'admin' && <AllRequests api={api} />}
        {page === 'activity' && employee.role === 'admin' && <ActivityView api={api} />}
        {page === 'health' && <HomePage />}
      </main>
    </div>
  </div>
}

export default function App() {
  const [session, setSession] = useState<Session | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const choices = useResource(demoEmployees, revision)
  const currentToken = useRef<string | null>(null)

  function storeSession(next: Session) {
    currentToken.current = next.access_token
    sessionStorage.setItem(storageKey, JSON.stringify(next))
    setSession(next)
  }

  const clearSession = useCallback(() => {
    currentToken.current = null
    sessionStorage.removeItem(storageKey)
    setSession(null)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    const saved = storedSession()
    if (!saved) {
      setLoading(false)
      return
    }
    void restore(saved.access_token, controller.signal).then((employee) => {
      if (!controller.signal.aborted) storeSession({ ...saved, employee })
    }).catch(() => {
      if (!controller.signal.aborted) clearSession()
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })
    return () => controller.abort()
  }, [clearSession])

  const expire = useCallback((token: string) => {
    if (currentToken.current !== token) return
    clearSession()
    setError('Your session expired. Choose an employee to continue.')
  }, [clearSession])

  async function switchEmployee(code: string) {
    if (!code || busy || code === session?.employee.employee_code) return
    const previous = currentToken.current
    setBusy(true)
    setError('')
    clearSession()
    try {
      storeSession(await login(code))
      if (previous) void logout(previous).catch(() => undefined)
    } catch (requestError) {
      setError(readableError(requestError))
    } finally {
      setBusy(false)
    }
  }

  function signOut() {
    const token = currentToken.current
    clearSession()
    if (token) void logout(token).catch(() => undefined)
  }

  if (session) return <Workspace key={session.access_token} session={session} people={choices?.data ?? []}
    onSwitch={(code) => void switchEmployee(code)} onSignOut={signOut} onExpired={expire} />

  return <main className="sign-in">
    <div className="sign-in-art">
      <Brand />
      <div className="sign-in-copy"><h1>Your company knowledge, in one place.</h1>
        <p>Find policy answers, check your leave, and prepare routine requests.</p></div>
      <div className="welcome-decoration" aria-hidden="true"><i /><i /><i /></div>
    </div>
    <section className="sign-in-form">
      <h2>Enter the workspace</h2>
      <p>Choose a demo employee to open their workspace.</p>
      {(loading || busy || !choices) && <Loading>{busy ? 'Switching employee…' : 'Loading the workspace…'}</Loading>}
      {error && <Notice>{error}</Notice>}
      {choices?.error && <Notice>{choices.error} <button className="inline-action" type="button"
        onClick={() => setRevision((value) => value + 1)}>Retry</button></Notice>}
      <EmployeeSelect people={choices?.data ?? []} code="" disabled={loading || busy} onChange={(code) => void switchEmployee(code)} />
    </section>
  </main>
}
