import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  createRefreshCoordinator,
  shouldAttemptTokenRefresh,
  shouldRedirectToLogin,
} from '../src/services/authInterceptor.ts'

test('skips token refresh on auth endpoints, retried requests, non-401, and missing config', () => {
  assert.equal(shouldAttemptTokenRefresh(401, { url: '/v2/auth/login' }), false)
  assert.equal(shouldAttemptTokenRefresh(401, { url: '/api/v2/auth/login?next=%2F' }), false)
  assert.equal(shouldAttemptTokenRefresh(401, { url: '/v2/auth/register' }), false)
  assert.equal(shouldAttemptTokenRefresh(401, { url: '/v2/auth/refresh' }), false)
  assert.equal(shouldAttemptTokenRefresh(401, { url: '/v2/kbs', _retry: true }), false)
  assert.equal(shouldAttemptTokenRefresh(403, { url: '/v2/kbs' }), false)
  assert.equal(shouldAttemptTokenRefresh(401, undefined), false)

  assert.equal(shouldAttemptTokenRefresh(401, { url: '/v2/kbs' }), true)
  assert.equal(shouldAttemptTokenRefresh(401, { url: '/v1/documents?kb_id=kb1' }), true)
})

test('does not redirect when already on login page', () => {
  assert.equal(shouldRedirectToLogin('/login'), false)
  assert.equal(shouldRedirectToLogin('/kb/123'), true)
})

test('deduplicates concurrent refresh calls and resets after settlement', async () => {
  let calls = 0
  let failNext = false
  const refresh = createRefreshCoordinator(async () => {
    calls += 1
    await new Promise((r) => setTimeout(r, 10))
    if (failNext) throw new Error('expired')
    return `token-${calls}`
  })

  const [t1, t2] = await Promise.all([refresh(), refresh()])
  assert.equal(calls, 1)
  assert.equal(t1, 'token-1')
  assert.equal(t2, 'token-1')

  failNext = true
  await assert.rejects(() => refresh(), /expired/)
  assert.equal(calls, 2)

  failNext = false
  const t3 = await refresh()
  assert.equal(calls, 3)
  assert.equal(t3, 'token-3')
})
