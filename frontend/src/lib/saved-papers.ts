import type { Item } from '@/components/paper-list'

export const SAVED_PAPERS_KEY = 'alertr.savedPapers'

export function readSavedPapers(storage: Storage): Item[] {
  try {
    const data: unknown = JSON.parse(storage.getItem(SAVED_PAPERS_KEY) ?? '[]')
    if (!Array.isArray(data)) return []
    return data.filter((item): item is Item =>
      item && typeof item === 'object' && typeof item.alertId === 'number' &&
      typeof item.alertQuery === 'string' && item.paper &&
      typeof item.paper.pmid === 'string' && typeof item.paper.title === 'string' &&
      typeof item.paper.date === 'string' && typeof item.paper.score === 'number' &&
      typeof item.paper.url === 'string' && Array.isArray(item.paper.pub_types),
    )
  } catch {
    return []
  }
}

/**
 * Prefer the current feed's metadata, but retain saved papers absent from it
 * while they are still starred or archived.
 */
export function mergePapers(current: Item[], saved: Item[], isSaved: (pmid: string) => boolean): Item[] {
  const byId = new Map<string, Item>()
  for (const item of [...current, ...saved.filter((s) => isSaved(s.paper.pmid))]) {
    if (!byId.has(item.paper.pmid)) byId.set(item.paper.pmid, item)
  }
  return [...byId.values()].sort((a, b) => b.paper.date.localeCompare(a.paper.date) || b.paper.score - a.paper.score)
}
