'use client'
import { useParams, useSearchParams } from 'next/navigation'
import React, { Suspense } from 'react'
import { LeadDetailView } from '@/components/app/LeadDetailView'

function Lead() {
  const { id } = useParams<{ id: string }>()
  return <LeadDetailView id={id} doing={useSearchParams()?.get('do') ?? null} />
}

export default function LeadDetailPage() {
  return <Suspense fallback={null}><Lead /></Suspense>
}
