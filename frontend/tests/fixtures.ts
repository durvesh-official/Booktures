import type { BookResponse, JobResponse, PageResponse } from '../src/api/types'

export const bookId = 'a'.repeat(64)
export const otherBookId = 'b'.repeat(64)
export const jobId = '7410bb36-9795-486b-af18-e2c4fe50c889'
const date = '2026-01-01T00:00:00Z'

export function book(overrides: Partial<BookResponse> = {}): BookResponse {
  return {
    book_id: bookId, source_name: 'Rain.pdf', total_pages: 5, status: 'pending',
    created_at: date, updated_at: date, source_available: true, active_job_id: null,
    completed_pages: 0, skipped_pages: 0, failed_pages: 0, pending_pages: 5,
    processed_pages: 0, progress: 0, is_complete: false, can_resume: true,
    ...overrides,
  }
}

export function job(overrides: Partial<JobResponse> = {}): JobResponse {
  return {
    job_id: jobId, book_id: bookId, status: 'queued', current_page: null,
    total_pages: 5, processed_pages: 0, progress: 0, stage: 'queued', error: null,
    created_at: date, started_at: null, finished_at: null,
    ...overrides,
  }
}

export function page(id: string, number: number, status: PageResponse['status']): PageResponse {
  const path = `/books/${id}/pages/${number}`
  return {
    page_number: number,
    status,
    original_url: status === 'pending' ? null : `${path}/original`,
    illustration_url: status === 'completed' ? `${path}/illustration` : null,
    message: status === 'failed' ? 'Page processing failed. Resume generation to retry.' : null,
  }
}

export function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((finish) => { resolve = finish })
  return { promise, resolve }
}
