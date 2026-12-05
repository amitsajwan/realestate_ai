import React from 'react'
import { expectedPrice, shownUrl, type ProjectLink } from '@/lib/app/projectLink'

/** The project a lead is about: its name, the expected price range, and the page's full address as a link. A plain <a>: the
 *  project page is the public site's, not Studio's (CLAUDE.md rule 10). */
export function ProjectLine({ project, bhk, className = '' }: { project?: ProjectLink | null; bhk?: string | number | null; className?: string }) {
  if (!project) return null
  const price = expectedPrice(project.price, bhk)
  return (
    <div className={`min-w-0 space-y-0.5 text-sm ${className}`}>
      {(project.name || price) && (
        <p className="text-gray-900">
          {project.name && <span className="font-semibold">{project.name}</span>}
          {project.name && price && ' · '}
          {price && <span className="font-medium text-emerald-800">{price}</span>}
        </p>
      )}
      <a href={project.url} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()}
        className="block break-all text-xs text-blue-700 underline">{shownUrl(project.url)}</a>
    </div>
  )
}
