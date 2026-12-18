# Portfolio and interview preparation

## Resume selection

AI/ML-focused bullets

- Built a hosted multimodal fiction illustration pipeline using GPT-OSS 20B structured output and FLUX.2 klein 4B, converting page-level narrative into grounded visual prompts and reusable character portraits.
- Implemented chronological character, location and object-custody memory with bounded context, source-evidence validation and conservative text-only fallback.
- Evaluated the Recipe 7 pipeline on a five-page live sample, producing illustrations for 3/5 pages, retaining original text renders on remaining pages and verifying provider-free cached replay. Ran an annotated two-story comparison with 16 Groq calls, 25 Cloudflare calls and 21 paired scene illustrations; an exploratory AI-assisted assessment measured 23/32 page-only versus 29/32 contextual narrative criteria.

Software engineering-focused bullets

- Developed a React/TypeScript reader and FastAPI service with PDF upload, catalogue, resumable background jobs, SQLite metadata, filesystem artifacts and recoverable deletion.
- Implemented versioned checkpoints and input fingerprints for ordered processing and cache reuse; historical cached replay completed in 0.088 s with zero additional provider operations.
- Added configurable provider pacing, operator-only deployment access, same-origin production serving, Docker and automated GitHub Actions verification. Final Windows automation validated 440 Python tests and 18 frontend tests, with one environment-dependent Python skip.

Use one to three bullets appropriate to the position. Describe the new benchmark as exploratory and the assessments as AI-assisted; independent human review remains future work.

## Project descriptions

Short: Booktures is an AI-powered illustrated fiction reader that combines source-grounded narrative analysis and visual identity conditioning with a resumable web application.

LinkedIn: Booktures explores how hosted language and image models can transform fiction PDFs into an illustrated reading experience. A chronological narrative pipeline tracks characters, locations and object custody, selects evidence-grounded scenes, and reuses character portraits to help maintain identity. A FastAPI backend and React/TypeScript reader expose page-by-page results, progress and recovery, with SQLite metadata and managed local artifacts. Evaluation includes historical live generation, deterministic recovery tests and a completed two-story annotated benchmark comparing page-only, context and portrait conditioning. The project demonstrates practical multimodal AI engineering and a deployable single-operator application.

## 30-second pitch

I built Booktures, a web reader that adds AI illustrations to fiction PDFs while retaining each original page. Instead of sending isolated pages straight to an image model, it uses structured analysis and a chronological memory of people, places and objects to build a grounded prompt, then reuses character portraits for visual continuity. The backend saves recoverable checkpoints and caches completed work, so users can resume interrupted generation. The frontend presents the result as an illustrated hardcover book. I also designed controlled evaluation and failure tests to understand where the AI succeeds and where it remains unreliable.

## Two-minute explanation

The system begins by validating the PDF, computing a content hash, extracting text and rendering the original pages. A single background job walks the book chronologically. Before a page is analyzed, the context manager retrieves a bounded serialization of previously committed events and entities. Groq outputs a typed scene, evidence and memory updates; validation rejects malformed results and degrades uncertain scenes to text-only pages. Object custody updates account for transfers and holder movement. A prompt builder selects one moment and sends it to Cloudflare FLUX along with relevant character identity portraits, isolated from unrelated scene props. The image, analysis, generation metadata and next memory state are written to disk, then the checkpoint is synchronized with SQLite.

The API separates job submission from polling so the browser does not hold open a request through multiple model calls. The React frontend displays original and illustrated pages together, handles generation progress and offers resume. Cached results are keyed by inputs and recipe settings, preventing incompatible replay. A single writer simplifies consistency on a low-cost host. The main limits come from model semantics and hosted quotas, not just application code. A historical five-page run generated three images and kept two text-only pages; its cached replay performed zero additional provider operations. In a new exploratory two-story comparison, both variants classified all eight pages correctly and contextual analysis passed 29 of 32 annotated criteria compared with 23 of 32 for page-only. Both contextual image variants scored 12/14 on character traits versus 8/14 page-only; portraits did not improve that trait score in this sample. I can explain the difference between integration correctness, narrative accuracy and subjective visual metrics, and why their evidence requires different tests.

## Interview questions and model answers

| Question | Answer |
|---|---|
| Why structured output? | Typed fields let us validate provider shape, separate scene and memory, and safely render deterministic prompts. Schema validity alone does not ensure correctness. |
| How do you avoid spoilers? | Only the current page and bounded state from committed prior pages enter analysis. The application advances memory after the current page and tests input ordering. |
| Why track custody separately from appearance? | A person may move while retaining an object, hand it over, or abandon it. Custody and placement are distinct from how the person looks; separating these reduces prop contamination. |
| How does evidence grounding work? | Normalize current-page PDF text and check the selected quote is a meaningful contiguous excerpt. Semantic entailment is still an annotation-based evaluation question. |
| Why portraits instead of whole previous illustrations? | Isolated head-and-shoulders references carry identity with fewer unrelated props, poses and backgrounds. The image model may still transfer unwanted details. |
| Why is the pipeline sequential? | The next page depends on trusted preceding memory. Parallel generation could violate these dependencies; isolated book jobs could be a future scaling path. |
| How does the cache work? | Content hash identifies a book; recipe/configuration and exact page/context fingerprint guard saved analyses. Successful intermediate assets and versioned checkpoints allow provider-free reuse. |
| Why SQLite? | The single-node workload benefits from transactions, simple operation and persistent metadata. Images and PDFs are too large to require relational storage; managed paths keep the binary lifecycle separate. |
| How is recovery safe? | Writes use temporary files and atomic replacement, checkpoint is authoritative, and catalogue reconciliation repairs interrupted state. Failures preserve a partial result for resume. |
| What is the major privacy/security concern? | Uploaded fiction and art may be private and public generation can exhaust quotas. The deployment gates all private UI/API routes with operator credentials and requires TLS. |
| How do you handle provider rate limits? | Bounded SDK/schema retries exist, and request-start pacing is configurable. Quota exhaustion requires checkpointed resume; retries can consume quota and do not promise success. |
| What is a meaningful baseline? | Keep source, model, analysis prompt and artistic style fixed. Compare empty context against chronological memory, then render the same contextual scene without and with portrait conditioning. |
| How would you measure extraction quality? | Use manually annotated page-level facts about people, appearance, location, custody, temporal events and illustration eligibility. Score each independent criterion and report unsupported claims and coverage. |
| Why not use CLIP alone? | Similarity can miss custody, temporal contradictions and character identity. Explicit visual criteria and blinded human review better align with the project objective. |
| What counts as a fair visual comparison? | Same scene and model settings, isolated output paths, anonymized variant order, multiple recurring scenes, independent reviewers, coverage and missing-image reporting. |
| What do the 3/5 images show? | Functional live verification and a conservative text-only fallback on one story. It doesn't establish generalization or a causal benefit of conditioning. |
| How would you scale? | Profile rendering and checkpoint costs, add bounded job scheduling and isolated per-book work, then evaluate storage requirements. Maintain sequential semantics within each book. |
| How did you verify agent-assisted work? | Be able to trace actual source modules, run tests, explain tradeoffs and independently inspect artifacts. State where tooling assisted with implementation; avoid claiming sole authorship. |

## Design trade-offs and future work

The service favors a single operator and persistent disk on a low-cost host. The model-driven entity representation is compact but alias and entailment errors persist. Text-only fallback reduces invalid visual generation at the cost of lower coverage. Pacing trades latency for quota stability. The bounded prior context improves operational predictability while potentially omitting relevant distant details. Future improvements can use larger annotated corpora, explicit stable entity IDs, stronger entailment evaluation, and verified object/location references. These are future improvements rather than delivered features.

## Demonstration storyboard (2–3 minutes)

| Time | Screen and action | Narration |
|---|---|---|
| 0:00–0:15 | Start on bookshelf showing the legally usable sample | "Booktures illustrates fiction PDFs while preserving their original pages." |
| 0:15–0:35 | Upload original evaluation sample or use preloaded sample | "The API validates the PDF and indexes it by content hash." |
| 0:35–0:55 | Show generation status or a saved live completed result | "A chronological memory and structured evidence guide the scene prompt." |
| 0:55–1:30 | Open reader, move through illustrated pages, switch focus mode and theme | "The original page remains beside the illustration. Portrait conditioning aims to maintain recurring identity." |
| 1:30–1:50 | Show a text-only page and progress/resume controls | "When evidence is uncertain, the page remains readable, and the pipeline can resume after a failure." |
| 1:50–2:10 | Show architecture diagram and evaluation table | "The five-page live integration sample produced three illustrations and reused cached results with no provider calls." |
| 2:10–2:25 | Show tests and GitHub README | "The project combines multimodal pipeline engineering, application reliability and reproducible evaluation." |

Recording: use Windows Snipping Tool screen recording or OBS. Use the isolated demo library, original project sample and approved existing saved live results; do not show your real .env, passwords, private PDF filenames, provider dashboards or API quota details. Record at 1080p with a readable browser viewport and perform one uninterrupted walkthrough. If generation is mocked, label the screen and narration "Offline demonstration — simulated AI responses". Do not present mock images as generated inference. Export MP4, review audio and check for private data, then link only after publication approval. A genuine silent cached-artwork walkthrough has been recorded at [docs/demo/booktures-cached-walkthrough.webm](demo/booktures-cached-walkthrough.webm) (42.32 seconds, 1440 × 960, approximately 6.3 MB). It captures the real browser, existing live-generated art, page navigation, focus mode, a text-only fallback and light theme. It contains no narration or live provider operation. Use the recording script above for a narrated presentation.

Actual screenshots of the browser rendering the historical Recipe 7 live-generated art are in [screenshots](screenshots). A cached-artifact demonstration performs no AI inference. To reproduce it locally from the historical stored assets, build the frontend, set BOOKTURES_DEMO_ROOT to a fresh directory under storage, then run python -m uvicorn experiments.phase14_cached_demo:app --host 127.0.0.1 --port 18082. Open http://127.0.0.1:18082. This is a local-only demonstration.


## Codebase walkthrough for interviews

Start with `src/api.py` (FastAPI) and `frontend/src/App.tsx` (React). The frontend uses `frontend/src/api/client.ts` for requests and `useGenerationJob.ts` for cancellable polling. The library and reader components own the display and navigation state.

- Upload and storage: `upload_manager.py` validates and hashes PDFs. `book_repository.py` and `database.py` store catalogue metadata, validate managed paths and synchronize committed content.
- Processing: `job_manager.py` runs one background job. `pipeline.py` and `page_pipeline.py` prepare pages, recover checkpoints and process each page chronologically.
- AI: `scene_analyzer.py` and `context_manager.py` validate structured source evidence and narrative memory. `prompt_builder.py`, `character_references.py`, `llm_client.py` and `image_generator.py` construct visual prompts, select portraits and communicate with hosted providers.
- Recovery: `storage_manager.py` writes artifacts atomically; fingerprints prevent reuse of incompatible results. JSON checkpoints are authoritative for recovery and SQLite holds the catalogue.
- Production: `deployment.py` mounts the API and built React assets behind operator authentication. `Dockerfile` builds the image and Compose mounts persistent storage.
- Verification: `tests/` isolates HTTP providers with fixtures and tests recovery, validation and storage. `frontend/tests/` covers client and workspace interactions. `experiments/` contains isolated benchmark and mock demo entry points.
