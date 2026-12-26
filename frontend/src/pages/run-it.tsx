import { Button } from "@/components/ui/button"
import { REPO } from "@/lib/demo"

const STEPS = `git clone ${REPO}
cd skill-search
npm --prefix frontend install
npm --prefix frontend run build
uv run playwright install chromium
uv run skill-search`

/** Stands in for the pages that need the server, in the online demo. */
export function RunIt({ title, children }: { title: string; children: string }) {
  return (
    <div className="grid max-w-prose grid-cols-1 gap-5">
      <h2 className="text-xl font-semibold">{title}</h2>
      <p>{children}</p>
      <p>
        With <a className="underline underline-offset-4" href="https://docs.astral.sh/uv/">uv</a> and{" "}
        <a className="underline underline-offset-4" href="https://nodejs.org/">Node.js</a> 22 or newer installed, run
        these commands, then open http://localhost:8000.
      </p>
      <pre className="overflow-x-auto rounded-md bg-muted p-4 text-sm">{STEPS}</pre>
      <div className="flex flex-wrap gap-3">
        <Button asChild>
          <a href={REPO}>View the code on GitHub</a>
        </Button>
        <Button variant="outline" asChild>
          <a href="#explore">Explore the sample jobs</a>
        </Button>
      </div>
    </div>
  )
}
