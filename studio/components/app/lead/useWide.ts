'use client'
import { useEffect, useState } from 'react'

/** From 1280 px the lead page has room for the chat in its own column beside the rest, with the leads list still on its left
 *  (each column is then about as wide as a phone). */
export const WIDE = '(min-width: 1280px)'

const now = () => typeof window !== 'undefined' && !!window.matchMedia?.(WIDE)?.matches

export function useWide(): boolean {
  const [wide, setWide] = useState(now)
  useEffect(() => {
    const mq = window.matchMedia?.(WIDE)
    if (!mq) return
    const on = () => setWide(mq.matches)
    on()
    mq.addEventListener?.('change', on)
    return () => mq.removeEventListener?.('change', on)
  }, [])
  return wide
}
