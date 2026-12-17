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
- [ ] Create FastAPI application
- [ ] Implement PDF upload endpoint
- [ ] Implement generation endpoints
- [ ] Implement generation jobs and progress tracking
- [ ] Implement page and illustration retrieval
- [ ] Validate requests and handle errors
- [ ] Test APIs

## Phase 10 — Frontend Development (Complete)
- [x] Integrate the React and TypeScript workspace with FastAPI for PDF upload, catalogue management and generation.
- [x] Implement the illustrated reader, page navigation, generation progress and recovery, and offline frontend regression tests through Phase 10.7.
- [x] Phase 10.8. Redesign the library around typographic bindings and the reader around a responsive open-book spread with focus mode and collapsible reading tools.
- [x] Verify the redesign with the production build, the frontend and API regression suites, and an isolated browser walkthrough at desktop, tablet and mobile sizes.

## Phase 11 — AI Evaluation
- [ ] Prepare evaluation dataset
- [ ] Establish baseline generation approaches
- [ ] Evaluate contextual generation
- [ ] Evaluate visual consistency
- [ ] Measure inference latency and cost
- [ ] Document experimental results

## Phase 12 — Testing and Optimization
- [ ] Expand automated test coverage
- [ ] Test edge cases
- [ ] Implement retry mechanisms
- [ ] Improve performance
- [ ] Secure application and API keys
- [ ] Refactor code

## Phase 13 — Deployment
- [ ] Finalize dependencies
- [ ] Containerize using Docker
- [ ] Select hosting providers
- [ ] Deploy application
- [ ] Configure automated testing and CI/CD
- [ ] Implement basic monitoring

## Phase 14 — Documentation and Placement Preparation
- [ ] Finalize README
- [ ] Update architecture documentation
- [ ] Document evaluation results and limitations
- [ ] Record demonstration video
- [ ] Prepare resume bullet points
- [ ] Prepare technical interview questions

## Phase 15 — Optional DLC Features
- [ ] Embeddings and vector search
- [ ] Spoiler-safe RAG chatbot
- [ ] Multiple illustration styles
- [ ] Illustration regeneration
- [ ] Scene-based generation
- [ ] Audio narration
- [ ] Advanced frontend
- [ ] Authentication and personal bookshelf
