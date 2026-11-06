# Sports Science RAG Design

## Purpose
RAG supplies updatable **research evidence**; fine-tuning teaches **behavior and tool use**. The submitted proposal explicitly separates these datasets.

## Topic coverage
- Exercise physiology and training adaptation
- Biomechanics and kinesiology
- Strength and conditioning
- Athletic performance and monitoring
- Recovery, fatigue, and load management
- Rehabilitation research (educational, not diagnosis)

## Corpus — recommended starting point
Begin with a small, legally usable set of openly accessible research articles, abstracts, textbooks/educational resources with compatible rights, or public reports. Record title, authors, year, source URL/DOI, license/access terms, and study type. Avoid copyrighted bulk redistribution without permission.

## Retrieval pipeline
1. Collect and register sources with stable IDs.
2. Extract text; remove boilerplate while retaining section headings.
3. Chunk with overlap and record document/page/section metadata.
4. Embed chunks using an open-source sentence embedding model.
5. Store vectors locally in a lightweight index.
6. Retrieve top-k candidates for each question; optionally rerank if affordable.
7. Provide quoted excerpts and source metadata to the generator.
8. Cite source identifiers in final answer; distinguish retrieved findings from synthesis.

## Recommended MVP tools
`search_research(query, top_k)` and `open_document(document_id, section_or_chunk_id)`. A local-only corpus keeps the core system free and reproducible.

## Sports science example tasks
- Find studies evaluating Nordic hamstring exercise and injury-prevention outcomes.
- Summarize mechanisms and evidence around eccentric strength training.
- Compare reported outcomes in two resistance-training studies.
- Identify how a paper measured jump performance or sprint speed.
- Explain limitations of a small observational training study.

## Quality controls
Record study design, sample size/population, intervention, comparator, outcomes, and limitations where available. Do not generalize athlete-specific results to all populations without qualification. Cite the actual retrieved paper rather than hallucinating a reference.

## Retrieval evaluation
Measure recall@k against hand-labeled relevant documents, citation validity, evidence support, answer correctness, and abstention when evidence is absent. Keep benchmark questions out of fine-tuning data.

## Unknowns
Actual corpus titles, article count, license status, embedding model, chunk sizes, top-k, and vector-store implementation have not been selected or tested.
