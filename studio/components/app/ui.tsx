'use client'
import React from 'react'
import { t } from '@shared/strings'
import type { ListingStatus, Temperature, Transaction } from '@/lib/app/types'
import { StatusPill } from './list'
import type { PillTone } from './list'

type BtnProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'whatsapp' | 'danger' | 'ghost'
  block?: boolean
}

/** Navy and gold, like the tab bar and the list pattern (2026-10-27: buttons were a brighter blue than everything around them). */
const VARIANTS: Record<NonNullable<BtnProps['variant']>, string> = {
  primary: 'bg-[#0f2340] text-white active:bg-[#1c355c] disabled:bg-gray-300 disabled:text-gray-600',
  secondary: 'bg-white text-[#0f2340] border border-gray-300 active:bg-gray-50 disabled:text-gray-400',
  whatsapp: 'bg-green-600 text-white active:bg-green-700 disabled:bg-green-300',
  danger: 'bg-white text-red-600 border border-red-200 active:bg-red-50',
  ghost: 'bg-transparent text-gray-700 active:bg-gray-100',
}

/** Big touch target (>= 48px). */
export function Btn({ variant = 'primary', block = true, className = '', ...rest }: BtnProps) {
  return (
    <button
      type="button"
      {...rest}
      className={`min-h-[52px] rounded-xl px-5 text-base font-semibold transition-colors ${block ? 'w-full' : ''} ${VARIANTS[variant]} ${className}`}
    />
  )
}

/** Anchor that looks like a Btn. */
export function LinkBtn({
  variant = 'primary',
  block = true,
  className = '',
  ...rest
}: React.AnchorHTMLAttributes<HTMLAnchorElement> & Pick<BtnProps, 'variant' | 'block'>) {
  return (
    <a
      {...rest}
      className={`flex min-h-[52px] items-center justify-center rounded-xl px-5 text-base font-semibold ${block ? 'w-full' : ''} ${VARIANTS[variant]} ${className}`}
    />
  )
}

export function Chip({ children, tone = 'gray', className = '' }: { children: React.ReactNode; tone?: string; className?: string }) {
  const tones: Record<string, string> = {
    gray: 'bg-gray-100 text-gray-700',
    green: 'bg-green-100 text-green-800',
    amber: 'bg-amber-100 text-amber-800',
    red: 'bg-red-100 text-red-700',
    blue: 'bg-blue-100 text-blue-800',
    purple: 'bg-purple-100 text-purple-800',
  }
  return <span className={`inline-block rounded-full px-2.5 py-1 text-xs font-semibold ${tones[tone] ?? tones.gray} ${className}`}>{children}</span>
}

const STATUS_TONE: Record<ListingStatus, PillTone> = {
  draft: 'muted', live: 'ok', under_offer: 'info', sold: 'done', rented: 'done', paused: 'muted', expired: 'bad',
}
const STATUS_WORD: Record<Exclude<ListingStatus, 'live'>, string> = {
  draft: 'Draft', under_offer: 'Under offer', sold: 'Sold', rented: 'Rented', paused: 'Paused', expired: 'Expired',
}
/** The plain word for a listing's status: On sale / For rent / Under offer / Sold / Rented / Paused / Draft / Expired. */
export function listingStatusWord(status: ListingStatus, transaction?: Transaction | null): string {
  if (status === 'live') return transaction === 'rent' ? 'For rent' : 'On sale'
  return STATUS_WORD[status] ?? status
}
export function StatusChip({ status, transaction }: { status: ListingStatus; transaction?: Transaction | null }) {
  return <StatusPill tone={STATUS_TONE[status] ?? 'muted'}>{listingStatusWord(status, transaction)}</StatusPill>
}

const TEMP_TONE: Record<Temperature, string> = { hot: 'red', warm: 'amber', cold: 'blue' }
export function TempChip({ temperature, score }: { temperature: Temperature; score?: number }) {
  return (
    <Chip tone={TEMP_TONE[temperature]}>
      {t(temperature)}
      {score !== undefined ? ` ${score}` : ''}
    </Chip>
  )
}

const chipCls = (on: boolean) => `min-h-[44px] rounded-full border px-4 text-sm font-semibold disabled:opacity-50 ${on ? 'border-[#0f2340] bg-[#0f2340] text-white' : 'border-gray-300 bg-white text-gray-700'}`

export interface Option<K extends string | number> { key: K; label: string }

/** Pick one, or tap it again for none. */
export function Choice<K extends string | number>({ label, options, value, onChange }: {
  label: string; options: Array<Option<K>>; value: K | null; onChange: (k: K | null) => void
}) {
  return <ChoiceMany label={label} options={options} value={value === null ? [] : [value]} onChange={(ks) => onChange(ks.find((k) => k !== value) ?? null)} />
}

/** Pick any number of them. */
export function ChoiceMany<K extends string | number>({ label, options, value, onChange }: {
  label: string; options: Array<Option<K>>; value: K[]; onChange: (k: K[]) => void
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {options.map((o) => (
        <button key={String(o.key)} type="button" aria-pressed={value.includes(o.key)} className={chipCls(value.includes(o.key))}
          onClick={() => onChange(value.includes(o.key) ? value.filter((k) => k !== o.key) : [...value, o.key])}>{o.label}</button>
      ))}
    </div>
  )
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">
      <p>{message}</p>
      {onRetry && (
        <button type="button" onClick={onRetry} className="mt-2 min-h-[44px] font-semibold underline">
          {t('tryAgain')}
        </button>
      )}
    </div>
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex flex-col items-center gap-3 py-10 text-gray-500" role="status">
      <div className="h-8 w-8 animate-spin rounded-full border-4 border-gray-200 border-t-[#0f2340]" />
      <span className="text-sm">{label ?? t('loading')}</span>
    </div>
  )
}

export const inputCls =
  'w-full min-h-[52px] rounded-xl border border-gray-300 bg-white px-4 text-base text-gray-900 placeholder-gray-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200'

export function Field({
  label,
  error,
  check,
  required,
  children,
  htmlFor,
}: {
  label: string
  error?: string
  check?: boolean
  required?: boolean
  children: React.ReactNode
  htmlFor?: string
}) {
  const flagged = !!error || check
  return (
    <div className={`rounded-xl p-2 ${error ? 'bg-red-50' : check ? 'bg-amber-50' : ''}`} data-flag={error ? 'error' : check ? 'check' : undefined}>
      <label htmlFor={htmlFor} className="mb-1 flex items-center justify-between text-sm font-medium text-gray-700">
        <span>{label}</span>
        {flagged && (
          <span className={`text-xs font-semibold ${error ? 'text-red-600' : 'text-amber-700'}`}>
            {error ? (required ? t('required') : error) : t('pleaseCheck')}
          </span>
        )}
      </label>
      {children}
      {error && !required && <p className="mt-1 text-xs text-red-600">{error}</p>}
    </div>
  )
}

export function PageTitle({ children, action }: { children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <div className="mb-4 flex items-center justify-between gap-3">
      <h1 className="text-2xl font-bold text-gray-900">{children}</h1>
      {action}
    </div>
  )
}

/**
 * Style for a sticky action bar that sits right on top of the tab bar. A sticky element stops at the scroll area's padding, and
 * AppShell's <main> keeps pb-28 (112 px) for the fixed tab bar, which is 61 px tall plus the phone's safe area. So the bar goes
 * 51 px into that padding. `bottom: 60px` (the old value) left a 70 px gap with the form showing through under the button.
 */
export const ABOVE_TAB_BAR: React.CSSProperties = { bottom: 'calc(env(safe-area-inset-bottom, 0px) - 51px)' }
