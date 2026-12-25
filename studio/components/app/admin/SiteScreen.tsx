'use client'
import React from 'react'
import { TabBar, useUrlTab } from '@/components/app/list'
import { PageTitle } from '@/components/app/ui'
import { useIsOwner } from '../agents/useIsOwner'
import { AreaPhotosScreen } from './AreaPhotosScreen'
import { AreaPicturesReview } from './AreaPicturesReview'
import { MapPinsReview } from './MapPinsReview'
import { MapPhotosReview } from './MapPhotosReview'
import { FloorPlansReview } from './FloorPlansReview'
import { BrochureChecksReview } from './BrochureChecksReview'
import { SiteVisits } from './SiteVisits'
import { SpotlightEditor } from './SpotlightEditor'

const TABS = ['banner', 'visits', 'pins', 'plans', 'brochures', 'above', 'photos', 'gphotos']
const LABEL: Record<string, string> = { banner: 'Hot banner', visits: 'On the ground', pins: 'Map pins', plans: 'Floor plans', brochures: 'Brochures', above: 'From above', photos: 'Photos', gphotos: 'Google photos' }
/** Studio > Site (owner only, 2026-11-19): what the owner edits on the public site, one tab each. It was four sections at the
 *  bottom of Admin, between the day's numbers and the system's health. */
export function SiteScreen() {
  const owner = useIsOwner()
  const [tab, setTab] = useUrlTab('tab', 'banner', TABS)
  if (!owner) return <p className="rounded-2xl bg-white p-4 text-sm text-gray-600">Only the owner edits the site.</p>
  return (
    <div className="space-y-3 pb-4" data-testid="site-screen">
      <PageTitle>Site</PageTitle>
      <TabBar label="Site" value={tab} onChange={setTab} tabs={TABS.map((k) => ({ key: k, label: LABEL[k] }))} />
      {tab === 'banner' ? <SpotlightEditor /> : tab === 'visits' ? <SiteVisits /> : tab === 'pins' ? <MapPinsReview /> : tab === 'plans' ? <FloorPlansReview /> : tab === 'brochures' ? <BrochureChecksReview /> : tab === 'above' ? <AreaPicturesReview /> : tab === 'gphotos' ? <MapPhotosReview /> : <AreaPhotosScreen embedded />}
    </div>
  )
}
