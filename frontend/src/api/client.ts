import type {
  HealthResponse,
  BookResponse,
  UploadResponse,
  JobResponse,
  PageResponse,
} from './types'

const API_PREFIX = '/api'
const DEFAULT_TIMEOUT = 15_000
const UPLOAD_TIMEOUT = 120_000

export class ApiError extends Error {
  readonly statusCode: number | null

  constructor(message: string, statusCode: number | null = null) {
    super(message)

    this.name = 'ApiError'
    this.statusCode = statusCode
  }
}

async function readJson<T>(response: Response): Promise<T> {
  try {
    return (await response.json()) as T
  } catch {
    throw new ApiError('Invalid JSON response from the backend.')
  }
}

async function getErrorMessage(response: Response): Promise<string> {
  try {
    const data: unknown = await response.json()

    if (
      typeof data === 'object' &&
      data !== null &&
      'detail' in data &&
      typeof data.detail === 'string'
    ) {
      return data.detail
    }
  } catch {
    // Use a generic fallback for non-JSON error responses.
  }

  return `Backend request failed (HTTP ${response.status}).`
}

export function createApiClient(
  fetcher: typeof fetch = globalThis.fetch.bind(globalThis)
) {
  async function request<T>(
    path: string,
    readResponse: (response: Response) => Promise<T>,
    options: RequestInit = {},
    timeoutMs = DEFAULT_TIMEOUT,
  ): Promise<T> {
    const timeoutSignal = AbortSignal.timeout(timeoutMs)

    const signal = options.signal
      ? AbortSignal.any([options.signal, timeoutSignal])
      : timeoutSignal

    try {
      const response = await fetcher(`${API_PREFIX}${path}`, {
        ...options,
        signal,
        cache: 'no-store',
        redirect: 'error',
      })

      if (!response.ok) {
        throw new ApiError(
          await getErrorMessage(response),
          response.status,
        )
      }

      return await readResponse(response)
    } catch (error) {
      if (options.signal?.aborted) {
        throw error
      }

      if (timeoutSignal.aborted) {
        throw new ApiError(
          'Request timed out. Refresh the application status before retrying.'
        )
      }

      if (error instanceof ApiError) {
        throw error
      }

      throw new ApiError(
        'Unable to connect to the Booktures backend.'
      )
    }
  }

  function bookPath(bookId: string): string {
    return `/books/${encodeURIComponent(bookId)}`
  }

  return {
    async health(signal?: AbortSignal): Promise<HealthResponse> {
      const data = await request(
        '/health',
        readJson<HealthResponse>,
        { signal },
        5_000,
      )

      if (data?.status !== 'ok') {
        throw new ApiError('Unexpected backend health response.')
      }

      return data
    },

    listBooks(signal?: AbortSignal): Promise<BookResponse[]> {
      return request(
        '/books',
        readJson<BookResponse[]>,
        { signal },
      )
    },

    getBook(
      bookId: string,
      signal?: AbortSignal,
    ): Promise<BookResponse> {
      return request(
        bookPath(bookId),
        readJson<BookResponse>,
        { signal },
      )
    },

    uploadBook(
      file: File,
      signal?: AbortSignal,
    ): Promise<UploadResponse> {
      const formData = new FormData()

      formData.append('file', file)

      return request(
        '/books/upload',
        readJson<UploadResponse>,
        {
          method: 'POST',
          body: formData,
          signal,
        },
        UPLOAD_TIMEOUT,
      )
    },

    deleteBook(
      bookId: string,
      signal?: AbortSignal,
    ): Promise<void> {
      return request(
        bookPath(bookId),
        async () => undefined,
        {
          method: 'DELETE',
          signal,
        },
        30_000,
      )
    },

    generateBook(
      bookId: string,
      signal?: AbortSignal,
    ): Promise<JobResponse> {
      return request(
        `${bookPath(bookId)}/generate`,
        readJson<JobResponse>,
        {
          method: 'POST',
          signal,
        },
      )
    },

    getJob(
      jobId: string,
      signal?: AbortSignal,
    ): Promise<JobResponse> {
      return request(
        `/jobs/${encodeURIComponent(jobId)}`,
        readJson<JobResponse>,
        { signal },
      )
    },

    listPages(
      bookId: string,
      signal?: AbortSignal,
    ): Promise<PageResponse[]> {
      return request(
        `${bookPath(bookId)}/pages`,
        readJson<PageResponse[]>,
        { signal },
      )
    },

    getPage(
      bookId: string,
      pageNumber: number,
      signal?: AbortSignal,
    ): Promise<PageResponse> {
      return request(
        `${bookPath(bookId)}/pages/${pageNumber}`,
        readJson<PageResponse>,
        { signal },
      )
    },

    getImage(
      path: string,
      signal?: AbortSignal,
    ): Promise<Blob> {
      const validImagePath =
        /^\/books\/[0-9a-f]{64}\/pages\/[1-9][0-9]*\/(original|illustration)$/

      if (path !== path.trim() || !validImagePath.test(path)) {
        return Promise.reject(
          new ApiError('Invalid reader image URL.')
        )
      }

      return request(
        path,
        async (response) => {
          const contentType = response.headers.get('content-type')

          if (contentType?.split(';')[0].trim().toLowerCase() !== 'image/png') {
            throw new ApiError('Invalid reader image response.')
          }

          return response.blob()
        },
        { signal },
        30_000,
      )
    },
  }
}

export const api = createApiClient()
