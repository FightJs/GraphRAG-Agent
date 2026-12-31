import type { DocStatus } from '@/types'

export function canStartDocumentIndex(status: DocStatus): boolean {
  return status === 'uploaded' || status === 'failed' || status === 'cancelled'
}
