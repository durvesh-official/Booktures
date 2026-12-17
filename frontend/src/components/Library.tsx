import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'

import { useGenerationJob } from '../hooks/useGenerationJob'

import type {
  ChangeEvent,
  FormEvent,
} from 'react'

import { api } from '../api/client'
import { formatBookTitle } from '../bookTitle'

import type { BookResponse } from '../api/types'

import BookDetails, {
  BookProgress,
  BookStatusBadge,
} from './BookDetails'

import Reader from './Reader'

import WorkspaceShell from './WorkspaceShell'
import GenerationPanel, { GenerationProgress } from './GenerationPanel'

const MAX_UPLOAD_BYTES = 50 * 1024 * 1024
const bindingCloths = ['wine', 'indigo', 'olive', 'ochre', 'slate', 'plum']

type LoadState =
  | { status: 'loading' }
  | { status: 'ready' }
  | { status: 'error'; message: string }

type Notice = {
  kind: 'success' | 'info' | 'error'
  message: string
}

type Action = 'upload' | 'delete' | 'generate' | null

function getErrorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : 'An unexpected error occurred.'
}

export default function Library() {
  const [books, setBooks] = useState<BookResponse[]>([])

  const [selectedBookId, setSelectedBookId] =
    useState<string | null>(null)

  const [view, setView] =
    useState<'library' | 'reader'>('library')

  const [readingPositions, setReadingPositions] =
    useState<Record<string, number>>({})
  const [lastReadBookId, setLastReadBookId] = useState<string | null>(null)

  const [load, setLoad] = useState<LoadState>({
    status: 'loading',
  })

  const [revision, setRevision] = useState(0)

  const [file, setFile] = useState<File | null>(null)

  const [notice, setNotice] = useState<Notice | null>(null)

  const [action, setAction] = useState<Action>(null)

  const fileInput = useRef<HTMLInputElement>(null)

  const actionLock = useRef(false)
  const libraryScroll = useRef(0)

  useEffect(() => {
    const controller = new AbortController()

    api.listBooks(controller.signal)
      .then((data) => {
        if (controller.signal.aborted) {
          return
        }

        if (!Array.isArray(data)) {
          throw new Error('Invalid library response.')
        }

        setBooks(data)

        setSelectedBookId((previous) =>
          data.some((book) => book.book_id === previous)
            ? previous
            : null
        )

        setLoad({ status: 'ready' })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setLoad({
            status: 'error',
            message: getErrorMessage(error),
          })
        }
      })

    return () => controller.abort()
  }, [revision])

  const selectedBook = books.find(
    (book) => book.book_id === selectedBookId
  )
  const resumeBook = books.find((book) => book.book_id === lastReadBookId)
  const resumePage = resumeBook ? Math.min(readingPositions[resumeBook.book_id] ?? 0, resumeBook.total_pages) : 0

  const refreshLibrary = useCallback(() => {
    setLoad({ status: 'loading' })
    setRevision((previous) => previous + 1)
  }, [])

  const updateBook = useCallback((updated: BookResponse) => {
    setBooks((previous) =>
      previous.map((book) =>
        book.book_id === updated.book_id
          ? updated
          : book
      )
    )
  }, [])

  const generation = useGenerationJob(
    books,
    updateBook,
    refreshLibrary,
  )

  const activeBook = books.find(
    (book) => book.book_id === generation.activeBookId
  )

  const busy =
    action !== null || load.status === 'loading'

  const mutationsBlocked =
    busy ||
    load.status !== 'ready' ||
    generation.activeBookId !== null

  function chooseBookFile() {
    if (!mutationsBlocked) fileInput.current?.click()
  }

  function clearSelectedFile() {
    setFile(null)
    if (fileInput.current) fileInput.current.value = ''
  }

  function handleFileChange(
    event: ChangeEvent<HTMLInputElement>
  ) {
    const selectedFile = event.target.files?.[0] ?? null

    setNotice(null)
    setFile(null)

    if (!selectedFile) {
      return
    }

    let validationError: string | null = null

    if (!selectedFile.name.toLowerCase().endsWith('.pdf')) {
      validationError = 'Only PDF files are supported.'
    } else if (selectedFile.size === 0) {
      validationError = 'The selected file is empty.'
    } else if (selectedFile.size > MAX_UPLOAD_BYTES) {
      validationError = 'The PDF exceeds the 50 MiB upload limit.'
    }

    if (validationError) {
      setNotice({
        kind: 'error',
        message: validationError,
      })

      event.target.value = ''
      return
    }

    setFile(selectedFile)
  }

  async function handleUpload(
    event: FormEvent<HTMLFormElement>
  ) {
    event.preventDefault()

    if (!file || mutationsBlocked || actionLock.current) {
      return
    }

    actionLock.current = true

    setAction('upload')
    setNotice(null)

    try {
      const uploaded = await api.uploadBook(file)

      setBooks((previous) => [
        uploaded,
        ...previous.filter(
          (book) => book.book_id !== uploaded.book_id
        ),
      ])

      setSelectedBookId(uploaded.book_id)

      setNotice({
        kind: uploaded.duplicate ? 'info' : 'success',

        message: uploaded.duplicate
          ? 'This PDF already exists in your library.'
          : 'PDF uploaded successfully.',
      })

      clearSelectedFile()
    } catch (error) {
      setNotice({
        kind: 'error',
        message: getErrorMessage(error),
      })
    } finally {
      refreshLibrary()
      setAction(null)
      actionLock.current = false
    }
  }

  async function handleDelete(bookId: string) {
    if (mutationsBlocked || actionLock.current) {
      return
    }

    actionLock.current = true

    setAction('delete')
    setNotice(null)

    try {
      await api.deleteBook(bookId)

      setBooks((previous) =>
        previous.filter((book) => book.book_id !== bookId)
      )

      setSelectedBookId((previous) =>
        previous === bookId ? null : previous
      )
      setLastReadBookId((previous) => previous === bookId ? null : previous)
      setReadingPositions((previous) => {
        const positions = { ...previous }
        delete positions[bookId]
        return positions
      })

      setNotice({
        kind: 'success',
        message: 'Book deleted successfully.',
      })
    } catch (error) {
      setNotice({
        kind: 'error',
        message: getErrorMessage(error),
      })
    } finally {
      refreshLibrary()
      setAction(null)
      actionLock.current = false
    }
  }

  async function handleGenerate(bookId: string) {
    const book = books.find(
      (item) => item.book_id === bookId
    )

    if (
      !book ||
      !book.source_available ||
      !book.can_resume ||
      book.is_complete ||
      mutationsBlocked ||
      actionLock.current
    ) {
      return
    }

    actionLock.current = true

    setAction('generate')
    setNotice(null)

    try {
      const job = await api.generateBook(bookId)

      generation.trackJob(job)
    } catch (error) {
      setNotice({
        kind: 'error',
        message: getErrorMessage(error),
      })
    } finally {
      refreshLibrary()
      setAction(null)
      actionLock.current = false
    }
  }

  function openReader(bookId: string) {
    if (view === 'library') libraryScroll.current = document.documentElement.scrollTop
    if (readingPositions[bookId] !== undefined) setLastReadBookId(bookId)
    setFile(null)
    setSelectedBookId(bookId)
    setView('reader')
  }

  function selectBook(bookId: string) {
    setSelectedBookId(bookId)
    if (window.matchMedia('(max-width: 880px)').matches) {
      requestAnimationFrame(() => document.getElementById('selected-book-title')?.focus())
    }
  }

  const readerVisible = view === 'reader' && selectedBook !== undefined

  useLayoutEffect(() => {
    document.documentElement.scrollTop = readerVisible ? 0 : libraryScroll.current
  }, [readerVisible])

  const generationControls = {
    job: generation.job,
    activeBookId: generation.activeBookId,
    disabled: mutationsBlocked,
    submitting: action === 'generate',
    onGenerate: handleGenerate,
  }

  const failedJob = generation.job?.status === 'failed' ? generation.job : null
  const failedBook = failedJob && books.find((book) => book.book_id === failedJob.book_id)

  const messages = (
    <>
      {notice && (
        <div
          role={notice.kind === 'error' ? 'alert' : 'status'}
          className={`notice notice--${notice.kind}`}
        >
          {notice.message}
        </div>
      )}

      {failedJob && failedBook && !failedBook.is_complete && (
        <p role="alert" className="notice notice--error">
          Generation failed for {failedBook.source_name}.{' '}
          {failedJob.error ?? 'Generation did not complete.'}
        </p>
      )}

      {generation.pollingError && (
        <p role="status" className="notice">
          {generation.pollingError}
        </p>
      )}

      {load.status === 'error' && (
        <div role="alert" className="notice notice--error">
          {load.message}
          {readerVisible && (
            <button type="button" onClick={refreshLibrary} className="text-action notice-action">
              Retry library connection
            </button>
          )}
        </div>
      )}
    </>
  )

  if (readerVisible) {
    const bookId = selectedBook.book_id
    const pageNumber = Math.min(readingPositions[bookId] ?? 1, selectedBook.total_pages)

    return (
      <Reader
        key={bookId}
        book={selectedBook}
        pageNumber={pageNumber}
        generationActive={generation.activeBookId === bookId}
        onLibrary={() => setView('library')}
        onNavigate={(nextPage) => {
          setReadingPositions((previous) => ({ ...previous, [bookId]: nextPage }))
          setLastReadBookId(bookId)
        }}
        tools={
          <>
            <h2>Reading tools</h2>
            <div className="reader-book-list" aria-label="Switch book">
              {books.map((book) => (
                <button
                  key={book.book_id}
                  type="button"
                  aria-pressed={book.book_id === bookId}
                  disabled={action !== null}
                  onClick={() => openReader(book.book_id)}
                  className="text-action book-name"
                >
                  {book.source_name}
                </button>
              ))}
            </div>
            <BookProgress book={selectedBook} />
            {generation.activeBookId !== bookId && (
              <GenerationPanel book={selectedBook} {...generationControls} />
            )}
          </>
        }
      >
        {activeBook && (
          <GenerationProgress book={activeBook} job={generation.job} compact />
        )}
        {messages}
      </Reader>
    )
  }

  return (
    <WorkspaceShell onAddBook={chooseBookFile} addDisabled={mutationsBlocked}>
      <main className="library-main">
        <input
          ref={fileInput}
          hidden
          type="file"
          accept=".pdf,application/pdf"
          aria-label="Add a book"
          onChange={handleFileChange}
          disabled={mutationsBlocked}
        />

        <div className="collection-heading">
          <div>
            <h1 id="collection-title">Your library</h1>
            <p className="small">{books.length} {books.length === 1 ? 'book' : 'books'}</p>
          </div>
          <button
            type="button"
            className="text-action"
            onClick={() => {
              setNotice(null)
              refreshLibrary()
            }}
            disabled={busy}
          >
            Refresh library
          </button>
        </div>

        {file && (
          <form onSubmit={handleUpload} className="upload-review" aria-label="Confirm book upload">
            <p className="upload-filename">{file.name}</p>
            <div className="upload-actions">
              <button type="button" className="text-action" onClick={clearSelectedFile} disabled={action === 'upload'}>
                Cancel upload
              </button>
              <button type="submit" className="button button--primary" disabled={mutationsBlocked}>
                {action === 'upload' ? 'Uploading…' : 'Upload PDF'}
              </button>
            </div>
          </form>
        )}

        {messages}
        {generation.activeBookId && (
          <p className="notice">
            Generating illustrations for {activeBook?.source_name ?? 'another book'}.
            Upload and deletion are paused.
          </p>
        )}

        {action === 'delete' && <p role="status" className="notice">Deleting book…</p>}

        {resumeBook && resumePage > 0 && (
          <section className="continue-reading" aria-labelledby="continue-title">
            <h2 id="continue-title">Continue reading</h2>
            <p className="continue-book">{formatBookTitle(resumeBook.source_name)}</p>
            <p className="small">Page {resumePage} of {resumeBook.total_pages}</p>
            <button type="button" className="text-action" onClick={() => openReader(resumeBook.book_id)} disabled={action !== null}>
              Resume reading <span aria-hidden="true">→</span>
            </button>
          </section>
        )}

        <div className="collection">
          <div className={selectedBook ? 'collection-layout collection-layout--selected' : 'collection-layout'}>
            <section aria-label="Bookshelf" className="bookshelf">
              {books.length === 0 && load.status === 'loading' && <p role="status">Loading library…</p>}
              {books.length === 0 && load.status === 'ready' && (
                <div className="empty-collection">
                  <h2>Your library is empty</h2>
                  <p>Add a PDF up to 50 MiB and 300 pages.</p>
                  <button type="button" className="text-action" onClick={chooseBookFile} disabled={mutationsBlocked}>
                    Add your first book <span aria-hidden="true">→</span>
                  </button>
                </div>
              )}
              {books.length > 0 && (
                <ul className="book-list">
                  {books.map((book) => {
                    const selected = book.book_id === selectedBookId
                    const title = formatBookTitle(book.source_name)
                    const colorIndex = (book.book_id.charCodeAt(0) + book.book_id.charCodeAt(book.book_id.length - 1)) % bindingCloths.length

                    return (
                      <li key={book.book_id}>
                        <button
                          type="button"
                          aria-label={book.source_name}
                          aria-describedby={`binding-caption-${book.book_id}`}
                          aria-pressed={selected}
                          disabled={action !== null}
                          className="collection-book"
                          onClick={() => selectBook(book.book_id)}
                        >
                          <span className="book-binding" data-cloth={bindingCloths[colorIndex]} aria-hidden="true">
                            <span className="book-volume">
                              <span className="book-head" />
                              <span className="book-cover"><span>{title}</span></span>
                            </span>
                          </span>
                          <span className="book-caption" id={`binding-caption-${book.book_id}`}>
                            <span className="small">
                              {book.total_pages} {book.total_pages === 1 ? 'page' : 'pages'}
                              {' · '}
                              {generation.activeBookId === book.book_id ? 'Generating' : <BookStatusBadge status={book.status} />}
                            </span>
                          </span>
                        </button>
                      </li>
                    )
                  })}
                </ul>
              )}
            </section>

            {selectedBook && (
              <BookDetails
                key={selectedBook.book_id}
                book={selectedBook}
                deleteDisabled={mutationsBlocked}
                onDelete={handleDelete}
                onOpenReader={() => openReader(selectedBook.book_id)}
                generation={generationControls}
              />
            )}
          </div>
        </div>
      </main>
    </WorkspaceShell>
  )
}
