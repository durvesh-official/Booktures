
# Booktures — Baseline Image Generation Evaluation

## 1. Objective

Evaluate independent text-to-image generation before introducing
context-aware generation, narrative memory and visual conditioning.

## 2. Experimental Configuration

- LLM: Groq — openai/gpt-oss-20b
- Image provider: Cloudflare Workers AI
- Image model: FLUX.2 [klein] 4B
- Dataset: The Forgotten Temple (5-page sample PDF)
- Resolution: 1024 × 1024
- Output format: PNG
- Reference images: None
- Character memory: None
- Narrative memory: None
- Fixed artistic style: None

## 3. Technical Results

- Successfully generated illustrations: 5/5
- Phase 5 automated tests: 24/24 passed
- Total project automated tests: 68/68 passed
- Page-to-image mapping: Successful
- Image storage: Successful

## 4. Visual Evaluation

| Metric | Weight | Score |
|---|---:|---:|
| Narrative accuracy | 20% | 80% |
| Prompt adherence | 15% | 84% |
| Character accuracy | 15% | 52% |
| Character consistency | 20% | 40% |
| Location and object accuracy | 10% | 74% |
| Art style consistency | 10% | 50% |
| Visual quality | 5% | 86% |
| Artifact avoidance | 5% | 88% |

Weighted baseline score: 65.5/100

## 5. Key Findings

- Individual illustrations demonstrate good visual quality.
- Character appearances change significantly across pages.
- Character descriptions are lost during independent scene analysis.
- Locations and recurring objects lack visual continuity.
- Object states are not consistently preserved.
- Generic artistic prompts produce inconsistent illustration styles.
- Independent image generation is insufficient for continuous
  visual storytelling.

## 6. Proposed Phase 6 Improvements

- Previous-page narrative context
- Persistent character memory
- Location memory
- Object state tracking
- Narrative summarization
- Visual reference conditioning
- Prevention of future-page information leakage
- Consistent hybrid Manga-Manhwa artistic direction

## 7. Artistic Direction

Booktures will adopt a hybrid Manga-Manhwa aesthetic combining:

- Traditional manga ink linework
- Expressive stylized characters
- Cross-hatching and screentone textures
- Controlled manhwa-inspired colouring
- Cel shading
- Subtle paper textures
- Narrative-focused composition
- Non-photorealistic artwork

## 8. Limitations

- Evaluation is based on a single five-page sample story.
- Visual scores are subjective AI-assisted assessments.
- Results do not represent scientifically benchmarked model accuracy.
- Pages 1–3 were regenerated during an accidental pytest collection
  of the manual testing script.
- An HTTP 400 error occurred during that accidental generation run;
  its underlying cause remains unverified.
- Further evaluation is required across different books and genres.

## 9. Conclusion

Phase 5 establishes a functional hosted image generation pipeline
and a preliminary baseline for evaluating context-aware improvements.

Phase 6 will focus on narrative continuity, character consistency
and a coherent artistic identity.
