import { ArrowDown, ArrowRight, ArrowUpRight, CalendarDays, FileText, RefreshCw, Send, Sparkles, Wallet } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent } from 'react'
import type { WorkspaceApi } from './api'
import { readableError } from './api'
import { ConfirmationCard, DraftCard, RichText, SourceCards, ToolTimeline } from './ChatCards'
import { Loading, nextLeaveDate, Notice } from './common'
import type { Action, Employee, Message } from './types'

const quickPrompts = [
  { title: 'Travel reimbursement', hint: 'Find a policy and its source', icon: FileText, prompt: 'What is the domestic hotel reimbursement limit?' },
  { title: 'My leave balance', hint: 'Check your available leave', icon: Wallet, prompt: 'How many casual leave days do I have available?' },
  { title: 'Carry-forward rules', hint: 'Combine policy and your balance', icon: ArrowDown, prompt: 'How many of my earned leave days can I carry forward into next year?' },
  { title: 'Prepare a leave request', hint: 'Review a proposal before submitting', icon: CalendarDays,
    prompt: () => `Prepare a one-day casual leave request on ${nextLeaveDate()} for a personal appointment.` },
]

export default function ChatView({ api, employee, conversationId, onOpen, onActivity }: {
  api: WorkspaceApi
  employee: Employee
  conversationId: number | null
  onOpen: (id: number) => void
  onActivity: () => void
}) {
  const [messages, setMessages] = useState<Message[]>([])
  const [title, setTitle] = useState('')
  const [loading, setLoading] = useState(conversationId !== null)
  const [revision, setRevision] = useState(0)
  const [question, setQuestion] = useState('')
  const [pending, setPending] = useState('')
  const [error, setError] = useState('')
  const request = useRef<AbortController | null>(null)
  const textarea = useRef<HTMLTextAreaElement>(null)
  const transcript = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const controller = new AbortController()
    request.current = controller
    if (conversationId !== null) {
      void api.conversation(conversationId, controller.signal).then((detail) => {
        if (controller.signal.aborted) return
        setMessages(detail.messages)
        setTitle(detail.title)
        setError('')
      }).catch((requestError) => {
        if (!controller.signal.aborted) setError(readableError(requestError))
      }).finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    }
    return () => controller.abort()
  }, [api, conversationId, revision])

  useEffect(() => {
    if (transcript.current) transcript.current.scrollTop = transcript.current.scrollHeight
  }, [messages.length, pending])

  function updateAction(current: Action) {
    setMessages((previous) => previous.map((message) => message.result
      ? {
          ...message, result: {
            ...message.result, proposals: message.result.proposals.map((item) => item.id === current.id ? current : item),
          },
        }
      : message))
  }

  async function send(event?: FormEvent) {
    event?.preventDefault()
    const message = question.trim()
    const controller = request.current
    if (!message || pending || loading || !controller) return
    setError('')
    setQuestion('')
    setPending(message)
    try {
      const reply = await api.chat(message, conversationId, controller.signal)
      if (controller.signal.aborted) return
      if (conversationId === null) {
        onOpen(reply.conversation_id)
      } else {
        const sent = new Date().toISOString()
        setMessages((previous) => [...previous,
          { id: -reply.message_id, role: 'user', status: 'complete', content: message, result: null, tool_calls: reply.tool_calls, created_at: sent },
          { id: reply.message_id, role: 'assistant', status: 'complete', content: reply.answer, result: reply, tool_calls: [], created_at: sent },
        ])
      }
    } catch (requestError) {
      if (!controller.signal.aborted) {
        setError(readableError(requestError))
        setQuestion(message)
      }
    } finally {
      if (!controller.signal.aborted) {
        setPending('')
        onActivity()
      }
    }
  }

  function submitOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault()
      void send()
    }
  }

  const hasThread = conversationId !== null || !!pending
  return <section className={`chat-view ${hasThread ? 'has-thread' : ''}`} aria-label="Assistant">
    {conversationId !== null && <div className="thread-header">
      <h1>{title || 'Conversation'}</h1>
      <button className="icon-button" type="button" title="Refresh conversation" aria-label="Refresh conversation"
        disabled={loading || !!pending} onClick={() => { setLoading(true); setRevision((value) => value + 1) }}>
        <RefreshCw size={17} aria-hidden="true" />
      </button>
    </div>}
    <div className="transcript" ref={transcript}>
      {!hasThread && <div className="chat-welcome">
        <div className="welcome-panel">
          <span className="welcome-icon"><Sparkles size={24} aria-hidden="true" /></span>
          <h1>How can I help, {employee.name}?</h1>
          <p>Ask about a company policy, check your leave, or prepare a request.</p>
          <div className="welcome-decoration" aria-hidden="true"><i /><i /><i /></div>
        </div>
        <h2 className="prompt-title">Try asking</h2>
        <div className="prompt-grid">{quickPrompts.map(({ title: label, hint, icon: Icon, prompt }) => (
          <button type="button" className="prompt-card" key={label} onClick={() => {
            setQuestion(typeof prompt === 'function' ? prompt() : prompt)
            textarea.current?.focus()
          }}>
            <span className="prompt-icon"><Icon size={19} aria-hidden="true" /></span>
            <span><strong>{label}</strong><small>{hint}</small></span>
            <ArrowUpRight size={15} className="prompt-arrow" aria-hidden="true" />
          </button>
        ))}</div>
      </div>}
      {loading && <Loading>Loading conversation…</Loading>}
      {messages.map((message, index) => message.role === 'user' ? (
        <div className="user-turn" key={message.id}>
          <div className="user-bubble">{message.content}</div>
          {message.status === 'failed' && <Notice>That message could not be completed.</Notice>}
          {message.status === 'processing' && <Loading>Processing message…</Loading>}
          {message.status !== 'complete' && <ToolTimeline calls={message.tool_calls} />}
        </div>
      ) : (
        <article className="assistant-turn" key={message.id} aria-label="Assistant answer">
          <span className="assistant-icon"><Sparkles size={17} aria-hidden="true" /></span>
          <div className="assistant-content">
            <h2>WorkFlow AI</h2>
            <RichText text={message.content} />
            {message.result && <>
              <SourceCards sources={message.result.citations} />
              {message.result.proposals.map((action) => <ConfirmationCard key={action.id} action={action} api={api} onUpdate={updateAction} />)}
              {message.result.email_drafts.map((draft, draftIndex) => <DraftCard key={draftIndex} draft={draft} />)}
            </>}
            <ToolTimeline calls={messages[index - 1]?.tool_calls ?? []} />
          </div>
        </article>
      ))}
      {pending && <>
        <div className="user-turn"><div className="user-bubble">{pending}</div></div>
        <Loading>WorkFlow AI is working…</Loading>
      </>}
    </div>
    <div className="composer-wrap">
      {error && <Notice>{error}</Notice>}
      <form className="composer" onSubmit={(event) => void send(event)}>
        <label className="sr-only" htmlFor="chat-message">Message WorkFlow AI</label>
        <textarea id="chat-message" ref={textarea} placeholder="Ask WorkFlow AI…" rows={2} maxLength={2000}
          value={question} onChange={(event) => setQuestion(event.target.value)} onKeyDown={submitOnEnter} disabled={!!pending || loading} />
        <button type="submit" className="send-button" aria-label="Send message" title="Send message"
          disabled={!question.trim() || !!pending || loading}>
          <Send size={18} aria-hidden="true" />
        </button>
      </form>
      <div className="composer-note"><span>Enter to send · Shift + Enter for a new line</span><span><ArrowRight size={13} aria-hidden="true" /> Actions require your confirmation</span></div>
    </div>
  </section>
}
