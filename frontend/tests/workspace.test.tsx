// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import Library from '../src/components/Library'
import { book, bookId, deferred, job, jobId, otherBookId, page } from './fixtures'
import type { BookResponse } from '../src/api/types'

const fetcher = vi.hoisted(() => vi.fn<typeof fetch>())
vi.mock('../src/api/client', async (importOriginal) => {
  const module = await importOriginal<typeof import('../src/api/client')>()
  return { ...module, api: module.createApiClient(fetcher) }
})

type Handler = (method: string, path: string, request?: RequestInit) => Response | Promise<Response>
const secondBook = book({ book_id: otherBookId, source_name: 'Bridge.pdf' })
const png = () => new Response('image body', { headers: { 'Content-Type': 'image/png' } })
const problem = (detail: string, status: number) => Response.json({ detail }, { status })
const button = (name: string | RegExp) => screen.getByRole('button', { name }) as HTMLButtonElement
const fileInput = () => screen.getByLabelText('Add a book') as HTMLInputElement
const choose = (file: File) => fireEvent.change(fileInput(), { target: { files: [file] } })
const requested = (path: string, method = 'GET') => fetcher.mock.calls.filter(([input, init]) =>
  input === `/api${path}` && (init?.method ?? 'GET') === method,
).length

function serve(handler: Handler) {
  fetcher.mockImplementation(async (input, request) => {
    const path = String(input)
    if (!path.startsWith('/api/')) throw new Error(`Unexpected outbound request ${path}`)
    return handler(request?.method ?? 'GET', path.slice(4), request)
  })
}

async function advance(ms = 0) {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms) })
}

beforeEach(() => {
  fetcher.mockReset()
  vi.stubGlobal('matchMedia', () => ({ matches: true }))
  vi.stubGlobal('URL', class extends URL {
    static createObjectURL = vi.fn(() => `blob:image-${this.createObjectURL.mock.calls.length}`)
    static revokeObjectURL = vi.fn()
  })
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

describe('library', () => {
  it('uses readable filename spacing on the binding while keeping the original accessible name', async () => {
    serve((_method, path) => path === '/books'
      ? Response.json([book({ source_name: 'booktures_sample.pdf' })])
      : new Response(null, { status: 404 }))
    render(<Library />)
    const binding = await screen.findByRole('button', { name: 'booktures_sample.pdf' })
    expect(within(binding).getByText('booktures sample')).toBeTruthy()
    fireEvent.click(binding)
    expect(screen.getByRole('heading', { name: 'booktures sample' })).toBeTruthy()
  })

  it('validates PDFs and selects an existing book when a duplicate is uploaded', async () => {
    let catalogue: BookResponse[] = []
    let uploads = 0
    serve((method, path) => {
      if (path === '/books') return Response.json(catalogue)
      if (method === 'POST' && path === '/books/upload') {
        catalogue = [book()]
        const duplicate = uploads++ > 0
        return Response.json({ ...catalogue[0], duplicate }, { status: duplicate ? 200 : 201 })
      }
      return problem('Unexpected request', 500)
    })
    render(<Library />)
    await screen.findByText('Your library is empty')
    choose(new File(['bad'], 'rain.txt'))
    expect(screen.getByRole('alert').textContent).toContain('Only PDF files')
    choose(new File([], 'rain.pdf'))
    expect(screen.getByRole('alert').textContent).toContain('empty')
    const oversized = new File(['large'], 'rain.pdf')
    Object.defineProperty(oversized, 'size', { value: 50 * 1024 * 1024 + 1 })
    choose(oversized)
    expect(screen.getByRole('alert').textContent).toContain('50 MiB')
    expect(screen.queryByRole('button', { name: 'Upload PDF' })).toBeNull()
    expect(uploads).toBe(0)

    const valid = new File(['%PDF'], 'Rain.PDF')
    choose(valid)
    fireEvent.click(button('Upload PDF'))
    await screen.findByText('PDF uploaded successfully.')
    await waitFor(() => expect(fileInput().disabled).toBe(false))
    choose(valid)
    fireEvent.click(button('Upload PDF'))
    await screen.findByText('This PDF already exists in your library.')
    expect(within(screen.getByRole('region', { name: 'Bookshelf' })).getAllByRole('button')).toHaveLength(1)
    expect(button(/Rain.pdf/).getAttribute('aria-pressed')).toBe('true')
  })

  it('requires confirmation for each selected book, refreshes failed mutations, and removes a deleted book', async () => {
    let catalogue = [book(), secondBook]
    let deletes = 0
    serve((method, path) => {
      if (path === '/books') return Response.json(catalogue)
      if (method === 'DELETE' && path === `/books/${otherBookId}`) {
        if (++deletes === 1) return problem('Another storage operation is in progress', 409)
        catalogue = [book()]
        return new Response(null, { status: 204 })
      }
      return problem('Unexpected request', 500)
    })
    render(<Library />)
    fireEvent.click(await screen.findByRole('button', { name: /Rain.pdf/ }))
    fireEvent.click(button('Delete book'))
    fireEvent.click(button('Cancel'))
    expect(deletes).toBe(0)
    fireEvent.click(button('Delete book'))
    fireEvent.click(button(/Bridge.pdf/))
    expect(screen.queryByRole('button', { name: 'Confirm deletion' })).toBeNull()
    fireEvent.click(button('Delete book'))
    fireEvent.click(button('Confirm deletion'))
    await screen.findByText('Another storage operation is in progress')
    await waitFor(() => expect(button('Delete book').disabled).toBe(false))
    expect(requested('/books')).toBe(2)
    fireEvent.click(button('Delete book'))
    fireEvent.click(button('Confirm deletion'))
    await screen.findByText('Book deleted successfully.')
    expect(screen.queryByRole('button', { name: /Bridge.pdf/ })).toBeNull()
  })

  it('recovers from a failed catalogue load and clears a pending upload when entering the reader', async () => {
    let connected = false
    serve((_method, path) => {
      if (path === '/books') return connected ? Response.json([book()]) : problem('Backend unavailable', 503)
      if (path === `/books/${bookId}/pages/1`) return Response.json(page(bookId, 1, 'pending'))
      return problem('Unexpected request', 500)
    })
    render(<Library />)
    await screen.findByRole('alert')
    expect(fileInput().disabled).toBe(true)
    connected = true
    fireEvent.click(button('Refresh library'))
    fireEvent.click(await screen.findByRole('button', { name: /Rain.pdf/ }))
    choose(new File(['%PDF'], 'Other.pdf'))
    expect(button('Upload PDF').disabled).toBe(false)
    fireEvent.click(button(/Open reader/))
    await screen.findByText('Page 1 of 5')
    fireEvent.click(button('Library'))
    expect(screen.queryByRole('button', { name: 'Upload PDF' })).toBeNull()
  })
})

describe('generation management', () => {
  it('submits once, reports queue and running progress, keeps failures visible in the reader, and resumes', async () => {
    vi.useFakeTimers()
    let currentBook = book()
    let currentJob = job()
    let submission = deferred<Response>()
    const generationPath = `/books/${bookId}/generate`
    const jobPath = `/jobs/${jobId}`
    serve((method, path) => {
      if (path === generationPath && method === 'POST') return submission.promise
      if (path === '/books') return Response.json([currentBook, secondBook])
      if (path === `/books/${bookId}`) return Response.json(currentBook)
      if (path.startsWith('/jobs/')) return Response.json(currentJob)
      if (path === `/books/${bookId}/pages/1`) return Response.json(page(bookId, 1, 'skipped'))
      if (path.endsWith('/original')) return png()
      return problem('Unexpected request', 500)
    })
    render(<Library />)
    await advance()
    fireEvent.click(button(/Rain.pdf/))
    expect(requested(generationPath, 'POST')).toBe(0)
    const start = button('Start generation')
    act(() => {
      start.click()
      start.click()
    })
    expect(requested(generationPath, 'POST')).toBe(1)
    currentBook = book({ active_job_id: jobId, can_resume: false })
    submission.resolve(Response.json(currentJob, { status: 202 }))
    await advance()
    expect(screen.getByText('Generation queued')).toBeTruthy()
    expect(fileInput().disabled).toBe(true)
    expect(button('Delete book').disabled).toBe(true)
    fireEvent.click(button(/Bridge.pdf/))
    expect(button('Start generation').disabled).toBe(true)
    fireEvent.click(button(/Rain.pdf/))
    fireEvent.click(button(/Open reader/))
    currentJob = job({ status: 'running', stage: 'illustration', current_page: 2, processed_pages: 1, progress: 0.2 })
    await advance(2000)
    expect(screen.getByText('Generating illustration · Processing page 2 of 5')).toBeTruthy()
    expect((screen.getByRole('progressbar', { name: 'Generation progress' }) as HTMLProgressElement).value).toBe(0.2)
    expect(screen.getByRole('img', { name: 'Original PDF page 1' })).toBeTruthy()

    currentJob = job({ status: 'failed', error: 'Simulated failure' })
    currentBook = book({ status: 'failed', processed_pages: 1, skipped_pages: 1, progress: 0.2, failed_pages: 1 })
    await advance(2000)
    expect(screen.getByRole('alert').textContent).toContain('Simulated failure')
    const pollsAtFailure = requested(jobPath)
    await advance(10_000)
    expect(requested(jobPath)).toBe(pollsAtFailure)
    fireEvent.click(button(/Reading tools/))
    expect(button('Resume generation').disabled).toBe(false)

    const resumedId = '403f8de8-7da8-4060-a974-564bf4900035'
    currentJob = job({ job_id: resumedId })
    currentBook = { ...currentBook, active_job_id: resumedId, can_resume: false }
    submission = deferred<Response>()
    fireEvent.click(button('Resume generation'))
    submission.resolve(Response.json(currentJob, { status: 202 }))
    await advance()
    currentJob = job({ job_id: resumedId, status: 'completed', processed_pages: 5, progress: 1 })
    currentBook = book({ status: 'completed', processed_pages: 5, completed_pages: 3, skipped_pages: 2, progress: 1, is_complete: true, can_resume: false })
    await advance(2000)
    await advance(10_000)
    expect(requested(generationPath, 'POST')).toBe(2)
    expect(requested(`/jobs/${resumedId}`)).toBe(2)
    expect(screen.getByText('All pages have been processed successfully.')).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Resume generation' })).toBeNull()
  })

  it('reconnects from catalogue discovery, retries transient errors and refreshes after a missing job', async () => {
    vi.useFakeTimers()
    let currentBook = book({ active_job_id: jobId, can_resume: false })
    let jobState: 'offline' | 'running' | 'missing' = 'offline'
    const jobPath = `/jobs/${jobId}`
    serve((_method, path) => {
      if (path === '/books') return Response.json([currentBook])
      if (path === `/books/${bookId}`) return Response.json(currentBook)
      if (path !== jobPath) return problem('Unexpected request', 500)
      if (jobState === 'offline') throw new TypeError('connection lost')
      if (jobState === 'missing') return problem('Generation job not found', 404)
      return Response.json(job({ status: 'running', stage: 'analysis', current_page: 2 }))
    })
    render(<Library />)
    await advance()
    fireEvent.click(button(/Rain.pdf/))
    expect(screen.getByText(/Retrying automatically/)).toBeTruthy()
    expect(button('Generation in progress').disabled).toBe(true)
    jobState = 'running'
    await advance(5000)
    expect(screen.getByText(/Analyzing narrative scene/)).toBeTruthy()
    expect(screen.queryByText(/Retrying automatically/)).toBeNull()
    jobState = 'missing'
    currentBook = book({ status: 'partial', processed_pages: 1, progress: 0.2 })
    await advance(2000)
    expect(screen.getByText(/The generation job is no longer available/)).toBeTruthy()
    expect(requested('/books')).toBe(2)
    expect(button('Resume generation').disabled).toBe(false)
    await advance(10_000)
    expect(requested(jobPath)).toBe(3)
  })
})

describe('reader', () => {
  it('defaults to dark and restores a selected theme on reopening the reader', async () => {
    window.localStorage.removeItem('booktures.reader-theme')
    serve((_method, path) => {
      if (path === '/books') return Response.json([book()])
      if (path.endsWith('/pages/1')) return Response.json(page(bookId, 1, 'pending'))
      return new Response(null, { status: 404 })
    })
    render(<Library />)
    fireEvent.click(await screen.findByRole('button', { name: /Rain.pdf/ }))
    fireEvent.click(button(/Open reader/))
    await screen.findByText(/An illustration has not been generated/)
    expect(screen.getByRole('main').getAttribute('data-reader-theme')).toBe('dark')
    fireEvent.click(button('Switch to light reader theme'))
    expect(screen.getByRole('main').getAttribute('data-reader-theme')).toBe('light')
    expect(window.localStorage.getItem('booktures.reader-theme')).toBe('light')

    fireEvent.click(button('Library'))
    expect(screen.getByRole('main').hasAttribute('data-reader-theme')).toBe(false)
    expect(screen.getByRole('main').closest('[data-library-theme]')?.getAttribute('data-library-theme')).toBe('light')
    fireEvent.click(button(/Open reader/))
    await screen.findByText(/An illustration has not been generated/)
    expect(screen.getByRole('main').getAttribute('data-reader-theme')).toBe('light')
    fireEvent.click(button('Switch to dark reader theme'))
    expect(window.localStorage.getItem('booktures.reader-theme')).toBe('dark')
    fireEvent.click(button('Library'))
    fireEvent.click(button('Switch to light library theme'))
    fireEvent.click(button(/Open reader/))
    expect(screen.getByRole('main').getAttribute('data-reader-theme')).toBe('light')
    window.localStorage.removeItem('booktures.reader-theme')
  })

  it('keeps page controls available in focus mode and exits with Escape', async () => {
    serve((_method, path) => {
      if (path === '/books') return Response.json([book()])
      if (path.endsWith('/pages/1')) return Response.json(page(bookId, 1, 'pending'))
      return new Response(null, { status: 404 })
    })
    render(<Library />)
    fireEvent.click(await screen.findByRole('button', { name: /Rain.pdf/ }))
    fireEvent.click(button(/Open reader/))
    await screen.findByText(/An illustration has not been generated/)
    fireEvent.click(button('Focus mode'))
    expect(button('Exit focus')).toBeTruthy()
    expect(button(/Next/).disabled).toBe(false)
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(button('Focus mode')).toBeTruthy()
  })

  it('pairs images for the current page, handles boundaries and text-only pages, and restores each book’s position', async () => {
    serve((_method, path) => {
      if (path === '/books') return Response.json([book(), secondBook])
      if (/\/(?:original|illustration)$/.test(path)) return png()
      const match = /^\/books\/(\w+)\/pages\/(\d+)$/.exec(path)
      if (!match) return problem('Unexpected request', 500)
      const [, id, number] = match
      return Response.json(page(id, Number(number), number === '1' ? 'skipped' : 'completed'))
    })
    render(<Library />)
    fireEvent.click(await screen.findByRole('button', { name: /Rain.pdf/ }))
    fireEvent.click(button(/Open reader/))
    await screen.findByRole('img', { name: 'Original PDF page 1' })
    expect(button(/Previous/).disabled).toBe(true)
    expect(screen.getByText(/This is a text-only page/)).toBeTruthy()
    expect(requested(`/books/${bookId}/pages/1/illustration`)).toBe(0)
    expect(requested(`/books/${bookId}/pages/2/original`)).toBe(0)
    expect(requested(`/books/${bookId}/pages`)).toBe(0)

    fireEvent.click(button(/Next/))
    await screen.findByRole('img', { name: 'AI illustration for page 2' })
    expect(screen.getByRole('img', { name: 'Original PDF page 2' })).toBeTruthy()
    expect(requested(`/books/${bookId}/pages/2/illustration`)).toBe(1)
    expect(requested(`/books/${bookId}/pages/2/original`)).toBe(1)

    const jump = screen.getByRole('spinbutton', { name: 'Page number' })
    fireEvent.change(jump, { target: { value: '0' } })
    fireEvent.click(button('Go'))
    expect(screen.getByRole('alert').textContent).toContain('Enter a page number from 1 to 5')
    fireEvent.change(jump, { target: { value: '5' } })
    fireEvent.click(button('Go'))
    await screen.findByRole('img', { name: 'AI illustration for page 5' })
    expect(button(/Next/).disabled).toBe(true)

    fireEvent.click(button('Library'))
    const continuation = screen.getByRole('region', { name: 'Continue reading' })
    expect(within(continuation).getByText('Page 5 of 5')).toBeTruthy()
    fireEvent.click(within(continuation).getByRole('button', { name: 'Resume reading' }))
    await screen.findByRole('img', { name: 'Original PDF page 5' })

    fireEvent.click(button(/Reading tools/))
    fireEvent.click(button(/Bridge.pdf/))
    await screen.findByRole('img', { name: 'Original PDF page 1' })
    expect(screen.queryByRole('img', { name: /page 5/ })).toBeNull()
    expect(requested(`/books/${otherBookId}/pages/1/original`)).toBe(1)
    fireEvent.click(button(/Reading tools/))
    fireEvent.click(button(/Rain.pdf/))
    await screen.findByRole('img', { name: 'AI illustration for page 5' })
    fireEvent.click(button(/Previous/))
    await screen.findByRole('img', { name: 'AI illustration for page 4' })
    expect(URL.revokeObjectURL).toHaveBeenCalled()
  })

  it('displays pending, failed, and missing assets and can retry a corrupt image', async () => {
    let status: 'pending' | 'failed' | 'completed' = 'pending'
    let missingOriginal = true
    serve((_method, path) => {
      if (path === '/books') return Response.json([book()])
      if (path.endsWith('/original')) return missingOriginal ? problem('Image not available', 404) : png()
      if (path.endsWith('/illustration')) return png()
      if (path.endsWith('/pages/1')) return Response.json(page(bookId, 1, status))
      return problem('Unexpected request', 500)
    })
    render(<Library />)
    fireEvent.click(await screen.findByRole('button', { name: /Rain.pdf/ }))
    fireEvent.click(button(/Open reader/))
    await screen.findByText(/An illustration has not been generated/)
    expect(screen.getByText(/It will be rendered during PDF preparation/)).toBeTruthy()
    status = 'failed'
    fireEvent.click(button('Refresh page'))
    await screen.findByText('Page processing failed. Resume generation to retry.')
    await screen.findByText('Image not available')
    expect(screen.getByText(/Resume generation when available/)).toBeTruthy()
    missingOriginal = false
    fireEvent.click(button('Retry image'))
    await screen.findByRole('img', { name: 'Original PDF page 1' })
    status = 'completed'
    fireEvent.click(button('Refresh page'))
    const image = await screen.findByRole('img', { name: 'AI illustration for page 1' })
    const failedUrl = image.getAttribute('src')
    fireEvent.error(image)
    expect(screen.getByText('The image could not be displayed.')).toBeTruthy()
    fireEvent.click(button('Retry image'))
    const replacement = await screen.findByRole('img', { name: 'AI illustration for page 1' })
    expect(replacement.getAttribute('src')).not.toBe(failedUrl)
    expect(URL.revokeObjectURL).toHaveBeenCalledWith(failedUrl)
  })

  it('aborts superseded requests, discards late images, and revokes URLs on unmount', async () => {
    const late = deferred<Response>()
    let firstSignal: AbortSignal | null | undefined
    serve((_method, path, request) => {
      if (path === '/books') return Response.json([book()])
      if (path.endsWith('/pages/1')) return Response.json(page(bookId, 1, 'skipped'))
      if (path.endsWith('/pages/2')) return Response.json(page(bookId, 2, 'completed'))
      if (path.endsWith('/pages/1/original')) {
        firstSignal = request?.signal
        return late.promise
      }
      if (/\/(?:original|illustration)$/.test(path)) return png()
      return problem('Unexpected request', 500)
    })
    const { unmount } = render(<Library />)
    fireEvent.click(await screen.findByRole('button', { name: /Rain.pdf/ }))
    fireEvent.click(button(/Open reader/))
    await waitFor(() => expect(firstSignal).toBeTruthy())
    fireEvent.click(button(/Next/))
    await screen.findByRole('img', { name: 'AI illustration for page 2' })
    expect(firstSignal?.aborted).toBe(true)
    await act(async () => { late.resolve(png()) })
    expect(screen.queryByRole('img', { name: 'Original PDF page 1' })).toBeNull()
    expect(URL.createObjectURL).toHaveBeenCalledTimes(2)
    const urls = screen.getAllByRole('img').map((image) => image.getAttribute('src'))
    unmount()
    for (const url of urls) expect(URL.revokeObjectURL).toHaveBeenCalledWith(url)
  })
})
