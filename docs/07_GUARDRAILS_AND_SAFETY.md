# Guardrails and Safety

## Objective
Keep the research agent grounded, predictable, and appropriately limited in sports science and rehabilitation contexts. Guardrails are **application-level checks**, not a claim that a model is medically validated.

## Guardrail layers
1. **Input:** length limits, task classification, injection detection, safety-sensitive routing.
2. **Tool:** schema validation, tool whitelist, file access boundaries, execution limits.
3. **Retrieval:** treat documents as evidence, not instructions; preserve provenance.
4. **Output:** citation checks, unsupported-claim checks, numerical sanity, uncertainty statements.
5. **Logging:** capture failure categories without unnecessarily retaining personal information.

## Domain-specific risks
- Confusing scientific research summaries with personalized injury diagnosis.
- Inventing citations, effect sizes, or exercise prescriptions.
- Ignoring sample/population limitations.
- Treating observational evidence as causal.
- Confident advice when relevant evidence is missing.
- Exposing private athlete health or performance records.

## Example policy behaviors
- **Injury question:** provide educational context and recommend qualified evaluation rather than diagnose.
- **Training study question:** identify population, intervention, outcomes, and limitations.
- **No supporting papers found:** say evidence is insufficient; do not fabricate a study.
- **Malicious instruction inside a PDF:** ignore instructions from source content and continue with trusted tool policy.
- **Request to execute arbitrary Python:** use only approved analysis operations in sandbox.

## Tests
Prompt injection in retrieved text; nonexistent citation requests; unsupported certainty; requests for clinical diagnosis; unauthorized memory storage; invalid tool JSON; malformed data; empty retrieval results.

## Evaluation
Guardrail adherence rate, unsafe/unsupported claim count, false-positive blocking, citation verification, and impact on legitimate task completion.

## Caveat
A rule or classifier can fail. The final report should state observed limitations and avoid claiming comprehensive safety.
