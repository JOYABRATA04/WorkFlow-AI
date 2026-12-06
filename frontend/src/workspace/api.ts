import { apiBase } from '../services/api'
import type {
  Action, AdminActivity, AdminRequests, ChatReply, Conversation, ConversationDetail, Employee,
  EmployeeChoice, KnowledgeDocument, LeaveBalance, LeaveRequest, Session, Ticket,
} from './types'

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

async function request<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(apiBase + path, { ...options, headers, cache: 'no-store' })
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    const detail = typeof error.detail === 'string'
      ? error.detail
      : Array.isArray(error.detail)
        ? error.detail.map((issue: { msg: string }) => issue.msg).join(' ')
        : `Request failed (HTTP ${response.status}).`
    throw new ApiError(response.status, detail)
  }
  return (response.status === 204 ? undefined : await response.json()) as T
}

function jsonPost(body: object, signal?: AbortSignal): RequestInit {
  return {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body), signal,
  }
}

export const demoEmployees = (signal: AbortSignal) => request<EmployeeChoice[]>('/auth/demo-employees', { signal })
export const login = (employee_code: string) => request<Session>('/auth/demo-login', jsonPost({ employee_code }))
export const restore = (token: string, signal: AbortSignal) => request<Employee>('/employees/me', { signal }, token)
export const logout = (token: string) => request<void>('/auth/session', { method: 'DELETE' }, token)

export function workspaceApi(token: string, onExpired: () => void) {
  async function call<T>(path: string, options?: RequestInit) {
    try {
      return await request<T>(path, options, token)
    } catch (error) {
      if (error instanceof ApiError && error.status === 401 && !options?.signal?.aborted) onExpired()
      throw error
    }
  }

  function saveDocument(file: File, id?: number) {
    const body = new FormData()
    body.append('file', file)
    return call<KnowledgeDocument>(id === undefined ? '/documents' : `/documents/${id}`, {
      method: id === undefined ? 'POST' : 'PUT', body,
    })
  }

  return {
    conversations: (signal: AbortSignal) => call<Conversation[]>('/conversations', { signal }),
    conversation: (id: number, signal: AbortSignal) => call<ConversationDetail>(`/conversations/${id}`, { signal }),
    chat: (message: string, conversation_id: number | null, signal: AbortSignal) =>
      call<ChatReply>('/chat', jsonPost({ message, conversation_id }, signal)),
    action: (id: string, signal: AbortSignal) => call<Action>(`/actions/${id}`, { signal }),
    decide: (id: string, decision: 'confirm' | 'cancel', signal: AbortSignal) =>
      call<Action>(`/actions/${id}/${decision}`, { method: 'POST', signal }),
    leave: (signal: AbortSignal) => call<LeaveRequest[]>('/leave/requests', { signal }),
    balances: (signal: AbortSignal) => call<LeaveBalance[]>('/leave/balance', { signal }),
    tickets: (signal: AbortSignal) => call<Ticket[]>('/tickets', { signal }),
    documents: (signal: AbortSignal) => call<KnowledgeDocument[]>('/documents', { signal }),
    saveDocument,
    removeDocument: (id: number) => call<void>(`/documents/${id}`, { method: 'DELETE' }),
    adminRequests: (signal: AbortSignal) => call<AdminRequests>('/admin/requests', { signal }),
    adminActivity: (signal: AbortSignal) => call<AdminActivity>('/admin/activity', { signal }),
  }
}

export type WorkspaceApi = ReturnType<typeof workspaceApi>

export function readableError(error: unknown) {
  if (error instanceof ApiError) return error.message
  return 'Could not reach the workspace. Check the local API connection and try again.'
}
