import type { ReactNode } from 'react'
import { useAppearance } from '../hooks/useAppearance'
import ThemeToggle from './ThemeToggle'

export default function WorkspaceShell({
  onAddBook,
  addDisabled,
  children,
}: {
  onAddBook?: () => void
  addDisabled?: boolean
  children: ReactNode
}) {
  const { theme, toggleAppearance } = useAppearance()

  return (
    <div className="library-shell" data-library-theme={theme}>
      <header className="masthead">
        <div className="masthead-inner">
          <span className="wordmark">Booktures<span aria-hidden="true">.</span></span>
          <div className="masthead-actions">
            {onAddBook && (
              <button type="button" className="button button--primary add-book" onClick={onAddBook} disabled={addDisabled}>
                <svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round"><path d="M12 5v14M5 12h14" /></svg>
                <span>Add book</span>
              </button>
            )}
            <ThemeToggle theme={theme} onToggle={toggleAppearance} scope="library" className="library-theme-toggle" />
          </div>
        </div>
      </header>
      {children}
    </div>
  )
}
