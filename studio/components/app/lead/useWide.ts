'use client'
import { useEffect, useState } from 'react'

const matches = (q: string) => typeof window !== 'undefined' && !!window.matchMedia?.(q)?.matches

/** True while the window is at least `px` wide. For what a screen draws differently, not only how it looks: hiding with CSS would put
 *  every lead on the page twice. */
export function useMinWidth(px: number): boolean {
  const q = `(min-width: ${px}px)`
  const [on, setOn] = useState(() => matches(q))
  useEffect(() => {
    const mq = window.matchMedia?.(q)
    if (!mq) return
    const look = () => setOn(mq.matches)
    look()
    mq.addEventListener?.('change', look)
    return () => mq.removeEventListener?.('change', look)
  }, [q])
  return on
}

/** From 1280 px the lead has room for the chat in its own column beside the rest (each column is then about as wide as a phone). */
export const useWide = () => useMinWidth(1280)
