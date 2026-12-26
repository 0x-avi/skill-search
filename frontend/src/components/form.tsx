import type { ComponentChildren } from "preact"
import { useId, useRef, useState } from "preact/hooks"
import { TriangleAlertIcon, UploadIcon } from "lucide-react"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Label } from "@/components/ui/label"
import { Progress } from "@/components/ui/progress"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group"
import { api, messageOf, type Task } from "@/lib/api"

export function Field({ label, hint, children }: {
  label: string
  hint?: string
  children: (id: string) => ComponentChildren
}) {
  const id = useId()
  return (
    <div className="grid content-start gap-1.5">
      <Label htmlFor={id}>{label}</Label>
      {children(id)}
      {hint && <p className="text-sm text-muted-foreground">{hint}</p>}
    </div>
  )
}

export function Choice({ id, value, onChange, options, placeholder }: {
  id?: string
  value: string
  onChange: (value: string) => void
  options: Record<string, string>
  placeholder?: string
}) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger id={id} className="w-full bg-card">
        <SelectValue placeholder={placeholder} />
      </SelectTrigger>
      <SelectContent position="popper">
        {Object.entries(options).map(([key, label]) => (
          <SelectItem key={key} value={key}>
            {label}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

export function Choices({ label, value, onChange, options }: {
  label: string
  value: string[]
  onChange: (value: string[]) => void
  options: Record<string, string>
}) {
  return (
    <fieldset className="grid gap-1.5">
      <legend className="mb-1.5 text-sm font-medium">{label}</legend>
      <ToggleGroup type="multiple" variant="outline" size="sm" spacing={1} className="flex-wrap" value={value} onValueChange={onChange}>
        {Object.entries(options).map(([key, name]) => (
          <ToggleGroupItem
            key={key}
            value={key}
            className="data-[state=on]:border-primary data-[state=on]:bg-primary data-[state=on]:text-primary-foreground"
          >
            {name}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
    </fieldset>
  )
}

export function Problem({ title, children }: { title: string; children: ComponentChildren }) {
  return (
    <Alert variant="destructive">
      <TriangleAlertIcon />
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>{children}</AlertDescription>
    </Alert>
  )
}

export function Upload({ accept, label, onDone }: {
  accept: string
  label: string
  onDone: (id: string) => void
}) {
  const input = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const send = async (file?: File) => {
    if (!file) return
    setBusy(true)
    setError("")
    try {
      onDone((await api.upload(file)).id)
    } catch (e) {
      setError(messageOf(e))
    } finally {
      setBusy(false)
      if (input.current) input.current.value = ""
    }
  }
  return (
    <div>
      <input
        ref={input}
        type="file"
        accept={accept}
        className="hidden"
        aria-label={label}
        onChange={(e) => send(e.currentTarget.files?.[0])}
      />
      <Button type="button" variant="outline" className="bg-card" disabled={busy} onClick={() => input.current?.click()}>
        <UploadIcon />
        {busy ? "Uploading" : label}
      </Button>
      {error && <p role="alert" className="mt-1.5 text-sm text-destructive">{error}</p>}
    </div>
  )
}

const duration = (seconds: number) =>
  seconds < 90 ? `${Math.round(seconds)} seconds` : `${Math.round(seconds / 60)} minutes`

export function RunStatus({ task, noun, onStop, children }: {
  task: Task
  noun: string
  onStop: () => void
  children?: ComponentChildren
}) {
  const running = task.status === "running"
  const seen = task.done + task.failed
  const left = seen ? (task.elapsed / seen) * (task.total - seen) : 0
  const heading = {
    running: `${task.done} of ${task.total} ${noun}`,
    done: `Finished with ${task.done} ${noun}`,
    stopped: `Stopped at ${task.done} ${noun}`,
    failed: `Ended early with ${task.done} ${noun}`,
  }[task.status]
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3" aria-live="polite">
        <div>
          <p className="text-xl font-semibold">{heading}</p>
          <p className="text-muted-foreground">
            {running && left > 0 && `About ${duration(left)} left. `}
            {!running && `Took ${duration(task.elapsed)}. `}
            {task.failed > 0 && `${task.failed} could not be read.`}
          </p>
        </div>
        {running && (
          <Button variant="outline" onClick={onStop}>
            Stop
          </Button>
        )}
      </div>
      {running && <Progress value={(seen / task.total) * 100} aria-label="Progress" />}
      {task.status === "failed" && <Problem title="The run ended early">{task.message}</Problem>}
      {children}
      <details open={running}>
        <summary className="cursor-pointer text-sm font-medium">Activity</summary>
        <ol className="mt-2 flex max-h-72 flex-col-reverse overflow-y-auto rounded-md bg-muted p-3 text-sm">
          {[...task.log].reverse().map((line, i) => (
            <li key={task.log.length - i} className="py-0.5 break-words">
              {line}
            </li>
          ))}
        </ol>
      </details>
    </div>
  )
}