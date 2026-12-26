export const EXPERIENCE = {
  "1": "Internship",
  "2": "Entry level",
  "3": "Associate",
  "4": "Mid-senior",
  "5": "Director",
  "6": "Executive",
}
export const JOB_TYPE = {
  F: "Full-time",
  P: "Part-time",
  C: "Contract",
  T: "Temporary",
  I: "Internship",
  V: "Volunteer",
}
export const WORKPLACE = { "1": "On-site", "2": "Remote", "3": "Hybrid" }
export const POSTED = { any: "Any time", r86400: "Past 24 hours", r604800: "Past week", r2592000: "Past month" }

export interface Search {
  keywords: string
  location: string
  posted: string
  experience: string[]
  jobType: string[]
  workplace: string[]
}

export function searchUrl(s: Search): string {
  const params = new URLSearchParams()
  if (s.keywords.trim()) params.set("keywords", s.keywords.trim())
  if (s.location.trim()) params.set("location", s.location.trim())
  if (s.posted !== "any") params.set("f_TPR", s.posted)
  if (s.experience.length) params.set("f_E", s.experience.join(","))
  if (s.jobType.length) params.set("f_JT", s.jobType.join(","))
  if (s.workplace.length) params.set("f_WT", s.workplace.join(","))
  return `https://www.linkedin.com/jobs/search/?${params}`
}