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

## 2. Verdicts (qwen2.5:7b, hybrid retrieval)

Exact agreement with labels: **51%** (25/49).
- Gave credit to a control the policy does not cover: **0/19** (the dangerous error for an auditor).
- Missed a control the policy does cover: **16/30**.
- Of those misses, the supporting sentence was in the prompt for **11** (the model failed to read it) and absent for 5 (retrieval failed).
- Verdicts overridden by the quote guardrail: 0.

| gold \ predicted | Met | Partially Met | Missing |
|---|---|---|---|
| Met | 6 | 7 | 13 |
| Partially Met | 1 | 0 | 3 |
| Missing | 0 | 0 | 19 |

Disagreements:

- A.5.1: gold **Met**, model **Missing**
- A.5.2: gold **Met**, model **Partially Met**
- A.5.12: gold **Met**, model **Partially Met**
- A.5.15: gold **Met**, model **Missing**
- A.8.5: gold **Met**, model **Missing**
- A.8.24: gold **Met**, model **Missing**
- A.5.19: gold **Met**, model **Missing**
- A.5.20: gold **Met**, model **Missing**
- A.5.22: gold **Met**, model **Missing**
- A.6.3: gold **Met**, model **Missing**
- A.6.4: gold **Met**, model **Missing**
- A.6.7: gold **Met**, model **Partially Met**
- A.5.30: gold **Met**, model **Partially Met**
- A.5.27: gold **Met**, model **Partially Met**
- A.7.7: gold **Met**, model **Partially Met**
- A.8.1: gold **Partially Met**, model **Missing**
- A.5.29: gold **Partially Met**, model **Missing**
- A.5.24: gold **Partially Met**, model **Missing**
- A.5.26: gold **Partially Met**, model **Met**
- DPDP-1: gold **Met**, model **Missing**
- DPDP-2: gold **Met**, model **Missing**
- DPDP-3: gold **Met**, model **Partially Met**
- DPDP-5: gold **Met**, model **Missing**
- DPDP-7: gold **Met**, model **Missing**
