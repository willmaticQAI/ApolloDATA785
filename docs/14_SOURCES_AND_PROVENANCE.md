# Sources and Provenance

## Primary supplied sources
1. **William McDonald, `william_mcdonald_project_proposal.pdf`**, one page. Primary authority for APOLLO's purpose, domains, agentic architecture, dataset separation, benchmark, metrics, and risks.
2. **`DATA 785 Deep Learning Final Project (1).pdf`**, four pages. Primary authority for assignment objectives, free-tier/open-source/reproducibility constraints, 5–7 minute presentation, deliverables, and rubric.
3. **`Bonsai Models Fine-Tuning Research.html`**, supplied research dossier dated October 31–November 1, 2026. Source for six-model comparison, checkpoint sizes, fine-tuning limitations, and runtime caveats. This is a research synthesis, not a direct independent verification of every vendor/community claim.
4. **Conversation planning decisions**. Source for the choice to focus on DATA 785 first, use Ternary Bonsai 1.7B for class, include RAG/guardrails, attempt LoRA, and train APOLLO identity/personality.

## Related uploaded materials
- `20260720-DATA785-Deep_Learning-Course_Details.pdf`
- `data785 w1.md`
- `data 785 - w1_p2.md`
- `wk2 data785.md`
- `unit 7 - data 785.md`

These lecture/course files are available as context but were **not relied on to invent specific project requirements or experimental results** in this package.

## Provenance rules
- **Proposal-derived:** preserve the original ambition and wording; distinguish planned from implemented.
- **Assignment-derived:** honor reproducibility, resource, rubric, and submission constraints.
- **Dossier-derived:** identify vendor claims and unresolved issues; do not represent as experimentally confirmed APOLLO results.
- **Design recommendations:** explicitly marked proposed, recommended, or suggested.
- **Unknowns:** clearly marked and not silently filled with invented details.

## Technical cautions to preserve
- Packed 1-bit/ternary GGUF and unpacked FP16 are different artifacts.
- Ordinary LoRA on unpacked FP16 does not guarantee native low-bit export.
- Shipped packed sizes are not total runtime memory.
- Vendor benchmark averages are not sports science task benchmarks.
- No operational APOLLO system or preliminary experimental metrics have yet been supplied.
