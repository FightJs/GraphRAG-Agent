import { test } from 'node:test'
import assert from 'node:assert/strict'
import { parseAttributesObject, resolveEdgeEndpointId } from '../src/components/kg/kgEditUtils.ts'

test('resolves both string IDs and D3-hydrated node objects for edge endpoints', () => {
  assert.equal(resolveEdgeEndpointId('n_1'), 'n_1')
  assert.equal(resolveEdgeEndpointId({ id: 'n_2' }), 'n_2')
  assert.equal(resolveEdgeEndpointId({}), '')
  assert.equal(resolveEdgeEndpointId(null), '')
  assert.equal(resolveEdgeEndpointId(undefined), '')
})

test('accepts plain JSON objects for node attributes and rejects non-objects', () => {
  assert.deepEqual(parseAttributesObject(''), {})
  assert.deepEqual(parseAttributesObject('  {"role": "lead"}  '), { role: 'lead' })
  assert.equal(parseAttributesObject('[]'), null)
  assert.equal(parseAttributesObject('null'), null)
  assert.equal(parseAttributesObject('"text"'), null)
  assert.equal(parseAttributesObject('42'), null)
  assert.equal(parseAttributesObject('{invalid'), null)
})
