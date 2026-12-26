import { bin, extent, format, max, range, scaleLinear } from "d3"
import { useState } from "preact/hooks"
import { ChartCard, Tooltip, useWidth, type Tip } from "./chart-card"

interface Props {
  title: string
  note?: string
  values: number[]
  xLabel: string
  /** One column per whole number, for things like years. */
  whole?: boolean
}

const H = 240
const M = { top: 12, right: 12, bottom: 44, left: 36 }

export function Histogram({ title, note, values, xLabel, whole }: Props) {
  const [ref, width] = useWidth()
  const [tip, setTip] = useState<Tip | null>(null)

  const [low = 0, high = 1] = extent(values)
  const x = scaleLinear([whole ? 0 : low, whole ? high + 1 : high === low ? low + 1 : high], [
    M.left,
    Math.max(M.left + 1, width - M.right),
  ])
  if (!whole) x.nice(10)
  const bins = bin()
    .domain(x.domain() as [number, number])
    .thresholds(whole ? range(1, high + 1) : x.ticks(10))(values)
    .filter((b) => b.x1! > b.x0!)
  const y = scaleLinear([0, max(bins, (b) => b.length) ?? 1], [H - M.bottom, M.top]).nice(4)
  const show = (n: number) => (n >= 10_000 ? format(".3~s")(n) : format(",")(n))
  const name = (b: (typeof bins)[number]) => (whole ? `${b.x0}` : `${show(b.x0!)} to ${show(b.x1!)}`)
  const every = Math.max(1, Math.ceil(28 / Math.max(1, x(1) - x(0))))

  return (
    <ChartCard
      title={title}
      note={note}
      empty={!values.length && "None of these jobs say."}
      table={{ head: [xLabel, "Jobs"], body: bins.map((b) => [name(b), b.length]) }}
    >
      <div ref={ref} className="relative contain-inline-size" onMouseLeave={() => setTip(null)}>
        {width > 0 && (
          <svg width={width} height={H} role="img" aria-label={`${title}. Use Show table for the numbers.`}>
            {y.ticks(4).filter(Number.isInteger).map((t) => (
              <g key={t} transform={`translate(0,${y(t)})`}>
                <line x1={M.left} x2={width - M.right} stroke="var(--border)" />
                <text x={M.left - 8} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-xs tabular-nums">
                  {t}
                </text>
              </g>
            ))}
            {bins.map((b) => {
              const left = x(b.x0!)
              const slot = x(b.x1!) - left
              const w = Math.max(1, Math.min(slot - 2, whole ? 24 : slot - 2))
              const h = y(0) - y(b.length)
              const r = Math.min(4, w / 2, h)
              const x0 = left + (slot - w) / 2
              return (
                <g
                  key={b.x0}
                  onMouseEnter={() =>
                    setTip({ x: left + slot / 2, y: Math.max(0, y(b.length) - 10), lines: [`${b.length} jobs`, `${xLabel}: ${name(b)}`] })
                  }
                >
                  <rect x={left} y={M.top} width={slot} height={H - M.top - M.bottom} fill="transparent" />
                  {h > 0 && (
                    <path
                      fill="var(--series-1)"
                      d={`M${x0},${y(0)}v${-(h - r)}q0,${-r} ${r},${-r}h${w - 2 * r}q${r},0 ${r},${r}v${h - r}z`}
                    />
                  )}
                </g>
              )
            })}
            <line x1={M.left} x2={width - M.right} y1={y(0)} y2={y(0)} stroke="var(--input)" />
            {(whole ? range(0, high + 1).filter((n) => n % every === 0) : x.ticks(Math.max(2, width / 90))).map((t) => (
              <text
                key={t}
                x={whole ? (x(t) + x(t + 1)) / 2 : x(t)}
                y={H - M.bottom + 18}
                textAnchor="middle"
                className="fill-muted-foreground text-xs tabular-nums"
              >
                {show(t)}
              </text>
            ))}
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