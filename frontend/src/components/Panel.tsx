import type { ReactNode } from 'react'

interface PanelProps {
  title: string
  right?: ReactNode
  children: ReactNode
  className?: string
  bodyClassName?: string
  testId?: string
}

export function Panel({ title, right, children, className = '', bodyClassName = '', testId }: PanelProps) {
  return (
    <section
      data-testid={testId}
      className={`flex min-h-0 min-w-0 flex-col rounded-md border border-border bg-panel ${className}`}
    >
      <header className="flex h-8 shrink-0 items-center justify-between border-b border-border px-3">
        <h2 className="flex min-w-0 items-center gap-2 truncate whitespace-nowrap text-[11px] font-semibold uppercase tracking-[0.12em] text-muted">
          <span className="h-3 w-0.5 rounded bg-accent" aria-hidden />
          {title}
        </h2>
        {right}
      </header>
      <div className={`min-h-0 flex-1 ${bodyClassName}`}>{children}</div>
    </section>
  )
}
