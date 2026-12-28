import { test } from 'node:test'
import assert from 'node:assert/strict'
import { toSafeHtml } from '../src/components/ui/markdownHtml.ts'

test('preserves asterisks and double asterisks inside inline code spans', () => {
  assert.equal(
    toSafeHtml('Use `a*b*c` and `**bold**` with **real bold** and *italic*'),
    'Use <code>a*b*c</code> and <code>**bold**</code> with <strong>real bold</strong> and <em>italic</em>',
  )
})

test('handles bold wrapping inline code and escapes HTML inside code', () => {
  assert.equal(
    toSafeHtml('**<script>x</script> `a*b`**\nnext'),
    '<strong>&lt;script&gt;x&lt;/script&gt; <code>a*b</code></strong><br/>next',
  )
})

test('handles null, undefined, and empty string safely', () => {
  assert.equal(toSafeHtml(null), '')
  assert.equal(toSafeHtml(undefined), '')
  assert.equal(toSafeHtml(''), '')
})
