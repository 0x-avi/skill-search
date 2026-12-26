import { useMemo, useState } from "preact/hooks"
import { ArrowDownIcon, ArrowUpIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Label } from "@/components/ui/label"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import type { Row } from "@/lib/api"

const COLUMNS: Partial<Record<keyof Row, string>> = {
  job_title: "Role", company: "Company", location: "Location", domain: "Domain",
  domain_specific_skills: "Skills", work_model: "Work model", min_experience: "Min years",
  max_experience: "Max years", min_salary: "Min pay", max_salary: "Max pay",
  salary_currency: "Currency", salary_period: "Pay period", education: "Education",
  number_of_employees: "Employees", no_of_applicants: "Applicants", weeks_since_posting: "Weeks old",
  company_type: "Company type", key_responsibilities: "Responsibilities",
  technical_requirements: "Requirements", benefits_culture: "Benefits and culture",
  unique_aspects: "Unusual aspects", applicant_insights: "Applicant insights",
}
const DEFAULT: (keyof Row)[] = ["job_title", "company", "location", "domain", "domain_specific_skills", "min_experience"]
const PAGE = 25

const show = (value: Row[keyof Row]) =>
  value == null || (Array.isArray(value) && !value.length)
    ? ""
    : Array.isArray(value)
      ? value.join(", ")
      : typeof value === "number"
        ? value.toLocaleString("en")
        : value

export function JobsTable({ rows }: { rows: Row[] }) {
  const [columns, setColumns] = useState(DEFAULT)
  const [sort, setSort] = useState<{ key: keyof Row; down: boolean } | null>(null)
  const [page, setPage] = useState(0)

  const sorted = useMemo(() => {
    if (!sort) return rows
    const { key, down } = sort
    return [...rows].sort((a, b) => {
      const [x, y] = [a[key], b[key]]
      if (show(x) === "" || show(y) === "") return Number(show(x) === "") - Number(show(y) === "")
      const order = typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y))
      return down ? -order : order
    })
  }, [rows, sort])

  const pages = Math.max(1, Math.ceil(rows.length / PAGE))
  const current = Math.min(page, pages - 1)
  const keys = Object.keys(COLUMNS) as (keyof Row)[]
  const visible = keys.filter((k) => columns.includes(k))

  return (
    <section className="grid min-w-0 grid-cols-1 gap-4" aria-labelledby="jobs-heading">
      <h2 id="jobs-heading" className="text-xl font-semibold">
        Jobs
      </h2>
      <details>
        <summary className="w-fit cursor-pointer text-sm font-medium">Choose columns</summary>
        <div className="mt-3 flex flex-wrap gap-x-5 gap-y-2.5">
          {keys.map((key) => (
            <Label key={key} className="font-normal">
              <Checkbox
                checked={columns.includes(key)}
                onCheckedChange={(on) => setColumns((c) => (on ? [...c, key] : c.filter((k) => k !== key)))}
              />
              {COLUMNS[key]}
            </Label>
          ))}
        </div>
      </details>
      <div className="overflow-x-auto rounded-md border bg-card">
        <Table>
          <TableHeader>
            <TableRow>
              {visible.map((key) => {
                const on = sort?.key === key
                return (
                  <TableHead key={key} aria-sort={on ? (sort.down ? "descending" : "ascending") : "none"}>
                    <button
                      type="button"
                      className="inline-flex cursor-pointer items-center gap-1 rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      onClick={() => setSort({ key, down: on ? !sort.down : false })}
                    >
                      {COLUMNS[key]}
                      {on && (sort.down ? <ArrowDownIcon className="size-3.5" /> : <ArrowUpIcon className="size-3.5" />)}
                    </button>
                  </TableHead>
                )
              })}
            </TableRow>
          </TableHeader>
          <TableBody>
            {sorted.slice(current * PAGE, (current + 1) * PAGE).map((row, i) => (
              <TableRow key={current * PAGE + i}>
                {visible.map((key) => (
                  <TableCell key={key} className="max-w-80 min-w-24 align-top whitespace-normal tabular-nums">
                    {key === "job_title" && /^https?:\/\//.test(row.application_link ?? "") ? (
                      <a href={row.application_link!} target="_blank" rel="noreferrer" className="underline underline-offset-4">
                        {show(row[key])}
                      </a>
                    ) : (
                      show(row[key])
                    )}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {pages > 1 && (
        <div className="flex items-center gap-3">
          <Button variant="outline" size="sm" disabled={current === 0} onClick={() => setPage(current - 1)}>
            Previous
          </Button>
          <span className="text-sm text-muted-foreground tabular-nums">
            Page {current + 1} of {pages}
          </span>
          <Button variant="outline" size="sm" disabled={current === pages - 1} onClick={() => setPage(current + 1)}>
            Next
          </Button>
        </div>
      )}
    </section>
  )
}