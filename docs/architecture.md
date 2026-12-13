# Booktures architecture

The Phase 7 entry point is `src.pipeline.process_book(pdf_path, storage_root, config=..., resume=True, on_progress=...)`. It accepts a digitally generated fiction PDF and returns ordered original and illustrated page paths, skip reasons and failure diagnostics.

```mermaid
flowchart TD
    A["Validate, hash and prepare PDF"] --> B["Read prior narrative context"]
    B --> C["Analyze current page with Groq"]
    C --> D["Build scene prompt and select portraits"]
    D --> E["Generate illustration with Workers AI"]
    E --> F["Commit page result and narrative checkpoint"]
    C -->|"No scene"| F
    F -->|"Next page"| B
```

| Module | Responsibility |
|---|---|
| `pdf_processor`, `page_preparation` | Validate the PDF, extract and clean text, cache extraction and render original pages. Deterministically skip recognizable nonnarrative pages. |
| `context_manager` | Serve up to 16,000 serialized characters from committed pages. Propagate valid holder movements across full retained memory. Persist uncertain object identities and exclude their stale records from possession context and inferred movement until grounded updates resolve them. |
| `scene_analyzer`, `schemas` | Project single grounded object records into memory and evidence views. Recipe 7 filters unsupported and ambiguous updates before persistence, records structured issues, and skips illustrations when evidence or continuity is uncertain. |
| `prompt_builder`, `character_references` | Render scene data in a single-frame Manga-Manhwa prompt. Strip explicit carried-prop clauses from appearance and condition on up to two existing or newly allocated identity portraits per image. |
| `llm_client`, `image_generator` | Use environment-configured Groq structured output and Cloudflare FLUX.2 klein 4B multipart generation. Groq logs request sizes, wall time, available provider usage and retry outcomes. |
| `page_pipeline`, `pipeline`, `storage_manager` | Persist analyses, generation prompts, PNGs and checkpoints. Recover a successful analysis or illustration saved before a checkpoint. |
| `progress` | Emit stage timing, progress and exception type. Successful page progress follows checkpoint persistence. |

## Storage and recovery

The SHA-256 of the PDF names its book directory. `pages.json` contains extracted text and the render settings. `analysis/` contains the validated scene and memory update, with the generation prompt and reference digests when applicable. `character_references/` contains the persistent portrait manifest and images. `checkpoint.json` records committed pages and the chronological memory snapshot.

Writes use flushed temporary files and same-directory atomic replacement. The pipeline uses recipe and configuration fingerprints to reject incompatible checkpoints, including differences in the configured Groq model and endpoint. Portrait manifests check the portrait recipe, image model, dimensions, style and budget. Use a fresh storage root for a different generation recipe to retain historical artifacts. Process one writer per book and storage root. Multi-process coordination, transactional storage and repair tooling are future work.

## Scope

Evidence validation normalizes typographic text and checks current-page quotations. Structurally valid semantic failures can degrade to a text-only page with independent memory updates. Malformed responses, exhausted provider failures and incompatible cached data still stop processing. The model interprets chronology, resolves aliases and decides which objects matter. FLUX may ignore restrictions or vary recurring geometry despite identical text. See [Phase 7 evaluation](phase7_evaluation.md) for live comparisons, the validation audit and Recipe 7 verification status. SQLite, FastAPI and Streamlit remain roadmap phases.

Recipe 7 completed live analysis across a rate-limit interruption. The subsequent live generation verification replayed all five analyses through the production pipeline from a separate destination. It generated three illustrations and one Ethan portrait with four Cloudflare requests and zero Groq requests. Pages 4 and 5 retained their readable original renders and committed narrative memory as text-only skips. The final checkpoint matches the analysis-only memory. The completed-book rerun reused that checkpoint with zero provider operations. This verifies production integration and cache reuse for the five-page sample.
