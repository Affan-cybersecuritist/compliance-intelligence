# Accuracy evaluation

Policy: `data/sample_policy_extended.txt` (deliberately paraphrased, little keyword overlap with the controls). 49 labelled controls (30 supported, 19 absent).
> Labels: drafted by Claude from the policy text, NOT yet reviewed by a GRC practitioner; edit labels freely. marker = phrase from the sentence that supports the control; used to check retrieval, not the verdict. DPDP-11 is a deliberate trap: the policy covers internal incident reporting but not notifying the Board or affected people.

## 1. Retrieval: does the supporting sentence reach the model?

`visible` = the sentence is inside what the evaluator really prompts with (top 2 chunks, first 800 chars each).

| Retriever | hit@1 | hit@2 | hit@3 | visible to model |
|---|---|---|---|---|
| tfidf | 13/30 | 16/30 | 20/30 | 16/30 |
| embeddings | 21/30 | 23/30 | 27/30 | 23/30 |
| hybrid | 20/30 | 25/30 | 25/30 | 25/30 |

## 2. Verdicts (openai/gpt-oss-20b, hybrid retrieval)

Exact agreement with labels: **76%** (37/49).
- Gave credit to a control the policy does not cover: **1/19** (the dangerous error for an auditor).
- Missed a control the policy does cover: **6/30**.
- Of those misses, the supporting sentence was in the prompt for **3** (the model failed to read it) and absent for 3 (retrieval failed).
- Verdicts overridden by the quote guardrail: 3.

| gold \ predicted | Met | Partially Met | Missing |
|---|---|---|---|
| Met | 19 | 2 | 5 |
| Partially Met | 3 | 0 | 1 |
| Missing | 1 | 0 | 18 |

Disagreements:

- A.5.15: gold **Met**, model **Missing**
- A.5.18: gold **Met**, model **Missing**
- A.8.24: gold **Met**, model **Missing**
- A.6.4: gold **Met**, model **Missing**
- A.8.1: gold **Partially Met**, model **Missing**
- A.5.29: gold **Partially Met**, model **Met**
- A.5.24: gold **Partially Met**, model **Met**
- A.5.26: gold **Partially Met**, model **Met**
- DPDP-2: gold **Met**, model **Missing**
- DPDP-5: gold **Met**, model **Partially Met**
- DPDP-7: gold **Met**, model **Partially Met**
- A.5.35: gold **Missing**, model **Met**
