/**
 * The address bar for tests of screens that read the address: `next/navigation` answered from one place, so a push, a replace or a
 * tapped link re-renders the screen as it would in the app.
 *
 *   jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)
 */
import { act } from '@testing-library/react'
import { useMemo, useSyncExternalStore } from 'react'

let at = '/studio'
const watching = new Set<() => void>()
const useAt = () => useSyncExternalStore((f) => { watching.add(f); return () => { watching.delete(f) } }, () => at, () => at)

function move(to: string) {
  at = to
  window.history.replaceState(null, '', to)
  watching.forEach((f) => f())
}
const router = { push: jest.fn(move), replace: jest.fn(move), prefetch: jest.fn(), back: jest.fn(), forward: jest.fn(), refresh: jest.fn() }

export const navigation = {
  useRouter: () => router,
  usePathname: () => useAt().split('?')[0],
  useSearchParams: () => { const q = useAt().split('?')[1] ?? ''; return useMemo(() => new URLSearchParams(q), [q]) },
  useParams: () => { const id = /^\/studio\/leads\/([^/?]+)/.exec(useAt())?.[1]; return id ? { id } : {} },
}

export const nav = {
  router,
  /** Where the app is now. */
  get at() { return at },
  go: (to: string) => act(() => move(to)),
  /** Tap a link: jsdom does not open addresses. */
  follow: (link: HTMLElement) => act(() => move(link.getAttribute('href') ?? '')),
  reset(to: string) {
    at = to
    window.history.replaceState(null, '', to)
    Object.values(router).forEach((f) => f.mockClear())
  },
}

/** A window this many px wide, until the returned function is called. */
export function windowOf(px: number): () => void {
  const was = window.matchMedia
  window.matchMedia = ((q: string) => ({ matches: px >= Number(/min-width: (\d+)px/.exec(q)?.[1] ?? Infinity), addEventListener: () => undefined, removeEventListener: () => undefined })) as unknown as typeof window.matchMedia
  return () => { window.matchMedia = was }
}
