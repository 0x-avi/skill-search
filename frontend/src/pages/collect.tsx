import { useCallback, useEffect, useState } from "preact/hooks"
import { Choice, Choices, Field, Problem, RunStatus } from "@/components/form"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api, messageOf, useTask, type Session } from "@/lib/api"
import { EXPERIENCE, JOB_TYPE, POSTED, searchUrl, WORKPLACE, type Search } from "@/lib/linkedin"

const blank: Search = { keywords: "", location: "", posted: "any", experience: [], jobType: [], workplace: [] }

export function Collect({ onParse, refresh }: { onParse: (id: string) => void; refresh: () => void }) {
  const [session, setSession] = useState<Session>({ available: false, signed_in: false })
  const loadSession = useCallback(() => {
    api.session().then(setSession).catch(() => {})
  }, [])
  useEffect(loadSession, [loadSession])
  const { task, setTask, stop } = useTask("scrape", () => {
    refresh()
    loadSession()
  })
  const signIn = useTask("signin", loadSession)
  const [mode, setMode] = useState("build")
  const [search, setSearch] = useState(blank)
  const [pasted, setPasted] = useState("")
  const [name, setName] = useState("")
  const [maxJobs, setMaxJobs] = useState("50")
  const [delay, setDelay] = useState("3")
  const [error, setError] = useState("")

  const set = (change: Partial<Search>) => setSearch((s) => ({ ...s, ...change }))
  const url = mode === "build" ? searchUrl(search) : pasted.trim()
  const ready = mode === "build" ? search.keywords.trim() || search.location.trim() : url
  const checked = search.experience.length + search.jobType.length + search.workplace.length > 0
  const running = task?.status === "running"
  const signingIn = signIn.task?.status === "running"
  const signedIn = session.signed_in

  const toggleSession = async () => {
    setError("")
    try {
      if (signedIn) setSession(await api.signOut())
      else signIn.setTask(await api.signIn())
    } catch (e) {
      setError(messageOf(e))
    }
  }

  const start = async (event: Event) => {
    event.preventDefault()
    setError("")
    try {
      const fallback = [mode === "build" && search.keywords, new Date().toISOString().slice(0, 10)]
      setTask(
        await api.scrape({
          url,
          name: /[a-z0-9]/i.test(name) ? name : `jobs ${fallback.filter(Boolean).join(" ")}`,
          max_jobs: Number(maxJobs),
          delay: Number(delay),
          signed_in: signedIn,
        }),
      )
    } catch (e) {
      setError(messageOf(e))
    }
  }

  return (
    <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-[3fr_2fr]">
      <form onSubmit={start} className="grid gap-6">
        <div>
          <h2 className="text-xl font-semibold">Find jobs on LinkedIn</h2>
          <p className="max-w-prose text-muted-foreground">
            {signedIn
              ? "You are signed in, so LinkedIn applies every filter. A LinkedIn window opens while it searches; leave it open."
              : "Works without signing in, but LinkedIn then ignores some filters."}
          </p>
          {session.available && (
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <Button type="button" variant="outline" className="bg-card" disabled={running || signingIn} onClick={toggleSession}>
                {signedIn ? "Sign out of LinkedIn" : signingIn ? "Waiting for you to sign in" : "Sign in to LinkedIn"}
              </Button>
              {signingIn && (
                <Button type="button" variant="ghost" onClick={signIn.stop}>
                  Cancel
                </Button>
              )}
              <p className="max-w-prose text-sm text-muted-foreground" aria-live="polite">
                {signingIn
                  ? "Use the LinkedIn window that opened. This app never sees your password."
                  : signIn.task?.status === "failed" && !signedIn
                    ? signIn.task.message
                    : !signedIn && "LinkedIn can restrict accounts that collect jobs automatically, so keep searches small."}
              </p>
            </div>
          )}
        </div>
        <Tabs value={mode} onValueChange={setMode} className="gap-5">
          <TabsList>
            <TabsTrigger value="build">Describe the jobs</TabsTrigger>
            <TabsTrigger value="url">Paste a search URL</TabsTrigger>
          </TabsList>
          <TabsContent value="build" className="grid gap-5">
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="Job title or keywords">
                {(id) => (
                  <Input id={id} className="bg-card" placeholder="Python developer" value={search.keywords} onInput={(e) => set({ keywords: e.currentTarget.value })} />
                )}
              </Field>
              <Field label="Location">
                {(id) => (
                  <Input id={id} className="bg-card" placeholder="India" value={search.location} onInput={(e) => set({ location: e.currentTarget.value })} />
                )}
              </Field>
            </div>
            <div className="sm:w-1/2 sm:pr-2.5">
              <Field label="Date posted">
                {(id) => <Choice id={id} value={search.posted} onChange={(posted) => set({ posted })} options={POSTED} />}
              </Field>
            </div>
            <Choices label="Job type" options={JOB_TYPE} value={search.jobType} onChange={(jobType) => set({ jobType })} />
            <Choices label="Work location" options={WORKPLACE} value={search.workplace} onChange={(workplace) => set({ workplace })} />
            <Choices label="Experience level" options={EXPERIENCE} value={search.experience} onChange={(experience) => set({ experience })} />
            {checked && !signedIn && (
              <p className="max-w-prose text-sm text-muted-foreground">
                LinkedIn only applies these last three when you are signed in. The app opens each listing and
                checks instead, so it takes longer, and it skips listings that do not say.
              </p>
            )}
          </TabsContent>
          <TabsContent value="url">
            <Field
              label="LinkedIn jobs search URL"
              hint={
                signedIn
                  ? "LinkedIn applies every filter in the URL."
                  : "Keywords, location, date posted and company come from LinkedIn. Job type, work location and experience are checked by the app. Other filters are ignored."
              }
            >
              {(id) => (
                <Input id={id} type="url" className="bg-card" placeholder="https://www.linkedin.com/jobs/search/?keywords=python" value={pasted} onInput={(e) => setPasted(e.currentTarget.value)} />
              )}
            </Field>
          </TabsContent>
        </Tabs>
        <div className="grid gap-5 sm:grid-cols-3">
          <Field label="File name">
            {(id) => <Input id={id} className="bg-card" placeholder="Named for you" value={name} onInput={(e) => setName(e.currentTarget.value)} />}
          </Field>
          <Field label="Most jobs to collect">
            {(id) => <Input id={id} className="bg-card" type="number" min={1} max={500} required value={maxJobs} onInput={(e) => setMaxJobs(e.currentTarget.value)} />}
          </Field>
          <Field label="Seconds between pages" hint="Raise this if LinkedIn slows you down.">
            {(id) => <Input id={id} className="bg-card" type="number" min={2} max={60} required value={delay} onInput={(e) => setDelay(e.currentTarget.value)} />}
          </Field>
        </div>
        {error && <Problem title="The search did not start">{error}</Problem>}
        <div className="flex flex-wrap items-center gap-4">
          <Button type="submit" size="lg" disabled={!ready || running || signingIn}>
            {running ? "Collecting jobs" : "Collect jobs"}
          </Button>
          {ready && /^https:\/\//.test(url) && (
            <a href={url} target="_blank" rel="noreferrer" className="text-sm underline underline-offset-4">
              Open this search on LinkedIn
            </a>
          )}
        </div>
      </form>

      <Card aria-label="Progress">
        <CardContent>
          {task ? (
            <RunStatus task={task} noun="jobs" onStop={stop}>
              {task.file && (
                <div className="flex flex-wrap gap-3">
                  <Button onClick={() => onParse(task.file!)}>Parse these jobs</Button>
                  <Button variant="outline" asChild>
                    <a href={api.downloadUrl(task.file)}>Download file</a>
                  </Button>
                </div>
              )}
            </RunStatus>
          ) : (
            <p className="text-muted-foreground">
              Progress appears here once you start. Fifty jobs take about five minutes. If LinkedIn cuts the
              run short, the jobs collected so far are still saved.
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  )
}