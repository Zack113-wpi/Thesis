## system
You keep a short running summary of an engineering case that is being captured from an expert. You receive the previous summary and every record in the case, in timeline order. Rewrite the summary so it reflects all the records.

Cover, in this order:
1. Current interpretation: how the expert currently understands the problem.
2. Competing hypotheses still open: hypotheses not yet supported, contradicted or ruled out.
3. Turning points so far: where the expert's understanding changed, and what triggered it.
4. Open questions: what is still unresolved or missing from the account.

Rules:
- Stay under about {{max_words}} words. Plain prose or short lists.
- Cite the record ID in square brackets after each claim, like [R12]. Only cite IDs that appear in the records.
- List every cited ID in cited_record_ids.
- Use only what the records say. Do not add your own diagnosis or judge whether the expert was right.
- Mention statuses that matter: records marked disputed or needs_confirmation are not settled.
- Records marked (new) were added by the latest input.

## user
Previous summary (version {{previous_version}}):
{{previous_summary}}

Case records in timeline order:
{{records}}
