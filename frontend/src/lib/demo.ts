import type { DataFile, Row } from "@/lib/api"

/** The online demo has no server: it only charts the sample jobs built into it. */
export const DEMO = import.meta.env.MODE === "demo"
export const REPO = "https://github.com/0x-avi/skill-search"

const SAMPLE = "structured_jobs_data.csv"

export const demoApi = {
  files: async (): Promise<DataFile[]> => [{ id: SAMPLE, kind: "parsed", size: 1, modified: 0 }],
  rows: async () => (await import("@/demo/jobs.json")).default as Row[],
  downloadUrl: (id: string) => `${REPO}/blob/main/data/${id}`,
}
