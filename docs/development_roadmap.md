# Booktures — Development Roadmap

## Phase 1 — Project Setup
- [x] Create project folder
- [x] Set up Python virtual environment
- [x] Initialize Git and GitHub
- [x] Configure project files and dependencies

## Phase 2 — Project Planning
- [x] Define problem statement and objective
- [x] Finalize MVP features
- [x] Select initial technology stack
- [x] Design system architecture
- [x] Identify Black Boxes and module interfaces
- [x] Design folder structure
- [x] Document project plan

## Phase 3 — PDF Processing
- [x] Prepare sample PDF
- [x] Learn PyMuPDF fundamentals
- [x] Extract page-wise text
- [x] Implement text preprocessing
- [x] Preserve page-to-text mapping
- [x] Implement JSON storage and retrieval
- [x] Render original PDF pages as images
- [x] Implement automated tests
- [x] Pass all 21 automated tests
- [x] Document and commit PDF processing and its tests in `9a73a86`

## Phase 4 — NLP and LLM Integration
- [x] Understand LLMs and APIs
- [x] Select hosted LLM provider
- [x] Configure secure API access
- [x] Implement structured scene analysis
- [x] Validate LLM responses
- [x] Implement visual prompt generation
- [x] Test scene analysis and prompts

## Phase 5 — Image Generation
- [x] Understand diffusion model fundamentals
- [x] Select hosted image generation provider
- [x] Implement image generation module
- [x] Connect scene prompts to image generation
- [x] Save generated illustrations
- [x] Test image quality

## Phase 6 — Context-Aware Generation
- [x] Preserve Phase 5 baseline
- [x] Implement previous-page context
- [x] Implement character memory
- [x] Implement location memory
- [x] Implement object ownership and state tracking
- [x] Implement narrative summaries
- [x] Implement structured contextual scene analysis
- [x] Implement LLM schema validation retry
- [x] Establish hybrid Manga-Manhwa artistic configuration
- [x] Implement contextual artistic prompt builder
- [x] Implement visual reference conditioning
- [x] Implement reference selection and deduplication
- [x] Restrict future-page context and reference access
- [x] Evaluate full-scene reference conditioning
- [x] Diagnose visual reference contamination
- [x] Evaluate isolated character reference conditioning
- [x] Implement automated character portrait generation
- [x] Implement portrait caching and generation budget
- [x] Complete sequential generation experiments
- [x] Evaluate narrative and artistic consistency
- [x] Pass all 104 automated tests
- [x] Document experimental results and limitations

## Phase 7 - Core Pipeline Integration
- [x] Integrate PDF preparation, contextual analysis, portrait conditioning and illustration generation.
- [x] Verify the original five-page live run and cached reuse from saved artifacts.
- [x] Persist versioned analyses, manifests, illustrations and resumable checkpoints.
- [x] Verify 300-page mocked scalability and 100-page interruption recovery.
- [x] Add grounded scene evidence and possession-continuity regression coverage.
- [x] Complete targeted review of evidence, full-memory holder movement, cache invalidation and offline tests.
- [x] Inspect the completed five-page recipe 3 comparison and document remaining failures.
- [x] Add frame-time classification, persistent-object coverage and offline regression tests in recipe 4.
- [x] Inspect both partial recipe 4 runs and record the page 2 validation failure and diagnostic limits.
- [x] Add bounded semantic correction and analysis-only resumption in recipe 5. Verify recovery offline.
- [x] Inspect the recipe 5 correction failure and replace duplicate provider object lists with grounded updates in recipe 6.
- [x] Inspect the recipe 6 interruption and classify recoverable semantic failures.
- [x] Add degraded page handling, checkpointed object uncertainty and long-book regressions in recipe 7.
- [x] Verify recipe 7 live analysis completion and cache replay across the rate-limit interruption. Record three illustration-eligible pages and two text-only pages.
- [x] Review Phase 7 source and rehearse capped production generation, text-only skips and provider-free rerun offline.
- [x] Complete the capped recipe 7 live generation verification. Reuse all five analyses, render eligible pages 1–3, and verify text-only skips, final checkpoint and provider-free replay.
- [x] Complete the final Phase 7 artifact review, offline tests, documentation and proposed commit inventory.
- [x] Commit Phase 7 after explicit authorization.

Phase 11 retains broader narrative extraction, source entailment, reasoning-effort optimization, recurring visual conditioning and multi-book evaluation. Provider-aware pacing and bounded backoff remain reliability work.

## Phase 8 — Database and Storage
- [x] Design SQLite database schema
- [x] Implement metadata storage
- [x] Implement narrative memory storage
- [x] Implement illustration caching
- [x] Implement data deletion
- [x] Integrate SQLite with the Recipe 7 production pipeline
- [x] Implement transactional checkpoint synchronization and reconciliation
- [x] Implement recoverable deletion and storage operation locking
- [x] Preserve provider-free cache replay and chronological narrative memory
- [x] Complete offline regression testing and update architecture documentation

Phase 8 uses SQLite as a transactional application catalogue while
retaining the existing JSON checkpoint as the authoritative pipeline
recovery record. Binary assets remain in managed filesystem storage.
No AI recipe or provider changes were introduced.

Catalogue-wide startup reconciliation and automatic recovery of
interrupted deletions are retained for backend integration.

## Phase 9 — Backend Development
- [x] Create FastAPI application
- [x] Implement PDF upload endpoint
- [x] Implement generation endpoints
- [x] Implement generation jobs and progress tracking
- [x] Implement page and illustration retrieval
- [x] Validate requests and handle errors
- [x] Test APIs

## Phase 10 — Frontend Development (Complete)
- [x] Integrate the React and TypeScript workspace with FastAPI for PDF upload, catalogue management and generation.
- [x] Implement the illustrated reader, page navigation, generation progress and recovery, and offline frontend regression tests through Phase 10.7.
- [x] Phase 10.8. Redesign the library around typographic bindings and the reader around a responsive open-book spread with focus mode and collapsible reading tools.
- [x] Verify the redesign with the production build, the frontend and API regression suites, and an isolated browser walkthrough at desktop, tablet and mobile sizes.

## Phase 11 — AI Evaluation
- [x] Prepare evaluation dataset
- [x] Establish baseline generation approaches
- [x] Evaluate contextual generation
- [x] Evaluate visual consistency (single AI-assisted review)
- [x] Measure inference latency and cost
- [x] Document experimental results

The approved eight-page live benchmark completed with 16 Groq requests and 25 Cloudflare requests. Broader independent human assessment, reasoning-effort ablation and recurring object/location reference conditioning remain future research.

## Phase 12 — Testing and Optimization
- [x] Expand automated test coverage
- [x] Test edge cases
- [x] Verify bounded retry mechanisms and implement configurable Groq pacing
- [ ] Improve performance (resource profiling completed; no speedup claimed without evidence)
- [x] Secure application and API keys for the operator-only deployment
- [ ] Refactor code (deferred unless a demonstrated need arises)

Phase 12 validated 437 passing Windows tests with one directory-symlink skip, all 438 tests in the final Linux container without external networking, and 18 frontend tests. The existing cache and recovery strategy is retained. Resource measurements are documented in phase12_reliability.md and deployment.md; no systematic speedup is claimed.

## Phase 13 — Deployment
- [x] Finalize dependencies
- [x] Containerize using Docker
- [x] Evaluate hosting providers and select local deployment
- [x] Deploy and verify the local Docker application
- [x] Configure automated testing and CI container build
- [x] Implement basic monitoring (health endpoint and logs)

Public deployment was deferred by explicit user choice. The local persistent-volume, restricted-access container and restart verification passed. The final milestone is authorized for normal publication after local verification. Remote [GitHub Actions](https://github.com/durvesh-official/Booktures/actions) runs on the pushed revision.

## Phase 14 — Documentation and Placement Preparation
- [x] Finalize README
- [x] Update architecture documentation
- [x] Document evaluation results and limitations
- [x] Record a genuine silent cached-artifact demonstration video
- [x] Prepare resume bullet points
- [x] Prepare technical interview questions

## Final code audit and closure
- [x] Review and harden upload limits and production boundary.
- [x] Complete repository, Python, frontend, Docker, browser and dependency verification.
- [x] Finalize portfolio documentation, evaluation claims and curated demo recording.
- [x] Preserve Recipe 7 and existing storage/cache compatibility.

Final verification recorded 440 passing Windows tests, one directory-symlink skip, 441 passing network-disabled Linux container tests, and 18 passing frontend tests. See [final code audit](final_code_audit.md) for findings and limitations. Performance optimization and refactoring remain deferred without a demonstrated need.

## Phase 15 — Optional DLC Features
- [ ] Embeddings and vector search
- [ ] Spoiler-safe RAG chatbot
- [ ] Multiple illustration styles
- [ ] Illustration regeneration
- [ ] Scene-based generation
- [ ] Audio narration
- [ ] Advanced frontend
- [ ] Authentication and personal bookshelf
