'use client'
import React from 'react'
import { t } from '@shared/strings'
import { CopyButton } from './CopyButton'

/** Copy the link, alone or with its message. `onShare` hears either one (home's setup list ticks "Share your website" with it). */
export function ShareBar({ url, message, onShare }: { url: string; message: string; onShare?: () => void }) {
  return (
    <div className="space-y-3">
      <CopyButton primary text={`${message} ${url}`} label="Copy message and link" done={t('copied')} onCopied={onShare} />
      <CopyButton text={url} label={t('copyLink')} done={t('copied')} onCopied={onShare} />
    </div>
  )
}
