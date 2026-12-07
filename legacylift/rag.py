"""Retrieval-augmented generation over two corpora:

* the migration guides in legacylift/knowledge (how to translate COBOL semantics), and
* the legacy codebase itself - every paragraph of every program, so questions like
  "where is the overdraft fee calculated?" return the exact COBOL lines.

Embeddings are 384-dimensional. By default a hashed word + character n-gram embedder
(offline, deterministic); set EMBEDDINGS_MODEL=sentence-transformers/all-MiniLM-L6-v2 for neural
embeddings of the same size. Vectors live in PostgreSQL + pgvector when available, otherwise
in memory with NumPy - same interface.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.pipeline import FeatureUnion
from sqlalchemy import text

KNOWLEDGE_DIR = Path(__file__).parent / "knowledge"
DIM = 384


@dataclass
class Chunk:
    id: str
    source: str  # "guide" | "code"
    title: str
    section: str
    text: str

    def public(self, score: float) -> dict:
        return {"id": self.id, "source": self.source, "title": self.title, "section": self.section,
                "text": self.text, "score": round(float(score), 4)}


def guide_chunks() -> list[Chunk]:
    out = []
    for path in sorted(KNOWLEDGE_DIR.glob("*.md")):
        raw = path.read_text()
        title = re.search(r"^#\s+(.+)$", raw, re.M).group(1).strip()
        for i, part in enumerate(re.split(r"^##\s+", raw, flags=re.M)[1:], start=1):
            section, _, body = part.partition("\n")
            if body.strip():
                out.append(Chunk(f"{path.stem}#{i}", "guide", title, section.strip(),
                                 f"{title} - {section.strip()}\n{body.strip()}"))
    return out


def code_chunks(programs: dict) -> list[Chunk]:
    """One chunk per paragraph: program name, paragraph name, line range and the COBOL text."""
    out = []
    for name, prog in programs.items():
        header = "\n".join(ln[7:72].rstrip() for ln in prog.lines[:12] if len(ln) > 7 and ln[6] == "*")
        out.append(Chunk(f"{name}:header", "code", name, "program description", f"{name} program\n{header}"))
        for para in prog.paragraphs:
            body = "\n".join(ln[7:72].rstrip() for ln in prog.lines[para.line - 1:para.end_line])
            out.append(Chunk(f"{name}:{para.name}", "code", name, f"{para.name} (lines {para.line}-{para.end_line})",
                             f"{name} {para.name}\n{body}"))
    return out


class HashingEmbedder:
    name = "hashing-384"

    def __init__(self, dim: int = DIM):
        self.vec = FeatureUnion([
            ("w", HashingVectorizer(n_features=dim, ngram_range=(1, 2), alternate_sign=False, norm=None,
                                    token_pattern=r"(?u)\b[\w-]+\b", stop_words="english")),
            ("c", HashingVectorizer(n_features=dim, analyzer="char_wb", ngram_range=(3, 5), alternate_sign=False,
                                    norm=None)),
        ])
        self.dim = dim

    def embed(self, texts: list[str]) -> np.ndarray:
        mtx = self.vec.transform([t.lower() for t in texts]).toarray()
        mtx = np.log1p(mtx[:, : self.dim] + 0.5 * mtx[:, self.dim:])
        norms = np.linalg.norm(mtx, axis=1, keepdims=True)
        return (mtx / np.where(norms == 0, 1, norms)).astype(np.float32)


def get_embedder():
    model = os.getenv("EMBEDDINGS_MODEL")
    if model:
        try:
            from sentence_transformers import SentenceTransformer

            st = SentenceTransformer(model)
            if st.get_sentence_embedding_dimension() == DIM:
                class _ST:
                    name = model

                    def embed(self, texts):
                        return np.asarray(st.encode(texts, normalize_embeddings=True), dtype=np.float32)
                return _ST()
        except Exception:
            pass
    return HashingEmbedder()


class MemoryStore:
    backend = "memory"

    def __init__(self):
        self.chunks: list[Chunk] = []
        self.matrix = np.zeros((0, DIM), dtype=np.float32)

    def index(self, chunks, vectors):
        self.chunks, self.matrix = list(chunks), vectors

    def search(self, qvec, k, source=None):
        idx = [i for i, c in enumerate(self.chunks) if source is None or c.source == source]
        if not idx:
            return []
        sims = self.matrix[idx] @ qvec
        order = np.argsort(-sims)[:k]
        return [(self.chunks[idx[i]], float(sims[i])) for i in order]


class PgVectorStore:
    backend = "pgvector"

    def __init__(self, engine):
        self.engine = engine
        with engine.begin() as conn:
            conn.exec_driver_sql(f"""CREATE TABLE IF NOT EXISTS kb_chunks (
                id TEXT PRIMARY KEY, source TEXT, title TEXT, section TEXT, text TEXT, embedding vector({DIM}))""")

    @staticmethod
    def lit(v) -> str:
        return "[" + ",".join(f"{x:.6f}" for x in v) + "]"

    def index(self, chunks, vectors):
        with self.engine.begin() as conn:
            conn.exec_driver_sql("TRUNCATE kb_chunks")
            conn.execute(text("""INSERT INTO kb_chunks (id, source, title, section, text, embedding)
                                 VALUES (:id, :source, :title, :section, :text, CAST(:e AS vector))"""),
                         [{**c.__dict__, "e": self.lit(v)} for c, v in zip(chunks, vectors, strict=True)])

    def search(self, qvec, k, source=None):
        where = "WHERE source = :src" if source else ""
        with self.engine.connect() as conn:
            rows = conn.execute(text(f"""SELECT id, source, title, section, text,
                                         1 - (embedding <=> CAST(:q AS vector)) AS sim FROM kb_chunks {where}
                                         ORDER BY embedding <=> CAST(:q AS vector) LIMIT :k"""),
                                {"q": self.lit(qvec), "k": k, "src": source}).all()
        return [(Chunk(r.id, r.source, r.title, r.section, r.text), float(r.sim)) for r in rows]


class KnowledgeBase:
    def __init__(self, programs: dict | None = None, engine=None, use_pgvector: bool = False):
        self.embedder = get_embedder()
        self.store = PgVectorStore(engine) if (engine is not None and use_pgvector) else MemoryStore()
        self.rebuild(programs or {})

    def rebuild(self, programs: dict):
        self.chunks = guide_chunks() + code_chunks(programs)
        # COBOL names are hyphenated (WS-EMI, 1000-CALC-EMI): index the words inside them too
        self.store.index(self.chunks, self.embedder.embed([f"{c.text}\n{c.text.replace('-', ' ')}"
                                                           for c in self.chunks]))

    @property
    def info(self) -> dict:
        return {"chunks": len(self.chunks), "guide_chunks": sum(c.source == "guide" for c in self.chunks),
                "code_chunks": sum(c.source == "code" for c in self.chunks), "embeddings": self.embedder.name,
                "vector_store": self.store.backend}

    def search(self, query: str, k: int = 4, source: str | None = None) -> list[dict]:
        qvec = self.embedder.embed([query])[0]
        return [c.public(s) for c, s in self.store.search(qvec, k, source)]
