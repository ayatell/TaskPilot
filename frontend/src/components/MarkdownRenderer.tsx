
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'

type MarkdownRendererProps = {
    content: string
}

function normalizeMath(content: string): string {
    // Preserve fenced code blocks and inline code.
    return content
        .split(/(```[\s\S]*?```|~~~[\s\S]*?~~~|`+[^`\n]+`+)/g)
        .map((part, index) => {
            if (index % 2 === 1) return part

            return part
                .replace(
                    /\\\[([\s\S]*?)\\\]/g,
                    (_, math: string) => `\n\n$$\n${math.trim()}\n$$\n\n`,
                )
                .replace(
                    /\\\(([\s\S]*?)\\\)/g,
                    (_, math: string) => `$${math.trim()}$`,
                )
        })
        .join('')
}

export default function MarkdownRenderer({
    content,
}: MarkdownRendererProps) {
    if (!content) return null

    return (
        <div className="markdown-content min-w-0 max-w-full">
            <ReactMarkdown
                remarkPlugins={[remarkGfm, remarkMath]}
                rehypePlugins={[rehypeKatex]}
            >
                {normalizeMath(content)}
            </ReactMarkdown>
        </div>
    )
}
