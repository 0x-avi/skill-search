import { max, scaleLinear } from "d3"
import type { Count } from "@/lib/analysis"
import { cn } from "@/lib/utils"
import { ChartCard } from "./chart-card"

interface Props {
  title: string
  note?: string
  counts: Count[]
  total: number
  limit?: number
  className?: string
  selected?: string[]
  onSelect?: (label: string) => void
}

export function BarList({ title, note, counts, total, limit = 10, className, selected = [], onSelect }: Props) {
  const shown = counts.slice(0, limit)
  const x = scaleLinear([0, max(shown, (c) => c.value) ?? 1], [0, 100])
  const isOn = (label: string) => selected.some((s) => s.toLowerCase() === label.toLowerCase())
  return (
    <ChartCard
      title={title}
      note={note}
      className={className}
      empty={!shown.length && "None of these jobs say."}
      table={{ head: [title, "Jobs"], body: counts.map((c) => [c.label, c.value]) }}
    >
      <ul className="space-y-1">
        {shown.map((c) => {
          const share = `${c.label}: ${c.value} of ${total} jobs (${Math.round((c.value / total) * 100)}%)`
          const content = (
            <>
              <span className="truncate text-left">{c.label}</span>
              <span className="flex items-center gap-2">
                <span
                  className="h-4 min-w-0.5 rounded-r transition-[width] duration-300 motion-reduce:transition-none"
                  style={{
                    width: `calc((100% - 3rem) * ${x(c.value) / 100})`,
                    background: isOn(c.label) ? "var(--series-2)" : "var(--series-1)",
                  }}
                />
                <span className="text-muted-foreground tabular-nums">{c.value}</span>
              </span>
            </>
          )
          const grid = "grid w-full grid-cols-[minmax(6rem,2fr)_3fr] items-center gap-3 rounded-md px-1.5 py-1"
          return (
            <li key={c.label} title={share}>
              {onSelect ? (
                <button
                  type="button"
                  aria-pressed={isOn(c.label)}
                  aria-label={share}
                  onClick={() => onSelect(c.label)}
                  className={cn(
                    grid,
                    "cursor-pointer outline-none hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring",
                    isOn(c.label) && "bg-muted font-medium",
                  )}
                >
                  {content}
                </button>
              ) : (
                <div className={grid}>{content}</div>
              )}
            </li>
          )
        })}
      </ul>
      {counts.length > limit && (
        <p className="mt-3 px-1.5 text-sm text-muted-foreground">
          {counts.length - limit} more in the table
        </p>
      )}
    </ChartCard>
  )
}