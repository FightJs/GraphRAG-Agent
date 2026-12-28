export function resolveEdgeEndpointId(
  endpoint: string | { id?: string } | null | undefined,
): string {
  if (typeof endpoint === 'string') return endpoint
  if (endpoint && typeof endpoint === 'object' && typeof endpoint.id === 'string') {
    return endpoint.id
  }
  return ''
}

export function parseAttributesObject(raw: string): Record<string, unknown> | null {
  try {
    const parsed: unknown = JSON.parse(raw.trim() || '{}')
    if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
      return null
    }
    return parsed as Record<string, unknown>
  } catch {
    return null
  }
}
