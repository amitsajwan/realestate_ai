import React from 'react'
import { LeadsWorkspace } from '@/components/app/leads/LeadsWorkspace'

/** Pipeline, List and an open lead are one screen that stays mounted between the three addresses: it reads the address itself, so the
 *  pages under it draw nothing. */
export default function LeadsLayout({ children }: { children: React.ReactNode }) {
  return <><LeadsWorkspace />{children}</>
}
