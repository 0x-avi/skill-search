import { median } from "d3"
import type { Row } from "./api"

export interface Count {
  label: string
  value: number
}

/** Count labels, treating "Python" and "python" as one and showing the commoner spelling. */
export function countBy(rows: Row[], read: (row: Row) => (string | null)[]): Count[] {
  const groups = new Map<string, { total: number; spellings: Map<string, number> }>()
  for (const row of rows) {
    const inRow = new Map<string, string>()
    for (const label of read(row)) {
      if (label && !inRow.has(label.toLowerCase())) inRow.set(label.toLowerCase(), label)
    }
    for (const [key, label] of inRow) {
      const group = groups.get(key) ?? { total: 0, spellings: new Map() }
      group.total += 1
      group.spellings.set(label, (group.spellings.get(label) ?? 0) + 1)
      groups.set(key, group)
    }
  }
  return [...groups.values()]
    .map((g) => ({
      label: [...g.spellings].sort((a, b) => b[1] - a[1])[0][0],
      value: g.total,
    }))
    .sort((a, b) => b.value - a.value || a.label.localeCompare(b.label))
}

export const splitList = (text: string | null) =>
  (text ?? "")
    .split(/[,;]\s*|\s+\/\s+/)
    .map((s) => s.trim())
    .filter(Boolean)

export function workplace(row: Row): string {
  const text = row.work_model ?? ""
  if (/hybrid/i.test(text)) return "Hybrid"
  if (/remote/i.test(text)) return "Remote"
  if (/on-?\s?site|office/i.test(text)) return "On-site"
  return "Not stated"
}

const SIZES: [number, string][] = [
  [10, "1-10"],
  [50, "11-50"],
  [200, "51-200"],
  [500, "201-500"],
  [1000, "501-1,000"],
  [5000, "1,001-5,000"],
  [10000, "5,001-10,000"],
  [Infinity, "Over 10,000"],
]

/** Put free-text company sizes ("10,001+", "52,000", "501-1,000 employees") into fixed bands. */
export function companySize(row: Row): string | null {
  const numbers = (row.number_of_employees ?? "").replace(/,/g, "").match(/\d+/g)?.map(Number)
  if (!numbers) return null
  const open = /\d\s*\+/.test(row.number_of_employees!)
  const top = Math.max(...numbers) + (open ? 1 : 0)
  return SIZES.find(([limit]) => top <= limit)![1]
}

export const sizeCounts = (rows: Row[]): Count[] =>
  SIZES.map(([, label]) => ({
    label,
    value: rows.filter((r) => companySize(r) === label).length,
  })).filter((c) => c.value > 0)

/** Pay is only comparable within one currency and period, so never mix them. */
export function payGroup(row: Row): string | null {
  if (row.min_salary == null && row.max_salary == null) return null
  if (!row.salary_currency) return "Currency not recorded"
  return `${row.salary_currency} per ${row.salary_period ?? "year"}`
}

export const midpoint = (values: (number | null)[]) =>
  median(values.filter((v): v is number => v != null)) ?? null

/** Least-squares line, or null when it would be meaningless. */
export function trend(points: { x: number; y: number }[]) {
  if (points.length < 10) return null
  const mx = points.reduce((s, p) => s + p.x, 0) / points.length
  const my = points.reduce((s, p) => s + p.y, 0) / points.length
  const spread = points.reduce((s, p) => s + (p.x - mx) ** 2, 0)
  if (spread === 0) return null
  const slope = points.reduce((s, p) => s + (p.x - mx) * (p.y - my), 0) / spread
  return (x: number) => my + slope * (x - mx)
}

export interface Filters {
  text: string
  skills: string[]
  domain: string
  place: string
}
export const ANY = "any"
export const noFilters: Filters = { text: "", skills: [], domain: ANY, place: ANY }

export function applyFilters(rows: Row[], f: Filters): Row[] {
  const text = f.text.trim().toLowerCase()
  const has = (list: string[], label: string) =>
    list.some((item) => item.toLowerCase() === label.toLowerCase())
  return rows.filter(
    (row) =>
      (!text ||
        [row.job_title, row.company, row.location].some((v) => v?.toLowerCase().includes(text))) &&
      f.skills.every((skill) => has(row.domain_specific_skills, skill)) &&
      (f.domain === ANY || has(splitList(row.domain), f.domain)) &&
      (f.place === ANY || workplace(row) === f.place),
  )
}

export interface GraphNode {
  id: string
  label: string
  kind: "company" | "role" | "domain" | "skill"
}
export interface GraphLink {
  source: string
  target: string
}

/** Companies, roles and domains joined to the most requested skills. */
export function buildGraph(rows: Row[], topSkills: number) {
  const nodes = new Map<string, GraphNode>()
  const links = new Map<string, GraphLink>()
  const node = (kind: GraphNode["kind"], label: string) => {
    const id = `${kind}:${label.toLowerCase()}`
    if (!nodes.has(id)) nodes.set(id, { id, label, kind })
    return id
  }
  const link = (source: string, target: string) =>
    links.set(`${source}|${target}`, { source, target })

  const shown = new Set(
    countBy(rows, (r) => r.domain_specific_skills)
      .slice(0, topSkills)
      .map((s) => s.label.toLowerCase()),
  )
  for (const row of rows) {
    if (!row.job_title) continue
    const role = node("role", row.job_title)
    if (row.company) link(node("company", row.company), role)
    for (const domain of splitList(row.domain)) link(role, node("domain", domain))
    for (const skill of row.domain_specific_skills) {
      if (shown.has(skill.toLowerCase())) link(role, node("skill", skill))
    }
  }
  return { nodes: [...nodes.values()], links: [...links.values()] }
}