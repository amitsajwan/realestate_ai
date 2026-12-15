import { renderHook, waitFor } from '@testing-library/react'
import { useIsOwner, useManagesLeads, useRole } from '@/components/app/agents/useIsOwner'

const mockMe = jest.fn()
jest.mock('@/lib/app/client', () => ({ isFixtureMode: () => false }))
jest.mock('@/lib/app/concierge', () => ({ conciergeApi: { list: () => Promise.reject(new Error('403')) } }))
jest.mock('@/lib/app/team', () => ({ ...jest.requireActual('@/lib/app/team'), teamApi: { me: () => mockMe() } }))

it('reads the role from the server: pre-sales manage leads without being the owner', async () => {
  mockMe.mockResolvedValue({ role: 'presales', can: {}, owner: false })
  const { result } = renderHook(() => [useRole(), useManagesLeads(), useIsOwner()])
  await waitFor(() => expect(result.current[0]).toBe('presales'))
  expect(result.current.slice(1)).toEqual([true, false])
  expect(window.sessionStorage.getItem('app_is_owner')).toBe('presales')
})
