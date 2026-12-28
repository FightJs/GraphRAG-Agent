export interface SSEDoneMeta {
  query_id: string
  tokens: { input: number; output: number }
  finish_reason: string
  sources?: unknown[]
}

export interface SSECallbacks {
  onDelta: (content: string) => void
  onDone: (meta: SSEDoneMeta) => void
  onError: (msg: string) => void
}

export function createSSEParser(opts: SSECallbacks) {
  let buf = ''
  let currentEvent = 'message'
  let terminated = false

  const processLine = (rawLine: string) => {
    const line = rawLine.replace(/\r$/, '')
    if (line === '') {
      currentEvent = 'message'
      return
    }
    if (line.startsWith('event:')) {
      currentEvent = line.slice(6).trim() || 'message'
      return
    }
    if (!line.startsWith('data:')) return
    const raw = line.slice(5).trim()
    if (!raw || raw === '[DONE]') return
    try {
      const ev = JSON.parse(raw)
      if (currentEvent === 'delta') {
        opts.onDelta(ev.content ?? '')
      } else if (currentEvent === 'done') {
        terminated = true
        opts.onDone({
          query_id: ev.query_id,
          tokens: {
            input: ev.token_usage?.input_tokens ?? 0,
            output: ev.token_usage?.output_tokens ?? 0,
          },
          finish_reason: ev.finish_reason,
          sources: ev.sources,
        })
      } else if (currentEvent === 'error') {
        terminated = true
        opts.onError(ev.msg ?? '未知错误')
      }
    } catch {
      /* skip malformed JSON chunk */
    }
  }

  return {
    feed(chunk: string) {
      buf += chunk
      const lines = buf.split('\n')
      buf = lines.pop() ?? ''
      for (const line of lines) processLine(line)
    },
    flush() {
      if (buf) {
        processLine(buf)
        buf = ''
      }
    },
    hasTerminated() {
      return terminated
    },
  }
}
