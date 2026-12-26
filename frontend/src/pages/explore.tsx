import { useEffect, useMemo, useState } from "preact/hooks"
import { XIcon } from "lucide-react"
import { BarList } from "@/components/charts/bar-list"
import { Histogram } from "@/components/charts/histogram"
import { Network } from "@/components/charts/network"
import { Scatter } from "@/components/charts/scatter"
import { Choice, Field, Problem, Upload } from "@/components/form"
import { JobsTable } from "@/components/jobs-table"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import {
  ANY, applyFilters, countBy, midpoint, noFilters, payGroup, sizeCounts, splitList, workplace, type Count, type Filters,
} from "@/lib/analysis"
import { api, messageOf, type DataFile, type Row } from "@/lib/api"
import { DEMO } from "@/lib/demo"

interface Props {
  files: DataFile[] | null
  file: string
  setFile: (id: string) => void
  onUpload: (id: string) => void
  onCollect: () => void
}

const known = (values: (number | null)[]) => values.filter((v): v is number => v != null)
const plural = (n: number, one: string, many: string) => `${n.toLocaleString("en")} ${n === 1 ? one : many}`
const asOptions = (any: string, counts: Count[]) =>
  Object.fromEntries([[ANY, any], ...counts.map((c) => [c.label, `${c.label} (${c.value})`])])

export function Explore({ files, file, setFile, onUpload, onCollect }: Props) {
  const [rows, setRows] = useState<Row[] | null>(null)
  const [error, setError] = useState("")
  const [filters, setFilters] = useState<Filters>(noFilters)
  const [pay, setPay] = useState("")

  useEffect(() => {
    setRows(null)
    setError("")
    setFilters(noFilters)
    if (!file) return
    let current = true
    api
      .rows(file)
      .then((r) => current && setRows(r))
      .catch((e) => current && setError(messageOf(e)))
    return () => {
      current = false
    }
  }, [file])

  const set = (change: Partial<Filters>) => setFilters((f) => ({ ...f, ...change }))
  const toggleSkill = (label: string) =>
    setFilters((f) => {
      const without = f.skills.filter((s) => s.toLowerCase() !== label.toLowerCase())
      return { ...f, skills: without.length < f.skills.length ? without : [...f.skills, label] }
    })

  const all = rows ?? []
  const options = useMemo(
    () => ({
      domains: asOptions("Any domain", countBy(all, (r) => splitList(r.domain))),
      places: asOptions("Any work location", countBy(all, (r) => [workplace(r)])),
    }),
    [rows],
  )
  const shown = useMemo(() => applyFilters(all, filters), [rows, filters])
  const total = shown.length
  const c = useMemo(
    () => ({
      skills: countBy(shown, (r) => r.domain_specific_skills),
      companies: countBy(shown, (r) => [r.company]),
      domains: countBy(shown, (r) => splitList(r.domain)),
      places: countBy(shown, (r) => [workplace(r)]),
      locations: countBy(shown, (r) => [r.location]),
      education: countBy(shown, (r) => [r.education]),
      pay: countBy(shown, (r) => [payGroup(r)]),
      sizes: sizeCounts(shown),
    }),
    [shown],
  )

  const picker = DEMO ? (
    <p className="max-w-prose text-muted-foreground">
      This is a demo with sample jobs.{" "}
      <a className="underline underline-offset-4" href="#collect">Run the full app</a> to collect your own, or{" "}
      <a className="underline underline-offset-4" href={api.downloadUrl(file)}>see the data</a>.
    </p>
  ) : (
    <div className="flex flex-wrap items-end gap-3">
      <div className="min-w-64 flex-1 sm:max-w-md">
        <Field label="Parsed jobs">
          {(id) => (
            <Choice
              id={id}
              value={file}
              onChange={setFile}
              placeholder="Choose a file"
              options={Object.fromEntries((files ?? []).filter((f) => f.kind === "parsed").map((f) => [f.id, f.id]))}
            />
          )}
        </Field>
      </div>
      <Upload accept=".csv" label="Upload a CSV" onDone={onUpload} />
      {file && (
        <Button variant="outline" className="bg-card" asChild>
          <a href={api.downloadUrl(file)}>Download CSV</a>
        </Button>
      )}
    </div>
  )

  if (files && !file) {
    return (
      <div className="grid gap-6">
        <p className="max-w-prose text-lg">There is nothing to chart yet. Collect some jobs, or upload a CSV from an earlier run.</p>
        <div className="flex gap-3">
          <Button onClick={onCollect}>Collect jobs</Button>
          <Upload accept=".csv" label="Upload a CSV" onDone={onUpload} />
        </div>
      </div>
    )
  }
  if (error) return <div className="grid gap-6">{picker}<Problem title="This file could not be opened">{error}</Problem></div>
  if (!rows) return <div className="grid gap-6">{picker}<p className="text-muted-foreground">Loading jobs</p></div>

  const typical = midpoint(shown.map((r) => r.min_experience))
  const remote = shown.filter((r) => workplace(r) === "Remote").length
  const filtered = filters !== noFilters && total !== all.length
  const payKey = c.pay.some((p) => p.label === pay) ? pay : (c.pay[0]?.label ?? "")
  const paid = shown.filter((r) => payGroup(r) === payKey)
  const payNote = payKey ? `${payKey}, ${plural(paid.length, "job", "jobs")}` : undefined

  return (
    <div className="grid grid-cols-1 gap-8">
      {picker}
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[2fr_3fr]">
        <div className="grid content-start gap-6">
          <p className="text-3xl leading-tight font-semibold tracking-tight text-balance" aria-live="polite">
            {plural(total, "job", "jobs")} at {plural(c.companies.length, "company", "companies")}
            {filtered && `, out of ${all.length}`}.
            {typical != null && ` The typical minimum is ${plural(typical, "year", "years")} of experience.`}
            {total > 0 && ` ${remote ? remote : "None"} ${remote === 1 ? "is" : "are"} remote.`}
          </p>
          <div className="grid gap-4">
            <Field label="Search titles, companies and places">
              {(id) => <Input id={id} type="search" className="bg-card" value={filters.text} onInput={(e) => set({ text: e.currentTarget.value })} />}
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Domain">
                {(id) => <Choice id={id} value={filters.domain} onChange={(domain) => set({ domain })} options={options.domains} />}
              </Field>
              <Field label="Work location">
                {(id) => <Choice id={id} value={filters.place} onChange={(place) => set({ place })} options={options.places} />}
              </Field>
            </div>
            <div className="flex min-h-8 flex-wrap items-center gap-2">
              {filters.skills.length === 0 && (
                <p className="text-muted-foreground">Click a skill to see only the jobs that ask for it.</p>
              )}
              {filters.skills.map((skill) => (
                <Badge key={skill} asChild className="h-7 cursor-pointer px-2.5 text-sm">
                  <button type="button" aria-label={`Remove ${skill}`} onClick={() => toggleSkill(skill)}>
                    {skill}
                    <XIcon />
                  </button>
                </Badge>
              ))}
              {filters !== noFilters && (
                <Button variant="ghost" size="sm" onClick={() => setFilters(noFilters)}>
                  Clear filters
                </Button>
              )}
            </div>
          </div>
        </div>
        <BarList
          title={filters.skills.length ? "Skills these jobs ask for" : "Skills employers ask for"}
          counts={c.skills}
          total={total}
          limit={15}
          selected={filters.skills}
          onSelect={toggleSkill}
        />
      </div>

      <Tabs defaultValue="roles" className="gap-5">
        <TabsList>
          <TabsTrigger value="roles">Roles</TabsTrigger>
          <TabsTrigger value="companies">Companies</TabsTrigger>
          <TabsTrigger value="pay">Pay</TabsTrigger>
          <TabsTrigger value="network">Connections</TabsTrigger>
        </TabsList>
        <TabsContent value="roles" className="grid grid-cols-1 gap-5 md:grid-cols-2">
          <Histogram title="Minimum experience" values={known(shown.map((r) => r.min_experience))} xLabel="Years" whole />
          <BarList title="Domains" counts={c.domains} total={total} limit={8} />
          <BarList title="Work location" counts={c.places} total={total} />
          <BarList title="Minimum education" counts={c.education} total={total} />
        </TabsContent>
        <TabsContent value="companies" className="grid grid-cols-1 gap-5 md:grid-cols-2">
          <BarList title="Companies with most jobs" counts={c.companies} total={total} />
          <BarList title="Places" counts={c.locations} total={total} />
          <BarList title="Company size" note="By number of employees" counts={c.sizes} total={total} />
        </TabsContent>
        <TabsContent value="pay" className="grid grid-cols-1 gap-5 md:grid-cols-2">
          {c.pay.length > 1 && (
            <div className="md:col-span-2 md:w-1/2 md:pr-2.5">
              <Field label="Currency and period">
                {(id) => (
                  <Choice id={id} value={payKey} onChange={setPay} options={Object.fromEntries(c.pay.map((p) => [p.label, `${p.label} (${p.value})`]))} />
                )}
              </Field>
            </div>
          )}
          <Histogram title="Lowest pay offered" note={payNote} values={known(paid.map((r) => r.min_salary))} xLabel={payKey || "Pay"} />
          <Histogram title="Highest pay offered" note={payNote} values={known(paid.map((r) => r.max_salary))} xLabel={payKey || "Pay"} />
          <div className="md:col-span-2">
            <Scatter
              title="Experience and lowest pay"
              note={payNote}
              xLabel="Minimum years of experience"
              yLabel={payKey || "Pay"}
              points={paid.flatMap((r) =>
                r.min_experience != null && r.min_salary != null
                  ? [{ x: r.min_experience, y: r.min_salary, label: `${r.job_title ?? "Untitled"} at ${r.company ?? "unknown"}` }]
                  : [],
              )}
            />
          </div>
        </TabsContent>
        <TabsContent value="network">
          <Network rows={shown} />
        </TabsContent>
      </Tabs>

      <JobsTable rows={shown} />
    </div>
  )
}