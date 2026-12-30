'use client'
import Link from 'next/link'
import React from 'react'
import { TabBar, useUrlTab } from '@/components/app/list'
import { noteScreenBehind, useAfterLead } from '@/lib/app/leadPop'
import { ErrorBox, PageTitle, Spinner } from '@/components/app/ui'
import { buyerText, timeAgo } from '@/lib/app/format'
import { CHANNEL_CHIP, CHANNEL_LABEL, inboxApi, isComment, isExpired, leftWithoutNumber, type InboxThread } from '@/lib/app/inbox'
import { useAsync } from '@/lib/app/useAsync'
import { getNotifications, markNotificationRead } from '@/lib/app/whatsapp'

const TABS = ['needs', 'all', 'buyers', 'comments', 'agents', 'expired']
const FROM: Record<string, string> = { them: 'They wrote', bot: 'Bot', you: 'You' }

function ThreadRow({ t, on }: { t: InboxThread; on?: boolean }) {
  return (
    <li>
      <Link href={`/studio/inbox/${encodeURIComponent(t.id)}`} data-testid="inbox-row" onClick={() => noteScreenBehind()} aria-current={on ? 'page' : undefined}
        className={'block space-y-1 rounded-2xl border p-4 active:bg-gray-50 ' + (on ? 'bg-blue-50 ring-2 ring-[#0f2340] ' : 'bg-white ') + (t.needs_you ? 'border-amber-400' : 'border-gray-200')}>
        <div className="flex items-center justify-between gap-2">
          <p className="min-w-0 truncate font-semibold text-gray-900">{t.name || (t.role === 'agent' ? 'Agent' : t.channel === 'website' ? 'Website visitor' : 'Buyer')}</p>
          <span className="shrink-0 text-xs text-gray-500">{t.last_at ? timeAgo(t.last_at) : ''}</span>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <span className={'rounded-full px-2 py-0.5 text-xs font-semibold ' + (CHANNEL_CHIP[t.channel] ?? CHANNEL_CHIP.website)}>{CHANNEL_LABEL[t.channel] ?? t.channel}</span>
          <span className={'rounded-full px-2 py-0.5 text-xs font-semibold ' + (t.role === 'agent' ? 'bg-sky-100 text-sky-800' : 'bg-orange-100 text-orange-800')}>{t.role === 'agent' ? 'Agent' : 'Buyer'}</span>
          {t.needs_you && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">Needs you</span>}
          {t.lead_saved && <span className="rounded-full bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-800">Lead saved</span>}
          {t.unreachable && <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-semibold text-gray-700">Left, no number</span>}
          {t.passed === 'out' && <span className="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-semibold text-gray-700">Passed to agent</span>}
          {t.passed === 'in' && <span className="rounded-full bg-sky-100 px-2 py-0.5 text-xs font-semibold text-sky-800">Passed to you</span>}
          {t.opted_out && <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-800">Said STOP</span>}
        </div>
        {t.project && <p className="truncate text-sm font-semibold text-gray-900" data-testid="inbox-project">{t.project.name}</p>}
        {t.summary && <p className="text-sm text-gray-700">{t.summary}</p>}
        <p className="line-clamp-2 text-sm text-gray-600"><span className="font-semibold">{t.last_from ? `${FROM[t.last_from]}: ` : ''}</span>{t.last_from === 'them' ? buyerText(t.last_text).text : t.last_text}</p>
      </Link>
    </li>
  )
}

/** Studio > Inbox's list (inbox/layout.tsx shows it beside the open conversation on a computer): every conversation in one list. Needs you first (their message is the last one), then everything, agents, buyers. */
export function InboxList({ selected }: { selected?: string | null }) {
  const { data, error, loading, reload } = useAsync(() => inboxApi.threads(), [])
  useAfterLead(reload)
  // beside an open conversation on a computer the list stays on screen: read it again when another one is opened or left
  const first = React.useRef(true)
  React.useEffect(() => {
    if (first.current) { first.current = false; return }
    reload()
  }, [selected, reload])
  const all = data ?? []
  const now = Date.now()
  // a "Needs you" nobody answered in a week is Expired (6 Dec 2026: three month-old items kept the queue from meaning "act now")
  const expired = all.filter((t) => isExpired(t, now))
  const needs = all.filter((t) => t.needs_you && !isExpired(t, now))
  const left = leftWithoutNumber(all, now)
  // opens on Needs you while anyone waits for an answer (2026-10-27: it opened on All, with the waiting ones mixed in)
  const [tab, setTab] = useUrlTab('tab', needs.length ? 'needs' : 'all', TABS)
  // opening the inbox is seeing the new messages: the WhatsApp alerts on Studio home are cleared
  React.useEffect(() => {
    if (!data) return
    getNotifications(true)
      .then((n) => Promise.all(n.items.filter((x) => x.kind.includes('whatsapp') || x.kind.includes('chat') || x.kind.includes('comment') || x.kind === 'buyer_passed').map((x) => markNotificationRead(x.id))))
      .catch(() => undefined)
  }, [data])
  if (loading && !data) return <Spinner />
  if (error && !data) return <ErrorBox message={error} onRetry={reload} />
  const comments = all.filter((t) => isComment(t.channel))
  const buyers = all.filter((t) => t.role !== 'agent' && !isComment(t.channel))
  const agents = all.filter((t) => t.role === 'agent')
  const shown = tab === 'needs' ? needs : tab === 'expired' ? expired : tab === 'agents' ? agents : tab === 'buyers' ? buyers : tab === 'comments' ? comments : all
  return (
    <div className="space-y-4">
      <PageTitle>Inbox</PageTitle>
      <p className="text-sm text-gray-600">WhatsApp, Facebook and Instagram messages and comments, and your website chat, newest first.</p>
      <TabBar label="Inbox" value={tab} onChange={setTab} tabs={[
        { key: 'needs', label: 'Needs you', count: needs.length, tone: 'urgent' },
        { key: 'all', label: 'All', count: all.length },
        { key: 'buyers', label: 'Chats', count: buyers.length },
        { key: 'comments', label: 'Comments', count: comments.length },
        ...(agents.length ? [{ key: 'agents', label: 'Agents', count: agents.length }] : []),
        ...(expired.length ? [{ key: 'expired', label: 'Expired', count: expired.length }] : []),
      ]} />
      {tab === 'needs' && left.length > 0 && (
        <p className="text-sm text-gray-600" data-testid="left-note">
          {left.length === 1 ? '1 website visitor' : `${left.length} website visitors`} left the site this week without a number, so nobody can
          reach them. Their chats are under All, marked Left, no number. A message you write there waits in case they come back.
        </p>
      )}
      {tab === 'expired' && <p className="text-sm text-gray-600">Waited over 7 days with no reply from us. Answer one if it still matters, or leave it here.</p>}
      {shown.length === 0 ? (
        <p className="rounded-2xl bg-white p-6 text-center text-gray-600">
          {tab === 'needs' ? 'Nothing waiting for you. The bot answers the rest and saves anyone who leaves a number as a lead.'
            : 'No conversations yet. They start when buyers message you on WhatsApp, comment on a post or use the chat on your website.'}
        </p>
      ) : (
        <ul className="space-y-2">{shown.map((t) => <ThreadRow key={t.id} t={t} on={!!selected && t.id === selected} />)}</ul>
      )}
    </div>
  )
}
