# Project Charter

## Submitted proposal title
**APOLLO: A Lightweight Local AI Research Agent for Sports Science**.

## Problem and motivation — committed
Most sophisticated research agents assume larger models, expensive compute, paid APIs, or substantial AI engineering. APOLLO asks whether a **compact local language model** can become a useful graduate-level research assistant through domain retrieval, structured tools, and task-specific fine-tuning.

## Domains — committed
Sports science, kinesiology, athletic performance, strength and conditioning, performance training, and rehabilitation. Rehabilitation content is for research and education; it is not autonomous clinical diagnosis or individualized treatment.

## Intended users
Graduate students, researchers, and potentially coaches/performance practitioners seeking evidence-aware literature assistance. Accessibility without expensive hardware or paid services is a design requirement.

## Original proposal commitments
- Bonsai as the core neural language/reasoning component.
- File retrieval, research search, calculation, Python analysis, persistent memory, and possible MCP integrations.
- A curated **research corpus** for retrieval, **not automatically the supervised fine-tuning dataset**.
- A separate **instruction/tool-use dataset**.
- A custom held-out benchmark of realistic sports science research tasks.
- Before/after fine-tuning comparison and full agent evaluation.
- Metrics: task completion, tool selection accuracy, memory recall, resource usage.
- Local or free academic computing, open-source implementation, reproducible repository.

## DATA 785-specific refinement — recommended
Choose **PrismML Ternary Bonsai 1.7B** as the initial class backbone, add RAG and guardrails, and attempt supervised LoRA on its unpacked FP16 checkpoint. A 4B model is reserved for a separate, later QAI Lab prototype. Do not make 4B a requirement for the class.

## Primary research question
Can a small, locally runnable Bonsai-based research agent improve sports science research-task performance through retrieval, tool integration, guardrails, and parameter-efficient supervised adaptation?

## Subquestions
1. How much does local RAG improve evidence retrieval and answer grounding?
2. Can the model reliably choose among a few structured tools?
3. Does task-specific LoRA improve tool selection, task completion, and APOLLO identity consistency?
4. What are the memory, latency, and reproducibility costs?

## Minimum viable deliverable
A working local/free-tier pipeline that accepts a sports science question, retrieves from a curated corpus, optionally invokes a small number of tools, returns evidence-linked output, and can be evaluated with a repeatable script. Fine-tuning is a planned experiment, not a prerequisite for a functioning fallback.

## Success criteria — recommended, not yet measured
- End-to-end run works from documented setup on accessible hardware.
- Benchmark cases are held out from supervised training.
- At least base vs RAG/tool-enabled comparisons are measured.
- Fine-tuning attempt and its outcome are documented transparently, including failure.
- Resource usage and error cases are reported.
- No claim of clinical validation or general safety certification.
