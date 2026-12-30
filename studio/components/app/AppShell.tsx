'use client'
import Link from 'next/link'
import { usePathname } from 'next/navigation'
import React, { useCallback, useEffect, useState } from 'react'
import { api, isFixtureMode } from '@/lib/app/client'
import { contentApi } from '@/lib/app/content'
import { inboxApi, isExpired } from '@/lib/app/inbox'
import { deskApi, owedCount } from '@/lib/app/leadDesk'
import { alertHref, mutedSounds, pickSound, play, POLL_MS, rangFor, rememberRang, soundsOffUntil, titleWith, unlockOnFirstTap, type LastSound } from '@/lib/app/alertSound'
import { getNotifications } from '@/lib/app/whatsapp'
import { newsroomApi } from '@/lib/app/newsroom'
import { t, type StringKey } from '@shared/strings'
import { ownerOnlyPath } from '@/lib/app/owner'
import { useChair, useNoChair, useRole } from './agents/useIsOwner'
import { agentBusinessPath, deskPath, isStaff, managesLeads, MY_TEAM_PATH, salesShutPath, type Chair, type Role } from '@/lib/app/team'
import { ChairNotice, ChairSwitch, NoChairNote } from './team/ChairSwitch'
import { SoundButton, SoundToast } from './SoundControl'
import { Spinner } from './ui'
import { needsYou } from '@/lib/app/leads'

interface Tab { href: string; label: StringKey; icon: string }

const HOME_TAB: Tab = { href: '/studio', label: 'home', icon: 'M3 11l9-8 9 8v9a1 1 0 01-1 1h-5v-6H9v6H4a1 1 0 01-1-1z' }
const LISTINGS_TAB: Tab = { href: '/studio/listings', label: 'listings', icon: 'M4 6h16M4 12h16M4 18h16' }
/** Results replaced Interest (2026-10-17): numbers only; comments moved to the Inbox. */
const RESULTS_TAB: Tab = { href: '/studio/results', label: 'results', icon: 'M3 3v18h18M7 16v-4M12 16V8M17 16v-7' }
const INBOX_TAB: Tab = { href: '/studio/inbox', label: 'inbox', icon: 'M22 12h-6l-2 3h-4l-2-3H2M5.45 5.11L2 12v6a2 2 0 002 2h16a2 2 0 002-2v-6l-3.45-6.89A2 2 0 0016.76 4H7.24a2 2 0 00-1.79 1.11z' }
const NEWSROOM_TAB: Tab = { href: '/studio/newsroom', label: 'newsroom', icon: 'M19 20H5a2 2 0 01-2-2V6a2 2 0 012-2h11a2 2 0 012 2v3h3v9a2 2 0 01-2 2zM7 8h7M7 12h7M7 16h4' }
const SEO_TAB: Tab = { href: '/studio/seo', label: 'seo', icon: 'M11 19a8 8 0 100-16 8 8 0 000 16zM21 21l-4.3-4.3M8 13l2-2 2 2 3-3' }
const CONTENT_TAB: Tab = { href: '/studio/content', label: 'content', icon: 'M4 5h16v14H4zM4 15l4-4 4 4 3-3 5 5M9 9h.01' }
/** Every lead waiting for a first call, least time left first (spec, 6 Dec 2026: the agent's home screen; components/app/ActNow.tsx). */
const ACT_TAB: Tab = { href: '/studio/act', label: 'actNow', icon: 'M12 8v4l3 2M12 21a9 9 0 100-18 9 9 0 000 18z' }
const LEADS_TAB: Tab = { href: '/studio/leads', label: 'leads', icon: 'M17 20h5v-2a4 4 0 00-3-3.87M9 20H4v-2a4 4 0 014-4h2a4 4 0 014 4v2zM12 7a3 3 0 11-6 0 3 3 0 016 0z' }
/** Owner only (the server answers 403 to anyone else, so these are simply not shown). */
const LEAD_BOARD_TAB: Tab = { href: '/studio/lead-board', label: 'leadBoard', icon: 'M3 4h18v16H3zM3 9h18M9 9v11' }
const AGENTS_TAB: Tab = { href: '/studio/agents', label: 'agents', icon: 'M16 11a4 4 0 10-8 0 4 4 0 008 0zM4 21a8 8 0 0116 0M18 8l2 2 3-3' }
const ADMIN_TAB: Tab = { href: '/studio/admin', label: 'admin', icon: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM9 12l2 2 4-4' }
/** Owner only: this month's press story and the pitch drafts to journalists (docs/plan/visibility-base.md). */
const PRESS_TAB: Tab = { href: '/studio/press', label: 'press', icon: 'M4 4h16v12H5l-1 3V4zM8 8h8M8 11h5' }
const RADAR_TAB: Tab = { href: '/studio/radar', label: 'radar', icon: 'M12 12m-9 0a9 9 0 1018 0 9 9 0 10-18 0M12 12m-5 0a5 5 0 1010 0 5 5 0 10-10 0M12 12l6-6' }
/** Everyone: agents send photos of their areas, the owner publishes them on the area guides (docs/plan/area-pictures.md step 4). */
const AREA_PHOTOS_TAB: Tab = { href: '/studio/area-photos', label: 'areaPhotos', icon: 'M3 7h4l2-3h6l2 3h4v13H3zM12 17a4 4 0 100-8 4 4 0 000 8z' }
/** Owner: what he edits on the public site (hot banner, map pins, pictures from above, area photos), out of Admin 2026-11-19. */
const SITE_TAB: Tab = { href: '/studio/site', label: 'site', icon: 'M3 12a9 9 0 1018 0 9 9 0 10-18 0M3 12h18M12 3a14 14 0 010 18M12 3a14 14 0 000 18' }
/** Admin: who is admin, pre-sales and sales (lib/app/team.ts). */
const TEAM_TAB: Tab = { href: '/studio/team', label: 'team', icon: 'M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2M9 11a4 4 0 100-8 4 4 0 000 8zM23 21v-2a4 4 0 00-3-3.87M16 3.13a4 4 0 010 7.75' }
/** Admin and pre-sales: how the leads and agents are doing, and which agents get which area (components/app/desk/). */
const DESK_TAB: Tab = { href: '/studio/desk', label: 'desk', icon: 'M3 3v18h18M7 14l4-4 3 3 5-6' }
/** How everyone's leads are doing, from which a number opens those leads (owner's team, 24 Dec 2026; components/app/dashboard/). */
const DASHBOARD_TAB: Tab = { href: '/studio/dashboard', label: 'dashboard', icon: 'M4 13h6V4H4zM14 20h6v-9h-6zM4 20h6v-4H4zM14 8h6V4h-6z' }
const PROFILE_TAB: Tab = { href: '/studio/profile', label: 'profile', icon: 'M20 21a8 8 0 00-16 0M12 13a4 4 0 100-8 4 4 0 000 8z' }
/** Sales have no brand or website here: their name, this phone's alerts and signing out. */
const MY_PROFILE_TAB: Tab = { ...PROFILE_TAB, label: 'myProfile' }
/** An agent's own sales people (22 Dec 2026, docs/plan/agent-teams.md). */
const MY_TEAM_TAB: Tab = { ...TEAM_TAB, href: MY_TEAM_PATH, label: 'myTeam' }
const MORE_TAB: Tab = { href: '#more', label: 'more', icon: 'M5 12h.01M12 12h.01M19 12h.01' }

/**
 * Everyone who is not the owner: the four places used every day, then More (2026-10-27). Six tabs did not fit a phone at 12 px,
 * and My brand and Buyer radar were rows at the bottom of home that nobody scrolled to.
 */
// Act now took Listings' place on 6 Dec 2026: answering a buyer in minutes is the daily work; Listings is first under More
const AGENT_BAR: Tab[] = [HOME_TAB, ACT_TAB, INBOX_TAB, LEADS_TAB]
const AGENT_MORE: Tab[] = [DASHBOARD_TAB, LISTINGS_TAB, LEAD_BOARD_TAB, RESULTS_TAB, CONTENT_TAB, RADAR_TAB, AREA_PHOTOS_TAB, PROFILE_TAB]
/**
 * The owner has nine places and a phone bar holds five (UX review, 2026-10-06): the four used daily, then More,
 * a bottom sheet with the rest. Leads took Newsroom's place on 2026-12-05: following up buyers is the daily work (the 5 Dec
 * review), and the newsroom runs by itself, its count still shown on More.
 */
// 6 Dec 2026: Act now took Content's place on the bar (Content is first under More, its count on More's badge)
const OWNER_BAR: Tab[] = [HOME_TAB, ACT_TAB, INBOX_TAB, LEADS_TAB]
const OWNER_MORE: Tab[] = [DASHBOARD_TAB, CONTENT_TAB, DESK_TAB, LEAD_BOARD_TAB, NEWSROOM_TAB, SEO_TAB, LISTINGS_TAB, RESULTS_TAB, RADAR_TAB, AGENTS_TAB, SITE_TAB, ADMIN_TAB, TEAM_TAB, PRESS_TAB, PROFILE_TAB]
/**
 * Pre-sales and sales (15 Dec 2026): the house's own staff work leads only, so they get the lead places and nothing of the
 * owner's site, SEO or content, nor an agent's listings and marketing. Pre-sales see every lead and assign them; sales the ones
 * given to them.
 */
const STAFF_BAR: Tab[] = [HOME_TAB, ACT_TAB, INBOX_TAB, LEADS_TAB]
// pre-sales also open the Desk and the Lead board; sales, ours or an agent's, work the leads given to them (22 Dec 2026)
// and the house's listings, to add and edit them (30 Dec 2026); never for someone sitting as sales in an agent's team
const PRESALES_MORE: Tab[] = [DASHBOARD_TAB, LISTINGS_TAB, DESK_TAB, LEAD_BOARD_TAB, PROFILE_TAB]
const SALES_MORE: Tab[] = [DASHBOARD_TAB, LISTINGS_TAB, MY_PROFILE_TAB]

export function tabsFor(role: Role | null, runsTeam = false, salesChair = false): { bar: Tab[]; more: Tab[] } {
  // not known yet (the first page load of a session): the four places every role shares and nothing under More, so the owner no
  // longer sees an agent's Listings and Area photos for a moment before their own menu (owner review, 18 Dec 2026)
  if (role === null) return { bar: AGENT_BAR, more: [] }
  if (role === 'admin') return { bar: OWNER_BAR, more: OWNER_MORE }
  if (role === 'presales') return { bar: STAFF_BAR, more: PRESALES_MORE }
  if (role === 'sales') return { bar: STAFF_BAR, more: salesChair ? SALES_MORE.filter((x) => x !== LISTINGS_TAB) : SALES_MORE }
  return { bar: AGENT_BAR, more: runsTeam ? [MY_TEAM_TAB, ...AGENT_MORE] : AGENT_MORE }
}

export function FixtureBanner() {
  const [on, setOn] = useState(false)
  useEffect(() => setOn(isFixtureMode()), [])
  if (!on) return null
  return <div className="bg-amber-100 px-3 py-1 text-center text-xs font-medium text-amber-900">{t('fixtureBanner')}</div>
}

// ---- badges --------------------------------------------------------------------------------------------------------------
type Badges = Partial<Record<string, number>>

/** Posts waiting for the owner's OK, one per slug (the Instagram and Facebook copies are one card on Content). */
export function countWaitingPosts(items: { slug: string; id: string; status: string }[]): number {
  return new Set(items.filter((i) => i.status === 'planned').map((i) => i.slug || i.id)).size
}

/**
 * Counts on the tabs: Inbox = conversations waiting for an answer, Leads = leads nobody answered yet (under More for the owner, and
 * More adds up what is inside it), Content = posts waiting for approval, Newsroom = drafts waiting for review (both owner only).
 * Asked on load and again when the app comes back to the front; never blocks rendering; a failed call shows no badge.
 */
export function useNavBadges(enabled: boolean, owner = true): Badges {
  const [badges, setBadges] = useState<Badges>({})
  useEffect(() => {
    if (!enabled) return
    let alive = true
    const put = (href: string, n: number | undefined) => { if (alive) setBadges((b) => ({ ...b, [href]: n })) }
    const load = () => {
      deskApi.queue().then((q) => put(ACT_TAB.href, owedCount(q)), () => put(ACT_TAB.href, undefined))
      inboxApi.threads().then((ts) => put(INBOX_TAB.href, ts.filter((t) => t.needs_you && !isExpired(t)).length), () => put(INBOX_TAB.href, undefined))
      Promise.resolve().then(() => api.listLeads())
        .then((ls) => put(LEADS_TAB.href, ls.filter((l) => needsYou(l.contact)).length), () => put(LEADS_TAB.href, undefined))
      if (!owner) return  // content approval and the newsroom are the owner's
      contentApi.getUpcoming().then((items) => put(CONTENT_TAB.href, countWaitingPosts(items)), () => put(CONTENT_TAB.href, undefined))
      newsroomApi.getStatus().then((s) => put(NEWSROOM_TAB.href, Number(s?.counts?.pending_review) || 0), () => put(NEWSROOM_TAB.href, undefined))
    }
    load()
    const onVisible = () => { if (document.visibilityState === 'visible') load() }
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      alive = false
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [enabled, owner])
  return enabled ? badges : {}
}

/**
 * Studio's own sounds and the tab title's count (lib/app/alertSound.ts; spec of 6 Dec 2026). Reads the unread alerts every 30 s,
 * also with the tab in the background; the first read only learns what is already there, so opening Studio never rings.
 * Each sound says what it rang for (18 Dec 2026): the alert is kept for the sound settings and returned for the shell's toast.
 */
export function useAlertSounds(enabled: boolean): { rang: LastSound | null; dismiss: () => void } {
  const [rang, setRang] = useState<LastSound | null>(null)
  const dismiss = useCallback(() => setRang(null), [])
  useEffect(() => {
    if (!enabled || isFixtureMode()) return
    unlockOnFirstTap()
    let alive = true
    let seen: Set<string> | null = null
    const base = document.title
    const check = () => {
      getNotifications(true).then((n) => {
        if (!alive) return
        const fresh = seen ? n.items.filter((x) => !seen!.has(x.id)) : []
        seen = new Set(n.items.map((x) => x.id))
        document.title = titleWith(n.unread, document.title || base)
        const sound = pickSound(fresh.map((x) => x.kind), mutedSounds(), new Date(), soundsOffUntil())
        if (!sound) return
        play(sound)
        const why = rangFor(fresh, sound)
        if (!why) return
        const last: LastSound = { at: new Date().toISOString(), sound, summary: why.summary || 'Open Studio to see it', href: alertHref(why.ref) }
        rememberRang(last)
        setRang(last)
      }, () => undefined)
    }
    check()
    const id = window.setInterval(check, POLL_MS)
    return () => {
      alive = false
      window.clearInterval(id)
      document.title = titleWith(0, document.title)
    }
  }, [enabled])
  return { rang, dismiss }
}

function Badge({ n }: { n?: number }) {
  if (!n || n <= 0) return null
  return (
    <span data-testid="nav-badge" aria-hidden
      className="absolute -right-3 -top-1.5 min-w-[20px] rounded-full bg-[#f0b440] px-1 text-center text-[11px] font-bold leading-[20px] tabular-nums text-[#0f2340] ring-2 ring-white">
      {n > 9 ? '9+' : n}
    </span>
  )
}

// ---- bar -----------------------------------------------------------------------------------------------------------------
function Icon({ d }: { d: string }) {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
      <path d={d} />
    </svg>
  )
}

/** 12 px labels, 60 px targets, the active one navy with a bar on top. [display:flex]: styles/components.css redefines .flex. */
const itemCls = (on: boolean) =>
  `relative min-h-[60px] w-full flex-col items-center justify-center gap-1 text-xs font-semibold [display:flex] ${
    on ? 'text-[#0f2340] before:absolute before:inset-x-3 before:top-0 before:h-[3px] before:rounded-b-full before:bg-[#0f2340]' : 'text-gray-500'}`

function TabInner({ tab, badge }: { tab: Tab; badge?: number }) {
  return (
    <>
      <span className="relative"><Icon d={tab.icon} /><Badge n={badge} /></span>
      <span className="max-w-full truncate">{t(tab.label)}</span>
      {badge ? <span className="sr-only">{`, ${badge} waiting`}</span> : null}
    </>
  )
}

/** The computer's menu for someone with many places: the daily ones stay in sight, the rest wait folded under what they are for
 *  (owner, 29 Dec 2026: "UI of studio, too difficult to use"; the menu was twenty rows of the same weight). */
const GROUPS: Array<{ name: string; tabs: Tab[] }> = [
  { name: 'Leads and agents', tabs: [DESK_TAB, LEAD_BOARD_TAB, AGENTS_TAB, TEAM_TAB, RADAR_TAB] },
  { name: 'Site and posts', tabs: [CONTENT_TAB, LISTINGS_TAB, NEWSROOM_TAB, SEO_TAB, RESULTS_TAB, SITE_TAB, PRESS_TAB] },
  { name: 'Settings', tabs: [ADMIN_TAB, PROFILE_TAB] },
]
const FOLD_FROM = 12   // a shorter menu fits a laptop as it is

function SideLink({ it, on, badge }: { it: Tab; on: boolean; badge?: number }) {
  return (
    <li>
      <Link href={it.href} aria-current={on ? 'page' : undefined}
        className={`min-h-[42px] items-center gap-3 rounded-xl px-3 text-sm font-semibold [display:flex] ${on ? 'bg-[#e7ebf2] text-[#0f2340]' : 'text-gray-700 hover:bg-gray-100'}`}>
        <span className="shrink-0 scale-90"><Icon d={it.icon} /></span>
        <span className="flex-1 truncate">{t(it.label)}</span>
        {!!badge && <SideCount n={badge} />}
      </Link>
    </li>
  )
}

function SideCount({ n }: { n: number }) {
  return <span data-testid="nav-badge" className="min-w-[22px] rounded-full bg-[#f0b440] px-1.5 text-center text-xs font-bold leading-[22px] tabular-nums text-[#0f2340]">{n}</span>
}

/** One folded part of the menu. It opens by itself on the page the person is on, and shows its count while it is shut. */
function SideGroup({ name, tabs, active, badges }: { name: string; tabs: Tab[]; active: (href: string) => boolean; badges: Badges }) {
  const here = tabs.some((x) => active(x.href))
  const [open, setOpen] = useState(here)
  useEffect(() => { if (here) setOpen(true) }, [here])
  const waiting = tabs.reduce((n, x) => n + (badges[x.href] ?? 0), 0)
  return (
    <li>
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
        className="min-h-[42px] w-full items-center gap-2 rounded-xl px-3 text-left text-sm font-semibold text-gray-600 hover:bg-gray-100 [display:flex]">
        <span className="flex-1">{name}</span>
        {!open && waiting > 0 && <SideCount n={waiting} />}
        <span aria-hidden className={`text-lg leading-none transition-transform ${open ? 'rotate-90' : ''}`}>›</span>
      </button>
      <ul hidden={!open} className="space-y-0.5">
        {tabs.map((it) => <SideLink key={it.href} it={it} on={active(it.href)} badge={badges[it.href]} />)}
      </ul>
    </li>
  )
}

/**
 * A computer's navigation (2026-12-05, Studio on desktop): every place in a sidebar on the left, the daily ones first, with the same
 * badges, instead of a phone's tab bar and its More sheet. Phones keep the bar.
 */
function Sidebar({ items, active, badges }: { items: Tab[]; active: (href: string) => boolean; badges: Badges }) {
  const groups = items.length < FOLD_FROM ? [] : GROUPS.map((g) => ({ ...g, tabs: g.tabs.filter((x) => items.includes(x)) })).filter((g) => g.tabs.length)
  const folded = new Set(groups.flatMap((g) => g.tabs))
  return (
    <nav aria-label="All sections" className="fixed inset-y-0 left-0 z-10 hidden w-60 flex-col border-r border-gray-200 bg-white lg:[display:flex]">
      <Link href="/studio" className="flex min-h-[64px] items-center gap-2 px-5 text-lg font-bold text-[#0f2340]">
        <span className="h-8 w-8 rounded-lg bg-[#0f2340] text-center text-base font-bold leading-8 text-[#f0b440]">A</span> Studio
      </Link>
      <ChairSwitch place="sidebar" />
      <ul className="flex-1 space-y-0.5 overflow-y-auto px-3 pb-6">
        {items.filter((x) => !folded.has(x)).map((it) => <SideLink key={it.href} it={it} on={active(it.href)} badge={badges[it.href]} />)}
        {groups.map((g) => <SideGroup key={g.name} {...g} active={active} badges={badges} />)}
      </ul>
      <div className="border-t border-gray-200 px-3 py-2"><SoundButton /></div>
    </nav>
  )
}

/** The rest of the owner's places as large rows in a bottom sheet (the ConfirmSheet look). */
function MoreSheet({ items, active, badges, onClose }: { items: Tab[]; active: (href: string) => boolean; badges: Badges; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-[60] items-end bg-black/50 [display:flex]" role="dialog" aria-modal="true" aria-label={t('more')} onClick={onClose}>
      <div className="mx-auto max-h-[92vh] w-full max-w-md overflow-y-auto rounded-t-3xl bg-white p-5" onClick={(e) => e.stopPropagation()}
        style={{ paddingBottom: 'calc(1.25rem + env(safe-area-inset-bottom, 0px))' }}>
        <div className="mb-2 items-center justify-between [display:flex]">
          <h2 className="text-lg font-bold text-gray-900">{t('more')}</h2>
          <button type="button" onClick={onClose} aria-label="Close" className="min-h-[48px] min-w-[48px] text-2xl text-gray-500">×</button>
        </div>
        <div className="mb-1 border-b border-gray-100 pb-1"><SoundButton big /></div>
        <ul className="space-y-1">
          {items.map((it) => {
            const on = active(it.href)
            return (
              <li key={it.href}>
                <Link href={it.href} onClick={onClose} aria-current={on ? 'page' : undefined}
                  className={`min-h-[56px] items-center gap-4 rounded-2xl px-4 text-base font-semibold [display:flex] ${on ? 'bg-[#e7ebf2] text-[#0f2340]' : 'text-gray-900 active:bg-gray-100'}`}>
                  <Icon d={it.icon} />
                  <span className="flex-1">{t(it.label)}</span>
                  {!!badges[it.href] && (
                    <span className="min-w-[24px] rounded-full bg-[#f0b440] px-1.5 text-center text-sm font-bold leading-6 tabular-nums text-[#0f2340]">{badges[it.href]}</span>
                  )}
                  <span aria-hidden className="text-xl text-gray-400">›</span>
                </Link>
              </li>
            )
          })}
        </ul>
      </div>
    </div>
  )
}

/** Someone on a screen their role does not open: what it is and the way back, instead of the server's refusal. Pre-sales and sales
 *  are told their role works leads; an agent that the screen runs the whole site. */
function OwnerOnlyNote({ role, chair }: { role: Role | null; chair: Chair | null }) {
  const staff = isStaff(role)
  return (
    <div className="space-y-3 rounded-2xl bg-white p-5 text-center" data-testid="owner-only">
      <h1 className="text-lg font-bold text-gray-900">{staff ? 'This screen is not part of your role' : 'This screen is for the owner'}</h1>
      <p className="text-sm text-gray-600">{staff
        ? role === 'presales'
          ? 'Your role works the leads and listings: Act now, Inbox, Leads, Listings, the Dashboard and the Lead board. The owner can change your role in Team.'
          : chair?.sales_chair
            ? 'Your role works the leads given to you: Act now, Inbox, Leads and the Dashboard.'
            : 'Your role works the leads given to you and the listings: Act now, Inbox, Leads, Listings and the Dashboard. The owner can change your role in Team.'
        : "It runs the whole site, so only the owner's account opens it. Everything for your own leads and listings is on your Home."}</p>
      <Link href="/studio" className="inline-flex min-h-[48px] items-center justify-center rounded-xl bg-[#0f2340] px-5 font-semibold text-white">Back to Home</Link>
    </div>
  )
}

/** Screens laid out for a computer as well (owner's design, 5 Dec 2026: the lead board as a table with a side panel). On a large
 *  screen their column grows to 1440 px; each page keeps anything that is phone-shaped in its own narrow column. */
const WIDE_PATHS = ['/studio/lead-board', '/studio/inbox', '/studio/leads', '/studio/pipeline', '/studio/desk', '/studio/dashboard']
// dashboards: two or three columns of cards on a computer, not a table's width
const MEDIUM_PATHS = ['/studio/admin', '/studio/results']

const under = (path: string, p: string) => path === p || path.startsWith(p + '/')

export function wideOnDesktop(path: string): boolean {
  return path === '/studio' || WIDE_PATHS.some((p) => under(path, p))
}

/** The page column's width class: a phone column everywhere, wider on a computer for the screens laid out for one. */
export function pageWidth(path: string): string {
  if (wideOnDesktop(path)) return 'max-w-md lg:max-w-[1440px] lg:px-8'
  if (MEDIUM_PATHS.some((p) => under(path, p))) return 'max-w-md lg:max-w-5xl lg:px-8'
  return 'max-w-md lg:max-w-xl'
}

/**
 * Full-screen phone shell. The root layout renders the legacy Navigation, so the shell is a fixed overlay
 * (z-50) that owns the whole viewport: scrollable content + bottom tab bar.
 * Owner: Home, Inbox, Content, Newsroom, More. Everyone else: Home, Inbox, Leads, Listings, More.
 */
export function AppShell({ children, hideTabs = false }: { children: React.ReactNode; hideTabs?: boolean }) {
  const path = usePathname() || ''
  const role = useRole()
  const chair = useChair()
  const noChair = useNoChair()
  const who = role === null ? null : role === 'admin' ? 'owner' : 'agent'
  const owner = who === 'owner'
  // the owner's screens for anyone but an admin; an agent's own business screens for pre-sales and sales, and the lead board for sales
  const gated = ownerOnlyPath(path) || (isStaff(role) && agentBusinessPath(path, role, !!chair?.sales_chair)) || (role === 'sales' && salesShutPath(path)) || (deskPath(path) && !managesLeads(role))
  const badges = useNavBadges(!hideTabs && !noChair, owner)
  const alerts = useAlertSounds(who !== null)
  const [moreOpen, setMoreOpen] = useState(false)
  const closeMore = useCallback(() => setMoreOpen(false), [])
  useEffect(() => setMoreOpen(false), [path])
  // the pipeline board and Import buyers belong to Leads, so the Leads tab stays lit on them
  const here = ['/studio/pipeline', '/studio/import'].some((p) => path === p || path.startsWith(p + '/')) ? '/studio/leads' : path
  const active = (href: string) => (href === '/studio' ? here === '/studio' : here === href || here.startsWith(href + '/'))
  const { bar, more } = tabsFor(role, !!chair?.runs_team, !!chair?.sales_chair)
  const moreActive = more.some((x) => active(x.href))
  const moreBadge = more.reduce((n, x) => n + (badges[x.href] ?? 0), 0)
  return (
    <div data-surface="v2" className="fixed inset-0 z-50 flex flex-col bg-gray-50 text-gray-900">
      <FixtureBanner />
      {/* pb-28 leaves room for the tab bar; without tabs a sticky action bar must sit at the very bottom */}
      {!hideTabs && <Sidebar items={[...bar, ...more]} active={active} badges={badges} />}
      <div className={`flex min-h-0 flex-1 flex-col ${hideTabs ? '' : 'lg:pl-60'}`}>
      {!hideTabs && <ChairSwitch place="header" />}
      <main className={`mx-auto w-full flex-1 overflow-y-auto px-4 pt-4 ${pageWidth(path)} ${hideTabs ? 'pb-0' : 'pb-28 lg:pb-10'}`}><ChairNotice />{noChair ? <NoChairNote text={noChair} /> : gated && who === 'agent' ? <OwnerOnlyNote role={role} chair={chair} /> : gated && who === null ? <Spinner /> : children}</main>
      </div>
      {!hideTabs && (
        <nav
          aria-label="Main"
          className="fixed inset-x-0 bottom-0 border-t border-gray-200 bg-white lg:hidden"
          style={{ paddingBottom: 'env(safe-area-inset-bottom, 0px)' }}
        >
          <ul className="mx-auto max-w-md [display:flex]">
            {bar.map((tab) => (
              <li key={tab.href} className="min-w-0 flex-1">
                <Link href={tab.href} aria-current={active(tab.href) ? 'page' : undefined} className={itemCls(active(tab.href))}>
                  <TabInner tab={tab} badge={badges[tab.href]} />
                </Link>
              </li>
            ))}
            <li className="min-w-0 flex-1">
              <button type="button" aria-haspopup="dialog" aria-expanded={moreOpen} aria-current={moreActive ? 'page' : undefined}
                onClick={() => setMoreOpen(true)} className={itemCls(moreActive || moreOpen)}>
                <TabInner tab={MORE_TAB} badge={moreBadge} />
              </button>
            </li>
          </ul>
        </nav>
      )}
      <SoundToast last={alerts.rang} onClose={alerts.dismiss} />
      {moreOpen && !hideTabs && <MoreSheet items={more} active={active} badges={badges} onClose={closeMore} />}
    </div>
  )
}
