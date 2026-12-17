import { useEffect, useState } from 'react'

import { api, ApiError } from '../api/client'

import type {
  BookResponse,
  JobResponse,
} from '../api/types'


const POLL_INTERVAL = 2_000
const RETRY_INTERVAL = 5_000


function isActiveJob(job: JobResponse): boolean {
  return job.status === 'queued' || job.status === 'running'
}


function getErrorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : 'Unable to retrieve generation progress.'
}


export function useGenerationJob(
  books: BookResponse[],
  updateBook: (book: BookResponse) => void,
  refreshLibrary: () => void,
) {
  const [job, setJob] = useState<JobResponse | null>(null)

  const [unavailableJobId, setUnavailableJobId] =
    useState<string | null>(null)

  const [pollingError, setPollingError] =
    useState<string | null>(null)

  const catalogueActiveBook = books.find(
    (book) => book.active_job_id !== null &&
      book.active_job_id !== unavailableJobId &&
      !(job && !isActiveJob(job) && book.active_job_id === job.job_id),
  )

  const trackedActiveJob =
    job &&
    isActiveJob(job) &&
    job.job_id !== unavailableJobId
      ? job
      : null

  const discoveredJobId =
    catalogueActiveBook?.active_job_id ?? null

  const pollJobId = trackedActiveJob?.job_id ?? discoveredJobId

  const activeBookId =
    trackedActiveJob?.book_id ??
    catalogueActiveBook?.book_id ??
    null

  useEffect(() => {
    if (!pollJobId) {
      return
    }

    const jobId = pollJobId
    const controller = new AbortController()

    let timer: number | undefined

    function scheduleNextPoll(delay: number) {
      if (!controller.signal.aborted) {
        timer = window.setTimeout(() => {
          void poll()
        }, delay)
      }
    }

    async function poll() {
      let snapshot: JobResponse

      try {
        snapshot = await api.getJob(
          jobId,
          controller.signal,
        )

        if (controller.signal.aborted) {
          return
        }

        if (snapshot.job_id !== jobId) {
          throw new ApiError('Unexpected generation job response.')
        }
      } catch (error) {
        if (controller.signal.aborted) {
          return
        }

        if (
          error instanceof ApiError &&
          error.statusCode === 404
        ) {
          setUnavailableJobId(jobId)

          setJob((previous) =>
            previous?.job_id === jobId
              ? null
              : previous
          )

          setPollingError(
            'The generation job is no longer available. ' +
            'The library is being refreshed.'
          )

          refreshLibrary()

          return
        }

        setPollingError(
          `${getErrorMessage(error)} Retrying automatically.`
        )

        scheduleNextPoll(RETRY_INTERVAL)

        return
      }

      if (!isActiveJob(snapshot)) {
        setJob(snapshot)
        setPollingError(null)

        // Retrieve the final committed book state.
        refreshLibrary()

        return
      }

      setJob(snapshot)

      try {
        const book = await api.getBook(
          snapshot.book_id,
          controller.signal,
        )

        if (controller.signal.aborted) {
          return
        }

        updateBook(book)
        setPollingError(null)
      } catch (error) {
        if (controller.signal.aborted) {
          return
        }

        setPollingError(
          `${getErrorMessage(error)} Retrying automatically.`
        )

        scheduleNextPoll(RETRY_INTERVAL)

        return
      }

      scheduleNextPoll(POLL_INTERVAL)
    }

    void poll()

    return () => {
      controller.abort()

      if (timer !== undefined) {
        window.clearTimeout(timer)
      }
    }
  }, [pollJobId, updateBook, refreshLibrary])

  function trackJob(snapshot: JobResponse) {
    setUnavailableJobId(null)
    setPollingError(null)
    setJob(snapshot)
  }

  return {
    job,
    activeBookId,
    pollingError,
    trackJob,
  }
}
