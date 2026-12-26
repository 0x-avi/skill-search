import { describe, expect, it } from "vitest"
import {
  applyFilters, buildGraph, companySize, countBy, midpoint, noFilters, payGroup, trend, workplace,
} from "./analysis"
import type { Row } from "./api"
import { searchUrl } from "./linkedin"

const row = (over: Partial<Row>) => ({ domain_specific_skills: [], ...over }) as unknown as Row

describe("analysis", () => {
  it("merges spellings and counts a job once", () => {
    const rows = [["Python", "python"], ["Python"], ["SQL"]].map((s) => row({ domain_specific_skills: s }))
    expect(countBy(rows, (r) => r.domain_specific_skills)).toEqual([
      { label: "Python", value: 2 },
      { label: "SQL", value: 1 },
    ])
  })
  it("bands company sizes however they are written", () => {
    const size = (s: string | null) => companySize(row({ number_of_employees: s }))
    expect(size("501-1,000 employees")).toBe("501-1,000")
    expect(size("10,001+")).toBe("Over 10,000")
    expect(size("10,000+")).toBe("Over 10,000")
    expect(size("52,000")).toBe("Over 10,000")
    expect(size(null)).toBeNull()
  })
  it("never mixes currencies", () => {
    expect(payGroup(row({ min_salary: 1, salary_currency: "INR", salary_period: "year" }))).toBe("INR per year")
    expect(payGroup(row({ min_salary: 1 }))).toBe("Currency not recorded")
    expect(payGroup(row({}))).toBeNull()
  })
  it("reads the workplace", () => {
    expect(workplace(row({ work_model: "Remote, Contract" }))).toBe("Remote")
    expect(workplace(row({ work_model: "Full-time" }))).toBe("Not stated")
  })
  it("requires every chosen skill", () => {
    const rows = [["Python", "SQL"], ["Python"]].map((s) => row({ domain_specific_skills: s }))
    expect(applyFilters(rows, { ...noFilters, skills: ["python", "sql"] })).toHaveLength(1)
  })
  it("finds medians and trends", () => {
    expect(midpoint([1, null, 3, 10])).toBe(3)
    expect(midpoint([null])).toBeNull()
    expect(trend([1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((x) => ({ x, y: 2 * x })))!(20)).toBeCloseTo(40)
    expect(trend(Array(12).fill({ x: 1, y: 1 }))).toBeNull()
  })
  it("keeps same-named nodes of different kinds apart", () => {
    const { nodes, links } = buildGraph(
      [row({ job_title: "Oracle", company: "Oracle", domain: "Web", domain_specific_skills: ["Oracle"] })], 5)
    expect(nodes).toHaveLength(4)
    expect(links).toHaveLength(3)
  })
})

it("builds a search URL", () => {
  expect(
    searchUrl({ keywords: "c++ dev", location: "", posted: "r604800", experience: [], jobType: ["F", "C"], workplace: [] }),
  ).toBe("https://www.linkedin.com/jobs/search/?keywords=c%2B%2B+dev&f_TPR=r604800&f_JT=F%2CC")
})