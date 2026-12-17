# Product

## Platform and users

Booktures is a web application for fiction readers who want to revisit their own PDFs as illustrated editions. The React and TypeScript frontend uses Vite and the existing FastAPI API. Generation runs through the existing hosted-provider pipeline.

## Core experience

A reader adds a PDF, selects it from their personal collection, and can start or resume illustration generation. The reader pairs each illustration with its original page and remembers the last page for each book during the session. Pages remain readable as soon as their original images are available.

The library supports duplicate detection and confirmed deletion. The workspace explains processing, unavailable files, and recovery without interrupting ordinary reading. A filename and page count are the available catalogue metadata. When the API supplies no cover, the collection uses a typographic binding.

## Constraints and success

Keyboard and touch users need equivalent access to navigation and recovery. Keep the original PDF page and artwork at their native aspect ratios. Keep the existing API, storage and pipeline contracts. Verify the full experience with isolated mock storage and mocked providers.
