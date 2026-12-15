"""rag_engine.py - RAG: load documents, chunk, embed, FAISS index, retrieve, grounded answer."""
import hashlib
import json
import re

import numpy as np

from config import (DOC_DIR, VECTOR_DIR, EMBED_MODEL_NAME, CHUNK_SIZE, CHUNK_OVERLAP, TOP_K, RELATIVE_MARGIN,
                    DEFAULT_MIN_SCORE, NOT_FOUND_MESSAGE, RETRIEVAL_FAIL_MESSAGE, log_event)
from llm import llm_complete

_STATE = {"embedder": None, "index": None, "chunks": None, "min_score": DEFAULT_MIN_SCORE}


# ---------------- loading and cleaning ----------------
def clean_text(text):
    """Normalise whitespace but keep paragraph breaks (they guide chunking)."""
    text = text.replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _document_files():
    if not DOC_DIR.exists():
        return []
    return [p for p in sorted(DOC_DIR.iterdir()) if p.is_file() and not p.name.startswith(("_", "."))
            and p.suffix.lower() in (".txt", ".md", ".pdf")]


def document_titles():
    """Readable document names (used by the question router)."""
    return [p.stem.replace("_", " ") for p in _document_files()]


def load_documents():
    """Return a list of {source, page, text} for every .txt/.md/.pdf file in documents/."""
    docs = []
    for path in _document_files():
        if path.suffix.lower() in (".txt", ".md"):
            t = clean_text(path.read_text(encoding="utf-8", errors="ignore"))
            if t:
                docs.append({"source": path.name, "page": None, "text": t})
        else:
            from pypdf import PdfReader
            for p, page in enumerate(PdfReader(str(path)).pages, 1):
                t = clean_text(page.extract_text() or "")
                if t:
                    docs.append({"source": path.name, "page": p, "text": t})
    return docs


# ---------------- chunking ----------------
def _split_long(s, size):
    return [s[i:i + size] for i in range(0, len(s), size)]


def chunk_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """Pack paragraphs (then sentences, if needed) into chunks of at most ~size characters."""
    units = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if len(para) <= size:
            units.append(para)
        else:
            for sent in re.split(r"(?<=[.!?])\s+", para):
                units += _split_long(sent, size) if len(sent) > size else [sent]
    chunks, current = [], ""
    for u in units:
        if current and len(current) + len(u) + 1 > size:
            chunks.append(current)
            tail = current[-overlap:]
            current = tail[tail.find(" ") + 1:] if " " in tail else tail
        current = (current + "\n" + u).strip() if current else u
    if current.strip():
        chunks.append(current.strip())
    return chunks


def build_chunks(docs):
    chunks = []
    for d in docs:
        for i, piece in enumerate(chunk_text(d["text"])):
            label = d["source"] + (f"#p{d['page']}" if d["page"] else "")
            chunks.append({"chunk_id": f"{label}#{i}", "source": d["source"], "page": d["page"], "text": piece})
    return chunks


def chunk_embedding_text(c):
    title = c["source"].rsplit(".", 1)[0].replace("_", " ")
    return f"{title}: {c['text']}"


# ---------------- embeddings and FAISS ----------------
def get_embedder():
    if _STATE["embedder"] is None:
        from sentence_transformers import SentenceTransformer
        _STATE["embedder"] = SentenceTransformer(EMBED_MODEL_NAME)     # first run downloads the model
    return _STATE["embedder"]


def embed(texts):
    """Texts -> float32 matrix of unit-length vectors (inner product = cosine similarity)."""
    return np.asarray(get_embedder().encode(list(texts), normalize_embeddings=True, show_progress_bar=False), dtype="float32")


def _fingerprint():
    """Changes whenever a document is added, removed or edited, so a stale index is rebuilt."""
    h = hashlib.md5()
    for p in _document_files():
        h.update(f"{p.name}:{p.stat().st_size}".encode())
    return h.hexdigest()


def _read_meta():
    path = VECTOR_DIR / "meta.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def build_index():
    """Documents -> chunks -> embeddings -> FAISS index, saved to vector_store/."""
    import faiss
    docs = load_documents()
    if not docs:
        raise FileNotFoundError("No readable documents found in the documents/ folder.")
    chunks = build_chunks(docs)
    vectors = embed([chunk_embedding_text(c) for c in chunks])
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)

    VECTOR_DIR.mkdir(exist_ok=True)
    faiss.write_index(index, str(VECTOR_DIR / "faiss.index"))
    (VECTOR_DIR / "chunks.json").write_text(json.dumps(chunks, ensure_ascii=False, indent=1), encoding="utf-8")
    meta = _read_meta()                                   # keep the calibrated min_score if there is one
    meta.update({"embedding_model": EMBED_MODEL_NAME, "chunk_size": CHUNK_SIZE, "chunk_overlap": CHUNK_OVERLAP,
                 "num_chunks": len(chunks), "dimensions": int(vectors.shape[1]), "fingerprint": _fingerprint()})
    (VECTOR_DIR / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    _STATE.update(index=index, chunks=chunks, min_score=float(meta.get("min_score", DEFAULT_MIN_SCORE)))
    return len(chunks)


def ensure_index():
    """Load the saved index, or (re)build it when it is missing or the documents changed."""
    if _STATE["index"] is not None:
        return
    import faiss
    meta = _read_meta()
    files_ok = (VECTOR_DIR / "faiss.index").exists() and (VECTOR_DIR / "chunks.json").exists()
    if files_ok and meta.get("fingerprint") == _fingerprint():
        _STATE["index"] = faiss.read_index(str(VECTOR_DIR / "faiss.index"))
        _STATE["chunks"] = json.loads((VECTOR_DIR / "chunks.json").read_text(encoding="utf-8"))
        _STATE["min_score"] = float(meta.get("min_score", DEFAULT_MIN_SCORE))
    else:
        build_index()


def rag_status():
    """For the app sidebar. Does NOT load the embedding model."""
    meta = _read_meta()
    ready = (VECTOR_DIR / "faiss.index").exists()
    return {"ready": ready, "chunks": meta.get("num_chunks"), "documents": [p.name for p in _document_files()],
            "min_score": meta.get("min_score", DEFAULT_MIN_SCORE),
            "message": "Index ready" if ready else "Index will be built on the first document question"}


# ---------------- retrieval and grounded answer ----------------
def format_source(h):
    return h["source"] + (f" (page {h['page']})" if h.get("page") else "")


def retrieve(query, k=TOP_K):
    ensure_index()
    scores, ids = _STATE["index"].search(embed([query]), k)
    hits = []
    for rank, (s, i) in enumerate(zip(scores[0], ids[0]), 1):
        if i < 0:
            continue
        hits.append({"rank": rank, "score": float(s), **_STATE["chunks"][i]})
    return hits


RAG_SYSTEM_PROMPT = """You answer questions about company documents.

RULES
1. Use ONLY the CONTEXT provided. Never use outside knowledge and never guess.
2. If the context does not contain the answer, output exactly: NOT_FOUND
3. Be concise (at most 120 words). Quote numbers exactly as they appear in the context.
4. Do not write file names or source labels in your answer; sources are added separately."""


def unsupported_numbers(answer, context):
    """Numbers that appear in the answer but NOT in the retrieved text (possible hallucination)."""
    ctx = context.replace(",", "")
    nums = set(re.findall(r"\d+(?:\.\d+)?", answer.replace(",", "")))
    return sorted(n for n in nums if not re.search(rf"(?<![\d.]){re.escape(n)}(?!\d)", ctx))


def rag_answer(question, k=TOP_K):
    """Retrieve -> filter -> ask the LLM -> attach real sources. Never raises."""
    out = {"question": question, "status": "", "answer": "", "message": "", "sources": [],
           "hits": [], "used": [], "unsupported_numbers": []}

    def finish(status, message=""):
        out["status"], out["message"] = status, message
        top = out["hits"][0]["score"] if out["hits"] else 0.0
        log_event(question, "RAG", "", f"top_score={top:.2f}", status)
        return out

    try:
        hits = retrieve(question, k)
    except Exception as e:
        log_event(question, "RAG", "", "-", "RETRIEVAL_ERROR", str(e)[:200])
        out["status"], out["message"] = "RETRIEVAL_ERROR", RETRIEVAL_FAIL_MESSAGE
        return out
    out["hits"] = hits
    min_score = _STATE["min_score"]
    if not hits or hits[0]["score"] < min_score:
        return finish("NOT_FOUND", NOT_FOUND_MESSAGE)

    cutoff = max(min_score, hits[0]["score"] - RELATIVE_MARGIN)
    used = [h for h in hits if h["score"] >= cutoff]
    out["used"] = used
    out["sources"] = list(dict.fromkeys(format_source(h) for h in used))

    context = "\n\n".join(f"[{i}] ({format_source(h)})\n{h['text']}" for i, h in enumerate(used, 1))
    try:
        answer = llm_complete(RAG_SYSTEM_PROMPT, f"CONTEXT\n{context}\n\nQUESTION: {question}", max_tokens=400)
    except Exception as e:
        log_event(question, "RAG", "", "-", "LLM_ERROR", str(e)[:200])
        out["status"], out["message"] = "LLM_ERROR", "The language model could not be reached. Check the API key, model name and internet connection."
        return out

    if answer.strip().upper().startswith("NOT_FOUND"):
        out["sources"] = []
        return finish("NOT_FOUND_LLM", NOT_FOUND_MESSAGE)
    out["answer"] = answer.strip()
    out["unsupported_numbers"] = unsupported_numbers(out["answer"], context)
    return finish("ANSWERED")
