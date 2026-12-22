'use client'
import { useParams } from 'next/navigation'
import React from 'react'
import { LeadsList } from '@/components/app/LeadsList'
import { SplitView } from '@/components/app/SplitView'

/** Leads on a phone: the list, or one lead. On a computer: the list on the left and the open lead beside it (2026-12-05). */
export default function LeadsLayout({ children }: { children: React.ReactNode }) {
  const { id } = useParams<{ id?: string }>()
  return <SplitView slim list={<LeadsList selected={id ?? null} />} open={!!id} empty="Pick a lead to see it here.">{children}</SplitView>
}
