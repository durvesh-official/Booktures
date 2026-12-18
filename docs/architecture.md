# Booktures architecture

Booktures is a single-node web application for illustrated fiction reading. The frontend is React/TypeScript (Vite), the API is FastAPI, and a single background job processes PDFs with hosted structured language and illustration models.

```mermaid
flowchart LR
    U["Reader browser"] --> F["React bookshelf and reader"]
    F --> A["FastAPI /api"]
    A --> J["Single background job manager"]
    A --> R["Book repository"]
    J --> P["Recipe 7 page pipeline"]
    P --> G["Groq GPT-OSS 20B"]
    P --> I["Cloudflare FLUX.2 klein 4B"]
    P --> R
    R --> S[("SQLite catalogue")]
    R --> D[("Managed PDF, PNG and JSON storage")]
```

```mermaid
flowchart TD
    A["Validate, hash and prepare PDF"] --> B["Read current page and committed prior memory"]
    B --> C["Groq structured scene and memory analysis"]
    C --> D["Validate schema and current-page evidence"]
    D -->|Scene supported| E["Build one-frame prompt and select identity portraits"]
    E --> F["Generate or reuse FLUX illustration"]
    F --> G["Atomically persist page result and memory checkpoint"]
    D -->|No reliable scene| G
    G --> H["Synchronize SQLite and reader progress"]
    H -->|Next page| B
```

| Component | Responsibility |
|---|---|
| Upload and page preparation | Validate source and rendering limits, extract digitally generated text, hash document, render original pages. |
| Narrative context and analysis | Bound prior context to 16,000 serialized characters; track identities, locations, object state and ownership. Recipe 7 validates source excerpts, records uncertainty and can fall back to a text-only page while retaining independent memory. |
| Visual prompts and references | Select one frame and generate Manga-Manhwa direction. Carry props are removed from portrait appearance, and up to two prior identity portraits are selected per illustration. |
| Model clients | Groq structured GPT-OSS 20B output; Cloudflare Workers AI FLUX.2 klein 4B image generation. Provider credentials are loaded from environment. |
| Pipeline and storage | Persist versioned checkpoints and page files using atomic replacement. Configuration and input fingerprints reject incompatible cached results. A valid substituted image is outside current provenance guarantees. |
| Catalogue | SQLite stores transactional metadata, synchronizes authoritative JSON checkpoints, tracks deletion and reconciles stale records. |
| API and jobs | FastAPI validates requests, exposes catalogue and page data, starts one background generation job and reports progress. Upload/delete mutations are coordinated with active generation. The upload path bounds actual multipart request bytes before parsing and separately validates the PDF file size. |
| Reader | React renders the personal bookshelf, hardcover reading spread, themes, original page, illustration, progress and recoverable errors. |

The SHA-256 of the PDF names its directory. The original PDF and binary artwork remain on disk. 'pages.json' stores extracted text and render settings; 'analysis/' stores validated page analyses and generation metadata; 'character_references/' stores portrait manifests and assets; 'checkpoint.json' tracks ordered results and chronological memory. A committed checkpoint is authoritative for recovery; SQLite is the application catalogue. Resume validates compatibility and reuses saved work.

Limits: digital text PDFs only, one active job, one operator in production, model-dependent grounding and identity continuity, no guaranteed semantic entailment of matching quotes, no generalization claim from five pages. See [Phase 7 evaluation](phase7_evaluation.md), [Phase 11 evaluation](phase11_evaluation.md) and [deployment](deployment.md).

The production entry point in `src/deployment.py` serves the compiled React application and mounts FastAPI under /api. Operator authentication protects the UI and API, with a separate minimal health endpoint. The local development API stays loopback-bound.
