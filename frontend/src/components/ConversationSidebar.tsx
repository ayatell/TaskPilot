import { useState } from 'react'
import type { Conversation } from '../types'

type Props = {
    conversations: Conversation[]
    activeId: number | null
    onSelect: (id: number) => void
    onCreate: () => void
    onDelete: (id: number) => void
    onRename: (id: number, title: string) => void
    onCollapse?: () => void
}

export default function ConversationSidebar({
    conversations,
    activeId,
    onSelect,
    onCreate,
    onDelete,
    onRename,
    onCollapse,
}: Props) {
    const [editingId, setEditingId] = useState<number | null>(null)
    const [draft, setDraft] = useState('')

    const startEdit = (c: Conversation) => {
        setEditingId(c.id)
        setDraft(c.title)
    }

    const commit = (c: Conversation) => {
        const title = draft.trim()
        setEditingId(null)
        if (title && title !== c.title) onRename(c.id, title)
    }

    const handleDelete = (c: Conversation) => {
        if (
            window.confirm(
                `Are you sure you want to delete "${c.title}"?\n\nThis will permanently delete this conversation and all its messages.`,
            )
        ) {
            onDelete(c.id)
        }
    }

    return (
        <aside className="conversation-sidebar min-w-0">
            <div className="mb-3 flex items-center justify-between gap-2">
                <span className="text-sm font-semibold">Conversations</span>
                {onCollapse && (
                    <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={onCollapse}
                        aria-label="Hide conversation sidebar"
                        title="Hide conversation sidebar"
                    >
                        ◀
                    </button>
                )}
            </div>

            <button type="button" className="btn btn-gradient w-full" onClick={onCreate}>
                + New conversation
            </button>

            <h3 className="mt-5 text-sm font-semibold">
                Your conversations ({conversations.length})
            </h3>

            <div className="scroll-thin mt-3 flex max-h-[65svh] min-w-0 flex-col gap-2 overflow-y-auto">
                {conversations.length === 0 ? (
                    <p className="py-4 text-center text-sm opacity-60">
                        No conversations yet. Start a new one!
                    </p>
                ) : (
                    conversations.map((c) => (
                        <div key={c.id} className={`conversation-item ${activeId === c.id ? 'active' : ''}`}>
                            {editingId === c.id ? (
                                <input
                                    className="input min-w-0 flex-1"
                                    value={draft}
                                    maxLength={200}
                                    autoFocus
                                    onChange={(e) => setDraft(e.target.value)}
                                    onBlur={() => commit(c)}
                                    onKeyDown={(e) => {
                                        if (e.key === 'Enter') commit(c)
                                        if (e.key === 'Escape') setEditingId(null)
                                    }}
                                />
                            ) : (
                                <button
                                    type="button"
                                    className="min-w-0 flex-1 text-left"
                                    title="Double-click to rename"
                                    onClick={() => onSelect(c.id)}
                                    onDoubleClick={() => startEdit(c)}
                                >
                                    <span className="block truncate text-sm font-semibold">{c.title}</span>
                                    <span className="text-xs opacity-60">
                                        {new Date(c.updated_at).toLocaleDateString()}
                                    </span>
                                </button>
                            )}

                            <button
                                type="button"
                                className="btn btn-ghost btn-sm"
                                aria-label={`Delete ${c.title}`}
                                title="Delete conversation"
                                onClick={() => handleDelete(c)}
                            >
                                🗑️
                            </button>
                        </div>
                    ))
                )}
            </div>
        </aside>
    )
}