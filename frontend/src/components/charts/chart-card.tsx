import type { ComponentChildren } from "preact"
import { useEffect, useRef, useState } from "preact/hooks"
import { Button } from "@/components/ui/button"
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { cn } from "@/lib/utils"

interface Props {
  title: string
  note?: string
  /** The same numbers as a table: a header row, then the body. */
  table?: { head: string[]; body: (string | number)[][] }
  empty?: string | false
  className?: string
  children: ComponentChildren
}

export function ChartCard({ title, note, table, empty, className, children }: Props) {
  const [asTable, setAsTable] = useState(false)
  return (
    <Card className={cn("min-w-0", className)}>
      <CardHeader>
        <CardTitle>
          <h3>{title}</h3>
        </CardTitle>
        {note && <CardDescription>{note}</CardDescription>}
        {table && !empty && (
          <CardAction>
            <Button variant="ghost" size="sm" aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>
              {asTable ? "Show chart" : "Show table"}
            </Button>
          </CardAction>
        )}
      </CardHeader>
      <CardContent>
        {empty ? (
          <p className="py-6 text-muted-foreground">{empty}</p>
        ) : asTable && table ? (
          <div className="max-h-80 overflow-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  {table.head.map((h) => (
                    <TableHead key={h}>{h}</TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {table.body.map((cells, i) => (
                  <TableRow key={i}>
                    {cells.map((cell, j) => (
                      <TableCell key={j} className="tabular-nums">
                        {cell}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        ) : (
          children
        )}
      </CardContent>
    </Card>
  )
}

/** Measure an element so an SVG can be drawn at its real size. */
export function useWidth() {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    if (!ref.current) return
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)))
    observer.observe(ref.current)
    return () => observer.disconnect()
  }, [])
  return [ref, width] as const
}

export interface Tip {
  x: number
  y: number
  lines: string[]
}

export function Tooltip({ tip, width }: { tip: Tip | null; width: number }) {
  if (!tip) return null
  const right = tip.x > width / 2
  return (
    <div
      role="status"
      className="pointer-events-none absolute z-10 max-w-64 rounded-md border bg-popover px-2.5 py-1.5 text-sm text-popover-foreground shadow-md"
      style={{ top: tip.y, [right ? "right" : "left"]: right ? width - tip.x + 10 : tip.x + 10 }}
    >
      {tip.lines.map((line, i) => (
        <div key={i} className={i ? "text-muted-foreground" : "font-medium"}>
          {line}
        </div>
      ))}
    </div>
  )
}