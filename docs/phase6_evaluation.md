# Booktures — Phase 6: Context-Aware Generation Evaluation

## 1. Objective

Improve narrative continuity, character consistency and artistic
quality across novel illustrations while maintaining computational
efficiency, limited API consumption and book-independent architecture.

## 2. Experimental Configuration

- LLM: Groq — openai/gpt-oss-20b
- Image provider: Cloudflare Workers AI
- Image model: FLUX.2 [klein] 4B
- Dataset: The Forgotten Temple (5-page sample PDF)
- Output resolution: 1024 × 1024
- Output format: PNG
- Reference resolution: Maximum 480 × 480
- Default references per illustration: 2
- Default character portrait budget: 4
- Art style: Hybrid Manga-Manhwa
- Local AI model execution: None

## 3. Implemented Features

- Sequential previous-page narrative context
- Character appearance memory
- Location memory
- Object ownership, location and state tracking
- Rolling narrative summaries
- Structured contextual scene analysis
- Separation of selected scenes and end-of-page memory
- Bounded retry for LLM schema validation failures
- Centralized artistic configuration
- Deterministic contextual prompt construction
- Multi-image reference conditioning
- Reference deduplication and temporal restrictions
- Automated isolated character portrait generation
- Disk-based portrait caching
- Configurable character portrait budget
- Experimental sequential generation and resumption

## 4. Artistic Direction

Booktures adopts a hybrid Manga-Manhwa aesthetic featuring:

- Expressive tapered ink strokes
- Varied line weights
- Cross-hatching and screentone textures
- Restrained harmonious colours
- Defined cel shading
- Distinctive stylized characters
- Subtle paper grain
- Narrative-focused composition
- Non-photorealistic illustrated forms

The artistic configuration is centralized in art_style.py
and reused for character portraits and narrative illustrations.

## 5. Experimental Approaches

### Approach A — Independent Text-to-Image Generation

Phase 5 baseline without narrative memory or visual references.

Observed limitations:

- Significant character appearance changes
- Inconsistent artistic styles
- Weak object and location continuity

### Approach B — Context-Aware Text-Only Generation

Introduced contextual narrative analysis and a consistent art style.

Observed improvements:

- Stronger ink illustration aesthetic
- Better narrative grounding
- Improved artistic distinctiveness

Cross-page visual identity remained unverified at this stage.

### Approach C — Full-Scene Reference Conditioning

Reused existing illustrations as character and style references.

Observed improvements:

- Strong character appearance consistency
- Consistent artistic medium and colouring

Observed failures:

- Repeated poses and compositions
- Unwanted object carryover
- Duplicate characters
- Incorrect environments
- Copied speech bubbles

These failures demonstrated visual reference contamination.

### Approach D — Manually Isolated Character References

Extracted character portraits from existing illustrations.

The revised Page 5 illustration eliminated duplicate characters,
unwanted staffs, incorrect scenery and speech bubbles.

Both reference content and prompt instructions were modified,
so the improvement cannot be attributed exclusively to cropping.

Manual cropping was unsuitable for automated book processing.

### Approach E — Automated Isolated Character Portraits

Final selected approach:

- Generate isolated character portraits when needed.
- Cache portraits for subsequent reuse.
- Limit the number of dedicated portraits per processing run.
- Select references only for characters in the current scene.
- Preserve character identity while allowing new compositions.
- Use current narrative information for actions and possessions.
- Avoid complete multi-character scene references.

This approach produced the strongest overall results on the
sample book without requiring manual character isolation.

## 6. Technical Results

| Metric | Phase 5 | Phase 6 |
|---|---:|---:|
| Total automated tests passed | 68 | 104 |
| Completed sample illustrations | 5/5 | 5/5 |
| Narrative context | No | Yes |
| Visual reference conditioning | No | Yes |
| Reusable character portraits | No | Yes |

Phase 6 introduced 36 additional automated tests.

Live generation requests are mocked during automated testing.

## 7. Final Visual Evaluation

The final portrait-conditioned illustration set was evaluated
using the original Phase 5 weighted evaluation methodology.

| Metric | Weight | Phase 5 | Phase 6 |
|---|---:|---:|---:|
| Narrative accuracy | 20% | 80 | 87 |
| Prompt adherence | 15% | 84 | 85 |
| Character accuracy | 15% | 52 | 94 |
| Character consistency | 20% | 40 | 92 |
| Location and object accuracy | 10% | 74 | 84 |
| Artistic style consistency | 10% | 50 | 93 |
| Visual quality | 5% | 86 | 91 |
| Artifact avoidance | 5% | 88 | 96 |
| Weighted total | 100% | 65.5 | 89.7 |

Absolute improvement: 24.2 points.

Relative improvement over baseline: approximately 36.9%.

These scores represent subjective AI-assisted visual assessments
and are not scientifically benchmarked model accuracy measurements.

The Phase 5 scores are retained from the original evaluation.

## 8. Target Achievement

| Metric | Target | Result | Status |
|---|---:|---:|---|
| Overall weighted score | 85+ | 89.7 | Achieved |
| Character consistency | 85+ | 92 | Achieved |
| Narrative accuracy | 95+ | 87 | Not achieved |
| Artistic style consistency | 90+ | 93 | Achieved |

Three of four experimental targets were achieved.

## 9. Performance Evaluation

Final portrait-conditioned generation timings:

| Page | References | Time |
|---|---:|---:|
| Page 1 | 1 | 10.89 seconds |
| Page 2 | 1 | 10.57 seconds |
| Page 3 | 1 | 12.32 seconds |
| Page 4 | 2 | 20.08 seconds |
| Page 5 | 2 | 18.29 seconds |

Average image generation time: 14.43 seconds.

Initial character portrait generation:

- Ethan: 10.09 seconds
- Mira: 10.28 seconds
- Combined: 20.37 seconds

Final four-image experiment:

- New illustrations: 4
- Reused illustrations: 1
- New portraits: 0
- Total execution time: 53.89 seconds

Page 5 was reused from the preceding portrait experiment.

Estimated sequential generation time for 100 illustrations:
approximately 24 minutes, based on the observed five-image average.

This estimate excludes LLM analysis, PDF processing, portrait
creation, quota restrictions, retries and network variability.

## 10. Remaining Limitations

- Exact character actions and object quantities are not guaranteed.
- Rolling summaries can lose earlier narrative details.
- Narrative context can grow as book length increases.
- Recurring environments and objects may change visually.
- Character clothing and appearance changes require further testing.
- Portrait selection may prioritize minor characters encountered early.
- Portrait budgets are enforced per processing run.
- Persistent cache invalidation and quota accounting remain pending.
- Experimental resumption relies on existing output files.
- Automated illustration quality validation is not implemented.
- Future-page input restrictions reduce leakage risk but do not
  guarantee complete semantic spoiler prevention.
- Long-book processing and multiple genres remain unverified.
- Evaluation uses a single small sample without independent raters
  or repeated controlled trials.

## 11. Experimental Artifacts

Preserved locally under storage/booktures_sample/:

- baseline_illustrations/
- contextual_illustrations/
- character_references/
- art_experiments/
- portrait_illustrations/
- baseline_scenes.json
- contextual_analysis.json

Successful and failed experiments are retained for comparison.

Generated illustrations and local storage are excluded from Git.

## 12. Conclusion

Phase 6 establishes a functional context-aware illustration system
with narrative memory, a coherent artistic identity and automated
character reference conditioning.

The selected portrait-based approach demonstrated substantially
better character consistency and narrative alignment on the
sample book than independent generation or full-scene references.

Phase 6 is complete for the MVP, with documented limitations
reserved for future evaluation and optimization.

Phase 7 will integrate the independently developed modules into
a unified end-to-end PDF illustration pipeline.
