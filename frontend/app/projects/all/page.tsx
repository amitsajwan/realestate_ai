import React from 'react'
import ProjectsPage, { generateMetadata } from '../page'

// /projects as most visitors and every crawler ask for it, with no filter: the same page, kept. The page itself reads the address's
// filters, so Next draws it again on every visit, ~90 ms of CPU against ~20 for a kept one (2026-12-23, when one robot asked for it
// over and over). proxy.ts serves this at /projects; its own address forwards there.
export const revalidate = 300

export { generateMetadata }

export default function KeptProjectsPage() {
  return <ProjectsPage />
}
