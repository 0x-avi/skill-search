import { useCallback, useEffect, useState } from "preact/hooks"
import { Problem } from "@/components/form"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { api, messageOf, type DataFile } from "@/lib/api"
import { Collect } from "@/pages/collect"
import { DEMO } from "@/lib/demo"
import { Explore } from "@/pages/explore"
import { Parse } from "@/pages/parse"
import { RunIt } from "@/pages/run-it"

const PAGES = ["collect", "parse", "explore"] as const
type Page = (typeof PAGES)[number]

const pageFromHash = (): Page => PAGES.find((p) => location.hash === `#${p}`) ?? "explore"

export function App() {
  const [page, setPage] = useState<Page>(pageFromHash)
  const [files, setFiles] = useState<DataFile[] | null>(null)
  const [error, setError] = useState("")
  const [rawFile, setRawFile] = useState("")
  const [parsedFile, setParsedFile] = useState("")

  const refresh = useCallback(async () => {
    try {
      const all = await api.files()
      const has = (id: string) => all.some((f) => f.id === id)
      // Open the file with the most in it to begin with; the newest one may be a small test.
      const first = (kind: DataFile["kind"]) =>
        all.filter((f) => f.kind === kind).sort((a, b) => b.size - a.size)[0]?.id ?? ""
      setFiles(all)
      setRawFile((id) => (has(id) ? id : first("raw")))
      setParsedFile((id) => (has(id) ? id : first("parsed")))
      setError("")
    } catch (e) {
      setError(messageOf(e))
    }
  }, [])

  useEffect(() => {
    refresh()
    const onHash = () => setPage(pageFromHash())
    addEventListener("hashchange", onHash)
    return () => removeEventListener("hashchange", onHash)
  }, [refresh])

  const go = (next: string) => {
    location.hash = next
  }
  const openRaw = async (id: string) => {
    await refresh()
    setRawFile(id)
    go("parse")
  }
  const openParsed = async (id: string) => {
    await refresh()
    setParsedFile(id)
    go("explore")
  }

  return (
    <Tabs value={page} onValueChange={go} className="mx-auto w-full max-w-7xl gap-8 px-4 py-6 sm:px-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-bold tracking-tight">Skill Search</h1>
        <TabsList>
          <TabsTrigger value="collect">Collect jobs</TabsTrigger>
          <TabsTrigger value="parse">Parse details</TabsTrigger>
          <TabsTrigger value="explore">Explore skills</TabsTrigger>
        </TabsList>
      </header>
      {error && <Problem title="Files could not be loaded">{error}</Problem>}
      <main>
        <TabsContent value="collect">
          {DEMO ? (
            <RunIt title="Collecting jobs needs the full app">
              This online demo shows sample jobs. The full app opens LinkedIn in a browser on your computer, so it has to run there.
            </RunIt>
          ) : (
            <Collect onParse={openRaw} refresh={refresh} />
          )}
        </TabsContent>
        <TabsContent value="parse">
          {DEMO ? (
            <RunIt title="Parsing jobs needs the full app">
              This online demo shows jobs that are already parsed. The full app pulls skills, pay and experience out of listings, with text rules or an AI model.
            </RunIt>
          ) : (
            <Parse files={files ?? []} file={rawFile} setFile={setRawFile} refresh={refresh} onExplore={openParsed} />
          )}
        </TabsContent>
        <TabsContent value="explore">
          <Explore
            files={files}
            file={parsedFile}
            setFile={setParsedFile}
            onUpload={openParsed}
            onCollect={() => go("collect")}
          />
        </TabsContent>
      </main>
    </Tabs>
  )
}