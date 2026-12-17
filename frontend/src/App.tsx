import { useEffect, useState } from 'react'

import { api } from './api/client'

import Library from './components/Library'
import WorkspaceShell from './components/WorkspaceShell'

type ConnectionState =
  | { status: 'checking' }
  | { status: 'connected' }
  | { status: 'disconnected'; message: string }

function App() {
  const [connection, setConnection] =
    useState<ConnectionState>({
      status: 'checking',
    })

  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()

    api.health(controller.signal)
      .then(() => {
        if (!controller.signal.aborted) {
          setConnection({ status: 'connected' })
        }
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setConnection({
            status: 'disconnected',
            message:
              error instanceof Error
                ? error.message
                : 'Unable to connect to the backend.',
          })
        }
      })

    return () => controller.abort()
  }, [attempt])

  function refreshConnection() {
    setConnection({ status: 'checking' })
    setAttempt((previous) => previous + 1)
  }

  if (connection.status === 'connected') {
    return <Library />
  }

  const checking = connection.status === 'checking'

  return (
    <WorkspaceShell>
      <main className="connection-room">
        <h1>{checking ? 'Connecting to your library' : 'Library unavailable'}</h1>
        <p role={checking ? 'status' : 'alert'} className="notice">
          {checking ? 'Checking the Booktures API…' : connection.message}
        </p>
        {!checking && <button type="button" className="button button--primary" onClick={refreshConnection}>Retry connection</button>}
      </main>
    </WorkspaceShell>
  )
}

export default App
