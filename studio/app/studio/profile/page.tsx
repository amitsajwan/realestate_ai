'use client'
import React from 'react'
import { useChair } from '@/components/app/agents/useIsOwner'
import { BrandEditor } from '@/components/app/BrandEditor'
import { PhoneAppCard } from '@/components/app/PhoneApp'
import { SiteCard } from '@/components/app/SiteCard'
import { PageTitle, Spinner } from '@/components/app/ui'
import { brandingApi } from '@/lib/app/branding'
import { displayPhone } from '@/lib/app/format'
import { turnOffAlerts } from '@/lib/app/phone'
import { useSession } from '@/lib/app/session'
import { chairName, isStaff, ROLE_LABEL } from '@/lib/app/team'
import { t } from '@shared/strings'

const load = () => brandingApi.load()
const save = (patch: Parameters<typeof brandingApi.save>[0]) => brandingApi.save(patch)
const upload = (file: File) => brandingApi.uploadFile(file)

/** The agent's own brand: how his public page looks (logo, banner, colours, texts, RERA agent number). Pre-sales and sales have none of that:
 *  their page says who they are signed in as, turns this phone's alerts on or off and signs out. */
export default function ProfilePage() {
  const { siteUrl, phone, logout } = useSession(false)
  const chair = useChair()
  // a phone that signs out stops ringing for this agent (another agent may sign in on it); never blocks the sign-out
  const signOut = async () => {
    await turnOffAlerts().catch(() => undefined)
    logout()
  }
  const signOutButton = (
    <button type="button" onClick={() => void signOut()} className="min-h-[48px] w-full rounded-xl border border-gray-300 bg-white text-sm font-semibold text-gray-700">
      {t('logout')}
    </button>
  )
  if (!chair) return <Spinner />
  if (isStaff(chair.role)) {
    const now = chair.chairs.find((c) => c.team === chair.team)
    return (
      <div className="space-y-4" data-testid="sales-profile">
        <PageTitle>{t('myProfile')}</PageTitle>
        <section className="space-y-1 rounded-2xl bg-white p-4">
          <p className="font-semibold text-gray-900">{now ? chairName(now) : ROLE_LABEL[chair.role]}</p>
          {phone && <p className="text-sm text-gray-700">Signed in with {displayPhone(phone)}</p>}
          <p className="text-sm text-gray-600">{chair.role === 'presales' ? 'You see every lead of the house and send them to agents.'
            : `You see the leads given to you. A buyer's number shows once ${chair.sales_chair ? 'your agent' : 'the team'} shows it to you.`}
            {chair.role === 'presales' ? ' You can add and update any agent’s listings.' : !chair.sales_chair && ' You can add and edit listings.'}</p>
        </section>
        <PhoneAppCard place="profile" />
        {signOutButton}
      </div>
    )
  }
  return (
    <div className="space-y-4">
      <PageTitle>My brand</PageTitle>
      <p className="text-sm text-gray-600">This is how your website looks to buyers. Changes show on your page straight after you save.</p>
      {siteUrl && <SiteCard siteUrl={siteUrl} />}
      <BrandEditor loadBranding={load} saveBranding={save} uploadImage={upload} />
      <PhoneAppCard place="profile" />
      <a href="/for-agents/guide" data-testid="agent-guide" className="flex min-h-[48px] items-center justify-center rounded-xl border border-gray-300 bg-white font-semibold text-gray-900 no-underline">Guide: how everything works</a>
      {signOutButton}
    </div>
  )
}
