import { redirect } from 'next/navigation'

/** The Lead board was removed (owner, 30 Dec 2026: "no need we have pipeline"). Old alerts and links shared on WhatsApp still
 *  point here, so they open the Pipeline. */
export default function LeadBoardGone() {
  redirect('/studio/pipeline')
}
