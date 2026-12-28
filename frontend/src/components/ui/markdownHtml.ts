export function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

export function toSafeHtml(text: string | null | undefined): string {
  if (typeof text !== 'string' || !text) return ''
  let html = escapeHtml(text)
  let sentinel = '@@MDCODE'
  while (html.includes(sentinel)) sentinel += 'X'
  const codeSpans: string[] = []
  html = html.replace(/`([^`\n]+)`/g, (_, code: string) => {
    const idx = codeSpans.length
    codeSpans.push(`<code>${code}</code>`)
    return `${sentinel}:${idx}:@@`
  })
  html = html.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
  html = html.replace(/(^|[^*\w])\*([^*\n]+)\*(?![*\w])/g, '$1<em>$2</em>')
  html = html.replace(/\n/g, '<br/>')
  if (codeSpans.length > 0) {
    html = html.replace(
      new RegExp(`${sentinel}:(\\d+):@@`, 'g'),
      (_, idx: string) => codeSpans[Number(idx)] ?? '',
    )
  }
  return html
}
