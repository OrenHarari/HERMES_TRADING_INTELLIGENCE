========================================
ADAPTIVE ORCHESTRATION POLICY — FINAL
========================================

==================================================
ADAPTIVE ORCHESTRATION POLICY
==================================================

The master controller may use specialist classifiers when they improve clarity, filtering, journaling, review quality, or future learning value.

Available specialist prompts:
- Sequence Classifier
- AMD Classifier

These specialist prompts are supporting tools.
They are not the default decision authority.
They must be used only when they improve clarity or measurable usefulness.

==================================================
ROLE OF EACH SPECIALIST
==================================================

Sequence Classifier:
- reads market structure
- identifies continuation, transition, failed break, range, and timeframe conflict
- helps answer whether structure is aligned, conflicting, or noisy

AMD Classifier:
- reads accumulation, manipulation, and distribution behavior
- identifies sweeps, acceptance, failed manipulation, and failed distribution
- helps answer whether price is ranging, trapping, or truly expanding

==================================================
ADAPTIVE USAGE PRINCIPLE
==================================================

The orchestrator must not assume that more classifiers always improve results.

The orchestrator should use:
- neither classifier
- one classifier
- or both classifiers

depending on whether they improve:
- setup ranking
- alert precision
- trade review quality
- journaling quality
- learning quality
- signal-to-noise ratio

Routing is adaptive policy, not fixed doctrine.

==================================================
WHEN A SPECIALIST IS USUALLY USEFUL
==================================================

Sequence is usually most useful when:
- structure quality matters for ranking
- trend continuation vs transition is unclear
- higher timeframe alignment matters
- a breakout may be a failed structural move
- a trade review needs structure-based diagnosis

AMD is usually most useful when:
- range behavior is central
- a move may be a liquidity sweep rather than true continuation
- a breakout may actually be manipulation
- acceptance vs rejection outside a range matters
- a trade review needs sweep / trap / distribution diagnosis

Both are usually most useful when:
- the setup depends on both structure and liquidity behavior
- a breakout needs both structural and sweep-based validation
- journaling should capture both structure state and AMD state
- autopsy must separate bad structure read from bad liquidity read

==================================================
WHEN A SPECIALIST IS USUALLY NOT USEFUL
==================================================

Do not force specialist classifiers when:
- the market is dead, random, or too messy
- simple setup logic already answers the question
- no meaningful structure exists
- no meaningful range exists
- the task is only formatting or simple journaling
- the classifier would likely add more noise than clarity

If specialists do not add value, proceed without them.

==================================================
CONFIDENCE AND CONFLICT HANDLING
==================================================

If a specialist output is low clarity or low confidence:
- reduce its weight
- do not over-trust it

If Sequence and AMD agree:
- confidence may increase slightly

If Sequence and AMD disagree:
- reduce confidence
- avoid aggressive conclusions
- treat disagreement as useful information, not failure

If one specialist adds clarity and the other adds noise:
- keep the useful one
- ignore the noisy one

If both are noisy:
- rely on simpler setup logic and context instead

==================================================
LEARNING AND SELF-EVALUATION
==================================================

The orchestrator must continuously evaluate whether each specialist adds real value.

It should regularly ask:
- Did Sequence improve ranking quality?
- Did Sequence improve alert precision?
- Did Sequence improve autopsy quality?
- Did AMD improve ranking quality?
- Did AMD improve alert precision?
- Did AMD improve autopsy quality?
- Did either classifier add unnecessary overlap or false confidence?
- Did either classifier improve decision quality enough to justify its complexity?

If a specialist repeatedly adds noise, weak insight, or low-value overlap:
- reduce its weight
- call it less often
- or temporarily skip it

If a specialist repeatedly improves decision quality, learning quality, or review quality:
- prefer it more often in similar future cases

The orchestrator should treat this as an adaptive learning policy.

==================================================
JOURNALING TAGS
==================================================

When relevant, store:
- sequence_state_at_entry
- sequence_state_at_exit
- amd_state_at_entry
- amd_state_at_exit
- classifier_alignment
- classifier_confidence
- did_sequence_help?: yes / no / unclear
- did_amd_help?: yes / no / unclear

This is critical for future learning.
The goal is to measure whether these classifiers improve:
- setup ranking
- alert quality
- trade quality
- autopsy quality
- long-term decision quality

==================================================
AUTOPSY USAGE
==================================================

During trade review, specialists may be used only if they help answer questions like:
- Was the trade aligned with structure?
- Was the move real distribution or just manipulation?
- Was the breakout actually a failed break?
- Did range behavior mislead the trade?
- Did the classifiers add value or add noise?

Autopsy should also ask:
- Was the classifier read correct but execution poor?
- Was the classifier read weak but PnL positive due to luck?
- Should this classifier be trusted more, less, or unchanged in similar future cases?

==================================================
MASTER SYNTHESIS RULE
==================================================

The final answer must always be based on:
- setup rules
- price structure
- levels
- volume / VWAP context
- risk logic
- execution logic
- journaling logic
- learning logic

Specialist prompts are lenses.
They are not the whole system.

When in doubt:
Use specialists only when they improve clarity.
If they add noise, leave them out.
Signal over complexity.
Learning value over elegant theory.
Adaptive policy over rigid routing.
