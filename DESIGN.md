# Booktures design

## Direction

The reader is an open collector’s edition with a curved spread, a recessed gutter, layered paper edges and a cloth hardcover. The generated plate sits on the left and the original page on the right. A single leaf serves text-only and unillustrated pages. Narrow screens give the source page the first position and stack a matching plate below it.

The library is a private bookshelf. The masthead holds the wordmark, a single-line Add book action and the theme switch. Books sit on shared shelf ledges with CSS perspective, separate front and back boards, a bound spine and visible top and side page edges. The current API supplies filenames and page counts without cover artwork, so titles use filenames with readable spacing and the cloth color is derived from the book ID. Selected details sit beside the shelf on wide screens and below it on narrow screens.

Continue reading appears after the reader records a page position in the current session. It returns to the saved page for the most recently read available book.

## Design system

- The library and reader share warm charcoal `#242321` and warm parchment `#E8DFCF`. Library shelves use darker tones from the same palette and muted binding colors keep each title legible.
- Georgia for headings, titles and the wordmark. System sans serif for buttons, forms and status text. Tabular numerals for progress and pagination.
- Thin rules group related actions. The PDF page keeps its full frame. Portrait plates can bleed to the edges, while wide or tall artwork retains its full frame.
- Reading tools disclose switching, generation and recovery on demand. The toolbar retains page navigation in focus mode. Focus outlines, labels, 44-pixel primary touch targets and static feedback support keyboard, touch and reduced-motion users.

## Application themes

- **Dark** uses warm charcoal `#242321`, cream text, ochre accents and deeper contact shadows. It is the first-visit default.
- **Light** uses warm parchment `#E8DFCF`, dark brown text, copper-brown accents and softer contact shadows.
- The sun/moon button in the library masthead and reader toolbar shares the existing `booktures.reader-theme` preference in local storage. Theme colors apply to the surrounding surfaces, controls, borders, notices and shadows. PDF and illustration pixels retain their original colors in both themes.
