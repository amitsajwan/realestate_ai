/** What a buyer is told about their number, beside every box that asks for it (owner 2026-12-27: "we need confidence of website
 *  visitor that their phone number will not be shared and we will not call them unless asked"). One sentence for every form, so the
 *  promise cannot drift; Studio's lead page reminds whoever works a lead who did not ask for a call. */
export const numberPromise = (who: string): string =>
  `${who} replies on WhatsApp and calls only if you ask for a call or a site visit. We never share your number without your OK.`
