# Booktures

AI-powered illustrated fiction reader built with **React, TypeScript, FastAPI, SQLite, Groq and Cloudflare Workers AI**.

Booktures turns digitally generated fiction PDFs into an illustrated reading experience. Pages remain accessible alongside generated art, while chronological narrative memory and character portrait conditioning help preserve story continuity across illustrations.

![Booktures illustrated reader using saved live Recipe 7 artwork](docs/screenshots/reader.png)

[42-second cached-artwork walkthrough](docs/demo/booktures-cached-walkthrough.webm) · [Bookshelf](docs/screenshots/bookshelf.png) · [Text-only fallback](docs/screenshots/text-only.png) · [Mobile reader](docs/screenshots/mobile-reader.png)

The silent walkthrough shows previously generated illustrations in the working reader, with no live inference.

## Features

- Responsive bookshelf and hardcover reader with dark/light themes and focus mode.
- PDF upload, page extraction, original page renders and text-only fallback.
- Structured, source-anchored scene analysis with character, location and object custody memory.
- Context-aware illustration prompts and reusable character identity portraits.
- Resumable background jobs, cached illustrations, transactional catalogue and recoverable storage.

## Architecture

```mermaid
flowchart LR
  R["React reader"] --> A["FastAPI"]
  A --> J["Background job"]
  J --> P["Chronological Recipe 7 pipeline"]
  P --> G["Groq scene analysis"]
  P --> C["Cloudflare FLUX generation"]
  P --> S[("SQLite + files")]
  S --> A
```

[Architecture](docs/architecture.md) · [Evaluation methodology](docs/phase11_evaluation.md) · [Reliability](docs/phase12_reliability.md) · [Final code audit](docs/final_code_audit.md) · [Deployment](docs/deployment.md) · [Product](PRODUCT.md) · [Design](DESIGN.md)

## Quick start on Windows

Requirements: Python 3.14.6, Node.js 24 and npm, provider accounts for real generation.

```powershell
git clone https://github.com/durvesh-official/Booktures.git
cd Booktures
python -m venv .venv
. .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m uvicorn src.api:app --host 127.0.0.1 --port 8000
```

Set the Groq and Cloudflare credentials in the root .env before starting real generation. Use the second terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173. Development API docs are at http://127.0.0.1:8000/docs. See deployment instructions for the restricted operator-only container. Never publish the unprotected development API.

## Verification and evaluation

```powershell
python -m pytest -q
python -m pip check
cd frontend
npm test
npm run lint
npm run build
```

Historical Recipe 7 evaluation used a five-page fictional sample. Three pages were illustrated, two were conservatively text-only, and generation replay used zero provider operations. The cached-analysis generation run took 38.370 seconds and cached replay 0.088 seconds on the local machine. These are one-run historical observations. The completed exploratory eight-page, two-story experiment compared page-only and contextual analysis, plus paired image generation with and without portraits. Both text variants classified eligibility correctly on all 8 pages. An AI-assisted review of 32 annotated narrative criteria found 23/32 passing for page-only and 29/32 for contextual. A separate anonymized visual review of 21 scene images found stronger character-trait scores in both contextual variants (12/14 versus 8/14 page-only), with no measured incremental trait-score benefit from portrait conditioning. The small synthetic dataset and single AI-assisted reviewer limit generalization.

| Phase 11 comparison | Page-only | Contextual | Contextual + portraits |
|---|---:|---:|---:|
| Narrative criterion coverage | 23/32 | 29/32 | Same analysis |
| Character visual score | 8/14 | 12/14 | 12/14 |
| Overall visual score | 57/70 | 56/70 | 58/70 |

| Verification | Observed |
|---|---|
| Final Python suite (Windows) | 440 passed, 1 skipped |
| Final Python suite (Linux container, no network) | 441 passed |
| Frontend | 18 passed; lint and build passed |
| Historical illustration coverage | 3/5 pages |
| Historical cached replay | 0 additional provider requests |
| New controlled experiment | 16 Groq requests, 25 Cloudflare requests, 21 scene images + 4 portraits |
| Estimated metered-equivalent experiment cost | $0.04483 (actual billing unknown) |

[Full evaluation report](docs/phase11_evaluation.md) · [Paired visual comparison](docs/evaluation/phase11_visual_comparison.png) · [Measured results JSON](docs/evaluation/phase11_results.json)

Local Docker deployment was built and verified with an isolated persistent volume, protected API access and restart recovery. Public hosting was deferred by choice.

## Limitations

The pipeline depends on hosted model quota and response accuracy. Matching evidence quotations establish presence but do not establish all semantic claims. Portrait conditioning may introduce or miss visual details. Image correspondence and semantic generalization require broader evaluation and independent human review. The service is currently single-operator; uploads and generated artwork stay local unless the operator deploys it. No OCR or multi-user account infrastructure is implemented.

[Roadmap](docs/development_roadmap.md) · [Completion checkpoint](docs/completion_progress.md)
