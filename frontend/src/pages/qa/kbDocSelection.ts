export const MAX_KB_QA_DOCS = 10

export function toggleDocSelection(
  prev: Set<string>,
  id: string,
  limit: number = MAX_KB_QA_DOCS,
): { next: Set<string>; hitLimit: boolean } {
  if (prev.has(id)) {
    const next = new Set(prev)
    next.delete(id)
    return { next, hitLimit: false }
  }
  if (prev.size >= limit) {
    return { next: prev, hitLimit: true }
  }
  const next = new Set(prev)
  next.add(id)
  return { next, hitLimit: false }
}

export function isAllSelectableSelected(
  selected: Set<string>,
  indexedDocIds: string[],
  limit: number = MAX_KB_QA_DOCS,
): boolean {
  const cap = Math.min(indexedDocIds.length, limit)
  if (cap === 0) return false
  let count = 0
  for (const id of indexedDocIds) {
    if (selected.has(id)) count += 1
  }
  return count >= cap
}

export function toggleAllDocSelection(
  selected: Set<string>,
  indexedDocIds: string[],
  limit: number = MAX_KB_QA_DOCS,
): { next: Set<string>; truncated: boolean } {
  if (isAllSelectableSelected(selected, indexedDocIds, limit)) {
    return { next: new Set(), truncated: false }
  }
  return {
    next: new Set(indexedDocIds.slice(0, limit)),
    truncated: indexedDocIds.length > limit,
  }
}
