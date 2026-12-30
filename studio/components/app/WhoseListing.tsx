'use client'
import React from 'react'
import type { ListingAccounts } from '@/lib/app/types'

/** Whose listings, for someone who works any agent's: '' is the house's own, listed first. */
export function WhoseListing({ label, accounts, value, onChange, disabled }:
  { label: string; accounts: ListingAccounts; value: string; onChange: (agent: string) => void; disabled?: boolean }) {
  return (
    <div className="items-center gap-2 [display:flex]">
      <label htmlFor="whose-listing" className="flex-none text-sm font-semibold text-gray-700">{label}</label>
      <select id="whose-listing" value={value} disabled={disabled} onChange={(e) => onChange(e.target.value)}
        className="min-h-[44px] min-w-0 flex-1 rounded-xl border border-gray-300 bg-white px-3 text-base text-gray-900">
        {accounts.items.map((a) => <option key={a.agent_id} value={a.agent_id === accounts.house ? '' : a.agent_id}>{a.name}</option>)}
      </select>
    </div>
  )
}

/** The name of the agent a listing screen is on; '' and the house's own id are the house. */
export function accountName(accounts: ListingAccounts | null, agent: string): string {
  return accounts?.items.find((a) => a.agent_id === (agent || accounts.house))?.name ?? 'the agent'
}
