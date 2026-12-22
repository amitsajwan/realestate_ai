'use client'
import React from 'react'
import type { MemberAccess } from '@/lib/app/team'

/** Their personal sign-in code, shown once. Each sign-in also sends a code on WhatsApp; this one works if that does not arrive. */
export function SendCode({ access }: { access: Pick<MemberAccess, 'code' | 'whatsapp_message' | 'whatsapp_url'> }) {
  return (
    <div className="space-y-2 rounded-xl border border-sky-200 bg-sky-50 p-3 text-sm text-sky-900" data-testid="team-code">
      <p>Their personal code is <span className="font-mono font-semibold">{access.code}</span>. It shows only now, so send it to them.</p>
      {access.whatsapp_message && <p className="whitespace-pre-line break-words text-gray-800">{access.whatsapp_message}</p>}
      {access.whatsapp_url && (
        <a href={access.whatsapp_url} target="_blank" rel="noreferrer" className="min-h-[48px] items-center justify-center rounded-xl bg-green-600 px-4 text-base font-semibold text-white [display:flex]">
          Send it to them on WhatsApp
        </a>
      )}
    </div>
  )
}
