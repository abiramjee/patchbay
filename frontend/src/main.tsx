import { FormEvent, StrictMode, useCallback, useEffect, useMemo, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Answer, Hit, Project, Summary, api, demoSearch } from './lib'
import './styles.css'
import { Backend, Workspace } from './workspace'

const DEMO = import.meta.env.VITE_DEMO === 'true'

function useTheme() {
  const [theme, setTheme] = useState(() => {
    try { const saved = localStorage.getItem('theme'); if (saved) return saved } catch { /* storage blocked */ }
    return matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  })
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try { localStorage.setItem('theme', theme) } catch { /* storage blocked */ }
  }, [theme])
  return [theme, () => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))] as const
}

function App() {
  const [theme, toggle] = useTheme()
  const [email, setEmail] = useState<string | null | undefined>(DEMO ? null : undefined)
  useEffect(() => { if (!DEMO) api<{ email: string }>('/me').then((u) => setEmail(u.email), () => setEmail(null)) }, [])
  return (
    <div className="mx-auto flex min-h-screen max-w-6xl flex-col px-4">
      <header className="flex items-center justify-between border-b border-line py-4">
        <span className="font-mono text-lg font-bold tracking-tight"><span className="text-accent" aria-hidden>●─● </span>patchbay</span>
        <div className="flex items-center gap-2">
          {email && <button className="btn-quiet" onClick={() => api('/auth/logout', { method: 'POST' }).then(() => setEmail(null))}>Sign out</button>}
          <button className="btn-quiet" onClick={toggle}>{theme === 'dark' ? 'Light theme' : 'Dark theme'}</button>
        </div>
      </header>
      <main className="flex-1 py-8">
        {DEMO ? <Demo /> : email === undefined ? <p role="status">Loading…</p> : email ? <Dashboard /> : <Landing onSignedIn={setEmail} />}
      </main>
      <footer className="border-t border-line py-4 text-xs text-muted">Portfolio project, built with AI assistance. Repository code is parsed, never executed.</footer>
    </div>
  )
}

function Hero() {
  return (
    <div className="space-y-4">
      <h1 className="max-w-xl text-4xl font-bold tracking-tight">See how a codebase is wired together.</h1>
      <p className="max-w-xl text-muted">Upload a repository. Patchbay parses it, maps which files import which, and lets you search it and ask where things happen, with line-level citations.</p>
    </div>
  )
}

function Landing({ onSignedIn }: { onSignedIn: (email: string) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('register')
  const [error, setError] = useState('')
  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError('')
    const body = JSON.stringify(Object.fromEntries(new FormData(event.currentTarget)))
    try { onSignedIn((await api<{ email: string }>(`/auth/${mode}`, { method: 'POST', body })).email) } catch (e) { setError((e as Error).message) }
  }
  return (
    <div className="grid items-start gap-10 md:grid-cols-[1.4fr_1fr]">
      <Hero />
      <form onSubmit={submit} className="panel space-y-3">
        <h2 className="font-semibold">{mode === 'register' ? 'Create an account' : 'Sign in'}</h2>
        <label className="block text-sm">Email<input name="email" type="email" required autoComplete="email" className="field mt-1" /></label>
        <label className="block text-sm">Password (10+ characters)<input name="password" type="password" required minLength={10} autoComplete={mode === 'register' ? 'new-password' : 'current-password'} className="field mt-1" /></label>
        {error && <p role="alert" className="text-sm text-accent">{error}</p>}
        <button className="btn w-full">{mode === 'register' ? 'Create account' : 'Sign in'}</button>
        <button type="button" className="cursor-pointer text-sm text-muted underline" onClick={() => setMode(mode === 'register' ? 'login' : 'register')}>
          {mode === 'register' ? 'I already have an account' : 'I need an account'}
        </button>
      </form>
    </div>
  )
}

function Dashboard() {
  const [projects, setProjects] = useState<Summary[]>()
  const [project, setProject] = useState<Project>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const refresh = useCallback(() => api<Summary[]>('/projects').then(setProjects, (e) => setError(e.message)), [])
  useEffect(() => { refresh() }, [refresh])
  const open = (id: number) => api<Project>(`/projects/${id}`).then(setProject, (e) => setError(e.message))
  const upload = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const form = event.currentTarget
    setBusy(true); setError('')
    try {
      const created = await api<Summary>('/projects', { method: 'POST', body: new FormData(form) })
      form.reset(); await refresh(); await open(created.id)
    } catch (e) { setError((e as Error).message) }
    setBusy(false)
  }
  const backend = useMemo<Backend | null>(() => project ? {
    search: (q) => api<{ results: Hit[] }>(`/projects/${project.id}/search?q=${encodeURIComponent(q)}`).then((r) => r.results),
    ask: (question) => api<Answer>(`/projects/${project.id}/ask`, { method: 'POST', body: JSON.stringify({ question }) }),
  } : null, [project])
  return (
    <div className="grid gap-6 md:grid-cols-[18rem_1fr]">
      <h1 className="sr-only">Your repositories</h1>
      <aside className="space-y-4">
        <form onSubmit={upload} className="panel space-y-3">
          <h2 className="font-semibold">Add a repository</h2>
          <label className="block text-sm">Name<input name="name" required maxLength={100} className="field mt-1" /></label>
          <label className="block text-sm">Zip file (up to 20 MB)<input name="archive" type="file" accept=".zip" required className="field mt-1" /></label>
          <p className="text-xs text-muted">On GitHub: Code, then Download ZIP.</p>
          <button className="btn w-full" disabled={busy}>{busy ? 'Indexing…' : 'Index repository'}</button>
        </form>
        <ul aria-label="Your repositories" className="space-y-1">
          {projects?.map((p) => <li key={p.id}><button className="btn-quiet w-full text-left" aria-current={project?.id === p.id} onClick={() => open(p.id)}>{p.name}</button></li>)}
        </ul>
        {projects?.length === 0 && <p className="text-sm text-muted">No repositories yet.</p>}
      </aside>
      <div className="min-w-0 space-y-3">
        {error && <p role="alert" className="text-accent">{error}</p>}
        {project && backend ? <Workspace key={project.id} project={project} backend={backend} /> : <p className="panel text-muted">Add or pick a repository to start exploring.</p>}
      </div>
    </div>
  )
}

function Demo() {
  const [data, setData] = useState<{ project: Project; chunks: Hit[] }>()
  const [failed, setFailed] = useState(false)
  useEffect(() => { fetch('demo.json').then((r) => { if (!r.ok) throw new Error(); return r.json() }).then(setData, () => setFailed(true)) }, [])
  const backend = useMemo<Backend>(() => ({ search: async (q) => demoSearch(data?.chunks ?? [], q), ask: null }), [data])
  return (
    <div className="space-y-8">
      <Hero />
      <p className="panel text-sm"><strong>Read-only demo.</strong> This page shows a snapshot of Patchbay's own source code. There is no server behind it: search here is keyword search in your browser, and uploads and question answering are off.</p>
      {failed && <p role="alert">The demo data could not be loaded.</p>}
      {data ? <Workspace project={data.project} backend={backend} /> : !failed && <p role="status">Loading…</p>}
    </div>
  )
}

createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
