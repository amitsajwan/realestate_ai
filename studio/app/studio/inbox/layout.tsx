'use client'
import { useParams } from 'next/navigation'
import React from 'react'
import { InboxList } from '@/components/app/InboxList'
import { SplitView } from '@/components/app/SplitView'

/** Inbox on a phone: the list, or one conversation. On a computer: the list on the left and the open conversation beside it
 *  (2026-12-05, Studio on desktop), so moving between chats is one click and the list's "Needs you" stays in sight. */
export default function InboxLayout({ children }: { children: React.ReactNode }) {
  const { id } = useParams<{ id?: string }>()
  const open = id ? safeDecode(id) : null
  return <SplitView list={<InboxList selected={open} />} open={!!open} empty="Pick a conversation to read it here.">{children}</SplitView>
}

function safeDecode(s: string): string {
  try { return decodeURIComponent(s) } catch { return s }
}
