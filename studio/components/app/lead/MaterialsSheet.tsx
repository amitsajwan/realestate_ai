'use client'
import React from 'react'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn, ErrorBox, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { deskApi, type Materials } from '@/lib/app/leadDesk'

/**
 * A project's brochure and floor plans for one buyer (owner, 30 Dec 2026: "we don't need to send on one click, we need to see
 * ourself first"): open each file, tick the ones to send, look once more at what will go and the words under each, then send.
 * Nothing goes on any tap before that last one. When WhatsApp can't take them now, the files still open and the sheet says why.
 */
export function MaterialsSheet({ leadId, name, onSent, onDismiss }: {
  leadId: string
  /** The buyer's first name. */
  name: string
  onSent: (said: string) => void
  onDismiss: () => void
}) {
  const [data, setData] = React.useState<Materials | null>(null)
  const [picked, setPicked] = React.useState<string[]>([])
  const [checking, setChecking] = React.useState(false)
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)

  const load = React.useCallback(() => {
    setError(null)
    deskApi.materials(leadId).then(setData, (e) => setError(errorMessage(e)))
  }, [leadId])
  React.useEffect(load, [load])

  const chosen = (data?.files ?? []).filter((f) => picked.includes(f.url))
  const toggle = (url: string) => setPicked((p) => (p.includes(url) ? p.filter((u) => u !== url) : [...p, url]))

  async function send() {
    setBusy(true)
    setError(null)
    try {
      const r = await deskApi.sendMaterials(leadId, chosen.map((f) => f.url))
      if (!r.ok) throw new Error('WhatsApp did not take the files. Look at the chat and try again.')
      onSent(`${r.sent} file${r.sent === 1 ? '' : 's'} sent to ${name}${r.failed ? `; ${r.failed} did not go` : ''}. The bot is now quiet with them.`)
    } catch (e) {
      setError(errorMessage(e))
      setChecking(false)
    } finally {
      setBusy(false)
    }
  }

  return (
    <BottomSheet title={`Brochure and floor plans for ${name}`} onDismiss={onDismiss}>
      {!data && !error && <Spinner label="Loading" />}
      {error && <ErrorBox message={error} onRetry={load} />}
      {data && data.project && <p className="text-sm font-semibold text-gray-900">{data.project}</p>}
      {data?.why_not && <p role="note" className="rounded-xl bg-amber-50 p-3 text-sm font-semibold text-amber-900">{data.why_not}</p>}

      {data && !checking && data.files.length > 0 && (
        <ul className="space-y-2">
          {data.files.map((f) => (
            <li key={f.url} className="rounded-xl border border-gray-200 bg-white p-3">
              <div className="flex items-center justify-between gap-2">
                <label className="flex min-h-[44px] min-w-0 flex-1 items-center gap-3 text-sm font-semibold text-gray-900">
                  <input type="checkbox" className="h-5 w-5 flex-none" disabled={!data.can_send} checked={picked.includes(f.url)} onChange={() => toggle(f.url)} />
                  <span>{f.label}{f.sent_before ? <span className="font-normal text-gray-600"> (sent before)</span> : null}</span>
                </label>
                <a href={f.url} target="_blank" rel="noopener noreferrer" aria-label={`Open ${f.label}`}
                  className="inline-flex min-h-[44px] items-center px-2 text-sm font-semibold text-blue-700 underline">Open</a>
              </div>
              {f.kind === 'floor_plan' && (
                // eslint-disable-next-line @next/next/no-img-element -- the file as the buyer gets it
                <img src={f.url} alt={f.label} loading="lazy" className="mt-1 h-32 w-full rounded-lg bg-gray-50 object-contain" />
              )}
            </li>
          ))}
        </ul>
      )}
      {data?.can_send && !checking && <Btn disabled={!chosen.length} onClick={() => setChecking(true)}>{chosen.length ? `Check ${chosen.length} before sending` : 'Tick what to send'}</Btn>}

      {data && checking && (
        <section aria-label="What will go" className="space-y-2">
          <p className="text-sm text-gray-700">{name} gets {chosen.length} WhatsApp message{chosen.length === 1 ? '' : 's'} from our number:</p>
          <ol className="space-y-2">
            {chosen.map((f) => (
              <li key={f.url} className="rounded-lg bg-[#d9fdd3] p-3 text-sm text-gray-900">
                <a href={f.url} target="_blank" rel="noopener noreferrer" className="font-semibold text-[#027eb5] underline">{f.label}</a>
                <p>{f.caption}</p>
              </li>
            ))}
          </ol>
          <Btn variant="whatsapp" disabled={busy} onClick={send} className="!bg-green-700">{busy ? 'Sending...' : `Send ${chosen.length === 1 ? 'this' : 'these'} to ${name}`}</Btn>
          <Btn variant="secondary" disabled={busy} onClick={() => setChecking(false)}>Back</Btn>
        </section>
      )}
    </BottomSheet>
  )
}
