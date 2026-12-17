import { afterEach, describe, expect, it, vi } from 'vitest'
import { createApiClient } from '../src/api/client'
import { book, bookId, job, jobId, page } from './fixtures'

function setup() {
  const fetcher = vi.fn<typeof fetch>()
  return { client: createApiClient(fetcher), fetcher }
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.useRealTimers()
})

describe('public API client', () => {
  it('checks health and reads the catalogue, book, job, and page metadata', async () => {
    const { client, fetcher } = setup()
    const metadata = page(bookId, 1, 'skipped')
    fetcher.mockResolvedValueOnce(Response.json({ status: 'ok' }))
      .mockResolvedValueOnce(Response.json([book()]))
      .mockResolvedValueOnce(Response.json(book()))
      .mockResolvedValueOnce(Response.json(job()))
      .mockResolvedValueOnce(Response.json([metadata]))
      .mockResolvedValueOnce(Response.json(metadata))

    await expect(client.health()).resolves.toEqual({ status: 'ok' })
    await expect(client.listBooks()).resolves.toEqual([book()])
    await expect(client.getBook(bookId)).resolves.toEqual(book())
    await expect(client.getJob(jobId)).resolves.toEqual(job())
    await expect(client.listPages(bookId)).resolves.toEqual([metadata])
    await expect(client.getPage(bookId, 1)).resolves.toEqual(metadata)
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
      '/api/health', '/api/books', `/api/books/${bookId}`, `/api/jobs/${jobId}`,
      `/api/books/${bookId}/pages`, `/api/books/${bookId}/pages/1`,
    ])
    expect(fetcher.mock.calls[0][1]).toMatchObject({ cache: 'no-store', redirect: 'error' })
  })

  it('uploads a multipart PDF and preserves the duplicate result for HTTP 200', async () => {
    const { client, fetcher } = setup()
    const file = new File(['%PDF-1.7'], 'Rain.pdf', { type: 'application/pdf' })
    fetcher.mockResolvedValueOnce(Response.json({ ...book(), duplicate: false }, { status: 201 }))
      .mockResolvedValueOnce(Response.json({ ...book(), duplicate: true }))

    await expect(client.uploadBook(file)).resolves.toMatchObject({ duplicate: false })
    await expect(client.uploadBook(file)).resolves.toMatchObject({ duplicate: true })
    const [url, options] = fetcher.mock.calls[0]
    expect(url).toBe('/api/books/upload')
    expect(options).toMatchObject({ method: 'POST', body: expect.any(FormData) })
    expect((options?.body as FormData | undefined)?.get('file')).toEqual(file)
    expect(options?.headers).toBeUndefined()
  })

  it('posts an explicit generation request and handles an empty 204 deletion', async () => {
    const { client, fetcher } = setup()
    fetcher.mockResolvedValueOnce(Response.json(job(), { status: 202 }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
    await expect(client.generateBook(bookId)).resolves.toEqual(job())
    await expect(client.deleteBook(bookId)).resolves.toBeUndefined()
    expect(fetcher).toHaveBeenNthCalledWith(1, `/api/books/${bookId}/generate`, expect.objectContaining({ method: 'POST' }))
    expect(fetcher).toHaveBeenNthCalledWith(2, `/api/books/${bookId}`, expect.objectContaining({ method: 'DELETE' }))
  })

  it('retains HTTP 404 and 409 with safe errors for JSON and non-JSON responses', async () => {
    const { client, fetcher } = setup()
    fetcher.mockResolvedValueOnce(Response.json({ detail: 'Generation job not found' }, { status: 404 }))
      .mockResolvedValueOnce(new Response('<html>busy</html>', { status: 409 }))
    await expect(client.getJob(jobId)).rejects.toMatchObject({ statusCode: 404, message: 'Generation job not found' })
    await expect(client.deleteBook(bookId)).rejects.toMatchObject({ statusCode: 409, message: 'Backend request failed (HTTP 409).' })
  })

  it('reports invalid health, malformed success, and connection errors', async () => {
    const { client, fetcher } = setup()
    fetcher.mockResolvedValueOnce(Response.json({ status: 'starting' }))
      .mockResolvedValueOnce(new Response('not JSON'))
      .mockRejectedValueOnce(new TypeError('fetch failed'))
    await expect(client.health()).rejects.toThrow('Unexpected backend health response.')
    await expect(client.listBooks()).rejects.toThrow('Invalid JSON response')
    await expect(client.listBooks()).rejects.toThrow('Unable to connect')
  })

  it('forwards caller cancellation and turns a timeout into an actionable API error', async () => {
    vi.useFakeTimers()
    vi.spyOn(AbortSignal, 'timeout').mockImplementation((ms) => {
      const timeout = new AbortController()
      setTimeout(() => timeout.abort(new DOMException('Timed out', 'TimeoutError')), ms)
      return timeout.signal
    })
    const { client, fetcher } = setup()
    fetcher.mockImplementation((_url, options) => new Promise((_resolve, reject) => {
      options?.signal?.addEventListener('abort', () => reject(options.signal?.reason), { once: true })
    }))
    const controller = new AbortController()
    const canceled = expect(client.listBooks(controller.signal)).rejects.toMatchObject({ name: 'AbortError' })
    controller.abort()
    await canceled
    const timedOut = expect(client.health()).rejects.toThrow('Request timed out')
    await vi.advanceTimersByTimeAsync(5_000)
    await timedOut
  })

  it('accepts only public reader image paths and PNG media types', async () => {
    const { client, fetcher } = setup()
    const path = `/books/${bookId}/pages/1/original`
    for (const invalid of [`https://example.test${path}`, `//example.test${path}`, `${path}?x=1`, `${path}\n`, path.replace('/1/', '/0/'), path.replace('original', '../original')]) {
      await expect(client.getImage(invalid)).rejects.toThrow('Invalid reader image URL')
    }
    expect(fetcher).not.toHaveBeenCalled()
    fetcher.mockResolvedValueOnce(new Response('png data', { headers: { 'Content-Type': 'IMAGE/PNG; x=y' } }))
      .mockResolvedValueOnce(new Response('<svg/>', { headers: { 'Content-Type': 'image/svg+xml' } }))
      .mockResolvedValueOnce(new Response('PNG with no MIME', { headers: {} }))
    await expect((await client.getImage(path)).text()).resolves.toBe('png data')
    await expect(client.getImage(path)).rejects.toThrow('Invalid reader image response')
    await expect(client.getImage(path)).rejects.toThrow('Invalid reader image response')
  })
})
