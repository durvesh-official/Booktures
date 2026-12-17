import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import type { BookResponse } from '../api/types'
import { useAppearance } from '../hooks/useAppearance'
import ReaderPage from './ReaderPage'
import ThemeToggle from './ThemeToggle'

interface ReaderProps {
  book: BookResponse
  pageNumber: number
  generationActive: boolean
  tools: ReactNode
  children: ReactNode
  onLibrary: () => void
  onNavigate: (pageNumber: number) => void
}

export default function Reader({
  book,
  pageNumber,
  generationActive,
  tools,
  children,
  onLibrary,
  onNavigate,
}: ReaderProps) {
  const [pageInput, setPageInput] = useState(String(pageNumber))
  const [navigationError, setNavigationError] = useState<string | null>(null)
  const [toolsOpen, setToolsOpen] = useState(false)
  const [focusMode, setFocusMode] = useState(false)
  const { theme, toggleAppearance } = useAppearance()
  const bookStart = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!focusMode) return

    function exitFocus(event: KeyboardEvent) {
      if (event.key === 'Escape') setFocusMode(false)
    }

    window.addEventListener('keydown', exitFocus)
    return () => window.removeEventListener('keydown', exitFocus)
  }, [focusMode])

  function navigate(nextPage: number) {
    if (!Number.isInteger(nextPage) || nextPage < 1 || nextPage > book.total_pages) {
      setNavigationError(`Enter a page number from 1 to ${book.total_pages}.`)
      return
    }

    setNavigationError(null)
    setPageInput(String(nextPage))
    onNavigate(nextPage)

    const start = bookStart.current
    if (start && start.getBoundingClientRect().top < 0) {
      start.scrollIntoView({ block: 'start' })
    }
  }

  function handlePageJump(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    navigate(Number(pageInput))
  }

  return (
    <main className={`reader ${focusMode ? 'reader--focus' : ''}`} data-reader-theme={theme}>
      <header className="reader-bar">
        <button type="button" className="reader-library text-action" onClick={onLibrary}>
          <span aria-hidden="true">← </span>Library
        </button>
        <div className="reader-title">
          <h1 className="book-name">{book.source_name.replace(/\.pdf$/i, '')}</h1>
          <p aria-live="polite">Page {pageNumber} of {book.total_pages}</p>
        </div>
        <div className="reader-actions">
          <button
            type="button"
            className="reader-tools-toggle text-action"
            aria-expanded={toolsOpen}
            aria-controls="reader-tools"
            onClick={() => setToolsOpen((open) => !open)}
          >
            Reading tools <span aria-hidden="true">{toolsOpen ? '−' : '+'}</span>
          </button>
          <button type="button" className="text-action" onClick={() => setFocusMode((focused) => !focused)}>
            {focusMode ? 'Exit focus' : 'Focus mode'}
          </button>
          <ThemeToggle theme={theme} onToggle={toggleAppearance} scope="reader" className="reader-theme-toggle" />
        </div>
      </header>

      <div id="reader-tools" className="reader-tools" hidden={!toolsOpen || focusMode}>
        {tools}
      </div>
      <div className="reader-notices">{children}</div>

      <div className="reader-pagination">
        <nav className="pagination" aria-label="Page navigation">
          <button
            type="button"
            className="folio-button"
            disabled={pageNumber <= 1}
            onClick={() => navigate(pageNumber - 1)}
          >
            <span aria-hidden="true">← </span>Previous
          </button>
          <form onSubmit={handlePageJump} noValidate className="page-jump">
            <input
              aria-label="Page number"
              aria-invalid={navigationError !== null}
              aria-describedby={navigationError ? 'page-error' : undefined}
              type="number"
              min={1}
              max={book.total_pages}
              step={1}
              required
              value={pageInput}
              onChange={(event) => setPageInput(event.target.value)}
            />
            <button type="submit" className="folio-button">Go</button>
          </form>
          <button
            type="button"
            className="folio-button"
            disabled={pageNumber >= book.total_pages}
            onClick={() => navigate(pageNumber + 1)}
          >
            Next<span aria-hidden="true"> →</span>
          </button>
        </nav>

        {navigationError && (
          <p role="alert" className="reader-error" id="page-error">{navigationError}</p>
        )}
      </div>

      <div className="reader-book-start" ref={bookStart}>
        <ReaderPage
          key={`${book.book_id}:${pageNumber}`}
          bookId={book.book_id}
          pageNumber={pageNumber}
          generationActive={generationActive}
        />
      </div>

      <progress
        className="reading-position"
        aria-label="Reading position"
        value={pageNumber}
        max={book.total_pages}
      />
    </main>
  )
}
