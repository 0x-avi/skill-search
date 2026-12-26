import { useEffect, useMemo, useState } from "preact/hooks"
import { BarList } from "@/components/charts/bar-list"
import { Choice, Field, Problem, RunStatus, Upload } from "@/components/form"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { countBy } from "@/lib/analysis"
import { api, messageOf, useTask, type DataFile, type Preview, type Row } from "@/lib/api"

interface Props {
  files: DataFile[]
  file: string
  setFile: (id: string) => void
  refresh: () => Promise<void>
  onExplore: (id: string) => void
}

export function Parse({ files, file, setFile, refresh, onExplore }: Props) {
  const { task, setTask, stop } = useTask("parse", refresh)
  const [provider, setProvider] = useState("rules")
  const [apiKey, setApiKey] = useState("")
  const [apiBase, setApiBase] = useState("http://localhost:11434")
  const [models, setModels] = useState<string[]>([])
  const [model, setModel] = useState("")
  const [loading, setLoading] = useState(false)
  const [delay, setDelay] = useState("2")
  const [separator, setSeparator] = useState("-".repeat(80))
  const [preview, setPreview] = useState<Preview | null>(null)
  const [error, setError] = useState("")
  const [rows, setRows] = useState<Row[]>([])

  const raw = files.filter((f) => f.kind === "raw")
  const running = task?.status === "running"

  useEffect(() => {
    setPreview(null)
    if (!file) return
    let current = true
    api
      .preview(file, separator)
      .then((p) => current && (setPreview(p), setError("")))
      .catch((e) => current && setError(messageOf(e)))
    return () => {
      current = false
    }
  }, [file, separator])

  // Refresh the live chart every few jobs, and once more at the end.
  const step = task ? (running ? Math.floor(task.done / 3) : -1) : null
  useEffect(() => {
    if (task && task.done > 0) api.taskRows(task.id).then(setRows).catch(() => {})
    else setRows([])
  }, [task?.id, step])

  const skills = useMemo(() => countBy(rows, (r) => r.domain_specific_skills), [rows])

  const pickProvider = (next: string) => {
    setProvider(next)
    setModels([])
    setModel("")
    setError("")
  }
  const loadModels = async () => {
    setLoading(true)
    setError("")
    try {
      const found = await api.models({ provider, api_key: apiKey, api_base: apiBase })
      setModels(found)
      const preferred = provider === "groq" ? "openai/gpt-oss-120b" : ""
      setModel(found.includes(preferred) ? preferred : (found[0] ?? ""))
      if (!found.length) setError("No models found. In Ollama, download one with: ollama pull gemma3")
    } catch (e) {
      setError(messageOf(e))
    } finally {
      setLoading(false)
    }
  }
  const start = async (event: Event) => {
    event.preventDefault()
    setError("")
    try {
      setTask(
        await api.parse({
          file, provider, model, separator,
          api_key: provider === "groq" ? apiKey : null,
          api_base: provider === "ollama" ? apiBase : null,
          delay: Number(delay),
        }),
      )
    } catch (e) {
      setError(messageOf(e))
    }
  }

  const modelFields = (
    <>
      <div className="flex flex-wrap items-end gap-3">
        <Button type="button" variant="outline" className="bg-card" disabled={loading} onClick={loadModels}>
          {loading ? "Loading models" : "Load models"}
        </Button>
        {models.length > 0 && (
          <div className="min-w-64 flex-1">
            <Field label="Model">
              {(id) => <Choice id={id} value={model} onChange={setModel} options={Object.fromEntries(models.map((m) => [m, m]))} />}
            </Field>
          </div>
        )}
      </div>
      <div className="sm:w-1/2">
        <Field label="Seconds between jobs" hint="Raise this if you hit a usage limit.">
          {(id) => <Input id={id} className="bg-card" type="number" min={0} max={300} value={delay} onInput={(e) => setDelay(e.currentTarget.value)} />}
        </Field>
      </div>
    </>
  )

  return (
    <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-[3fr_2fr]">
      <form onSubmit={start} className="grid gap-6">
        <div>
          <h2 className="text-xl font-semibold">Pull the details out of each job</h2>
          <p className="max-w-prose text-muted-foreground">
            Reads the skills, experience, pay and education from collected jobs, ready to chart.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-64 flex-1">
            <Field label="Collected jobs">
              {(id) => (
                <Choice id={id} value={file} onChange={setFile} placeholder="Choose a file" options={Object.fromEntries(raw.map((f) => [f.id, f.id]))} />
              )}
            </Field>
          </div>
          <Upload
            accept=".json,.txt"
            label="Upload a file"
            onDone={async (id) => {
              await refresh()
              setFile(id)
            }}
          />
        </div>
        {preview && (
          <div className="rounded-md bg-muted p-3 text-sm">
            <p className="font-medium">{preview.count} jobs in this file, starting with:</p>
            <ul className="mt-1 text-muted-foreground">
              {preview.jobs.slice(0, 3).map((j, i) => (
                <li key={i} className="truncate">
                  {j.title || "Untitled"} at {j.company || "an unnamed company"}
                </li>
              ))}
            </ul>
          </div>
        )}
        {file.endsWith(".txt") && (
          <Field label="Text between jobs" hint="How the file separates one job from the next.">
            {(id) => <Input id={id} className="bg-card" value={separator} onChange={(e) => setSeparator(e.currentTarget.value)} />}
          </Field>
        )}
        <Tabs value={provider} onValueChange={pickProvider} className="gap-4">
          <TabsList>
            <TabsTrigger value="rules">Text rules</TabsTrigger>
            <TabsTrigger value="groq">Groq AI</TabsTrigger>
            <TabsTrigger value="ollama">Ollama AI</TabsTrigger>
          </TabsList>
          <TabsContent value="rules">
            <p className="max-w-prose text-muted-foreground">
              Instant and free. Looks for about 130 known skills and common ways of writing experience and pay.
              The AI options also summarise responsibilities, benefits and culture.
            </p>
          </TabsContent>
          <TabsContent value="groq" className="grid gap-4">
            <Field label="Groq API key" hint="Used for this run only, and not saved. Leave blank to use GROQ_API_KEY from .env. Job text is sent to Groq.">
              {(id) => <Input id={id} className="bg-card" type="password" autoComplete="off" value={apiKey} onInput={(e) => setApiKey(e.currentTarget.value)} />}
            </Field>
            {modelFields}
          </TabsContent>
          <TabsContent value="ollama" className="grid gap-4">
            <Field label="Ollama address" hint="Runs on your own computer.">
              {(id) => <Input id={id} className="bg-card" value={apiBase} onInput={(e) => setApiBase(e.currentTarget.value)} />}
            </Field>
            {modelFields}
          </TabsContent>
        </Tabs>
        {error && <Problem title="That did not work">{error}</Problem>}
        <div>
          <Button type="submit" size="lg" disabled={!file || running || (provider !== "rules" && !model)}>
            {running ? "Parsing jobs" : "Parse jobs"}
          </Button>
        </div>
      </form>

      <div className="grid gap-6">
        <Card aria-label="Progress">
          <CardContent>
            {task ? (
              <RunStatus task={task} noun="jobs" onStop={stop}>
                {task.file && (
                  <div className="flex flex-wrap gap-3">
                    <Button onClick={() => onExplore(task.file!)}>Explore results</Button>
                    <Button variant="outline" asChild>
                      <a href={api.downloadUrl(task.file)}>Download CSV</a>
                    </Button>
                  </div>
                )}
              </RunStatus>
            ) : (
              <p className="text-muted-foreground">Progress and a first look at the skills appear here.</p>
            )}
          </CardContent>
        </Card>
        {rows.length > 0 && <BarList title="Skills so far" counts={skills} total={rows.length} />}
      </div>
    </div>
  )
}