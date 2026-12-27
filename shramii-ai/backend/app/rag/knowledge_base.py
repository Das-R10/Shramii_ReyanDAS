"""Knowledge base loader, LangChain chunking, and ChromaDB vector store management."""

from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path
from typing import Any, Dict, List

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.core.config import BACKEND_DIR, get_settings

FAQ_DIR = BACKEND_DIR / "data" / "faq"
COLLECTION_NAME = "shramii_knowledge_base"


class LocalHashEmbeddingFunction(EmbeddingFunction[Documents]):
    """Deterministic offline-safe 256-dim embedding using normalized unigram/bigram hashing.

    Used automatically when OPENAI_API_KEY is not configured so ChromaDB runs reliably
    in DEMO MODE without external network downloads.
    """

    def __init__(self, dims: int = 256) -> None:
        self.dims = dims

    def __call__(self, input: Documents) -> Embeddings:
        vectors: Embeddings = []
        for text in input:
            vec = [0.0] * self.dims
            tokens = re.findall(r"[a-z0-9\u0900-\u097f]+", text.lower())
            features = list(tokens) + [f"{tokens[i]}_{tokens[i+1]}" for i in range(len(tokens) - 1)]
            for feat in features:
                digest = hashlib.sha256(feat.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:2], "big") % self.dims
                sign = 1.0 if (digest[2] % 2 == 0) else -1.0
                vec[idx] += sign
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors


class OpenAICompatibleEmbeddingFunction(EmbeddingFunction[Documents]):
    """ChromaDB embedding wrapper backed by LangChain OpenAIEmbeddings."""

    def __init__(self) -> None:
        from langchain_openai import OpenAIEmbeddings

        settings = get_settings()
        self._embedder = OpenAIEmbeddings(
            api_key=settings.OPENAI_API_KEY,
            base_url=settings.OPENAI_BASE_URL,
            model=settings.OPENAI_EMBEDDING_MODEL,
        )

    def __call__(self, input: Documents) -> Embeddings:
        return self._embedder.embed_documents(list(input))


class KnowledgeBaseManager:
    def __init__(self) -> None:
        settings = get_settings()
        persist_dir = Path(settings.CHROMA_PERSIST_DIR)
        persist_dir.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(path=str(persist_dir))
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=450,
            chunk_overlap=60,
            separators=["\n## ", "\n\n", "\n", ". ", " "],
        )
        self._embedding_mode = "openai" if settings.is_llm_configured else "local_hash_demo"
        self.embedding_fn = (
            OpenAICompatibleEmbeddingFunction()
            if settings.is_llm_configured
            else LocalHashEmbeddingFunction()
        )
        self.collection = self._get_or_create_collection()
        self._seed_default_docs_if_empty()

    def _get_or_create_collection(self):
        # Use separate collection suffix per embedding dimension/mode to avoid dimension mismatch
        name = f"{COLLECTION_NAME}_{self._embedding_mode}"
        return self.client.get_or_create_collection(
            name=name,
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )

    def _seed_default_docs_if_empty(self) -> None:
        if self.collection.count() > 0:
            return
        self.reload_default_documents()

    def reload_default_documents(self) -> int:
        total_chunks = 0
        for file_path in sorted(FAQ_DIR.glob("*.md")):
            content = file_path.read_text(encoding="utf-8")
            category = "pricing" if "price" in file_path.stem.lower() else "faq"
            title = file_path.stem.replace("_", " ").title()
            total_chunks += self.add_document(
                doc_id_prefix=file_path.stem,
                title=title,
                category=category,
                content=content,
                source=file_path.name,
            )
        return total_chunks

    def add_document(
        self,
        *,
        title: str,
        category: str,
        content: str,
        source: str = "custom_operator_doc",
        doc_id_prefix: str | None = None,
    ) -> int:
        prefix = doc_id_prefix or re.sub(r"[^a-z0-9_]+", "_", title.lower()).strip("_") or "doc"
        chunks = self.splitter.split_text(content.strip())
        if not chunks:
            return 0
        ids = [f"{prefix}_chunk_{i}_{hashlib.md5(c.encode('utf-8')).hexdigest()[:8]}" for i, c in enumerate(chunks)]
        metadatas = [
            {
                "title": title,
                "category": category,
                "source": source,
                "chunk_index": i,
            }
            for i in range(len(chunks))
        ]
        self.collection.upsert(ids=ids, documents=chunks, metadatas=metadatas)
        return len(chunks)

    def list_documents(self) -> List[Dict[str, Any]]:
        result = self.collection.get(include=["documents", "metadatas"])
        docs: List[Dict[str, Any]] = []
        for idx, doc_id in enumerate(result.get("ids", [])):
            meta = (result.get("metadatas") or [{}])[idx] or {}
            text = (result.get("documents") or [""])[idx]
            docs.append(
                {
                    "id": doc_id,
                    "title": meta.get("title", "Document"),
                    "category": meta.get("category", "faq"),
                    "source": meta.get("source", "unknown"),
                    "chunk_index": meta.get("chunk_index", 0),
                    "content": text,
                }
            )
        return docs

    def list_source_files(self) -> List[Dict[str, Any]]:
        files = []
        for fp in sorted(FAQ_DIR.glob("*.md")):
            files.append(
                {
                    "filename": fp.name,
                    "category": "pricing" if "price" in fp.stem.lower() else "faq",
                    "content": fp.read_text(encoding="utf-8"),
                }
            )
        return files

    def search(self, query: str, top_k: int = 4) -> List[Dict[str, Any]]:
        count = self.collection.count()
        if count == 0:
            return []
        res = self.collection.query(
            query_texts=[query],
            n_results=min(top_k, count),
            include=["documents", "metadatas", "distances"],
        )
        hits: List[Dict[str, Any]] = []
        ids = (res.get("ids") or [[]])[0]
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]

        query_terms = set(re.findall(r"[a-z0-9\u0900-\u097f]{3,}", query.lower()))
        for i, doc_id in enumerate(ids):
            text = docs[i]
            meta = metas[i] or {}
            cosine_dist = float(dists[i]) if i < len(dists) else 1.0
            vector_sim = max(0.0, 1.0 - cosine_dist)
            doc_terms = set(re.findall(r"[a-z0-9\u0900-\u097f]{3,}", text.lower()))
            lexical_overlap = (
                len(query_terms & doc_terms) / max(1, len(query_terms)) if query_terms else 0.0
            )
            combined_score = round(0.65 * vector_sim + 0.35 * lexical_overlap, 4)
            hits.append(
                {
                    "id": doc_id,
                    "content": text,
                    "title": meta.get("title", "Knowledge Doc"),
                    "category": meta.get("category", "faq"),
                    "source": meta.get("source", "unknown"),
                    "vector_similarity": round(vector_sim, 4),
                    "lexical_overlap": round(lexical_overlap, 4),
                    "score": combined_score,
                }
            )
        hits.sort(key=lambda h: h["score"], reverse=True)
        return hits


_kb_manager: KnowledgeBaseManager | None = None


def get_knowledge_base() -> KnowledgeBaseManager:
    global _kb_manager
    if _kb_manager is None:
        _kb_manager = KnowledgeBaseManager()
    return _kb_manager
