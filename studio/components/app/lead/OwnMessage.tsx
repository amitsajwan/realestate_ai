'use client'
import React, { useEffect, useRef, useState } from 'react'
import { MessageComposer } from '@/components/app/MessageComposer'
import { ErrorBox, LinkBtn, Spinner } from '@/components/app/ui'
import { api, errorMessage } from '@/lib/app/client'
import { QUICK_REPLIES, inboxApi } from '@/lib/app/inbox'
import { buildWhatsappUrl } from '@/lib/app/leads'
import { t } from '@shared/strings'
import type { DraftLanguage, FollowupDraft } from '@/lib/app/types'

const LANGS: { key: DraftLanguage; label: 'langEn' | 'langHi' | 'langMr' }[] = [
  { key: 'en', label: 'langEn' },
  { key: 'hi', label: 'langHi' },
  { key: 'mr', label: 'langMr' },
]

/** A message from the person's own WhatsApp: the buyer brief's suggested reply, or one drafted from the lead in English, Hindi or Marathi, with why, in the same box as a chat reply.
 *  The page holds `text`, so the WhatsApp sheet and the Chat tab show one message, half written or not; null asks for a draft. The app
 *  never sends by itself. */
export function OwnMessage({ id, leadId, phone, text, onText, ready, onClose }: {
  id: string
  leadId: string
  phone: string
  text: string | null
  onText: (text: string) => void
  /** The buyer brief's suggested reply: the message starts from it, so Details and WhatsApp say the same. */
  ready?: string | null
  onClose?: () => void
}) {
  const [lang, setLang] = useState<DraftLanguage | null>(text === null && !ready ? 'en' : null)   // null: the words are in a language of their own
  const [draft, setDraft] = useState<FollowupDraft | null>(null)
  const [loading, setLoading] = useState(text === null && !ready)
  const [error, setError] = useState<string | null>(null)
  const seq = useRef(0)

  async function load(language: DraftLanguage) {
    const mine = ++seq.current
    setLoading(true)
    setError(null)
    try {
      const d = await api.createFollowupDraft(leadId, language)
      if (mine !== seq.current) return
      setDraft(d)
      onText(d.message)
    } catch (e) {
      if (mine === seq.current) setError(errorMessage(e))
    } finally {
      if (mine === seq.current) setLoading(false)
    }
  }

  useEffect(() => {
    if (text === null && ready) onText(ready)
    else if (text === null) void load('en')
    return () => {
      seq.current++
    }
    // only on opening: later the text is the person's
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [leadId])

  return (
    <section aria-label={t('draftFollowUp')} className="space-y-3 rounded-2xl border border-gray-200 bg-white p-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold">{t('draftFollowUp')}</h2>
        <div className="flex gap-1" role="group" aria-label="Language">
          {LANGS.map((l) => (
            <button key={l.key} type="button" aria-pressed={lang === l.key} onClick={() => { setLang(l.key); void load(l.key) }}
              className={`min-h-[44px] min-w-[44px] rounded-full border px-3 text-sm font-semibold ${lang === l.key ? 'border-[#0f2340] bg-[#0f2340] text-white' : 'border-gray-300 bg-white text-gray-700'}`}>
              {t(l.label)}
            </button>
          ))}
        </div>
      </div>
      {loading && <Spinner label={t('drafting')} />}
      {error && <ErrorBox message={error} onRetry={() => load(lang ?? 'en')} />}
      {!loading && (
        <MessageComposer id={id} label={t('yourMessage')} askLabel="Suggest message" text={text ?? ''} onText={onText} resetKey={lang ?? ''} ready={ready} quick={lang === 'en' ? QUICK_REPLIES : []}
          ask={async (steer) => (await inboxApi.suggestForLead(leadId, lang, steer)).replies}
          action={(
            <>
              {draft && draft.language !== lang && <p className="text-xs text-amber-800">{t('langFallback')}</p>}
              {!!text?.trim() && (
                <LinkBtn variant="whatsapp" href={buildWhatsappUrl(phone, text)} target="_blank" rel="noopener noreferrer" className="!bg-green-700">{t('sendOnWhatsapp')}</LinkBtn>
              )}
              <p className="text-xs text-gray-600">{t('neverSends')}</p>
              {!!draft?.based_on.length && (
                <div>
                  <p className="text-xs font-semibold text-gray-600">{t('whySection')}</p>
                  <ul className="list-disc pl-5 text-xs text-gray-600">{draft.based_on.map((b, i) => <li key={i}>{b}</li>)}</ul>
                </div>
              )}
              {onClose && <button type="button" onClick={onClose} className="min-h-[44px] w-full text-sm font-semibold text-gray-700 underline">Clear this message</button>}
            </>
          )} />
      )}
    </section>
  )
}
