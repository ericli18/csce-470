import { useCallback, useEffect, useMemo, useState } from 'react'

import { createAlert as createAlertApi, deleteAlert as deleteAlertApi, getAlertFeed, listAlerts } from '@/api'
import { AppSidebar, type View } from '@/components/app-sidebar'
import { type Item, PaperList } from '@/components/paper-list'
import { PaperView } from '@/components/paper-view'
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from '@/components/ui/resizable'
import { SidebarInset, SidebarProvider } from '@/components/ui/sidebar'
import { TooltipProvider } from '@/components/ui/tooltip'
import { useIsMobile } from '@/hooks/use-mobile'
import { type Inbox, type Paper } from '@/lib/papers'
import { mergePapers, readSavedPapers, SAVED_PAPERS_KEY } from '@/lib/saved-papers'

function useSet(key: string) {
  const [set, setSet] = useState<Set<string>>(() => {
    try {
      const saved: unknown = JSON.parse(localStorage.getItem(key) ?? '[]')
      return new Set(Array.isArray(saved) ? saved.filter((value): value is string => typeof value === 'string') : [])
    } catch {
      return new Set()
    }
  })
  useEffect(() => {
    try {
      localStorage.setItem(key, JSON.stringify([...set]))
    } catch {
      // Continue using in-memory state if browser storage is unavailable.
    }
  }, [key, set])
  const toggle = useCallback(
    (key: string, on?: boolean) =>
      setSet((prev) => {
        const next = new Set(prev)
        if (on ?? !next.has(key)) next.add(key)
        else next.delete(key)
        return next
      }),
    [],
  )
  return [set, toggle] as const
}

function useDarkMode() {
  const [dark, setDark] = useState(() => {
    try {
      const saved = localStorage.getItem('theme')
      if (saved) return saved === 'dark'
    } catch {
      /* storage unavailable */
    }
    return window.matchMedia('(prefers-color-scheme: dark)').matches
  })
  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark)
    try {
      localStorage.setItem('theme', dark ? 'dark' : 'light')
    } catch {
      /* storage unavailable */
    }
  }, [dark])
  return [dark, () => setDark((d) => !d)] as const
}

function App() {
  const [inboxes, setInboxes] = useState<Inbox[]>([])
  const [loading, setLoading] = useState<Set<number>>(new Set())
  const [initialLoading, setInitialLoading] = useState(true)
  const [error, setError] = useState('')
  const [feedErrors, setFeedErrors] = useState<Record<number, boolean>>({})
  const [view, setView] = useState<View>({ kind: 'all' })
  const [selected, setSelected] = useState<string | null>(null)
  const [filter, setFilter] = useState<'all' | 'unread'>('all')
  const [query, setQuery] = useState('')
  const [read, toggleRead] = useSet('alertr.read')
  const [starred, toggleStar] = useSet('alertr.starred')
  const [archived, toggleArchived] = useSet('alertr.archived')
  const [savedPapers, setSavedPapers] = useState<Item[]>(() => {
    try { return readSavedPapers(localStorage) } catch { return [] }
  })
  const [storageError, setStorageError] = useState(false)
  const [dark, toggleDark] = useDarkMode()
  const isMobile = useIsMobile()

  const loadFeed = useCallback(async (id: number) => {
    setLoading((s) => new Set(s).add(id))
    setFeedErrors((prev) => ({ ...prev, [id]: false }))
    try {
      const result = await getAlertFeed(id)
      setInboxes((prev) => prev.map((i) => i.id === id ? { ...i, total: result.total, papers: result.results } : i))
    } catch {
      setFeedErrors((prev) => ({ ...prev, [id]: true }))
    } finally {
      setLoading((s) => {
        const next = new Set(s)
        next.delete(id)
        return next
      })
    }
  }, [])

  useEffect(() => {
    let active = true
    listAlerts().then((alerts) => {
      if (!active) return
      setInboxes(alerts.map((alert) => ({ ...alert, total: 0, papers: [] })))
      alerts.forEach((alert) => { void loadFeed(alert.id) })
    }).catch(() => {
      if (active) setError('Could not load alerts. Check the API connection and reload the page.')
    }).finally(() => {
      if (active) setInitialLoading(false)
    })
    return () => { active = false }
  }, [loadFeed])

  // Every paper across all alerts, newest first. A paper that matches more
  // than one alert shows up once, under the first alert it matched.
  const everything = useMemo(() => {
    const seen = new Set<string>()
    const out: Item[] = []
    for (const inbox of inboxes)
      for (const paper of inbox.papers)
        if (!seen.has(paper.pmid)) {
          seen.add(paper.pmid)
          out.push({ paper, alertId: inbox.id, alertQuery: inbox.query })
        }
    return out.sort((a, b) => b.paper.date.localeCompare(a.paper.date) || b.paper.score - a.paper.score)
  }, [inboxes])

  // Preserve papers saved before snapshots were introduced, when still in a feed.
  useEffect(() => {
    setSavedPapers((previous) => {
      const known = new Set(previous.map((item) => item.paper.pmid))
      const missing = everything.filter((item) =>
        (starred.has(item.paper.pmid) || archived.has(item.paper.pmid)) && !known.has(item.paper.pmid),
      )
      return missing.length ? [...previous, ...missing] : previous
    })
  }, [everything, starred, archived])

  useEffect(() => {
    try {
      localStorage.setItem(SAVED_PAPERS_KEY, JSON.stringify(savedPapers))
      setStorageError(false)
    } catch {
      setStorageError(true)
    }
  }, [savedPapers])

  const library = useMemo(
    () => mergePapers(everything, savedPapers, (pmid) => starred.has(pmid) || archived.has(pmid)),
    [everything, savedPapers, starred, archived],
  )
  const remember = (item: Item) => setSavedPapers((previous) => [
    ...previous.filter((saved) => saved.paper.pmid !== item.paper.pmid), item,
  ])

  const currentInbox = view.kind === 'alert' ? inboxes.find((i) => i.id === view.id) : undefined

  const items = useMemo(() => {
    let list: Item[]
    if (view.kind === 'alert') {
      // Within one alert, keep the ranker's order.
      list = (currentInbox?.papers ?? []).map((paper: Paper) => ({
        paper,
        alertId: view.id,
        alertQuery: currentInbox!.query,
      }))
    } else if (view.kind === 'starred') {
      list = library.filter((i) => starred.has(i.paper.pmid))
    } else {
      list = library
    }
    list = list.filter((i) => view.kind === 'archived' ? archived.has(i.paper.pmid) : !archived.has(i.paper.pmid))
    // Keep the open paper in the Unread list even though opening marks it read.
    if (filter === 'unread') list = list.filter((i) => !read.has(i.paper.pmid) || i.paper.pmid === selected)
    const q = query.trim().toLowerCase()
    if (q)
      list = list.filter(({ paper: p }) =>
        [p.title, p.abstract, p.journal, ...(p.keywords ?? [])].some((s) => s?.toLowerCase().includes(q)),
      )
    return list
  }, [view, currentInbox, library, starred, archived, filter, read, selected, query])

  const unreadIn = useCallback(
    (inbox: Inbox) => inbox.papers.filter((p) => !read.has(p.pmid) && !archived.has(p.pmid)).length,
    [read, archived],
  )
  const totalUnread = library.filter((i) => !read.has(i.paper.pmid) && !archived.has(i.paper.pmid)).length

  const index = items.findIndex((i) => i.paper.pmid === selected)
  const current = index >= 0 ? items[index] : null

  const open = useCallback(
    (pmid: string | null) => {
      setSelected(pmid)
      if (pmid) toggleRead(pmid, true)
    },
    [toggleRead],
  )

  function changeView(v: View) {
    setView(v)
    setSelected(null)
    setQuery('')
    setFilter('all')
  }

  function archive() {
    if (!current) return
    const next = items[index + 1] ?? items[index - 1]
    remember(current)
    toggleArchived(current.paper.pmid, view.kind !== 'archived')
    open(next && next.paper.pmid !== current.paper.pmid ? next.paper.pmid : null)
  }

  function star() {
    if (!current) return
    remember(current)
    toggleStar(current.paper.pmid)
  }

  async function createAlert(q: string) {
    const alert = await createAlertApi(q)
    setInboxes((prev) => [ { ...alert, total: 0, papers: [] }, ...prev ])
    changeView({ kind: 'alert', id: alert.id })
    void loadFeed(alert.id)
  }

  async function deleteAlert(id: number) {
    setError('')
    try {
      await deleteAlertApi(id)
      setInboxes((prev) => prev.filter((i) => i.id !== id))
      if (view.kind === 'alert' && view.id === id) changeView({ kind: 'all' })
    } catch {
      setError('Could not delete this alert. Check the connection and try again.')
    }
  }

  // Mail-style keyboard shortcuts.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey) return
      const t = e.target as HTMLElement
      if (t.closest('input, textarea, [role="dialog"], [role="menu"]')) return
      const move = (d: number) => {
        const next = items[index < 0 ? 0 : index + d]
        if (next) open(next.paper.pmid)
      }
      switch (e.key) {
        case 'j':
        case 'ArrowDown':
          move(1)
          break
        case 'k':
        case 'ArrowUp':
          move(-1)
          break
        case 's':
          star()
          break
        case 'u':
          if (current) toggleRead(current.paper.pmid)
          break
        case 'e':
          archive()
          break
        case 'Escape':
          setSelected(null)
          break
        default:
          return
      }
      e.preventDefault()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  let title = 'All alerts'
  let subtitle = `${totalUnread} unread across ${inboxes.length} alerts`
  if (view.kind === 'starred') {
    title = 'Starred'
    const count = library.filter((i) => starred.has(i.paper.pmid) && !archived.has(i.paper.pmid)).length
    subtitle = `${count} starred ${count === 1 ? 'paper' : 'papers'}`
  } else if (view.kind === 'archived') {
    title = 'Archived'
    subtitle = 'Saved archived papers'
  } else if (currentInbox) {
    title = currentInbox.query
    subtitle = loading.has(currentInbox.id)
      ? 'Searching for new papers…'
      : `${unreadIn(currentInbox)} unread · ${currentInbox.total.toLocaleString()} matches in the 14 days ending on the latest indexed collection day`
  }

  const list = (
    <PaperList
      title={title}
      subtitle={subtitle}
      items={items}
      showSource={view.kind !== 'alert'}
      selected={selected}
      onSelect={open}
      isRead={(p) => read.has(p)}
      isStarred={(p) => starred.has(p)}
      filter={filter}
      onFilterChange={setFilter}
      search={query}
      onSearchChange={setQuery}
      loading={view.kind === 'starred' || view.kind === 'archived' ? false : initialLoading || (currentInbox ? loading.has(currentInbox.id) : loading.size > 0)}
      error={currentInbox && feedErrors[currentInbox.id] ? 'Could not load this feed.' : undefined}
      onRetry={currentInbox && feedErrors[currentInbox.id] ? () => { void loadFeed(currentInbox.id) } : undefined}
    />
  )

  const reader = (
    <PaperView
      item={current}
      read={current ? read.has(current.paper.pmid) : false}
      starred={current ? starred.has(current.paper.pmid) : false}
      archived={view.kind === 'archived'}
      onToggleRead={() => current && toggleRead(current.paper.pmid)}
      onToggleStar={star}
      onArchive={archive}
      onPrev={index > 0 ? () => open(items[index - 1].paper.pmid) : undefined}
      onNext={index >= 0 && index < items.length - 1 ? () => open(items[index + 1].paper.pmid) : undefined}
      onBack={isMobile ? () => setSelected(null) : undefined}
    />
  )

  return (
    <TooltipProvider>
      <SidebarProvider className="h-svh">
        <AppSidebar
          inboxes={inboxes}
          view={view}
          onViewChange={changeView}
          unread={unreadIn}
          totalUnread={totalUnread}
          starredCount={library.filter((i) => starred.has(i.paper.pmid) && !archived.has(i.paper.pmid)).length}
          dark={dark}
          onToggleDark={toggleDark}
          onCreateAlert={createAlert}
          onDeleteAlert={deleteAlert}
        />
        <SidebarInset className="min-w-0 overflow-hidden">
          {error && <div role="alert" className="px-4 py-2 text-sm text-destructive">{error}</div>}
          {storageError && <div role="alert" className="px-4 py-2 text-sm text-destructive">Saved papers cannot be stored in this browser; changes may be lost when you reload.</div>}
          {!currentInbox && Object.entries(feedErrors).some(([id, failed]) => failed && inboxes.some((i) => i.id === Number(id))) && (
            <div role="alert" className="px-4 py-2 text-sm text-destructive">Some feeds could not be loaded. Select an alert to retry.</div>
          )}
          {isMobile ? (
            current ? reader : list
          ) : (
            <ResizablePanelGroup orientation="horizontal">
              <ResizablePanel defaultSize="40%" minSize="28%" maxSize="60%">
                {list}
              </ResizablePanel>
              <ResizableHandle />
              <ResizablePanel defaultSize="60%" minSize="35%">
                {reader}
              </ResizablePanel>
            </ResizablePanelGroup>
          )}
        </SidebarInset>
      </SidebarProvider>
    </TooltipProvider>
  )
}

export default App
