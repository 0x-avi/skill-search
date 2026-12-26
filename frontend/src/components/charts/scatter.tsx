import { extent, format, max, scaleLinear } from "d3"
import { useState } from "preact/hooks"
import { trend } from "@/lib/analysis"
import { ChartCard, Tooltip, useWidth, type Tip } from "./chart-card"

export interface Point {
  x: number
  y: number
  label: string
}

const H = 300
const M = { top: 12, right: 16, bottom: 44, left: 56 }

export function Scatter({ title, note, points, xLabel, yLabel }: {
  title: string
  note?: string
  points: Point[]
  xLabel: string
  yLabel: string
}) {
  const [ref, width] = useWidth()
  const [tip, setTip] = useState<Tip | null>(null)
  const x = scaleLinear([0, Math.max(1, max(points, (p) => p.x) ?? 1)], [M.left, Math.max(M.left + 1, width - M.right)]).nice()
  const y = scaleLinear([0, max(points, (p) => p.y) ?? 1], [H - M.bottom, M.top]).nice(5)
  const line = trend(points)
  const [x0 = 0, x1 = 0] = extent(points, (p) => p.x)
  const show = format(".3~s")

  return (
    <ChartCard
      title={title}
      note={line ? [note, "The dashed line is the overall trend."].filter(Boolean).join(". ") : note}
      empty={!points.length && "No job here gives both experience and pay."}
      table={{ head: ["Job", xLabel, yLabel], body: points.map((p) => [p.label, p.x, format(",")(p.y)]) }}
    >
      <div ref={ref} className="relative contain-inline-size" onMouseLeave={() => setTip(null)}>
        {width > 0 && (
          <svg width={width} height={H} role="img" aria-label={`${title}. Use Show table for the numbers.`}>
            {y.ticks(5).map((t) => (
              <g key={t} transform={`translate(0,${y(t)})`}>
                <line x1={M.left} x2={width - M.right} stroke="var(--border)" />
                <text x={M.left - 8} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-xs tabular-nums">
                  {show(t)}
                </text>
              </g>
            ))}
            {x.ticks(Math.min(10, width / 60)).filter(Number.isInteger).map((t) => (
              <text key={t} x={x(t)} y={H - M.bottom + 18} textAnchor="middle" className="fill-muted-foreground text-xs tabular-nums">
                {t}
              </text>
            ))}
            {points.map((p, i) => (
              <g
                key={i}
                transform={`translate(${x(p.x)},${y(p.y)})`}
                onMouseEnter={() => setTip({ x: x(p.x), y: y(p.y), lines: [p.label, `${format(",")(p.y)}, ${p.x} years`] })}
              >
                <circle r={12} fill="transparent" />
                <circle r={5} fill="var(--series-1)" stroke="var(--card)" strokeWidth={2} />
              </g>
            ))}
            {line && (
              <line x1={x(x0)} x2={x(x1)} y1={y(line(x0))} y2={y(line(x1))} stroke="var(--muted-foreground)" strokeWidth={1.5} strokeDasharray="6 4" />
            )}
            <text x={(M.left + width - M.right) / 2} y={H - 4} textAnchor="middle" className="fill-muted-foreground text-xs">
              {xLabel}
            </text>
          </svg>
        )}
        <Tooltip tip={tip} width={width} />
      </div>
    </ChartCard>
  )
}