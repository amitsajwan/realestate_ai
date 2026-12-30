'use client'
import React, { useState } from 'react'
import { copyText } from '@/lib/app/share'
import { Btn } from './ui'

/** Words to paste somewhere else. Studio opens no WhatsApp on the person's own phone (owner, 30 Dec 2026): what it cannot send
 *  from our number is copied. */
export function CopyButton({ text, label, done = 'Copied', primary = false, onCopied, testId }: {
  text: string
  label: string
  done?: string
  primary?: boolean
  onCopied?: () => void
  testId?: string
}) {
  const [copied, setCopied] = useState(false)
  return (
    <Btn variant={primary ? 'primary' : 'secondary'} data-testid={testId} onClick={async () => {
      const ok = await copyText(text)
      setCopied(ok)
      if (ok) onCopied?.()
      setTimeout(() => setCopied(false), 2000)
    }}>
      {copied ? done : label}
    </Btn>
  )
}
