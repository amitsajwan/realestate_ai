'use client'
import React from 'react'

/**
 * Says what happened before a change on a lead is saved: a status, a logged call, "Mark done" or removing a wrong call (owner,
 * 5 Dec 2026: one "No answer" tapped by mistake read as "Person called" and "Contacted" on a buyer nobody had called). Nothing is
 * saved on one tap: the note is required, and Save stays off until it has words.
 */
export function NoteConfirm({
  title,
  placeholder = 'What happened? e.g. "Rang twice, switched off"',
  saveLabel = 'Save',
  busy = false,
  error,
  onSave,
  onSaveNext,
  onCancel,
}: {
  title: string
  placeholder?: string
  saveLabel?: string
  busy?: boolean
  error?: string | null
  onSave: (note: string) => void
  /** Save, then open the next lead of the list the person is working through. */
  onSaveNext?: (note: string) => void
  onCancel: () => void
}) {
  const [note, setNote] = React.useState('')
  const ready = note.trim().length > 0
  return (
    <form
      aria-label={title}
      className="space-y-2 rounded-2xl border-2 border-[#0f2340] bg-white p-3"
      onSubmit={(e) => {
        e.preventDefault()
        if (ready && !busy) onSave(note.trim())
      }}
    >
      <p className="font-semibold text-gray-900">{title}</p>
      <textarea
        aria-label="Note"
        autoFocus
        maxLength={300}
        className="min-h-[72px] w-full rounded-xl border border-gray-300 px-3 py-2 text-sm"
        placeholder={placeholder}
        value={note}
        onChange={(e) => setNote(e.target.value)}
      />
      {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
      <div className="grid grid-cols-2 gap-2">
        <button type="button" onClick={onCancel} className="min-h-[44px] rounded-xl border border-gray-300 bg-white text-sm font-semibold text-gray-700">
          Cancel
        </button>
        <button type="submit" disabled={!ready || busy}
          className="min-h-[44px] rounded-xl bg-[#0f2340] text-sm font-semibold text-white disabled:bg-gray-300">
          {busy ? 'Saving...' : saveLabel}
        </button>
        {onSaveNext && (
          <button type="button" disabled={!ready || busy} onClick={() => onSaveNext(note.trim())}
            className="col-span-2 min-h-[44px] rounded-xl border border-[#0f2340] bg-white text-sm font-semibold text-[#0f2340] disabled:border-gray-300 disabled:text-gray-400">
            {saveLabel} and next lead →
          </button>
        )}
      </div>
    </form>
  )
}
