import clsx from 'clsx'

type Severity = 'Critical' | 'Urgent' | 'Watch' | 'Informational'

const styles: Record<Severity, string> = {
  Critical: 'bg-red-100 text-red-800 border border-red-300',
  Urgent: 'bg-orange-100 text-orange-800 border border-orange-300',
  Watch: 'bg-yellow-100 text-yellow-800 border border-yellow-300',
  Informational: 'bg-blue-100 text-blue-800 border border-blue-300',
}

const dots: Record<Severity, string> = {
  Critical: 'bg-red-500 animate-pulse',
  Urgent: 'bg-orange-500 animate-pulse',
  Watch: 'bg-yellow-500',
  Informational: 'bg-blue-400',
}

interface Props {
  severity: Severity
  size?: 'sm' | 'md'
}

export function SeverityBadge({ severity, size = 'md' }: Props) {
  return (
    <span
      className={clsx(
        'inline-flex items-center gap-1.5 rounded-full font-semibold',
        styles[severity],
        size === 'sm' ? 'px-2 py-0.5 text-xs' : 'px-3 py-1 text-sm'
      )}
    >
      <span className={clsx('rounded-full', dots[severity], size === 'sm' ? 'h-1.5 w-1.5' : 'h-2 w-2')} />
      {severity}
    </span>
  )
}
