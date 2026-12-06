export interface EmployeeChoice {
  employee_code: string
  name: string
  department: string
}

export interface Employee extends EmployeeChoice {
  email: string
  role: 'employee' | 'admin'
  manager_name: string | null
  manager_email: string | null
}

export interface Session {
  access_token: string
  expires_at: string
  employee: Employee
}

export interface Conversation {
  id: number
  title: string
  created_at: string
  updated_at: string
}

export interface Citation {
  id: string
  document_id: number
  document_name: string
  version_id: number
  filename: string
  page_number: number | null
  section: string | null
  line_start: number | null
  line_end: number | null
  passage: string
  distance: number
}

export interface ToolCall {
  id: number
  tool_name: string
  status: 'succeeded' | 'rejected' | 'error'
  arguments: Record<string, unknown>
  output: Record<string, unknown>
  created_at: string
}

export interface LeaveDetails {
  leave_type: string
  start_date: string
  end_date: string
  reason: string
}

export interface TicketDetails {
  category: string
  priority: string
  subject: string
  description: string
}

export interface LeaveRequest extends LeaveDetails {
  id: number
  total_days: number
  status: string
  created_at: string
}

export interface Ticket extends TicketDetails {
  id: number
  status: string
  created_at: string
}

export interface LeaveBalance {
  leave_type: string
  leave_year: number
  total_days: number
  used_days: number
  reserved_days: number
  available_days: number
  carry_forward_days: number
}

export interface EmailDraft {
  recipient_name: string
  recipient_email: string
  subject: string
  body: string
}

export interface Action {
  id: string
  conversation_id: number
  status: 'pending' | 'confirmed' | 'cancelled' | 'expired' | 'invalid'
  expires_at: string
  resolved_at: string | null
  proposal:
    | { kind: 'leave'; payload: LeaveDetails; working_days: number }
    | { kind: 'ticket'; payload: TicketDetails }
  result:
    | { kind: 'leave'; leave_request: LeaveRequest; email_draft: EmailDraft | null }
    | { kind: 'ticket'; ticket: Ticket; email_draft: EmailDraft | null }
    | null
  error: string | null
}

export interface ChatAnswer {
  status: 'answered' | 'clarification' | 'unsupported' | 'insufficient_evidence'
  answer: string
  citations: Citation[]
  email_drafts: EmailDraft[]
  proposals: Action[]
}

export interface ChatReply extends ChatAnswer {
  conversation_id: number
  message_id: number
  tool_calls: ToolCall[]
}

export interface Message {
  id: number
  role: 'user' | 'assistant'
  status: 'processing' | 'complete' | 'failed'
  content: string
  result: ChatAnswer | null
  tool_calls: ToolCall[]
  created_at: string
}

export interface ConversationDetail extends Conversation {
  messages: Message[]
}

export interface DocumentVersion {
  id: number
  filename: string
  sha256: string
  size_bytes: number
  status: 'indexing' | 'ready' | 'failed' | 'retired'
  chunk_count: number
  error: string | null
  uploaded_at: string
}

export interface KnowledgeDocument {
  id: number
  name: string
  active_version: DocumentVersion | null
  latest_version: DocumentVersion
}

interface EmployeeTag {
  employee_name: string
  employee_code: string
}

export interface AdminRequests {
  leave_requests: (Omit<LeaveRequest, 'reason'> & EmployeeTag)[]
  tickets: (Omit<Ticket, 'description'> & EmployeeTag)[]
}

export interface AdminActivity {
  tool_calls: (ToolCall & EmployeeTag & { conversation_id: number })[]
  actions: (EmployeeTag & {
    id: string
    kind: string
    status: Action['status']
    conversation_id: number
    occurred_at: string
  })[]
}
