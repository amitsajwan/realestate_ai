import { cleanOurCheck, cleanTable } from '@/lib/news/data'

// the shapes the newsroom sends (backend newsroom: data stories and our_check), as the news desk reported them on 2026-11-28
describe('the news desk shapes', () => {
  test('a table with {key, label} columns shows the labels and reads cells by key', () => {
    const t = cleanTable({ title: 'From the MahaRERA record', columns: [{ key: 'label', label: 'Fact' }, { key: 'value', label: 'Value' }],
      rows: [{ label: 'Registration number', value: 'PR1260002601001' }, { label: 'Homes', value: 240 }] })
    expect(t).toEqual({ caption: 'From the MahaRERA record', columns: ['Fact', 'Value'],
      rows: [['Registration number', 'PR1260002601001'], ['Homes', '240']] })
  })

  test('our_check by place gives the nearest projects, a drive line and the MahaRERA count', () => {
    const c = cleanOurCheck({
      places: [{ place: 'wagholi', name: 'Wagholi', radius_km: 2, projects: 3, homes: 650,
        nearest: [{ name: 'Green Acres 7', slug: 'green-acres-7', path: '/pune/wagholi/green-acres-7', km: 0.4, homes: 150, possession: '2029-06-30' }],
        drive: { from: 'the Wagholi centre', rows: [{ hub: 'EON IT Park', am: [25, 40], pm: [30, 45], km: 9.1 }] } }],
      maharera: [{ regno: 'P1', on_record: true }, { regno: 'P2', on_record: false }],
      lines: ['3 projects being built within 2 km of the Wagholi centre, 650 homes, on our MahaRERA register.'],
    })!
    expect(c.projects).toEqual([{ name: 'Green Acres 7', slug: 'green-acres-7', path: '/pune/wagholi/green-acres-7', distance_km: 0.4, homes: 150, possession: '2029-06-30' }])
    expect(c.drive_time).toBe('From the Wagholi centre: EON IT Park 25 to 40 min at 9 am (Google, typical traffic).')
    expect(c.maharera).toBe('1 of 2 projects named in the report is on the MahaRERA record.')
    expect(c.lines).toHaveLength(1)
  })
})
