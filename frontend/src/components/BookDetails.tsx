import { useState } from 'react'
import { formatBookTitle } from '../bookTitle'

import type {
  BookResponse,
  BookStatus,
} from '../api/types'

import GenerationPanel from './GenerationPanel'

import type { GenerationControls } from './GenerationPanel'

export function BookStatusBadge({
  status,
}: {
  status: BookStatus
}) {
  return (
    <span
      className="book-status"
    >
      {status}
    </span>
  )
}

export function BookProgress({
  book,
}: {
  book: BookResponse
}) {
  return (
    <div>
      <div className="mb-2 flex justify-between text-xs text-muted">
        <span>
          {book.processed_pages} / {book.total_pages} pages
        </span>

        <span>
          {Math.round(book.progress * 100)}%
        </span>
      </div>

      <progress
        aria-label="Book processing progress"
        value={book.progress}
        max={1}
        className="block h-1.5 w-full"
      />
    </div>
  )
}

interface BookDetailsProps {
  book: BookResponse
  deleteDisabled: boolean
  onDelete: (bookId: string) => void
  generation: GenerationControls
  onOpenReader: () => void
}

export default function BookDetails({
  book,
  deleteDisabled,
  onDelete,
  generation,
  onOpenReader,
}: BookDetailsProps) {
  const [confirmDelete, setConfirmDelete] = useState(false)

  const statistics = [
    {
      label: 'Illustrated',
      value: book.completed_pages,
    },
    {
      label: 'Text-only',
      value: book.skipped_pages,
    },
    {
      label: 'Pending',
      value: book.pending_pages,
    },
    {
      label: 'Failed',
      value: book.failed_pages,
    },
  ]

  function handleDelete() {
    setConfirmDelete(false)
    onDelete(book.book_id)
  }

  return (
    <aside className="book-details">
      <h2 className="book-name" id="selected-book-title" tabIndex={-1}>
        {formatBookTitle(book.source_name)}
      </h2>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <BookStatusBadge status={book.status} />

        <span className="text-sm text-muted">
          {book.total_pages} pages
        </span>
      </div>

      <button type="button" onClick={onOpenReader} className="button button--primary open-reader">
        Open reader →
      </button>

      <div className="mt-6">
        <BookProgress book={book} />
      </div>

      <dl className="book-statistics">
        {statistics.map((statistic) => (
          <div key={statistic.label} className="flex min-w-0 flex-col-reverse">
            <dt className="mt-1 text-xs text-muted">
              {statistic.label}
            </dt>
            <dd className="text-lg font-semibold tabular-nums">
              {statistic.value}
            </dd>
          </div>
        ))}
      </dl>

      {!book.source_available && (
        <p className="notice">
          The source PDF is unavailable. Reupload the
          original PDF to restore it.
        </p>
      )}

      <GenerationPanel
        book={book}
        {...generation}
      />
      <div className="mt-6 border-t border-line pt-5">
        {confirmDelete ? (
          <div className="deletion-confirmation">
            <p className="font-medium">
              Permanently delete this book?
            </p>

            <p className="mt-2 text-xs text-muted">
              The stored PDF, illustrations and processing
              history will be removed.
            </p>

            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={handleDelete}
                disabled={deleteDisabled}
                className="button button--danger"
              >
                Confirm deletion
              </button>

              <button
                type="button"
                onClick={() => setConfirmDelete(false)}
                className="text-action"
              >
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <button
            type="button"
            onClick={() => setConfirmDelete(true)}
            disabled={deleteDisabled}
            className="text-action delete-action"
          >
            Delete book
          </button>
        )}
      </div>
    </aside>
  )
}
