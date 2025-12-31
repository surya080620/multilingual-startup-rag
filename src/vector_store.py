"""
FAISS vector store for embedding + semantic search.
"""

import os, json, logging
from typing import List, Dict
from sentence_transformers import SentenceTransformer
import faiss
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s — %(levelname)s — %(message)s")
logger = logging.getLogger("vector_store")

# 📌 Embedding model
MODEL_NAME = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")


class VectorStore:
    def __init__(self, index_path="vector_db/index.faiss", metadata_path="vector_db/metadata.json"):
        self.index_path = index_path
        self.metadata_path = metadata_path

        self.model = SentenceTransformer(MODEL_NAME)
        self.index = None
        self.metadata = []

        if os.path.exists(index_path) and os.path.exists(metadata_path):
            self.load()
        else:
            logger.info("🆕 No existing index. A new FAISS index will be created.")

    # ----------------------------------------------------------
    # 🧠 BUILD INDEX
    # ----------------------------------------------------------
    def build(self, documents: List[Dict]):
        """
        documents format:
        [
            {"text": "...", "source": "Zoho - Accel", "meta": {...}},
            ...
        ]
        """
        logger.info("📌 Building FAISS index...")
        texts = [d["text"] for d in documents]
        vectors = self.model.encode(texts, convert_to_numpy=True)

        dimension = vectors.shape[1]
        self.index = faiss.IndexFlatL2(dimension)
        self.index.add(vectors)

        self.metadata = documents
        self.save()
        logger.info("✅ Index built! %d vectors stored.", len(documents))

    # ----------------------------------------------------------
    # 🎯 SEARCH
    # ----------------------------------------------------------
    def search(self, query: str, top_k=5) -> List[Dict]:
        if self.index is None:
            raise ValueError("❌ Index not built. Run build_index.py first.")
        query_vec = self.model.encode([query], convert_to_numpy=True)
        distances, indices = self.index.search(query_vec, top_k)

        results = []
        for score, idx in zip(distances[0], indices[0]):
            if idx == -1: continue
            meta = self.metadata[idx]
            results.append({"score": float(score), **meta})
        return results

    # ----------------------------------------------------------
    # 💾 SAVE & LOAD
    # ----------------------------------------------------------
    def save(self):
        os.makedirs("vector_db", exist_ok=True)
        faiss.write_index(self.index, self.index_path)
        with open(self.metadata_path, "w") as f:
            json.dump(self.metadata, f, indent=2)

    def load(self):
        self.index = faiss.read_index(self.index_path)
        with open(self.metadata_path, "r") as f:
            self.metadata = json.load(f)
        logger.info("📂 Loaded vector DB with %d documents.", len(self.metadata))

