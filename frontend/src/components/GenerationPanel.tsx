import type {
  BookResponse,
  JobResponse,
} from '../api/types'


export interface GenerationControls {
  job: JobResponse | null
  activeBookId: string | null
  disabled: boolean
  submitting: boolean
  onGenerate: (bookId: string) => void
}


interface GenerationPanelProps extends GenerationControls {
  book: BookResponse
}


const stageLabels: Record<string, string> = {
  queued: 'Waiting to start',
  source_validation: 'Validating source PDF',
  book: 'Processing book',
  preparation: 'Preparing PDF pages',
  restore: 'Restoring saved progress',
  checkpoint: 'Saving progress',
  references_init: 'Preparing reference manager',
  page: 'Processing page',
  eligibility: 'Checking illustration eligibility',
  context: 'Retrieving narrative context',
  analysis: 'Analyzing narrative scene',
  illustration_cache: 'Checking illustration cache',
  prompt: 'Building illustration prompt',
  portraits: 'Preparing character references',
  illustration: 'Generating illustration',
  memory: 'Updating narrative memory',
  completed: 'Generation completed',
  failed: 'Generation failed',
}


export default function GenerationPanel({
  book,
  job,
  activeBookId,
  disabled,
  submitting,
  onGenerate,
}: GenerationPanelProps) {
  const active = activeBookId === book.book_id

  const anotherBookActive =
    activeBookId !== null &&
    activeBookId !== book.book_id

  const canGenerate =
    book.source_available &&
    book.can_resume &&
    !book.is_complete &&
    !active &&
    !anotherBookActive

  const resume =
    book.processed_pages > 0 ||
    book.status === 'partial' ||
    book.status === 'failed'

  return (
    <section className="generation-panel">
      <h3 className="text-base font-semibold">Illustration generation</h3>

      {active && <GenerationProgress book={book} job={job} />}

      {book.is_complete ? (
        <div className="generation-done">
          All pages have been processed successfully.
        </div>
      ) : (
        <button
          type="button"
          onClick={() => onGenerate(book.book_id)}
          disabled={disabled || submitting || !canGenerate}
          className="button button--primary generation-button"
        >
          {submitting
            ? 'Submitting...'
            : active
              ? 'Generation in progress'
              : resume
                ? 'Resume generation'
                : 'Start generation'}
        </button>
      )}

      {anotherBookActive && !book.is_complete && (
        <p className="mt-3 text-xs text-muted">
          Another book is currently being generated.
        </p>
      )}

      {!active &&
        !book.is_complete &&
        !book.can_resume &&
        book.source_available &&
        !anotherBookActive && (
          <p className="mt-3 text-xs text-muted">
            This book is not eligible for generation
            with the current backend configuration.
          </p>
        )}
    </section>
  )
}
export function GenerationProgress({
  book,
  job,
  compact = false,
}: {
  book: BookResponse
  job: JobResponse | null
  compact?: boolean
}) {
  const snapshot = job?.book_id === book.book_id &&
    (!book.active_job_id || book.active_job_id === job.job_id) &&
    (job.status === 'queued' || job.status === 'running')
    ? job
    : null

  const progress = snapshot?.progress ?? book.progress
  const stage = snapshot
    ? stageLabels[snapshot.stage] ?? snapshot.stage.replaceAll('_', ' ')
    : 'Waiting for job information'

  return (
    <div className="generation-progress">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-xs">
        <p className="min-w-0 text-accent">
          {snapshot?.status === 'queued' ? 'Generation queued' : 'Generation active'}
          {compact && <span className="book-name text-muted"> · {book.source_name}</span>}
        </p>
        <p className="tabular-nums text-muted">
          {snapshot?.processed_pages ?? book.processed_pages} / {book.total_pages} pages
          {' · '}{Math.round(progress * 100)}%
        </p>
      </div>
      <progress
        aria-label="Generation progress"
        max={1}
        value={progress}
        className="block h-1.5 w-full"
      />
      <p className="text-xs text-muted">
        {stage}
        {snapshot?.current_page != null && ` · Processing page ${snapshot.current_page} of ${snapshot.total_pages}`}
      </p>
    </div>
  )
}
