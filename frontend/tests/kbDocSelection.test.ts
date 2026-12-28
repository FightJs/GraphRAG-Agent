import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  MAX_KB_QA_DOCS,
  isAllSelectableSelected,
  toggleAllDocSelection,
  toggleDocSelection,
} from '../src/pages/qa/kbDocSelection.ts'

test('toggleDocSelection enforces MAX_KB_QA_DOCS limit and allows deselection', () => {
  let selected = new Set<string>()
  for (let i = 0; i < MAX_KB_QA_DOCS; i++) {
    const res = toggleDocSelection(selected, `d${i}`)
    assert.equal(res.hitLimit, false)
    selected = res.next
  }
  assert.equal(selected.size, MAX_KB_QA_DOCS)

  const blocked = toggleDocSelection(selected, 'd_extra')
  assert.equal(blocked.hitLimit, true)
  assert.equal(blocked.next.size, MAX_KB_QA_DOCS)

  const removed = toggleDocSelection(selected, 'd0')
  assert.equal(removed.hitLimit, false)
  assert.equal(removed.next.size, MAX_KB_QA_DOCS - 1)
  assert.equal(removed.next.has('d0'), false)
})

test('toggleAllDocSelection caps at 10 docs, reports truncation, and toggles off cleanly', () => {
  const manyIds = Array.from({ length: 14 }, (_, i) => `doc_${i}`)
  assert.equal(isAllSelectableSelected(new Set(), manyIds), false)

  const firstClick = toggleAllDocSelection(new Set(), manyIds)
  assert.equal(firstClick.truncated, true)
  assert.equal(firstClick.next.size, MAX_KB_QA_DOCS)
  assert.equal(isAllSelectableSelected(firstClick.next, manyIds), true)

  const secondClick = toggleAllDocSelection(firstClick.next, manyIds)
  assert.equal(secondClick.truncated, false)
  assert.equal(secondClick.next.size, 0)
  assert.equal(isAllSelectableSelected(secondClick.next, manyIds), false)
})

test('isAllSelectableSelected returns false for empty indexed list', () => {
  assert.equal(isAllSelectableSelected(new Set(), []), false)
})
