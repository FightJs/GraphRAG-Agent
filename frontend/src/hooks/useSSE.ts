import { useCallback, useEffect, useRef } from 'react'
import { useAuthStore } from '@/stores/authStore'
import { createSSEParser, type SSECallbacks } from '@/hooks/sseParser'

export function useSSE() {
  const abortRef = useRef<AbortController | null>(null)

  const stop = useCallback(() => {
    abortRef.current?.abort()
    abortRef.current = null
  }, [])

  useEffect(() => () => {
    abortRef.current?.abort()
    abortRef.current = null
  }, [])

  const connect = useCallback((url: string, body: Record<string, unknown>, opts: SSECallbacks) => {
    abortRef.current?.abort()
    const token = useAuthStore.getState().token
    const ctrl = new AbortController()
    abortRef.current = ctrl

    fetch(url, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(body),
      signal: ctrl.signal,
    }).then(async (res) => {
      if (!res.ok) {
        let msg = `请求失败 (${res.status})`
        try {
          const payload = await res.json()
          const detail = payload?.detail
          if (typeof detail === 'string' && detail) msg = detail
          else if (typeof detail?.msg === 'string' && detail.msg) msg = detail.msg
          else if (typeof payload?.msg === 'string' && payload.msg) msg = payload.msg
        } catch { /* ignore non-json error body */ }
        opts.onError(msg)
        return
      }
      const reader = res.body?.getReader()
      if (!reader) {
        opts.onError('流式响应不可用')
        return
      }
      const dec = new TextDecoder()
      const parser = createSSEParser(opts)
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        parser.feed(dec.decode(value, { stream: true }))
      }
      const tail = dec.decode()
      if (tail) parser.feed(tail)
      parser.flush()
      if (!ctrl.signal.aborted && !parser.hasTerminated()) {
        opts.onError('流式响应意外中断，请重试')
      }
    }).catch((e) => {
      if (e?.name !== 'AbortError') opts.onError(e?.message || '网络请求失败')
    }).finally(() => {
      if (abortRef.current === ctrl) abortRef.current = null
    })

    return () => {
      ctrl.abort()
      if (abortRef.current === ctrl) abortRef.current = null
    }
  }, [])

  return { connect, stop }
}
