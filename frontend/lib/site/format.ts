/** Moved to shared/site/format.ts (used by the site and Studio); this path keeps the site's imports working. */
export * from '@shared/site/format'

// the legal tail of a company's name, which a title can do without ("Kumar Properties and Promoters Private Limited")
const LEGAL_TAIL = /[\s,]+(private limited|pvt\.? ?ltd\.?|limited|ltd\.?|llp|l\.l\.p\.?|pvt\.?)$/i

/** A company's name as a title says it: in normal case, without "Private Limited", "Pvt. Ltd." or "LLP" at the end. */
export function shortCompanyName(name: string): string {
  let t = name.trim()
  for (let i = 0; i < 2 && LEGAL_TAIL.test(t); i++) t = t.replace(LEGAL_TAIL, '').trim()
  return t || name.trim()
}
