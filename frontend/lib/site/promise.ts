import { BRAND_NAME } from '@/lib/brand'
import { contactName, contactNameStart } from '@/lib/site/strings'

/** What a buyer is told about their number, beside every box that asks for it (owner 2026-12-27: "we need confidence of website
 *  visitor that their phone number will not be shared and we will not call them unless asked"). One sentence for every form, so the
 *  promise cannot drift; Studio's lead page reminds whoever works a lead who did not ask for a call. */
export const numberPromise = (who: string): string => {
  // our own team's line names the consultant who takes the enquiry up (owner 2026-12-29); an agent is named as they are
  const by = who === contactNameStart(BRAND_NAME) ? `A property consultant from ${contactName(BRAND_NAME)} replies on WhatsApp, and` : `${who} replies on WhatsApp and`
  return `${by} calls only if you ask for a call or a site visit. We never share your number without your OK.`
}
