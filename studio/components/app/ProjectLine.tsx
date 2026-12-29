import React from 'react'
import { expectedPrice, shownUrl, useLabel, type ProjectLink } from '@/lib/app/projectLink'

/** The project a lead is about: its name, the expected price range, and the page's full address as a link. A plain <a>: the
 *  project page is the public site's, not Studio's (CLAUDE.md rule 10). */
export function ProjectLine({ project, bhk, className = '', compact = false }: { /** On a card, which is a link of its own. The address is still shown whole. */ compact?: boolean; project?: ProjectLink | null; bhk?: string | number | null; className?: string }) {
  if (!project) return null
  const price = expectedPrice(project.price, bhk)
  const sells = useLabel(project)
  return (
    <div className={`min-w-0 space-y-0.5 text-sm ${className}`}>
      {(project.name || price || sells) && (
        <p className={`text-gray-900 ${compact ? 'line-clamp-2' : ''}`}>
          {project.name && <span className="font-semibold">{project.name}</span>}
          {sells && <span className="font-medium text-amber-800">{project.name ? ' · ' : ''}{sells}</span>}
          {(project.name || sells) && price && ' · '}
          {price && <span className="font-medium text-emerald-800">{compact ? price.replace(/^Expected /, '') : price}</span>}
        </p>
      )}
      <a href={project.url} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()}
        className={`block text-xs text-blue-700 underline ${compact ? 'relative z-10 !min-h-[24px] break-words py-0.5' : 'break-all'}`}>{shownUrl(project.url)}</a>
    </div>
  )
}
