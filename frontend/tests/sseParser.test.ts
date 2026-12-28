import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createSSEParser, type SSEDoneMeta } from '../src/hooks/sseParser.ts'

test('parses CRLF frames, resets event after blank line, and handles delta/done', () => {
  const deltas: string[] = []
  let doneMeta: SSEDoneMeta | null = null
  const errors: string[] = []

  const parser = createSSEParser({
    onDelta: (c) => deltas.push(c),
    onDone: (m) => { doneMeta = m },
    onError: (e) => errors.push(e),
  })

  parser.feed('event: delta\r\ndata: {"content":"你"}\r\n\r\n')
  parser.feed('event:delta\ndata:{"content":"好"}\n\n')
  parser.feed('data: {"content":"ignored without event"}\n\n')
  parser.feed('event: done\ndata: {"query_id":"q1","token_usage":{"input_tokens":3,"output_tokens":5},"finish_reason":"stop"}\n\n')
  parser.flush()

  assert.deepEqual(deltas, ['你', '好'])
  assert.deepEqual(errors, [])
  assert.equal(parser.hasTerminated(), true)
  assert.deepEqual(doneMeta, {
    query_id: 'q1',
    tokens: { input: 3, output: 5 },
    finish_reason: 'stop',
    sources: undefined,
  })
})

test('marks stream unterminated on premature EOF without done or error', () => {
  const deltas: string[] = []
  const parser = createSSEParser({
    onDelta: (c) => deltas.push(c),
    onDone: () => {},
    onError: () => {},
  })

  parser.feed('event: delta\ndata: {"content":"partial"}\n\n')
  parser.flush()

  assert.deepEqual(deltas, ['partial'])
  assert.equal(parser.hasTerminated(), false)
})

test('marks stream terminated when error event is received', () => {
  const errors: string[] = []
  const parser = createSSEParser({
    onDelta: () => {},
    onDone: () => {},
    onError: (e) => errors.push(e),
  })

  parser.feed('event: error\ndata: {"msg":"LLM调用失败"}\n\n')
  parser.flush()

  assert.deepEqual(errors, ['LLM调用失败'])
  assert.equal(parser.hasTerminated(), true)
})
