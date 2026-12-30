'use client'
import { useRole } from '@/components/app/agents/useIsOwner'
import { api } from '@/lib/app/client'
import { roleCan } from '@/lib/app/team'
import type { ListingAccounts } from '@/lib/app/types'
import { useAsync } from '@/lib/app/useAsync'

/** For someone who works any agent's listings from the listing screens (pre-sales, 30 Dec 2026): whether they do (`picks`), and
 *  whose there are once loaded. The owner keeps their own listings here and opens an agent's from the Agent filter, as before. */
export function useListingAccounts(): { picks: boolean; accounts: ListingAccounts | null } {
  const role = useRole()
  const picks = role !== null && role !== 'admin' && roleCan(role, 'all_listings')
  const { data } = useAsync<ListingAccounts | null>(
    () => (picks ? api.listingAccounts().catch(() => null) : Promise.resolve(null)), [picks])
  return { picks, accounts: picks ? data ?? null : null }
}
