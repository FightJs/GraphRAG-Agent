import { toSafeHtml } from '@/components/ui/markdownHtml'

export default function MarkdownText({ content, className }: { content: string; className?: string }) {
  return (
    <div
      className={className}
      // content is HTML-escaped before any tags are inserted
      dangerouslySetInnerHTML={{ __html: toSafeHtml(content) }}
    />
  )
}
