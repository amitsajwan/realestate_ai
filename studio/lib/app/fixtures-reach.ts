/** Demo numbers for the Dashboard. Fixed on purpose: how far leads got is worked out on the server (backend tracking/reach.py) and is
 *  not worked out a second time here. */
import type { Reach } from './types'

export const reachSample = (days: number): Reach => ({
  days,
  steps: [{ stage: 'new', count: 18 }, { stage: 'contacted', count: 14 }, { stage: 'site_visit', count: 8 }, { stage: 'negotiating', count: 4 }, { stage: 'won', count: 1 }],
  sources: [{ source: 'whatsapp', leads: 6, visits: 4, won: 1 }, { source: 'google', leads: 7, visits: 3, won: 0 }, { source: 'referral', leads: 1, visits: 1, won: 0 }, { source: 'instagram', leads: 4, visits: 0, won: 0 }],
  visits: {
    project: [{ name: 'Baner Heights', visits: 4, liked: 3, booked: 1, stopping: 'price' }, { name: 'Riverside Kharadi', visits: 3, liked: 1, booked: 0, stopping: 'location' }],
    source: [{ name: 'whatsapp', visits: 4, liked: 2, booked: 1, stopping: 'price' }, { name: 'google', visits: 3, liked: 2, booked: 0, stopping: 'location' }],
    agent: [{ name: 'Rahul Patil', visits: 5, liked: 3, booked: 1, stopping: 'price' }, { name: 'Sonal Kale', visits: 2, liked: 1, booked: 0, stopping: null }],
  },
})
