'use client'
import { useEffect } from 'react'
import { useChair, useManagesLeads } from '@/components/app/agents/useIsOwner'
import { api } from '@/lib/app/client'
import { deskApi } from '@/lib/app/desk'
import { isConversationOnly } from '@/lib/app/leads'
import { useAfterLead } from '@/lib/app/leadPop'
import { DEFAULT_COLUMNS, isUnassigned, setupOf } from '@/lib/app/pipeline'
import { useAsync } from '@/lib/app/useAsync'
import type { Lead, Listing } from '@/lib/app/types'

/**
 * The leads this person works, for Pipeline, List and Dashboard: one loader, so the three can never count different leads. The desk
 * (admin and pre-sales) also gets the ones it gave out, with who holds each. Read again every minute while the screen is in view,
 * because the cards say who is waiting and who is on the site now.
 */
export function useLeads() {
  const chair = useChair()
  const desk = useManagesLeads()
  const team = !!chair?.runs_team   // an agent with their own sales people
  const { data, error, loading, reload } = useAsync(async () => {
    const [all, totals, listings, coverage, columns] = await Promise.all([
      api.listLeads(undefined, { passed: desk }), api.getPipeline({ passed: desk }),
      // the rest only makes it better: without it the leads still show
      api.listListings().catch(() => [] as Listing[]),
      desk ? deskApi.coverage().catch(() => null) : null,
      api.getColumns().catch(() => DEFAULT_COLUMNS),
    ])
    return {
      leads: all.filter((l) => !isConversationOnly(l)),
      /** People who only commented or said hello, with no number yet: the Inbox has them. */
      inInbox: all.filter(isConversationOnly).length,
      titles: Object.fromEntries(listings.map((l) => [l.id, l.title])) as Record<string, string>,
      totals, listings, columns, setup: setupOf(coverage),
    }
  }, [desk])
  useAfterLead(reload)
  useEffect(() => {
    const id = setInterval(() => { if (document.visibilityState === 'visible') void reload() }, 60_000)
    return () => clearInterval(id)
  }, [reload])
  return {
    data, error, loading, reload, desk, team,
    /** Can filter and count by person: whoever gives leads out. */
    byPerson: desk || team,
    /** A sales person has only their own, so no card names them. */
    showWho: !chair?.sales_chair,
    canAssign: (l: Lead) => (desk || team) && isUnassigned(l),
    admin: chair?.role === 'admin',
    sales: chair?.role === 'sales',
  }
}
export type LeadsData = NonNullable<ReturnType<typeof useLeads>['data']>
export type Leads = ReturnType<typeof useLeads>
