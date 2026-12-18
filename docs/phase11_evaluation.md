# Phase 11 — Exploratory AI evaluation

**Completed live run, 2026-12-18.** Two original four-page stories, 16 structured analyses, three visual conditions, 21 scene images and four identity portraits. The separately approved request caps were 32 Groq and 28 Cloudflare. Actual attempted requests were 16 and 25, with zero judge API requests and zero retries. All 25 original generated PNGs decoded and were 1024 × 1024.

## Dataset and comparison

The five-page Forgotten Temple is a methodology-development example rather than a final test story. The final exploratory set is [phase11_dataset.json](../experiments/phase11_dataset.json), released under CC0-1.0. It includes 8 pages, 32 explicit semantic checks shared by each analysis variant, seven illustration-eligible pages, one nonnarrative page and two independent stories:

| Story | Topics |
|---|---|
| Tidal Signal (4 pages) | Recurring Iona and Ravi, outfit change, brass lantern transfer and abandonment, lighthouse/harbor movement, a reported memory and dialogue. |
| Glass Orchard (4 pages) | Recurring Nessa and Tomas, apron change, abandoned green glass key, workshop/orchard movement, nonnarrative discussion page, earlier details needed after a page gap. |

Materialize both stories as digitally generated PDFs with 'python -m experiments.phase11_dataset_pdf storage/phase11_dataset_pdfs'. Both four-page PDFs were generated and re-extracted successfully with normalized text equality. The benchmark analyzes the annotated page texts directly. It is a small synthetic controlled study, and its three-page-long dependencies do not represent a full novel.

| Variant | Text input | Image input |
|---|---|---|
| Page-only | Current page only | Same Recipe 7 scene prompt, no portraits |
| Contextual | Current page plus bounded chronological memory | Same contextual scene prompt, no portraits |
| Contextual conditioned | Exactly the same contextual scene output | Same prompt plus the existing portrait-selection instructions and reference bytes |

Each book and text condition has a fresh output directory. Only committed earlier context is passed to the contextual analyzer, and the page-only condition receives an empty context. The two contextual image conditions deliberately share the analysis output to isolate reference conditioning. Their image requests are independent. The model, analysis prompt, artistic style, output resolution and completion cap were held fixed. Groq model openai/gpt-oss-20b; Cloudflare @cf/black-forest-labs/flux-2-klein-4b; 1024 × 1024 PNG; two portraits per book maximum; no image seed is exposed by the existing client. The order was fixed and only one image per eligible page/condition was sampled.

The offline rehearsal passed with zero provider operations, and a mocked full-path test verified variant and chronological isolation and summary generation. The live runner disabled SDK transport retries, retained at most one schema retry and paced Groq request starts 65 seconds apart.

## Actual narrative results

| Objective metric | Page-only | Contextual |
|---|---:|---:|
| Evaluated pages | 8/8 | 8/8 |
| Eligibility true positives / true negatives | 7 / 1 | 7 / 1 |
| Eligibility false positives / false negatives | 0 / 0 | 0 / 0 |
| Accepted scene anchor validation | 7/7 | 7/7 |
| Accepted object evidence records | 10 | 8 |
| Application-recorded semantic issues | 0 | 0 |

The evidence validator confirms current-page excerpt presence for accepted scenes and object updates. The raw object evidence count measures extracted updates, with unchanged objects intentionally carried by contextual memory rather than re-emitted. A valid source quotation does not establish semantic entailment.

A single AI-assisted reviewer inspected the saved text analyses against the dataset criteria. Scene-level criteria were scored against the scene fields used for generation (excluding the quote), and end-of-page criteria against the saved memory state or the page-only update when applicable. Each conjunctive criterion requires all its stated facts. Unretained prior memory in the page-only condition counts as missing on the retained-memory criterion. Scores measure annotated criterion coverage, with no independent human adjudication.

| Book / page | Page-only | Contextual | Selected findings |
|---|---:|---:|---|
| Tidal 1 | 4/4 | 3/4 | Contextual scene omits the boat although its summary mentions it. |
| Tidal 2 | 3/4 | 4/4 | Both captured Ravi's transfer and the hanging coat; page-only lost the established yellow color. Contextual lists actions spanning several story instants; both record the hook as holder and retain stale worn-coat appearance. |
| Tidal 3 | 3/4 | 4/4 | Contextual moved Ravi's lantern to the harbor and retained prior appearance. Page-only lost custody and silver hair. Neither scene dramatized the recalled lamp failure. |
| Tidal 4 | 2/4 | 3/4 | Both capture the blue coat and lighthouse; both incorrectly use stone step as the lantern holder. Contextual retains Ravi's silver hair. |
| Glass 1 | 3/4 | 4/4 | Page-only scene omits pear tree. Contextual includes it and panes, but its memory interprets the orchard as glass trees. |
| Glass 2 | 3/4 | 3/4 | Page-only calls oak bench the key holder. Contextual correctly records holderless placement, but scene misses the white apron and memory introduces an unsupported broken-clock placement on the bench. |
| Glass 3 | 2/3 | 3/3 | Both skip non-story text. Contextual retains the trusted workshop memory across the skip. |
| Glass 4 | 3/5 | 5/5 | Page-only loses Nessa's shaved head and Tomas's spectacles. Both omit the abandoned key from the frame and retain its workshop placement in the available state. |
| **Total** | **23/32 (71.9%)** | **29/32 (90.6%)** | Small exploratory descriptive comparison. |

Important failures include explicit location-as-custodian mistakes, retained stale clothing in memory, the page-only first lighthouse description inventing stone/cliff details, time-of-day speculation, and the contextual scene mixing earlier transfer and later coat removal. Context helps recover visual traits and cross-page possession, but none of these source-entailment defects triggered application issues. A reliable quotation and accepted schema are narrower than accurate world state.

## Visual review

All eligible pages have a matched image in the three conditions (7 images each). Four additional images are character portrait assets. The reviewer first examined 21 randomly ordered, anonymized images with only story and page labels. Each category was scored 0 (absent/contradicted), 1 (partial), or 2 (present), then the variant key was revealed. The ratings are the author's AI assistant's subjective assessments, not independent human scores, and image quality is judged at the comparison-sheet scale. Equal weighting is used only for this exploratory descriptive aggregate.

| Visual criterion (max 14 per category) | Page-only | Contextual | Contextual + portrait |
|---|---:|---:|---:|
| Source alignment | 12 | 11 | 12 |
| Character trait accuracy | 8 | 12 | 12 |
| Important object representation | 9 | 8 | 9 |
| Location | 14 | 11 | 12 |
| Artistic quality / artifact avoidance | 14 | 14 | 13 |
| **Total (max 70)** | **57 (81.4%)** | **56 (80.0%)** | **58 (82.9%)** |

Recurring visual traits were more consistently preserved by both contextual conditions. Ravi's silver hair appeared in 1/3 page-only appearances and 3/3 in each contextual condition. Nessa's shaved head appeared in 1/3 page-only appearances and 3/3 in each contextual condition. Tomas's spectacles appeared in 1/2 page-only appearances and 2/2 in each contextual condition. The same explicit character-trait score was achieved with and without portrait conditioning, so this run gives no measurable incremental trait-score benefit from the reference step. Iona's blue coat appeared in all three final images; the white apron was absent from both contextual workshop images. A prior lantern was missing in all three harbor images. The conditioned lighthouse transfer image depicts a duplicate yellow coat on Iona and the hook, and the unconditioned contextual image gives Ravi a yellow coat. Page-only performed better on location in this small sample. These failures follow both analysis omissions and stochastic image generation. The overall scores do not establish a statistically significant benefit of any condition.

![Labelled paired outputs](evaluation/phase11_visual_comparison.png)

The [individual narrative criterion scores](evaluation/phase11_narrative_ratings.csv), [individual visual rubric scores](evaluation/phase11_visual_ratings.csv), [variant key](evaluation/phase11_visual_key.csv) and [machine-readable results](evaluation/phase11_results.json) preserve the review. The original anonymous sheet is in storage/phase11_live/visual_review/contact_sheet.png. A future independent human reviewer can use the same rating rubric and anonymized images.

## Operational results

| Metric | Page-only | Contextual |
|---|---:|---:|
| Analysis requests | 8 | 8 |
| Input tokens | 14,339 | 15,965 |
| Completion tokens | 14,616 | 14,186 |
| Reasoning tokens within completion | 12,544 | 11,902 |
| Mean reported provider processing time | 2.124 s | 2.066 s |
| Mean analysis wall time including intentional pacing | 52.531 s | 53.875 s |
| Estimated metered Groq cost | $0.00770 | $0.00782 |

| Image stage | Requests incl. portraits | Mean (range) | Estimated neurons | Metered-equivalent USD |
|---|---:|---|---:|---:|
| Page-only, no reference | 7 | 4.627 s (3.075–6.155) | 729.40 | $0.00802 |
| Contextual, no reference | 7 | 5.548 s (3.487–6.792) | 729.40 | $0.00802 |
| Contextual, conditioned including four portraits | 11 | 10.227 s (6.075–13.531), n=7 scene stages | 1,205.27 | $0.01326 |

![Observed stage latency](evaluation/phase11_stage_latency.png)

Combined totals: 30,304 input and 28,802 completion tokens (59,106 combined), including 24,446 reported reasoning tokens. Mean reported Groq provider processing time was 2.095 s (range 0.449–2.913 s), and mean SDK wall time including pacing was 53.184 s. The elapsed span from experiment directory creation to final operation report was approximately 994.1 s (16 minutes 34 seconds), including deliberate waits and image work. This is not a typical unpaced per-book pipeline latency.

Estimated metered cost was $0.01552 Groq plus $0.02930 Cloudflare, totaling **$0.04483**. Cloudflare's estimated usage is 2,664.07 neurons from 100 output tiles and 11 reference tiles, assuming each 480px reference bills one 512px tile. These are metered-equivalent estimates, not verified invoice charges. Published free limits at the time were 100 Groq requests/day, 8,000 TPM, 200,000 TPD and 10,000 Cloudflare neurons/day. This run consumed approximately 16% of the daily request limit, 29.6% of the daily token allowance and 26.6% of the daily image-neuron allowance in isolation. Account-specific remaining quota and actual billed charges are unknown. No paid service or additional judge calls were made.

Sources checked 2026-12-18: [Groq limits](https://console.groq.com/docs/rate-limits), [GPT-OSS 20B pricing](https://console.groq.com/docs/model/openai/gpt-oss-20b), [Workers AI pricing](https://developers.cloudflare.com/workers-ai/platform/pricing/).

## Historical cache result and reproducibility

The earlier Recipe 7 archive audit decoded all nine PNGs and verified its report status, with three illustrations and two text-only pages. The historical cache-prepared production generation run took 38.370 seconds with four Cloudflare requests and zero Groq operations. Completed-book replay took 0.088 seconds and performed zero provider requests. This current benchmark uses isolated cold variant outputs and does not claim a new cache-performance measurement.

From the project root in the existing environment:

    python -m experiments.phase11_evaluate --audit
    python -m experiments.phase11_evaluate --output storage/phase11_rehearsal_new
    python -m experiments.phase11_dataset_pdf storage/phase11_dataset_pdfs_new

The approved completed live command was:

    python -m experiments.phase11_evaluate --live --groq-limit 32 --cloudflare-limit 28 --output storage/phase11_live

Do not repeat the live command without separate budget approval. The raw operation report, page analyses, memory snapshots, portrait files and generated images are under storage/phase11_live. Run 'python -m experiments.phase11_summary storage/phase11_live' on a completed fresh run before ratings are created; this anonymizes outputs and produces a review template. After ratings are entered, 'python -m experiments.phase11_review_report storage/phase11_live docs/evaluation' recreates the published comparison and aggregate. The original run retained exactly the authorized configuration and stayed below both caps.

## Recommendations and limitations

- Keep text-only fallback and chronological memory. The multi-story result supports a small descriptive benefit for retained narrative facts and recurring visual traits.
- Distinguish physical placement from character custody with typed identities and a revised-recipe test. Improve evidence entailment and detect sequential actions mixed into a frame; avoid treating an accepted quotation as proof.
- Track clothing separately from stable appearance so scene updates retain explicit outfit changes. Narrow portrait conditioning to stable identity traits and test whether reference prompts propagate clothing.
- Broaden the evaluation to longer fiction and multiple independent reviewers. This tiny dataset, one sample per image condition and a single AI-assisted review cannot establish generalization or causal significance.
- Reasoning tokens accounted for approximately 84.9% of completion usage. A separately authorized controlled effort comparison could measure quality versus token cost. Reasoning-effort optimization and recurring non-character reference conditioning were not separately tested in this budget.
- Configure provider-aware pacing for small free-tier books and retain bounded retries/checkpoint recovery. The reported run completed without a schema or transport retry; it does not establish performance under sustained provider rate limits.

Phase 11's approved exploratory multi-story experiment, rubric assessment, latency and cost report are complete. Independent human review, larger-corpus evaluation, reasoning-effort ablation and recurring location/object conditioning remain future research.
