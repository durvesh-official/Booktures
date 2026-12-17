import { useEffect, useState } from 'react'

import { api } from '../api/client'

import type {
  PageResponse,
  PageStatus,
} from '../api/types'


const PAGE_POLL_INTERVAL = 3_000

const pageStatusLabels: Record<PageStatus, string> = {
  pending: 'Pending',
  completed: 'Illustrated',
  skipped: 'Text-only',
  failed: 'Failed',
}

function getErrorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : 'Unable to retrieve the requested content.'
}


type ImageState =
  | { status: 'loading' }
  | { status: 'ready'; url: string }
  | { status: 'error'; message: string }


interface ReaderImageProps {
  path: string
  alt: string
  isPlate: boolean
}


function ReaderImage({
  path,
  alt,
  isPlate,
}: ReaderImageProps) {
  const [state, setState] = useState<ImageState>({
    status: 'loading',
  })

  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    let objectUrl: string | null = null

    api.getImage(path, controller.signal)
      .then((blob) => {
        if (controller.signal.aborted) {
          return
        }

        if (blob.size === 0) {
          throw new Error('The image response is empty.')
        }

        objectUrl = URL.createObjectURL(blob)

        setState({
          status: 'ready',
          url: objectUrl,
        })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setState({
            status: 'error',
            message: getErrorMessage(error),
          })
        }
      })

    return () => {
      controller.abort()

      if (objectUrl) {
        URL.revokeObjectURL(objectUrl)
      }
    }
  }, [path, attempt])

  function retryImage() {
    setState({ status: 'loading' })
    setAttempt((previous) => previous + 1)
  }

  if (state.status === 'loading') {
    return (
      <div
        role="status"
        className="leaf-message"
      >
        Loading image...
      </div>
    )
  }

  if (state.status === 'error') {
    return (
      <div className="leaf-message">
        <p className="leaf-error">
          {state.message}
        </p>

        <button
          type="button"
          onClick={retryImage}
          className="text-action"
        >
          Retry image
        </button>
      </div>
    )
  }

  return (
    <img
      src={state.url}
      alt={alt}
      onLoad={({ currentTarget: image }) => {
        if (isPlate) {
          const ratio = image.naturalWidth / image.naturalHeight
          // Bleed near-folio plates. Keep the full framing of unusually wide or tall artwork.
          image.dataset.bleed = String(ratio >= 0.65 && ratio <= 0.82)
        }
      }}
      onError={() => {
        setState({
          status: 'error',
          message: 'The image could not be displayed.',
        })
      }}
      className="reader-image"
    />
  )
}


interface ImagePanelProps {
  title: string
  path: string | null
  expectedPath: string
  alt: string
  missingMessage: string
  revision: number
}


function ImagePanel({
  title,
  path,
  expectedPath,
  alt,
  missingMessage,
  revision,
}: ImagePanelProps) {
  const validPath = path === expectedPath
  const isPlate = title === 'Illustration'

  return (
    <section aria-label={title} className={`book-leaf ${isPlate ? 'book-leaf--plate' : 'book-leaf--text'}`}>
      <div className="book-face">
        {path && validPath ? (
          <ReaderImage key={`${path}:${revision}`} path={path} alt={alt} isPlate={isPlate} />
        ) : (
          <p className="leaf-message">
            {path && !validPath ? 'Unexpected image URL received from the backend.' : missingMessage}
          </p>
        )}
      </div>
    </section>
  )
}

interface ReaderPageProps {
  bookId: string
  pageNumber: number
  generationActive: boolean
}


interface PageState {
  page: PageResponse | null
  loading: boolean
  error: string | null
}


export default function ReaderPage({
  bookId,
  pageNumber,
  generationActive,
}: ReaderPageProps) {
  const [state, setState] = useState<PageState>({
    page: null,
    loading: true,
    error: null,
  })

  const [revision, setRevision] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    let timer: number | undefined

    function scheduleRefresh() {
      if (!controller.signal.aborted) {
        timer = window.setTimeout(() => {
          void loadPage()
        }, PAGE_POLL_INTERVAL)
      }
    }

    async function loadPage() {
      try {
        const page = await api.getPage(
          bookId,
          pageNumber,
          controller.signal,
        )

        if (controller.signal.aborted) {
          return
        }

        if (
          !page ||
          page.page_number !== pageNumber ||
          !Object.hasOwn(pageStatusLabels, page.status)
        ) {
          throw new Error('Unexpected page metadata response.')
        }

        setState({
          page,
          loading: false,
          error: null,
        })

        const awaitingAssets =
          page.status === 'pending' ||
          page.status === 'failed' ||
          !page.original_url ||
          (
            page.status === 'completed' &&
            !page.illustration_url
          )

        if (generationActive && awaitingAssets) {
          scheduleRefresh()
        }
      } catch (error) {
        if (controller.signal.aborted) {
          return
        }

        setState((previous) => ({
          ...previous,
          loading: false,
          error: getErrorMessage(error),
        }))

        if (generationActive) {
          scheduleRefresh()
        }
      }
    }

    void loadPage()

    return () => {
      controller.abort()

      if (timer !== undefined) {
        window.clearTimeout(timer)
      }
    }
  }, [
    bookId,
    pageNumber,
    generationActive,
    revision,
  ])

  function refreshPage() {
    setState((previous) => ({
      ...previous,
      loading: true,
      error: null,
    }))

    setRevision((previous) => previous + 1)
  }

  const page = state.page

  const basePath =
    `/books/${bookId}/pages/${pageNumber}`

  const illustration = page?.status === 'completed' ? page.illustration_url : null
  const statusLabel = generationActive && page?.status === 'pending'
    ? 'Processing'
    : page && pageStatusLabels[page.status]

  const pageNote = page?.status === 'skipped'
    ? 'This is a text-only page.'
    : page?.status === 'failed'
      ? 'Page processing failed. Resume generation when available.'
      : page?.status === 'pending'
        ? 'An illustration has not been generated for this page yet.'
        : page?.status === 'completed' && !illustration
          ? 'The committed illustration is unavailable.'
          : null

  return (
    <div className="reader-edition">
      {state.error && <p role="alert" className="reader-error">{state.error}</p>}
      {page?.status === 'failed' && page.message && (
        <p className="reader-error">{page.message}</p>
      )}

      <div className={illustration ? 'book-spread book-spread--illustrated' : 'book-spread'}>
        {illustration && (
          <ImagePanel
            title="Illustration"
            path={illustration}
            expectedPath={`${basePath}/illustration`}
            alt={`AI illustration for page ${pageNumber}`}
            missingMessage="The illustration is unavailable."
            revision={revision}
          />
        )}
        <ImagePanel
          title="Original page"
          path={page?.original_url ?? null}
          expectedPath={`${basePath}/original`}
          alt={`Original PDF page ${pageNumber}`}
          missingMessage={
            state.loading && !page
              ? 'Loading original page…'
              : state.error && !page
                ? 'Refresh this page to try again.'
                : 'The original page is unavailable. It will be rendered during PDF preparation.'
          }
          revision={revision}
        />
      </div>

      <div className="edition-caption">
        <div>
          {state.loading && <p role="status">Loading page…</p>}
          {!state.loading && <p>{pageNote ?? statusLabel}</p>}
        </div>
        <button type="button" onClick={refreshPage} disabled={state.loading} className="text-action">
          Refresh page
        </button>
      </div>
    </div>
  )
}
