# Compliance Intelligence


An AI-powered workspace for security policy gap analysis. Upload a policy document and get instant, evidence-backed compliance reporting against **ISO 27001:2022** (93 controls) and **India's DPDP Act 2023/Rules 2025** (25 controls) — every verdict tied to a quoted sentence from your actual document, not a black-box guess.

---

## Features

| Feature | Detail |
|---|---|
| **Multi-framework analysis** | ISO 27001:2022 Annex A (93 controls) + DPDP Act 2023/Rules 2025 (25 controls) in one upload |
| **Evidence-backed verdicts** | Every Met/Partially Met verdict quotes the exact policy sentence that supports it |
| **Anti-hallucination guardrail** | Code-level check — if the model's quote doesn't appear verbatim in retrieved text, the verdict is forced to Missing |
| **Dual retrieval** | TF-IDF (fast) or sentence-transformer embeddings (`all-MiniLM-L6-v2`) — switchable per request |
| **DPDP gap analysis** | Shows what an ISO-27001-only compliance program would miss for DPDP |
| **Run history** | SQLite-backed history — revisit any past report |
| **Free by default** | Ollama (local LLM) is the default. Claude API is opt-in only, never automatic |

---

## Quick start

```bash
pip install -r requirements.txt
ollama pull llama3.2
uvicorn app.main:app --reload
```

Open the UI at **`http://localhost:8000/ui`**, or call the API directly:

```bash
curl -X POST "http://localhost:8000/analyze?limit=5" \
  -F "file=@data/sample_policy.txt"
```

---

## Frontend

**Stack:** Vanilla HTML/CSS/JS + [anime.js](https://animejs.com/). No React, no build step.

**Access:** `http://localhost:8000/ui` (served by FastAPI) — or open `frontend/index.html` directly.

### Views

| View | Description |
|---|---|
| **Upload** | Drag-and-drop zone, framework + provider selection, entrance stagger animation |
| **Analyzing** | Scanning animation with 4-step progress indicator |
| **Results** | Compliance health ring, framework comparison cards, AI summary, 5-tab breakdown |
| **History** | Card grid of all past runs — click any to reload the full report |

### Results tabs

| Tab | Content |
|---|---|
| **Themes** | Stacked bar chart (Met/Partial/Missing) per ISO theme, animated from left |
| **Evidence** | Full control list with filters, confidence bars, quoted evidence in expandable accordions |
| **Top Gaps** | Numbered list of missing controls with AI reasoning |
| **DPDP Analysis** | DPDP-specific gaps — requirements your ISO 27001 program alone would miss |
| **Needs Review** | Controls with low-confidence verdicts flagged for human verification |

### anime.js animations

Sidebar entrance stagger · upload icon float loop · document scan-line sweep during analysis · compliance ring stroke-dashoffset draw · score/verdict count-up · theme bar width reveals · card cascade on history load · tab fade-slide transitions · toast slide-in/out · card hover lift

---

## API

### `POST /analyze`

```bash
curl -X POST http://localhost:8000/analyze \
  -F "file=@your_policy.pdf" \
  -F "frameworks=iso27001,dpdp" \
  -F "provider=ollama"
```

**Query parameters:**

| Param | Default | Description |
|---|---|---|
| `frameworks` | `iso27001,dpdp` | Comma-separated: `iso27001`, `dpdp`, or both |
| `provider` | `ollama` | `ollama` (local/free) or `anthropic` (needs `ANTHROPIC_API_KEY`) |
| `retrieval_method` | `embeddings` | `embeddings` or `tfidf` |
| `top_k` | `3` | Chunks retrieved per control |
| `limit` | — | Only evaluate first N controls (fast local debugging) |

**Response shape (abbreviated):**

```json
{
  "reports": {
    "iso27001": {
      "compliance_score_percent": 73.2,
      "total_controls": 93,
      "verdict_breakdown": { "Met": 52, "Partially Met": 18, "Missing": 23 },
      "theme_breakdown": { "Organizational": { "Met": 20, "Partially Met": 8, "Missing": 7, "total": 35 } },
      "top_gaps": [{ "control_id": "A.5.7", "control_name": "Threat intelligence", "reasoning": "..." }],
      "flagged_for_human_review": [...],
      "full_results": [...]
    },
    "dpdp": { ... }
  },
  "dpdp_gap_analysis": {
    "dpdp_specific_requirements_total": 15,
    "covered_by_this_document": 8,
    "gaps_not_covered_by_iso_alone": [...]
  },
  "llm_provider_used": "ollama",
  "history_id": 12
}
```

### `GET /history`

Returns last 50 analysis runs (summary + scores, no full results).

### `GET /history/{id}`

Returns the complete stored report for one run.

---

## How it works

```
Policy document (PDF / DOCX / TXT)
        │
        ▼
  Extract + chunk text          (document_parser.py)
        │
        ▼
  For each control in each      (retriever.py)
  framework, retrieve the
  most relevant chunk(s)
        │
        ▼
  LLM evaluates each control    (evaluator.py)
  → Met / Partially Met / Missing
  + confidence + quoted evidence
        │
        ▼
  Aggregate into reports +      (report.py)
  DPDP-specific gap analysis
        │
        ▼
  Save to SQLite history        (storage.py)
```

---

## Key design decisions

**Anti-hallucination (two-layer)** — The system prompt forbids copying control requirement text as evidence. Independently, `_quote_is_verifiable()` checks that every claimed quote appears verbatim in the retrieved text before allowing Met/Partially Met. Discovered after testing: small local models sometimes copy the *control's own description* back as if it were found in the document.

**Confidence scores, not just verdicts** — Low-confidence results (< 60%) are flagged separately for human review rather than presented with the same authority as high-confidence ones.

**RAG, not "dump the whole document in the prompt"** — One focused prompt per control with only the relevant retrieved excerpt is both cheaper and more accurate than a single giant prompt.

**Retrieval strategy as config** — TF-IDF (scikit-learn) and sentence-transformer embeddings (`all-MiniLM-L6-v2`) are both available, switchable per request with `retrieval_method=tfidf|embeddings`. Free local model throughout — no Voyage AI or OpenAI embeddings.

**Chunker respects section boundaries** — A `min_chars` threshold prevents merging unrelated policy sections into one chunk, which was causing the retriever to find real-but-wrong evidence.

**DPDP overlap is a static mapping, not an LLM judgment** — Each DPDP control is pre-tagged `unique`, `partial`, or `overlaps` against ISO 27001. The LLM's job stays narrow: "does this document satisfy this one specific control?"

**Async + bounded concurrency** — Controls are evaluated concurrently with a module-level `asyncio.Semaphore(5)` cap to avoid hammering Ollama/the API.

---

## Environment variables

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | Default provider |
| `OLLAMA_MODEL` | `llama3.2` | Ollama model name |
| `RETRIEVAL_METHOD` | `embeddings` | Default retrieval method |
| `ANTHROPIC_API_KEY` | — | Required only if `provider=anthropic` |

---

## Running tests

```bash
pytest
```

43 tests. No Ollama or network connection needed — LLM calls use a `FakeProvider`.

---

## Project structure

```
├── app/
│   ├── main.py                  # FastAPI app, all endpoints
│   └── services/
│       ├── document_parser.py   # PDF/DOCX/TXT extraction + chunker
│       ├── retriever.py         # TF-IDF and embedding retrieval
│       ├── evaluator.py         # LLM evaluation + anti-hallucination guardrail
│       ├── report.py            # Score aggregation + DPDP gap analysis
│       └── storage.py           # SQLite run history
├── data/
│   ├── iso27001_controls.json   # 93 ISO 27001:2022 Annex A controls
│   ├── dpdp_controls.json       # 25 DPDP Act 2023/Rules 2025 controls
│   ├── sample_policy.txt        # Short test document
│   └── sample_policy_extended.txt  # Longer test document (retrieval A/B testing)
├── frontend/
│   ├── index.html               # UI shell + all CSS
│   └── js/app.js                # All JavaScript + anime.js animations
├── tests/                       # pytest suite (43 tests, no live LLM calls)
├── requirements.txt
└── pytest.ini
```

---

## Honest limitations

**This is a first-pass assistant, not a certified audit replacement.** ISO 27001 auditors and DPDP compliance counsel apply judgment this tool can't replicate.

**DPDP controls are not legal advice.** The checklist was verified (2026-07-23) against DPDP Rules 2025 (notified November 14, 2025 in the Gazette of India). Phased enforcement — most substantive DPDP obligations reach full enforcement around May 2027, not immediately. Sources: [PIB notification](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2190014), [SCC Online key highlights](https://www.scconline.com/blog/post/2025/12/26/digital-personal-data-protection-rules-2025-key-highlights/).

**Embeddings vs TF-IDF: it's a wash, not a clean win.** A/B testing on 93 controls across a realistic policy document found no consistent pattern of embeddings outperforming TF-IDF on paraphrased sections. The chunking fix (section-boundary awareness) had a larger effect on verdict quality than retrieval method. The honest finding: for these document sizes, model capability matters more than retrieval strategy.

**The guardrail stops fabrication; it doesn't guarantee topical relevance.** A model can quote a real, verbatim sentence that's simply about the wrong topic. This is a known limitation of the top-k retrieval approach at small scale.

---

## Supported file types

PDF · DOCX · TXT · MD — up to 20 MB.
