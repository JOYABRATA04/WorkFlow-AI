import type { LucideIcon } from 'lucide-react'
import type { ServiceStatus } from '../types/health'

type Status = ServiceStatus['status'] | 'unchecked'

const labels: Record<Status, string> = {
  running: 'Running',
  connected: 'Connected',
  disconnected: 'Unavailable',
  configured: 'Configured',
  not_configured: 'Key needed',
  unchecked: 'Unchecked',
}

export default function ServiceCard({
  title, description, detail, status, icon: Icon,
}: {
  title: string
  description: string
  detail?: string
  status: Status
  icon: LucideIcon
}) {
  return (
    <li className="service-row">
      <span className="service-icon"><Icon size={20} aria-hidden="true" /></span>
      <div className="service-copy">
        <h3>{title}</h3>
        <p>{description}</p>
        {detail && <p className="service-detail">{detail}</p>}
      </div>
      <span className={`badge badge--${status}`}>{labels[status]}</span>
    </li>
  )
}
