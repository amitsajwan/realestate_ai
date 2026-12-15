import { renderHook, waitFor } from '@testing-library/react'
import { useRole } from '@/components/app/agents/useIsOwner'

jest.mock('@/lib/app/client', () => ({ isFixtureMode: () => false }))
jest.mock('@/lib/app/concierge', () => ({ conciergeApi: { list: async () => [] } }))
jest.mock('@/lib/app/team', () => ({ ...jest.requireActual('@/lib/app/team'), teamApi: { me: () => Promise.reject(new Error('404')) } }))

it('a server from before roles: the owner is whoever may read the concierge list', async () => {
  const { result } = renderHook(() => useRole())
  await waitFor(() => expect(result.current).toBe('admin'))
})
