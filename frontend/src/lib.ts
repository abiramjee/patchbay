export type FileNode = { path: string; language: string; lines: number; symbols: number }
export type Edge = { source: string; target: string }
export type Sym = { path: string; name: string; kind: string; start: number; end: number }
export type Hit = { path: string; start: number; end: number; symbol: string; text: string }
export type Summary = { id: number; name: string; files: number; symbols: number; edges: number; languages: Record<string, number> }
export type Project = Summary & { file_list: FileNode[]; symbol_list: Sym[]; edge_list: Edge[] }
export type Answer = { mode: string; answer: string; error?: string; citations: { id: number; path: string; start: number; end: number; suspicious: boolean }[] }

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('X-Patchbay', '1')
  if (typeof init.body === 'string') headers.set('Content-Type', 'application/json')
  const response = await fetch(`api${path}`, { ...init, headers })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    throw new Error(typeof detail === 'string' ? detail : Array.isArray(detail) ? 'Check the form: a field is invalid.' : `Request failed (${response.status})`)
  }
  return response.status === 204 ? (undefined as T) : response.json()
}

export function tokenize(text: string): string[] {
  return (text.replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase().match(/[a-z0-9]{2,}/g) ?? [])
    .map((w) => w.replace(/(ing|ed|es|s)$/, (s) => (w.length - s.length >= 3 ? '' : s)))
}

/** Keyword (BM25) search used only by the static demo, where there is no server. */
export function demoSearch(chunks: Hit[], query: string, limit = 8): Hit[] {
  const terms = tokenize(query)
  const docs = chunks.map((c) => tokenize(`${c.path} ${c.symbol} ${c.text}`))
  const average = docs.reduce((n, d) => n + d.length, 0) / (docs.length || 1)
  const df = new Map(terms.map((t) => [t, docs.filter((d) => d.includes(t)).length]))
  return docs
    .map((doc, i) => {
      let score = 0
      for (const term of terms) {
        const tf = doc.filter((w) => w === term).length
        if (!tf) continue
        const idf = Math.log(1 + (docs.length - df.get(term)! + 0.5) / (df.get(term)! + 0.5))
        score += (idf * tf * 2.4) / (tf + 1.4 * (0.25 + (0.75 * doc.length) / average))
      }
      return { chunk: chunks[i], score }
    })
    .filter((r) => r.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, limit)
    .map((r) => r.chunk)
}

/** Place files in columns by import depth. Cycles are capped rather than followed forever. */
export function layout(files: string[], edges: Edge[]): Map<string, { x: number; y: number }> {
  const depth = new Map(files.map((f) => [f, 0]))
  for (let pass = 0; pass < Math.min(files.length, 8); pass++)
    for (const e of edges) depth.set(e.target, Math.min(7, Math.max(depth.get(e.target)!, depth.get(e.source)! + 1)))
  const rows = new Map<number, number>()
  return new Map(files.map((f) => {
    const column = depth.get(f)!
    const row = rows.get(column) ?? 0
    rows.set(column, row + 1)
    return [f, { x: column * 250, y: row * 56 }]
  }))
}
