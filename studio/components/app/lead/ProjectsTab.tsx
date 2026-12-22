'use client'
import React from 'react'
import { MatchesList } from '@/components/app/LeadPanels'
import { NearbyProjects } from '@/components/app/lead/NearbyProjects'
import { ProjectLine } from '@/components/app/ProjectLine'
import type { LeadDetail, NearbyProject } from '@/lib/app/types'

/** What can be shown to this buyer: the project they asked about, the projects around it, and this account's own listings. */
export function ProjectsTab({ lead, active, onSend }: { lead: LeadDetail; active: boolean; onSend: (p: NearbyProject) => void }) {
  return (
    <div className="space-y-5">
      {lead.project && (
        <section aria-label="They asked about" className="space-y-1 rounded-2xl border border-gray-200 bg-white p-3">
          <h2 className="text-sm font-semibold text-gray-600">They asked about</h2>
          <ProjectLine project={lead.project} bhk={lead.requirement?.bhk ?? null} className="[&_a]:!min-h-[24px]" />
        </section>
      )}
      <NearbyProjects leadId={lead.id} active={active} onSend={onSend} />
      <MatchesList matches={lead.matches} />
    </div>
  )
}
