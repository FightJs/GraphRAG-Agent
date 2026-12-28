const AUTH_BYPASS_PATHS = new Set([
  '/v2/auth/login',
  '/v2/auth/register',
  '/v2/auth/refresh',
])

export interface RetryableConfig {
  url?: string
  _retry?: boolean
}

function normalizePath(url?: string): string {
  if (!url) return ''
  const withoutQuery = url.split('?')[0]
  if (withoutQuery.startsWith('http://') || withoutQuery.startsWith('https://')) {
    try {
      const pathname = new URL(withoutQuery).pathname
      return pathname.startsWith('/api/') ? pathname.slice(4) : pathname
    } catch {
      return withoutQuery
    }
  }
  return withoutQuery.startsWith('/api/') ? withoutQuery.slice(4) : withoutQuery
}

export function shouldAttemptTokenRefresh(
  status: number | undefined,
  config: RetryableConfig | undefined,
): boolean {
  if (status !== 401 || !config || config._retry) return false
  const path = normalizePath(config.url)
  return !AUTH_BYPASS_PATHS.has(path)
}

export function shouldRedirectToLogin(pathname: string): boolean {
  return pathname !== '/login'
}

export function createRefreshCoordinator(doRefresh: () => Promise<string>): () => Promise<string> {
  let inflight: Promise<string> | null = null
  return () => {
    if (!inflight) {
      inflight = doRefresh().finally(() => {
        inflight = null
      })
    }
    return inflight
  }
}
