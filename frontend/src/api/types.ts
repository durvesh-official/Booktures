export type BookStatus =
  | 'pending'
  | 'partial'
  | 'completed'
  | 'failed'

export type JobStatus =
  | 'queued'
  | 'running'
  | 'completed'
  | 'failed'

export type PageStatus =
  | 'pending'
  | 'completed'
  | 'skipped'
  | 'failed'

export interface HealthResponse {
  status: 'ok'
}

export interface BookResponse {
  book_id: string
  source_name: string
  total_pages: number
  status: BookStatus

  created_at: string
  updated_at: string

  source_available: boolean
  active_job_id: string | null

  completed_pages: number
  skipped_pages: number
  failed_pages: number
  pending_pages: number
  processed_pages: number

  progress: number
  is_complete: boolean
  can_resume: boolean
}

export interface UploadResponse extends BookResponse {
  duplicate: boolean
}

export interface JobResponse {
  job_id: string
  book_id: string
  status: JobStatus

  current_page: number | null
  total_pages: number
  processed_pages: number

  progress: number
  stage: string
  error: string | null

  created_at: string
  started_at: string | null
  finished_at: string | null
}

export interface PageResponse {
  page_number: number
  status: PageStatus

  original_url: string | null
  illustration_url: string | null

  message: string | null
}

export interface ErrorResponse {
  detail: string
}