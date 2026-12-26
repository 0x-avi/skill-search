import { useCallback, useEffect, useRef, useState } from "preact/hooks"
import { DEMO, demoApi } from "@/lib/demo"

export interface Row {
  company: string | null
  job_title: string | null
  location: string | null
  domain: string | null
  domain_specific_skills: string[]
  work_model: string | null
  min_experience: number | null
  max_experience: number | null
  number_of_employees: string | null
  weeks_since_posting: number | null
  min_salary: number | null
  max_salary: number | null
  salary_currency: string | null
  salary_period: string | null
  no_of_applicants: number | null
  company_type: string | null
  key_responsibilities: string | null
  technical_requirements: string | null
  education: string | null
  benefits_culture: string | null
  unique_aspects: string | null
  application_link: string | null
  applicant_insights: string | null
}

export interface DataFile {
  id: string
  kind: "raw" | "parsed"
  size: number
  modified: number
}

export interface Task {
  id: string
  kind: "scrape" | "parse" | "signin"
  status: "running" | "done" | "stopped" | "failed"
  total: number
  done: number
  failed: number
  message: string
  file: string | null
  log: string[]
  elapsed: number
}

export interface Session {
  available: boolean
  signed_in: boolean
}

export interface Preview {
  count: number
  jobs: { title: string | null; company: string | null; location: string | null }[]
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, init)
  } catch {
    throw new Error("Could not reach the app. Check that skill-search is still running")
  }
  if (response.ok) return response.json()
  const body = await response.json().catch(() => null)
  const detail = body?.detail
  if (typeof detail === "string") throw new Error(detail)
  if (Array.isArray(detail)) {
    throw new Error(detail.map((d) => `${d.loc?.at(-1)}: ${d.msg}`).join(". "))
  }
  throw new Error(`Something went wrong (HTTP ${response.status})`)
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  })

const q = encodeURIComponent

export const api = {
  files: () => request<DataFile[]>("/files"),
  rows: (id: string) => request<Row[]>(`/files/rows?id=${q(id)}`),
  preview: (id: string, separator: string) =>
    request<Preview>(`/files/preview?id=${q(id)}&separator=${q(separator)}`),
  downloadUrl: (id: string) => `/api/files/download?id=${q(id)}`,
  upload: (file: File) =>
    request<{ id: string }>(`/files?name=${q(file.name)}`, { method: "POST", body: file }),
  models: (body: { provider: string; api_key?: string; api_base?: string }) =>
    post<string[]>("/models", body),
  scrape: (body: { url: string; name: string; max_jobs: number; delay: number; signed_in: boolean }) =>
    post<Task>("/scrapes", body),
  session: () => request<Session>("/linkedin"),
  signIn: () => post<Task>("/linkedin"),
  signOut: () => request<Session>("/linkedin", { method: "DELETE" }),
  parse: (body: object) => post<Task>("/parses", body),
  tasks: () => request<Task[]>("/tasks"),
  task: (id: string) => request<Task>(`/tasks/${id}`),
  taskRows: (id: string) => request<Row[]>(`/tasks/${id}/rows`),
  stop: (id: string) => post<Task>(`/tasks/${id}/stop`),
  ...(DEMO ? demoApi : {}),
}

export const messageOf = (error: unknown) => (error instanceof Error ? error.message : String(error))

/** Follow a background run. Picks up one already going, so a page reload loses nothing. */
export function useTask(kind: Task["kind"], onEnd: () => void) {
  const [task, setTask] = useState<Task | null>(null)
  const ended = useRef(onEnd)
  ended.current = onEnd

  useEffect(() => {
    api
      .tasks()
      .then((all) => setTask((now) => now ?? all.filter((t) => t.kind === kind).at(-1) ?? null))
      .catch(() => {})
  }, [kind])

  const id = task?.status === "running" ? task.id : null
  useEffect(() => {
    if (!id) return
    let timer: number
    let live = true
    const poll = async () => {
      try {
        const next = await api.task(id)
        if (!live) return
        setTask(next)
        if (next.status !== "running") return ended.current()
      } catch (error) {
        if (!live) return
        // The server restarted, so the run is gone; anything else may be a brief hiccup.
        if (messageOf(error).includes("no longer exists")) {
          return setTask((t) => t && { ...t, status: "failed", message: messageOf(error) })
        }
      }
      timer = window.setTimeout(poll, 1000)
    }
    poll()
    return () => {
      live = false
      clearTimeout(timer)
    }
  }, [id])

  const stop = useCallback(() => {
    if (id) api.stop(id).catch(() => {})
  }, [id])
  return { task, setTask, stop }
}