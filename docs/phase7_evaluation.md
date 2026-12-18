# Phase 7 evaluation

## Initial audit

The local baseline was 259 passing tests in 29.53 seconds. Git HEAD was `f85cf86` at Phase 6. Phase 7 integration, tests and live outputs were present in the working tree and ignored storage. The audit used earlier project discussions, repository history, source and tests, the Phase 5 and 6 evaluations, and the original Phase 7 PDF, page analyses, reference manifest, images, checkpoint and benchmark. A verified working-tree backup excluded credentials and generated storage.

| Area | Initial finding |
|---|---|
| Chronology | The analysis payload is sequential and contains no future-page text. Scene selection can still reconstruct an earlier event mentioned on the current page and merge it with the actual scene. |
| Character references | Both saved appearance records include handheld props. The two portrait prompts passed them through verbatim, and the original portraits visibly show the staff and lantern. |
| Possession and placement | The original page 5 update released the staff but recorded only the broad temple location. The map remained assigned to the temple, and the omitted lantern update left it there as well. |
| Environment | The temple exterior memory included two statues, but the scene dropped them. The circular chamber and entrance shared one location name. The pedestal was never retained as its own recurring object in the saved object records. |
| Generation | Portrait reuse helps identity. It also supplied pixels for props that could be copied. A wordless prompt did not prevent the speech bubble on page 4. |
| Cache and recovery | Per-file atomic writes and checkpoint validation support sequential retry. A valid but substituted PNG is not proven authentic, and atomic replacement does not coordinate simultaneous writers. Corrupt committed results fail closed. |
| Scaling | Prompt context is bounded while checkpoints rewrite the full snapshot. The original PDF pages are all rendered and checked on startup. These costs increase with book length. |
| Secrets and diagnostics | Environment configuration and local ignore rules keep credentials out of tracked files. Tests initially relied on individual mocks. The revised suite blocks real HTTP transport and disables dotenv. Provider failure text is kept out of Cloudflare exception messages. |

## The Forgotten Temple

| Page | Evidence from original recipe | Revised acceptance criteria |
|---|---|---|
| 1 | The appearance and portrait prompt both included the staff. | Young explorer with the established hair and cloak; staff in his right hand in the scene only; misty pine forest. |
| 2 | Analysis stored the two statues in memory and omitted them from the scene and prompt. The image lacks statues and looks like Ethan is emerging from the doorway. | Show the vine-covered entrance and two weathered statues when depicting the approach; preserve direction and the staff grip. |
| 3 | The analysis substituted gazing for the interrupted reach. The illustration shows a large blue crystal cluster on an ornate pedestal. | Depict the halted reach or reaction to footsteps in the circular cracked chamber, with the glowing blue crystal on the central carved pedestal. |
| 4 | The analysis invented a pointing gesture and supplied an explicit warning action. The image has a speech bubble and changes the crystal to a small single shard and the pedestal to a glyph-covered block. | Convey the warning with an evidenced pose or expression. Keep the crystal and pedestal visually consistent, distinguish carved marks from lettering and omit speech bubbles. |
| 5 | The source says Ethan **had left** the staff beside the pedestal. The analysis selected the past abandonment together with Mira's later walk and the forest sunset. The prompt requested the staff and pedestal, and Ethan's reference showed the staff. The image shows the pedestal outdoors, the map resting on it and Ethan still holding the staff. | Show one sunset frame in the forest, both looking back toward the temple, Ethan with the map and Mira with the lantern. The staff and pedestal stay out of the frame. |

The original scene and generation prompt alone explain why FLUX drew the misplaced props. The references provide a second path for contamination. Their individual effect cannot be measured from one image.

## Implemented changes and deterministic comparison

The revised analysis adds a verified current-page excerpt, clearer frame selection rules, and holder movements. At checkpoint commit, holder movements propagate to unchanged possessions in complete retained memory, including records omitted from the LLM prompt. Explicit object updates retain their ownership, state and location. Previously recorded holderless or terminal-state objects do not follow a holder. Related possessions receive priority within the bounded context. The quote and structured holder movements are preserved for inspection and recovery. The quote stays out of the image prompt. The pipeline uses recipe 3, and the portrait recipe retains version 2 because its prompt and inputs were unchanged in this review.

The illustrative prompt uses the selected frame and keeps dialogue visual. Portraits are requested as neutral head-and-shoulders images and remove explicit carried-prop clauses from the appearance field. The image prompt restricts the intended use of references to identity. The existing Manga-Manhwa style and provider stack are retained. Both recipe versions were incremented to reject stale caches.

A mocked regression uses a different story with a previously abandoned pole, two carried objects and a later riverbank scene. It verifies that the abandoned pole stays at the kiln, the map-equivalent chart and lamp follow their holders, and the selected scene prompt and portrait omit the pole. The regression also rejects an excerpt absent from the current page. These tests exercise the code paths with controlled provider responses. They cannot measure Groq's semantic accuracy or FLUX's visual adherence.

## Original live measurements

| Metric | Original run |
|---|---:|
| Completed / failed | 5 / 0 |
| Analysis / new portraits / illustrations | 5 / 2 / 5 |
| First run / cached run | 95.004 s / 0.139 s |
| Repeated API operations on cached run | 0 reported |
| Mean illustration size | 1.802 MiB |
| Total book storage before benchmark JSON | 12.374 MiB |

The original benchmark JSON records times and operation counts. The five PNGs decode, the two portrait checksums match the references recorded in the analysis files, and storage sizes independently reproduce the reported values. The cached timing and operation count come from the original run and its guarded cache-check script. The historical 84.8/100 Phase 7 visual score was subjective.

## Mocked scalability and recovery

The full Python 3.14.6 suite finished with **280 passing tests in 27.70 seconds**. Existing tests retained their assertions, with provider mocks updated to match the expanded schema. A full benchmark run measured the following on the local Windows host.

| Metric | Historical report | Revised mocked run |
|---|---:|---:|
| 300-page processing | 10.401 s | 11.759 s |
| Illustrated / skipped | 271 / 29 | 271 / 29 |
| Remembered characters | 272 | 272 |
| Maximum context | 15,709 chars | 15,678 chars |
| Portrait allocations | 4 | 4 |
| Mean checkpoint time | 7.8 ms | 8.4 ms |
| Successful analysis / illustration operations repeated on recovery | 0 / 0 | 0 / 0 |

The timings come from single runs. They do not establish a performance improvement.

The 100-page test interrupts after page 41's illustration write, resumes from the 40-page checkpoint and verifies zero repeated successful analysis or illustration operations.

## Revised live comparison

An earlier attempt in an allowlisted environment was blocked before startup. The completed recipe 3 run is now present locally in both the revised archive and its extracted directory. All 21 archived files matched the extracted files byte for byte. The narrative page records are identical across runs. Both sets of five illustrations and two portraits decoded. Each run passed all seven illustration-to-portrait SHA-256 comparisons, and the portrait manifests identify Ethan on page 1 and Mira on page 4.

| Metric | Original | Revised recipe 3 |
|---|---:|---:|
| Completed / failed | 5 / 0 | 5 / 0 |
| Analysis / new portraits / illustrations | 5 / 2 / 5 | 5 / 2 / 5 |
| Initial run | 95.004 s | 185.777 s |
| Cached run | 0.139 s | 0.149 s |
| Cached provider operations | 0 reported | 0 recorded |
| Analysis stage total | 30.537 s | 75.899 s |
| Portrait preparation total | 19.044 s | 63.043 s |
| Illustration stage total | 45.336 s | 46.642 s |
| Mean illustration size | 1.802 MiB | 1.771 MiB |
| Total book storage before benchmark JSON | 12.374 MiB | 12.028 MiB |

Revised completed events report the following measurements.

| Page | Analysis (s) | Portraits (s) | Illustration (s) | Active context (characters) |
|---|---:|---:|---:|---:|
| 1 | 2.773 | 53.848 | 7.678 | 94 |
| 2 | 3.631 | 0.017 | 10.742 | 881 |
| 3 | 10.696 | 0.017 | 7.938 | 996 |
| 4 | 27.597 | 9.125 | 10.171 | 1,182 |
| 5 | 31.202 | 0.036 | 10.113 | 1,674 |

Ethan's portrait stage rose from 10.017 to 53.848 seconds, accounting for 43.831 seconds of the 43.999-second increase in total portrait preparation. Mira's rose from 8.945 to 9.125 seconds. The first measurement includes preparation and storage around generation. One outlier cannot identify a systematic regression or isolate provider time.

Pages 4 and 5 account for about 80% of the increase in analysis stage time. The active context stayed below 11% of the 16,000-character limit. The stage timings include structured generation, local validation and storage. The benchmark has no token counts, provider timing, finish reasons or retry counts. It cannot distinguish schema processing, reasoning, queueing or a retried request. The client leaves reasoning effort to the provider and caps completions at 4,096 tokens. The installed Groq SDK defaults to two transport retries on eligible failures, in addition to the application's bounded retry for a provider schema rejection. The 30-second request timeout does not cap the full stage. See [Groq reasoning](https://console.groq.com/docs/reasoning) and [Groq Python SDK](https://github.com/groq/groq-python#retries).

### Original stage timing and artifact inventory

The original live run recorded 30.537 seconds for analysis, 19.044 seconds in portrait preparation, 45.336 seconds for illustration generation and storage, 0.067 seconds for PDF preparation and 0.013 seconds across six checkpoint writes.

| Original illustration | Size in bytes |
|---|---:|
| Page 1 (local-only: `../storage/books/4260e8dcee9c8c2434461561a6273f668994e72b84c058ad0ad2409062ff9b32/illustrations/page_001.png`) | 1,977,519 |
| Page 2 (local-only: `../storage/books/4260e8dcee9c8c2434461561a6273f668994e72b84c058ad0ad2409062ff9b32/illustrations/page_002.png`) | 1,928,028 |
| Page 3 (local-only: `../storage/books/4260e8dcee9c8c2434461561a6273f668994e72b84c058ad0ad2409062ff9b32/illustrations/page_003.png`) | 1,782,985 |
| Page 4 (local-only: `../storage/books/4260e8dcee9c8c2434461561a6273f668994e72b84c058ad0ad2409062ff9b32/illustrations/page_004.png`) | 1,841,116 |
| Page 5 (local-only: `../storage/books/4260e8dcee9c8c2434461561a6273f668994e72b84c058ad0ad2409062ff9b32/illustrations/page_005.png`) | 1,917,033 |
| Ethan portrait (local-only: `../storage/books/4260e8dcee9c8c2434461561a6273f668994e72b84c058ad0ad2409062ff9b32/character_references/portrait_00001_680f1f621bf270c6e848f72f1f8b5a8e224b793ea4bfb51884347f897d72bc76.png`) | 1,630,915 |
| Mira portrait (local-only: `../storage/books/4260e8dcee9c8c2434461561a6273f668994e72b84c058ad0ad2409062ff9b32/character_references/portrait_00004_1db9223d6fccbcb12df0880f8e358d2d96f074d814fd0dbdf4cf05444d12390d.png`) | 1,626,506 |

### Weighted visual comparison

The ratings below are the supplied independent subjective assessments. The revised total as reported was 88.6. Applying the weights to the displayed integer ratings gives 88.50, so both figures are retained. The inspection here reproduces the visual observations qualitatively and uses no second numerical scoring pass.

| Criterion | Weight | Original | Revised |
|---|---:|---:|---:|
| Narrative accuracy | 20% | 79 | 85 |
| Prompt adherence | 15% | 80 | 86 |
| Character accuracy | 15% | 93 | 95 |
| Character consistency | 20% | 92 | 94 |
| Location and object accuracy | 10% | 65 | 69 |
| Artistic consistency | 10% | 94 | 94 |
| Visual quality | 5% | 90 | 93 |
| Artifact avoidance | 5% | 85 | 92 |
| Weighted total from displayed ratings | 100% | 84.80 | 88.50 |

| Artifact | Local observations and attribution |
|---|---|
| Portraits and page 1 | Both revised portraits and manifest prompts exclude carried props. Page 1 clearly depicts Ethan gripping the staff. The illustration uses both hands, whereas the source explicitly names his right hand and the revised scene prompt gives no handedness. |
| Page 2 | Wooden doors and the threshold are clearer. The scene and prompt say Ethan steps inside. With Ethan facing the viewer and a bright opening behind him, the direction still reads ambiguously to me. Both illustrations omit the statues. Original location memory retains them. Revised location memory, scene and prompt all omit them, even though the current source specifies two beside the entrance. |
| Page 3 | The revised reach is visible. An earlier reach is an eligible frame. The saved analysis puts footsteps in atmosphere while its action and focus describe the reach. The illustration conveys little visible interruption. A frame anchored at the interruption would need a visible halted gesture or reaction in the scene fields. |
| Page 4 | The revised image has no speech bubble. Ethan's staff overlaps the crystal area without a source instruction for that placement. The prompt combines emergence, warning, lowering and examination and gives no exact staff placement. Mira has a distinct glow at her raised hand alongside the hanging lantern, although the prompt specifies one lantern. Across pages 3 and 4, the crystal changes from an upright point to a low faceted form, and the pedestal's proportions and surfaces vary. The prompts specify broad traits and use character references. They provide no fixed object geometry, so object memory alone would leave room for image-model drift. |
| Page 5 | The original image shows the pedestal outdoors. The revised image removes it and shows the temple entrance, but Ethan appears to grip a staff and carries no identifiable map. The revised excerpt reports that Ethan previously left the staff. The scene and prompt combine that chamber placement with a forest setting and omit the map. The staff-in-hand rendering also departs from the prompt's stated floor placement. Clean reference portraits rule out staff pixels in the revised reference inputs. |

Recipe 3 registers no crystal on page 3 and no map on page 5, even though its summaries mention both. Neither has a structured object record anywhere in the revised analyses or final checkpoint. The original checkpoint contains both, with the map still assigned to the temple. The revised checkpoint correctly keeps the staff holderless in the circular chamber and moves the lantern with Mira to the ancient forest. The evidence locates the crystal and map failure upstream of the context merge.

## Recipe 4 offline implementation

The Phase 7 analysis operation now returns a frame-time classification and current-page evidence for new or changed persistent objects. It distinguishes an enacted moment, a dramatized flashback and background reports. The report classification is rejected for a selected frame. The prompt establishes the frame's instant before asking for location, pose and custody, and separately asks for cumulative memory through the end of the page. This follows the distinction between source order and event order in [A survey on narrative extraction from textual data](https://link.springer.com/article/10.1007/s10462-022-10338-7).

Object coverage is required independently of scene selection. The analyzer reviews discoveries, goal-relevant objects, consequential possession changes and recurring visual focal points. Durable fixtures can be recorded in location descriptions. Coverage names must match the explicit object updates, and each item must supply a current-page excerpt. Both the frame classification and object evidence are saved with the analysis. Evidence stays outside the image prompt and the continuity snapshot. Explicit memory updates and deterministic travel propagation still use the original merge path. Strict structured output enforces shape, and local validation checks these cross-field constraints. A jointly omitted object or a mislabeled event can still pass. Invalid cross-field evidence fails at analysis before image work. It can be retried through the existing resume path. No extra semantic call or automatic retry was introduced. See [Groq Structured Outputs](https://console.groq.com/docs/structured-outputs).

The Phase 7 prompt now states its rules directly instead of prepending Phase 7 requirements to the full Phase 6 prompt. For a fixed short sample the prompt decreased from about 8.9k to 4.9k characters. Its compact JSON schema increased from 2,842 to 3,346 characters with one extra record definition. These are character measurements. The provider's effective token cost and decoding latency need live measurement. The client logs prompt and schema sizes, request wall time, outcome, usage and provider timing when supplied, plus explicit schema retry numbers. Enable INFO for `src.llm_client` and the Groq SDK logger `groq._base_client` to capture application diagnostics and transport retry notices. The logs added here exclude prompt bodies, completion text and credentials.

This work introduced pipeline recipe **4** with portrait recipe 2. Offline regressions cover a completed abandonment with context clipped, a quoted background event rejected as a frame, an earlier possession before transfer, an enacted flashback, a newly discovered object outside the frame, incidental details, missing or invalid object evidence and snapshot round trips.

The full offline suite passed **287 tests in 28.56 seconds**, including the existing 300-page scalability and interruption recovery tests. `git diff --check` and the whitespace check for untracked Phase 7 files passed. This review consumed zero live provider calls.

## Recipe 4 analysis-only preparation

The approved five-page experiment is prepared in the ignored `manual_test.py` entry point. The historical full-generation script was preserved byte for byte in `storage/experiments/phase7_comparison_v2_manual_test.py`. The new entry point requires an explicit run mode. Its fully mocked rehearsal passed five sequential analyses, recorded one simulated Groq transport retry and one simulated provider schema retry, and replayed all five analysis caches with the analyzer blocked. The mock timings and token values are test inputs.

The initial environment's unauthenticated Groq reachability probe failed at DNS resolution. The live entry point remained uninvoked there. The historical Recipe 4 command used locally for the later attempts was:

```powershell
Set-Location -LiteralPath 'E:\Projects\Booktures'
& .\.venv\Scripts\python.exe .\manual_test.py --live
```

After the runner and diagnostics changes, the full offline suite passed **287 tests in 28.81 seconds**. `git diff --check` and the whitespace check for the ignored entry point passed.

The runner uses the repository's Groq settings and claims the fresh `storage/phase7_recipe4_analysis` directory once. Within its book directory, `analysis/page_*.json` contains the normal validated analysis cache entries, including each scene, evidence and exact input fingerprint. `analysis_experiment/page_*.json` contains memory after each page, a text-only prompt when a scene exists, and diagnostics. `analysis_experiment/final_memory.json` contains the last snapshot. `analysis_experiment/benchmark.json` records context lengths, logical and observable retry counts, request wall times, provider timings and reported token usage. Failures preserve successful artifacts and the partial benchmark.

The experiment writes a production initial checkpoint with the exact configuration fingerprint and zero committed pages. It leaves that checkpoint at page zero so an authorized illustration run with the same recipe, model, endpoint and pipeline configuration can replay the validated analyses from the beginning. The runner verifies the five input fingerprints and reconstructed memory snapshots in that order using the production cache loader. Illustrations and portraits require separate approval.

When live output is available, review every selected excerpt and scene against the source and check the memory snapshots independently. Verify the temple's environmental details, the page 3 crystal, the discovered map, the staff's final holder and placement, and the lantern's transfer through location change. On page 5, check the chosen frame's location, action and possessions for a single coherent moment. Compare total analysis wall time against the original 30.537 seconds and recipe 3's 75.899 seconds. Use provider usage and queue, prompt and completion time where reported. The SDK wall time includes observable retries and surrounding latency. The time outside those calls also includes prompt and schema construction, result validation and the cache write. A single experiment supports a case comparison.

Recipe 5 supersedes this command for the next verification. Defer broader visual asset conditioning and additional model review passes to Phase 11.

## Recipe 4 live interruption and Recipe 5 recovery

Both Recipe 4 directories were inspected in place. Each contains a page-zero checkpoint, one validated page 1 analysis with its memory and text-only prompt, and a partial benchmark. Their page 1 input fingerprints match, but the model produced different validated text and memory. The `FileExistsError` was an initial directory collision and made no provider calls.

| Recipe 4 directory under `storage` | Saved analysis | Stopped | Logical page calls / recorded Groq completions | Observed schema / transport retries | Partial analysis time |
|---|---|---|---:|---:|---:|
| `phase7_recipe4_analysis_backup_20261212_215649` | Page 1 | Page 2, benchmark records `ValueError` | 2 / 2 | 0 / 0 | 5.183 s |
| `phase7_recipe4_analysis` | Page 1 | Page 2, reported coverage/update mismatch | 2 / 2 | 0 / 0 | 6.039 s |

The two live attempts consumed four recorded Groq completions and zero portrait or illustration requests. Both page 2 requests finished with `stop`. The backup recorded 2,190 prompt, 1,806 completion and 1,279 reasoning tokens for page 2. The newer run recorded 2,166 prompt, 3,083 completion and 2,646 reasoning tokens. Its page 2 provider completion time was 3.131 s versus 1.914 s in the backup. These partial measurements cover different preceding memory texts and cannot establish a five-page performance comparison.

The reported traceback in the newer attempt locates the failure after response schema parsing and individual evidence checks. The validator compares canonical names from the two lists after trimming outer whitespace and folding case. The provider schema checks each list's shape. Cross-list equality is enforced locally. The rejected response was not persisted in either directory. The exact unmatched names, direction of the mismatch, and the backup's exact validation rule are unknown. A naming difference, an update without evidence, and evidence without an update are all possible. The page mentions the staff, the temple and its fixtures while the holder moves. That gives the analyzer different classification decisions to make. The evidence does not identify which decision failed. Recipe 4's instructions already called for matching records and movement-only updates, and the strict matching rule remains appropriate.

Recipe 5 clarifies that the same canonical name belongs in both lists. A mismatch receives at most one correction with the names present on only one side and instructions to recheck the source and return the complete structured result. The existing schema retry and this correction share a two-attempt application budget per page. Any corrected response goes through the original shape and semantic checks. Unrelated semantic errors still fail at the point of validation. Saved rejection diagnostics include a fixed reason, the unmatched counts by direction, the attempt number and whether correction was attempted. They exclude rejected prose, generated names, prompt bodies and credentials.

The analysis-only runner replays the contiguous cached prefix through the normal fingerprint checks and production memory updates. It saves each invocation's diagnostics separately, and the generation checkpoint stays at page zero. The current Recipe 4 page 1 was imported offline into a fresh Recipe 5 directory. Import verified the historical Recipe 4 configuration fingerprint, the exact current PDF input fingerprint and the unchanged evidence contract. The copied analysis is byte-identical, with its source and destination fingerprints recorded in `analysis_experiment/imported_recipe4.json`. The timestamped backup and the current Recipe 4 directory were preserved. The former Recipe 4 entry point was archived as `storage/experiments/phase7_recipe4_manual_test.py`.

The historical Recipe 5 continuation command was:

```powershell
Set-Location -LiteralPath 'E:\Projects\Booktures'
& .\.venv\Scripts\python.exe .\manual_test.py --resume
```

This command reuses page 1 and permits at most **four logical page analyses**, **eight SDK completion calls** including shared application retries, and **24 HTTP attempts** under the SDK's existing two transport retries. It makes zero Cloudflare requests. Benchmarks are under `storage/phase7_recipe5_analysis/<book-id>/analysis_experiment/attempts/`. The new recipe has no live verification. An illustration experiment remains pending review of coherent frames, crystal and map registration, staff and lantern continuity, and environmental details in a complete live analysis.

The full offline suite passed **290 tests in 29.30 seconds**. The runner's mocked regression reproduced exhaustion at page 2, refused a configuration change and resumed from the cached page 1. Both the post-resumption replay and `git diff --check` passed.

## Recipe 5 live failure and Recipe 6 response contract

The Recipe 5 attempt `90bf6cdeb6a64a8d9856a88bbb8a81cd` replayed page 1 without a provider call. It made one logical page analysis and two SDK completion calls on page 2, then stopped. Both responses finished with `stop`. There were zero provider schema retries, zero observed transport retries and zero Cloudflare requests. The benchmark records one corrective retry and a second rejection after its allowance was exhausted.

| Page 2 response | Memory updates without evidence | Evidence without memory updates | Prompt tokens | Completion tokens | Reasoning tokens within completion | SDK call wall time |
|---|---:|---:|---:|---:|---:|---:|
| Initial | 1 | 0 | 2,177 | 2,401 | 2,025 | 3.463 s |
| Correction | 1 | 0 | 2,259 | 2,061 | 1,653 | 2.768 s |
| Total | | | 4,436 | 4,462 | 3,678 | 6.230 s |

Page 2 analysis took 6.314 s overall. The Recipe 5 code put the unmatched names and correction instructions before the original prompt and passed the new prompt to the second SDK call. The earlier mock verified that path, and the recorded second completion and 82 extra prompt tokens are consistent with it. The benchmark did not record the exact transmitted prompt or rejected bodies. It cannot establish the identity of the unmatched record, whether it was the same record twice, or why the model left it without evidence. The counts show a one-sided difference in each response. The strict provider schema accepted the two collections, then local equality validation rejected them. Across the two Recipe 4 attempts and this Recipe 5 attempt, the archives record six Groq completions.

Recipe 6 places supporting evidence in the same provider record as the canonical name, description, holder, location and state. Each accepted record is projected deterministically into the existing memory and evidence views. The validator still rejects missing or unsupported excerpts, duplicate canonical names, invalid frame anchors, duplicate holder movements, and inconsistent skip or memory state. The two persisted views remain available for cache integrity, source inspection and compatible consumers. The provider no longer has to reconcile two separately authored lists. The object mismatch correction and its request path were removed. Existing bounded provider schema and SDK transport retries remain.

| Provider schema | Recipe 5 | Recipe 6 |
|---|---|---|
| Persistent object update | `memory_update.objects` held the object fields, and top-level `object_coverage` repeated its canonical name with evidence | `memory_update.objects[]` contains the five object fields and required `excerpt` |
| Frame time | Top-level nullable field, with `reported_background` rejected for a selected scene | Required within a selected scene, with only `main_timeline` and `dramatized_flashback` |
| Structure | Six top-level keys, seven referenced definitions, 3,346 compact schema characters | Four top-level keys, six referenced definitions, 3,004 compact schema characters |
| Remaining cross-field rules | Scene eligibility and skip reason, update and holder-movement consistency, equality of object lists, scene/time pairing | Scene eligibility and skip reason, update and holder-movement consistency, source checks |

The schema remains strict with required fields and closed objects. The size measurements are serialized characters. Live token use and latency remain unmeasured for Recipe 6. Scene objects and persistent updates retain different time scopes, so merging them could lose objects discovered outside the illustrated frame or overwrite its earlier custody. Holder movements also retain their own field so existing possessions can follow a character even when the provider sees only a bounded context. The summary, character and location updates, and skip reason continue to serve separate consumers.

The same production context, memory propagation, generation cache checks and portrait separation remain in use. New offline regressions verify that the reported one-sided mismatch cannot enter through the new wire format, that legacy mismatches fail migration, and that a valid object outside the frame creates one memory record with its evidence. Tests also cover unsupported and missing excerpts, duplicate names, omitted objects, earlier scenes and flashbacks, movement, abandonment and transfer, exhausted provider retries and cache validation. The mocked analysis runner rejects unsupported evidence on page 2, leaves page 1 intact, rejects changed settings and resumes from page 2 after the mock is corrected.

The full offline suite passed **294 tests in 29.69 seconds**. The mocked runner and `git diff --check` passed. The historical Recipe 5 runner remains byte-for-byte archived outside pytest's filename pattern.

### Prepared continuation

Page 1 was explicitly converted from the Recipe 5 cache into `storage/phase7_recipe6_analysis`. The import checked the historical configuration fingerprint, exact source and context input fingerprint, legacy evidence agreement, and the new strict schema and evidence validation. It required the resulting persisted analysis to equal the source. The page cache is byte-identical. `analysis_experiment/imported_recipe5.json` records the source file digest, input fingerprint and both configuration fingerprints. The Recipe 6 checkpoint remains at page zero for generation. The Recipe 4 and 5 artifacts are preserved, including the archived Recipe 5 runner at `storage/experiments/phase7_recipe5_manual_runner.py`.

The historical Recipe 6 continuation command was:

```powershell
Set-Location -LiteralPath 'E:\Projects\Booktures'
& .\.venv\Scripts\python.exe .\manual_test.py --resume
```

The command reuses page 1. The maximum is **four logical page analyses, eight SDK calls and 24 HTTP attempts** including existing retries. It makes zero Cloudflare requests. No Recipe 6 live requests were made during implementation. Review the finished analysis before authorizing illustrations. A wholly omitted entity or an existing passage that fails to support the claimed holder or state can still evade these checks. If the bounded verification finds those failures, retain the grounded single-record design and defer broader semantic accuracy work to Phase 11.

## Recipe 6 live interruption and Recipe 7 reliability policy

Recipe 6 attempt `c17810d4a8814783bcf86187719c4e87` replayed page 1 and stopped on page 2. The benchmark records one logical Groq analysis and one response that finished with `stop`. It used 2,065 input tokens and 3,605 completion tokens, of which 3,272 were reasoning tokens. SDK wall time was 4.619 s, and the analysis stage took 4.700 s. There were zero observed schema or transport retries and zero Cloudflare operations. Across the four interrupted Recipe 4–6 attempts, the archived benchmarks record seven Groq completions. The original Phase 7 and Recipe 3 each completed the five-page sample.

The reported traceback reaches the object evidence check after strict response parsing and selected-scene evidence validation. This branch rejects blank or non-alphanumeric evidence and excerpts absent from normalized page prose. The archived directory contains the source pages, the accepted page 1 analysis and its reconstructed memory, and timings for page 2. It contains neither the rejected response nor its excerpt or object name. Page 2 describes the temple, statues, doorway and the staff grip. The preceding page explicitly names the wooden staff and its holder, and page 2 refers to it as “the staff.” The benchmark's 1,022-character preceding context is consistent with the imported page 1 memory, including that possession. The records cannot establish which object triggered the failure.

The validator applies NFKC, converts curly quotes to straight quotes, removes soft hyphens, collapses whitespace, filters leading heading paragraphs, and matches case-sensitive text with word boundaries. This can reject paraphrase, invented or previous-page wording, casing or punctuation differences, and some heading-boundary cases. The saved page 2 prose has ordinary spacing and punctuation after extraction. With the excerpt unavailable, there is no demonstrated normalization defect or basis to distinguish these possibilities from a blank excerpt. Recipe 7 leaves quotation normalization and source matching in place and changes what a rejected claim can affect.

### Production validation audit

A denotes integrity checks that stop processing. B denotes model-semantic inconsistencies that can be handled without ending the book. C denotes checks whose placement or redundancy is worth simplifying. The provider contract and the persisted cache serve different purposes, so a recoverable provider inconsistency can still be an invalid persisted artifact.

| Rule or boundary | Class | Recipe 7 treatment |
|---|---|---|
| Readable PDF, page limit and extraction, positive render DPI, page cache identity/count/order, matching original-page renders | A | Preserve input and preparation checks. Clearly identified non-story text or blank pages use the established deterministic skip. |
| Nonempty direct analysis text, well-formed preceding context, provider/API errors, response choices and completion status, valid JSON object, required keys and exact types, closed objects and allowed enums | A | Reject malformed data at the boundary. Preserve the existing bounded provider schema and SDK transport retries. There are no new requests or semantic retries. |
| Selected-scene excerpt has meaningful words, matches normalized current-page prose, and avoids headings. Scene has a meaningful visual focus. | B | Skip the illustration on invalid scene evidence or empty focus. Commit independently accepted memory. Earlier moments and enacted flashbacks remain eligible. |
| Scene with missing memory or contradictory skip reason, and absent scene with missing/blank reason | B | Skip a contradictory scene and supply a deterministic reason when needed. Advance with available narrative evidence. |
| New or changed object must include nonempty, current-page evidence | B | Discard only the affected object record and evidence. Use a separate diagnostic for a verbatim match to the available previous-page text. Preserve independently valid objects, characters, locations and movements. |
| Blank entity names or competing canonical identities across character, location, or object updates | B | Filter invalid entries and all competing entries for the ambiguous identity. Preserve independent records. Cache and memory layers still reject ambiguity that reaches them. |
| Holder movement must have a distinct canonical holder, a nonblank destination and an accompanying memory update | B | Filter invalid or competing movements. Flag existing objects held by an identifiable rejected holder as uncertain unless the page supplies an independent valid object update. |
| New cumulative summary can repeat rejected claims | B | Discard the new summary when a memory record is filtered. Suppress the running summary from active context while object continuity is uncertain. Retain bounded real source text and independent structured records. |
| Frame-time pairing and duplicate provider evidence names | C | Recipe 6 already made frame time part of the selected scene and evidence part of the object record. Retain strict frame and projected evidence checks for saved or migrated content. The model never emits a second object list. |
| Persisted `PageAnalysis` consistency, valid projected evidence, unique entities/movements, valid uncertainty identities, exact cached page/source/context hash, fingerprinted recipe/configuration and validated migrations | A | Apply semantic filtering before creating a persisted analysis. Keep stored-state and migration checks. An old artifact is imported only through a validated round-trip. |
| Context order, page-zero constraints, unique snapshot records, result ordering and processed-page alignment, committed output status and path, required cache/checkpoint relationships and image integrity | A | Preserve chronological and cache guards. The original page remains available for skipped illustrations. |
| Alias resolution, significance, ownership entailment, coverage of omitted entities, visual adherence, cumulative summary length and character/location plausibility | B, quality checks | No general deterministic proof is available. The prompt guides extraction. Keep provider output bounded, report observable problems, and leave deeper semantic accuracy for Phase 11. |

### Graceful degradation and bounded verification

Recipe 7 keeps Recipe 6's single grounded object update and its strict wire schema. It filters semantic faults before constructing the validated analysis. A degraded page records the issue scope, reason and affected identity without storing the rejected quotation or object claim. The scene is conservatively skipped on that page when an inconsistency could affect the illustration. For established objects, the checkpoint retains the last trusted record and flags its continuity as uncertain. Uncertain records are excluded from active possession memory and deterministic holder movement until a later explicit grounded update resolves them. Relevant uncertain names share the context budget, and a later scene that explicitly references one of those names is skipped conservatively. The rejected update never replaces the prior state. If the identity is unusable or the model omits an object altogether, local checks cannot reliably know which object to flag.

The mocked runner continued through a page 2 evidence failure, recorded a skipped illustration, then stopped on a simulated exhausted provider error at page 3. Resumption reused both validated page analyses including the degraded one. The production 300-page tests cover clean responses and occasional bad evidence, continued processing, retained character memory, bounded context, checkpointed uncertainty, and reuse of a completed book. In the degraded variant, all 300 pages were processed, with 16 evidence-driven illustration skips in addition to 29 ordinary skips. Additional regressions cover previous-page quotes, unsupported transfer and abandonment, preservation of valid independent updates, scene skip decisions and resolution of uncertainty by a later explicit update. The full offline suite passed **298 tests in 44.17 seconds**. The mocked rehearsal and `git diff --check` passed.

Page 1 from Recipe 6 was migrated into `storage/phase7_recipe7_analysis` after checking its historical configuration, exact source and context fingerprint, and round-trip semantic equivalence. The Recipe 7 page payload differs only by its empty issues list. The migration manifest `analysis_experiment/imported_recipe6.json` records provenance, and generation's checkpoint remains at page zero. All prior experiments are preserved.

The historical Recipe 7 analysis-only continuation command was:

```powershell
Set-Location -LiteralPath 'E:\Projects\Booktures'
& .\.venv\Scripts\python.exe .\manual_test.py --resume
```

The cap is four new logical page analyses, eight SDK calls and 24 HTTP attempts including existing retries. Zero Cloudflare calls are permitted. Review the structured issues, final memory, and skip decisions. Completion and cache reuse are the primary Phase 7 reliability checks. Keep the text-first fallback when evidence is uncertain and defer broader semantic coverage, source entailment and visual continuity work to Phase 11. An unresolved identity can suppress useful summary context and cause conservative skips, and a genuine quotation can still fail to establish the claimed object state. No live Recipe 7 requests were made during that preparation.

## Recipe 7 live analysis and recovery result

Recipe 7 completed the five-page analysis experiment across two invocations. The local ZIP and the live output directory match byte for byte across all 24 files after path normalization. The second uploaded archive was independently reported to match the same set. Local verification re-extracted the PDF and matched the saved text, validated all accepted excerpts against their own source pages, checked every input fingerprint against chronological production replay and benchmark metadata, and compared the first three memory snapshots across attempts. The final snapshot matches page 5, the completed benchmark has `cache_replay_verified=true`, and the production generation checkpoint is still at page zero. No Cloudflare calls occurred.

| Page | Live analysis result | Scope and limitations |
|---|---|---|
| 1 | Imported validated analysis, illustration eligible | Ethan, the forest and staff ownership are supported by the source. |
| 2 | Illustration eligible, with accepted door and statue evidence and staff movement into the temple | The scene omits the staff and says one statue where the source describes two. The door's saved closed state lacks sufficient evidence. |
| 3 | Illustration eligible, with the blue crystal newly retained | Ethan reaching toward the crystal is a valid earlier moment. The interrupted gesture, staff and precise circular chamber description remain incomplete. The summary repeats the unsupported closed-door state. |
| 4 | Text-only skip, `scene/invalid_evidence` | Scene, frame time and text-only scene prompt are null. Mira and her lantern entered memory. |
| 5 | Text-only skip, `scene/invalid_evidence` | Scene, frame time and text-only scene prompt are null. The staff became holderless, Ethan acquired the map in the forest, and Mira's lantern moved with her. The staff location is the broad stone temple. The summary places the staff beside the pedestal. |

**Illustration eligibility is 3/5 (60%).** Pages 4 and 5 retained their readable original PDF page renders and valid independent memory. There is no Recipe 7 live illustration result, including for page 5. The discarded excerpts were not retained, so their precise rejection causes are unknown.

The final structured memory contains the wooden staff and blue crystal without holders in the stone temple, the small lantern with Mira in the forest, the old map with Ethan in the forest, and the wooden door and weathered statue in the temple. `uncertain_objects` is empty. The staff description still says it is carried by Ethan despite its holderless state. These fields retain different degrees of accuracy. A matching quotation establishes source presence and leaves entailment, counts, state, and appearance open to model error. The earlier Recipe 3 calculated visual score remains **88.50**, alongside the historically reported **88.6**.

### Analysis timing and rate-limit recovery

| Page | Successful new analysis (s) | Input tokens | Completion tokens | Reasoning tokens within completion |
|---|---:|---:|---:|---:|
| 2 | 2.587 | 2,065 | 1,563 | 1,246 |
| 3 | 3.348 | 2,170 | 2,433 | 2,102 |
| 4 | 3.696 | 2,221 | 2,596 | 2,238 |
| 5 | 4.566 | 2,291 | 3,746 | 3,317 |
| Total | 14.198 | 8,747 | 10,338 | 8,903 |

The successful calls reported 19,085 total tokens, 14.012 s of SDK wall time and 11.148 s of provider processing time. The first invocation stopped on the page 4 `RateLimitError` after 25.983 s and two observed transport retries. The operator reported HTTP 429 due to TPM. The saved diagnostic independently confirms the error class and retry count and omits the provider's error body, so the specific quota dimension is operator-reported. The second invocation reused pages 1–3 and completed pages 4–5. Combined elapsed time was 40.333 s, excluding the wait between invocations. Four successful new analyses and the one failed logical analysis were recorded across the invocations. These measurements do not establish typical latency. For long books, use provider-aware pacing plus bounded, provider-directed backoff and checkpointed resumption. Treat transport or quota failures differently from recoverable narrative issues.

### Final source review

| Area | Verified behavior and retained limitations |
|---|---|
| Validation and uncertainty | Strict provider shape checks and cache compatibility failures stop processing. Recoverable scene failures produce a skip with independent memory. Unsupported named objects keep their last trusted state as uncertain and stay out of inferred movement and active custody. A source-supported later update can resolve the flag. Alias failures and wholly omitted entities can evade the flag, and uncertainty can suppress useful running summary context. |
| Chronology and stale state | The cache key incorporates page number, current narrative and exact bounded preceding context. Movement applies after explicit accepted object updates only to eligible unchanged possessions. A holderless object stays put. Broad locations and stale descriptive prose can survive correct custody changes. This review leaves them documented. |
| Cache compatibility and resumption | Recipe and configuration fingerprints, input hashes, typed checkpoints, and ordered result counts remain enforced. Analysis-only state can seed generation through its page-zero checkpoint. Artifacts are written atomically per file, with one writer per book. The pipeline can reuse successfully saved intermediate work after a checkpoint failure. Valid substituted PNGs are outside the current provenance guarantees. |
| Progress and text fallback | Successful page progress follows durable checkpoint persistence. Analysis reuse and text-only skips appear as distinct events. The offline generation check verified readable original page renders, no illustration or generation metadata on pages 4–5, skip reasons matching the analysis cache, progress through all five committed pages, and exact final memory. |
| Errors and offline isolation | Provider/API failures keep a resumable partial result, with typed error and stage. Error payloads and credentials stay out of experiment reports. The offline test harness blocks real HTTP transports before collection and isolates dotenv and provider credential settings. The mocked generation verifier additionally blocks Groq and all unrelated HTTP operations. |

### Capped illustration verification prepared

The verification runner copies the five analyses, source renders and unchanged page-zero checkpoint into a fresh `storage/phase7_recipe7_generation` directory. It first replays and validates all five analysis fingerprints and memory snapshots. It then calls the normal production pipeline, with explicit guards against any Groq request, more than one Ethan portrait, more than three illustrations, and generation on pages 4–5. It verifies page statuses, progress events, original renders, reference hashes, checkpoint/final memory equality, and a completed-book rerun with all provider operations blocked. The offline rehearsal used a mocked Cloudflare transport with three illustration responses and one portrait response, followed by zero requests on the cached rerun. A deliberately corrupted fingerprint was rejected before provider access.

The live verification used this command in VS Code PowerShell. It requires an unused destination and should not be repeated for Phase 7.

```powershell
Set-Location -LiteralPath 'E:\Projects\Booktures'
& .\.venv\Scripts\python.exe -m experiments.verify_phase7_generation --live
```

Maximum budget is **zero Groq calls and four Cloudflare requests** (one Ethan portrait if needed and illustrations on pages 1–3 only), with no added image retries. The report is `generation_verification.json` inside the new book directory. A failed invocation retains its checkpoint and outputs, and the runner refuses an existing destination on a second invocation. The live outcome is recorded below. Phase 7 accepts a text-only fallback where the scene evidence is inadequate. Defer semantic extraction accuracy, reasoning effort, recurring visual assets and multi-book evaluation to Phase 11.

The preparation suite passed **298 tests in 43.65 seconds**, and `git diff --check` passed. The runner used the existing Recipe 7 production implementation.

## Final Recipe 7 live generation verification

The local archive passed ZIP integrity checks. All 18 archived files matched the generation directory byte for byte after path normalization, and all nine PNG files decoded. The five original renders are byte-identical to the analysis-only renders. All five stored analyses and input fingerprints match their analysis-only counterparts, and the generation checkpoint carries the same configuration fingerprint. The three generation records reference the same Ethan portrait and all three SHA-256 checks match. The four generated PNGs are 1024 × 1024.

The production report records five reused analyses, three illustrated pages, two text-only skips, zero failures, zero Groq requests and four Cloudflare requests. The skips on pages 4 and 5 retain the original page renders and have neither illustration metadata nor illustration files. Progress advanced through all five pages. The final checkpoint result equals the report, and its narrative memory equals the final analysis-only snapshot. The report records both `status=completed` and `cache_replay_verified=true`. The completed-book rerun reused the committed checkpoint with all provider operations blocked and issued zero additional requests.

| Generation measure | Observed result |
|---|---:|
| Page 1 portrait preparation | 8.793128 s |
| Page 1 illustration | 10.066302 s |
| Page 2 illustration | 10.746442 s |
| Page 3 illustration | 8.697790 s |
| Total illustration stage | 29.511 s |
| Generation pipeline after analysis cache preparation | 38.369883 s |
| Completed-book cached rerun | 0.088229 s |
| Mean illustration size | 1.779 MiB |
| Total uncompressed archive contents | 7.136 MiB (7,482,620 bytes) |

These stage and elapsed measurements come from the final generation report. They exclude the earlier analysis-only experiment and the verification runner's preflight. They describe one live run with cached analyses. They establish neither uncached end-to-end latency nor a systematic speed improvement.

| Generated asset | Visual review |
|---|---|
| Ethan portrait | Isolated head-and-shoulders portrait with brown hair, a green cloak and no handheld props. The face and silhouette remain recognizable in all three illustrations. |
| Page 1 | Woodland lighting and mist establish the forest. Ethan holds the staff in his right hand. |
| Page 2 | The vine-covered temple entrance, wooden door and one statue are visible. The second statue and staff are absent, and the direction of movement is ambiguous. |
| Page 3 | Ethan reaches toward the glowing blue crystal on a carved pedestal. The staff is absent. The selected earlier reaching moment is legitimate, and the later interruption is outside the frame. |

The three illustrations share a recognizable Manga-Manhwa style and character identity, with no obvious unwanted lettering, speech bubbles or watermarks. **Illustration coverage is 3/5 (60%)**. Pages 4 and 5 have no visual scores, and this run has no directly comparable five-page weighted score. Recipe 3 retains its recalculated **88.50** and the historically reported **88.6**.

Phase 7's live functional and reliability verification is complete. The final offline suite passed **298 tests in 43.74 seconds**, and `git diff --check` passed. The 24 proposed commit files were reviewed for source and documentation scope and scanned against the configured credential values and common literal secret formats. Local environment files, virtual environments, generated storage, temporary runners and the two root-level experiment archives are ignored. The commit remains pending authorization, with no files staged.

Broader narrative extraction, source entailment, reasoning effort, recurring asset conditioning and multi-book visual evaluation remain Phase 11 work. Provider-aware pacing and bounded backoff belong to reliability and optimization work. No additional live API calls were made during closure.

## Limitations and follow-up

- Evidence validation normalizes PDF spacing, common typographic quotes and Unicode ligatures, and rejects trivial scene fragments, partial words and recognized leading headings. The model still supplies temporal labels and decides object significance. Textual evidence and record coverage give audit points for evaluating those judgments.
- Object state and aliases are supplied by the LLM. Holder propagation uses complete retained object memory. It depends on the model recognizing character movement and explicitly recording changes to possession, state and location. A future structured entity model could use stable IDs and separate custody, condition and placement.
- Object and location visuals can change when the source specifies little physical detail. Evaluate scoped asset references on repeated objects or locations if textual grounding reaches its limit.
- The prop cleanup targets explicit carrying clauses. Clothing changes and novel phrasing may still leak through descriptions or reference images. Portrait allocation still prefers earlier eligible characters. Test a recurrence-aware policy before changing the budget behavior for first appearances.
- The single-writer filesystem design has no contention handling. If parallel workers become a requirement, introduce per-book locking, asset integrity digests and a recovery strategy before adding worker concurrency.
- Rendering, PNG verification and full snapshots dominate mocked long-book costs. Profile larger fixtures before changing the storage architecture. OCR, hostile uploads and deployment are outside Phase 7.

## Change summary

| Files | Changes |
|---|---|
| `scene_analyzer.py`, `schemas.py`, `context_manager.py` | Grounded scene schema, current-page validation, appearance cleanup, holder movement and memory ranking. |
| `prompt_builder.py`, `character_references.py`, `pipeline.py` | Single-frame prompts, portrait isolation and recipe versioning. |
| `image_generator.py` | Sanitized provider failure text. |
| `tests/conftest.py`, `tests/test_narrative_continuity.py`, `tests/test_phase7.py` | Provider transport guards before collection, evidence and full-memory regressions, strict-schema checks, and cache recipe, model and endpoint coverage. |
| `manual_test.py` | Ignored analysis-only entry point with a mocked rehearsal, a single-use live root and production-cache verification. |
| Architecture and roadmap | Current Phase 7 data flow, status and deferred work. |

Proposed Phase 7 commit message

`feat: complete resumable Phase 7 illustration pipeline with text-only fallback`.

## Provider references

- [Groq Structured Outputs](https://console.groq.com/docs/structured-outputs) documents strict schema support for GPT-OSS 20B, which provides structural validation.
- [Cloudflare FLUX.2 klein 4B](https://developers.cloudflare.com/changelog/post/2026-01-15-flux-2-klein-4b-workers-ai/) documents indexed multipart image references and the provider's size limits.
