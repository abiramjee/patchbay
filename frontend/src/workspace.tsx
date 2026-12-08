import { Background, Controls, ReactFlow } from '@xyflow/react'
import { FormEvent, useMemo, useState } from 'react'
import { Answer, Hit, Project, layout } from './lib'

export type Backend = {
  search: (q: string) => Promise<Hit[]>
  ask: ((q: string) => Promise<Answer>) | null
}

const TABS = ['Overview', 'Search', 'Ask', 'Dependency map'] as const

export function Workspace({ project, backend }: { project: Project; backend: Backend }) {
  const [tab, setTab] = useState<(typeof TABS)[number]>('Overview')
  return (
    <section aria-label={project.name} className="min-w-0 space-y-4">
      <h2 className="text-xl font-semibold">{project.name}</h2>
      <nav aria-label="Project views" className="flex flex-wrap gap-2">
        {TABS.map((name) => (
          <button key={name} aria-pressed={tab === name} onClick={() => setTab(name)}
            className={tab === name ? 'btn' : 'btn-quiet'}>{name}</button>
        ))}
      </nav>
      {tab === 'Overview' && <Overview project={project} />}
      {tab === 'Search' && <Search backend={backend} />}
      {tab === 'Ask' && <Ask backend={backend} />}
      {tab === 'Dependency map' && <Graph project={project} />}
    </section>
  )
}

function Overview({ project }: { project: Project }) {
  const total = Object.values(project.languages).reduce((a, b) => a + b, 0) || 1
  const largest = [...project.file_list].sort((a, b) => b.lines - a.lines).slice(0, 8)
  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-3 gap-3">
        {([['Files', project.files], ['Symbols', project.symbols], ['Internal imports', project.edges]] as const).map(([label, value]) => (
          <div key={label} className="panel"><dt className="text-xs text-muted">{label}</dt><dd className="font-mono text-2xl">{value}</dd></div>
        ))}
      </dl>
      <div className="panel">
        <h3 className="mb-3 font-semibold">Lines by language</h3>
        <ul className="space-y-2">
          {Object.entries(project.languages).map(([name, lines]) => (
            <li key={name} className="grid grid-cols-[7rem_1fr_4rem] items-center gap-3 text-sm">
              <span>{name}</span>
              <span className="h-2 rounded bg-wash"><span className="block h-2 rounded bg-accent" style={{ width: `${(100 * lines) / total}%` }} /></span>
              <span className="text-right font-mono text-muted">{lines}</span>
            </li>
          ))}
        </ul>
      </div>
      <div className="panel">
        <h3 className="mb-3 font-semibold">Largest files</h3>
        <ul className="font-mono text-sm">
          {largest.map((f) => <li key={f.path} className="flex justify-between gap-3 border-t border-line py-1.5"><span className="truncate">{f.path}</span><span className="shrink-0 text-muted">{f.lines} lines</span></li>)}
        </ul>
      </div>
    </div>
  )
}

function useRequest<T>(run: (q: string) => Promise<T>) {
  const [state, setState] = useState<{ data?: T; error?: string; busy?: boolean }>({})
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const q = String(new FormData(event.currentTarget).get('q')).trim()
    if (q.length < 2) return
    setState({ busy: true })
    try { setState({ data: await run(q) }) } catch (e) { setState({ error: (e as Error).message }) }
  }
  return { ...state, submit }
}

function Query({ label, action, busy, onSubmit }: { label: string; action: string; busy?: boolean; onSubmit: (e: FormEvent<HTMLFormElement>) => void }) {
  return (
    <form onSubmit={onSubmit} className="flex gap-2">
      <input name="q" aria-label={label} placeholder={label} maxLength={500} className="field" />
      <button className="btn" disabled={busy}>{busy ? 'Working…' : action}</button>
    </form>
  )
}

function Search({ backend }: { backend: Backend }) {
  const { data, error, busy, submit } = useRequest(backend.search)
  return (
    <div className="space-y-3">
      <Query label="Search the code, e.g. password hashing" action="Search" busy={busy} onSubmit={submit} />
      {error && <p role="alert" className="text-accent">{error}</p>}
      {data?.length === 0 && <p className="text-muted">No matches. Try different words.</p>}
      {data?.map((hit) => (
        <article key={`${hit.path}:${hit.start}`} className="panel">
          <h3 className="font-mono text-sm font-semibold">{hit.path} <span className="font-normal text-muted">lines {hit.start}–{hit.end}</span></h3>
          <pre tabIndex={0} aria-label={`Code from ${hit.path}`} className="mt-2 max-h-48 overflow-auto rounded bg-bg p-3 text-xs">{hit.text}</pre>
        </article>
      ))}
    </div>
  )
}

function Ask({ backend }: { backend: Backend }) {
  const { data, error, busy, submit } = useRequest(backend.ask ?? (async () => { throw new Error('unavailable') }))
  if (!backend.ask) return <p className="panel text-muted">Question answering needs the server. It is turned off in this static demo; run Patchbay locally to use it.</p>
  return (
    <div className="space-y-3">
      <Query label="Ask about this repository" action="Ask" busy={busy} onSubmit={submit} />
      {error && <p role="alert" className="text-accent">{error}</p>}
      {data && (
        <div className="panel space-y-3">
          <p className="text-xs text-muted">{data.mode === 'generative' ? 'Written by your configured language model. Check it against the sources.' : 'Retrieval only: no language model is configured, so this lists where to look.'}</p>
          {data.error && <p className="text-sm text-accent">{data.error}</p>}
          <p className="text-sm whitespace-pre-wrap">{data.answer}</p>
          {data.citations.some((c) => c.suspicious) && <p role="alert" className="text-sm text-accent">A retrieved file contains text that looks like instructions to an AI. Treat the answer with caution.</p>}
        </div>
      )}
    </div>
  )
}

function Graph({ project }: { project: Project }) {
  const { nodes, edges, hidden } = useMemo(() => {
    const linked = new Set(project.edge_list.flatMap((e) => [e.source, e.target]))
    const shown = project.file_list.map((f) => f.path).filter((p) => linked.has(p)).slice(0, 150)
    const set = new Set(shown)
    const list = project.edge_list.filter((e) => set.has(e.source) && set.has(e.target))
    const positions = layout(shown, list)
    return {
      nodes: shown.map((p) => ({ id: p, position: positions.get(p)!, data: { label: p.split('/').slice(-2).join('/') }, ariaLabel: p, sourcePosition: 'right' as never, targetPosition: 'left' as never, style: { width: 200 } })),
      edges: list.map((e) => ({ id: `${e.source}>${e.target}`, source: e.source, target: e.target })),
      hidden: project.files - shown.length,
    }
  }, [project])
  return (
    <div className="space-y-2">
      <p className="text-sm text-muted">Arrows run from a file to the file it imports. {hidden} files without internal imports (or over the display limit) are hidden.</p>
      <div className="h-[32rem] rounded-lg border border-line bg-panel">
        <ReactFlow nodes={nodes} edges={edges} fitView minZoom={0.1} nodesConnectable={false}><Background /><Controls showInteractive={false} /></ReactFlow>
      </div>
    </div>
  )
}
