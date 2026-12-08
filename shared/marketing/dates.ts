const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']

/** Formats a source date without timezone conversion; the exact ISO day is used in UI and sitemap metadata. */
export function contentDateLabel(iso: string | null | undefined): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '')
  if (!match) return ''
  const [, year, month, day] = match
  const monthNumber = Number(month)
  const dayNumber = Number(day)
  if (monthNumber < 1 || monthNumber > 12 || dayNumber < 1 || dayNumber > 31) return ''
  const date = new Date(Date.UTC(Number(year), monthNumber - 1, dayNumber))
  if (date.getUTCFullYear() !== Number(year) || date.getUTCMonth() !== monthNumber - 1 || date.getUTCDate() !== dayNumber) return ''
  return `${dayNumber} ${MONTHS[monthNumber - 1]} ${year}`
}
