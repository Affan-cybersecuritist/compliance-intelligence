import pytest

from app.services.retrieval.parser import chunk_text, extract_text


def test_empty_text_returns_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("   \n\n  ") == []


def test_single_short_paragraph_is_one_chunk():
    text = "A short policy statement."
    assert chunk_text(text, max_chars=1000, min_chars=400) == [text]


def test_short_paragraphs_merge_until_min_chars():
    para_a = "A" * 100
    para_b = "B" * 100
    text = f"{para_a}\n\n{para_b}"
    chunks = chunk_text(text, max_chars=1000, min_chars=400)
    assert len(chunks) == 1
    assert para_a in chunks[0] and para_b in chunks[0]


def test_chunk_closes_once_it_reaches_min_chars():
    # This is the bug found during retrieval testing: a short section used to
    # get glued onto the next, unrelated one. Once a chunk is already >=
    # min_chars, the next paragraph must start a new chunk instead.
    para_a = "A" * 500
    para_b = "B" * 50
    text = f"{para_a}\n\n{para_b}"
    chunks = chunk_text(text, max_chars=1000, min_chars=400, overlap=10)
    assert len(chunks) == 2
    assert chunks[0] == para_a
    assert para_b in chunks[1]


def test_oversized_paragraph_gets_split_not_left_whole():
    # A paragraph far larger than max_chars must be broken into multiple
    # pieces, not handed back as a single giant chunk — a whole-document-as-
    # one-chunk result defeats retrieval entirely, since every control query
    # would then be compared against the entire document at once instead of
    # a focused excerpt.
    para = "X" * 2000
    chunks = chunk_text(para, max_chars=1000, min_chars=400, overlap=100)
    assert len(chunks) > 1
    assert all(len(c) <= 1000 for c in chunks)


def test_pdf_style_text_with_no_blank_lines_still_gets_split():
    # pdfplumber-extracted PDF text is line-delimited (single "\n" between
    # lines) with no blank-line paragraph breaks at all — this is the exact
    # shape of text that triggered the whole-document-as-one-chunk bug.
    lines = [f"This is line number {i} of the policy document." for i in range(200)]
    text = "\n".join(lines)
    chunks = chunk_text(text, max_chars=1000, min_chars=400, overlap=100)
    assert len(chunks) > 1
    assert all(len(c) <= 1000 for c in chunks)


def test_overlap_carries_tail_into_next_chunk():
    para_a = "A" * 500
    para_b = "B" * 50
    text = f"{para_a}\n\n{para_b}"
    chunks = chunk_text(text, max_chars=1000, min_chars=400, overlap=20)
    assert chunks[1].startswith("A" * 20)


def test_extract_text_reads_plain_txt(tmp_path):
    p = tmp_path / "policy.txt"
    p.write_text("Hello policy.", encoding="utf-8")
    assert extract_text(str(p)) == "Hello policy."


def test_extract_text_reads_markdown(tmp_path):
    p = tmp_path / "policy.md"
    p.write_text("# Policy\nBody text.", encoding="utf-8")
    assert extract_text(str(p)) == "# Policy\nBody text."


def test_extract_text_rejects_unsupported_extension(tmp_path):
    p = tmp_path / "policy.xyz"
    p.write_text("nope", encoding="utf-8")
    with pytest.raises(ValueError):
        extract_text(str(p))
