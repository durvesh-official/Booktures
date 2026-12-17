import type { Appearance } from '../hooks/useAppearance'

export default function ThemeToggle({
  theme,
  className,
  scope,
  onToggle,
}: {
  theme: Appearance
  className: string
  scope: 'reader' | 'library'
  onToggle: () => void
}) {
  return (
    <button
      type="button"
      className={className}
      aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} ${scope} theme`}
      onClick={onToggle}
    >
      <svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
        {theme === 'dark' ? (
          <>
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5" />
          </>
        ) : (
          <path d="M20.8 15.2A9 9 0 0 1 8.8 3.2a9 9 0 1 0 12 12Z" />
        )}
      </svg>
    </button>
  )
}
