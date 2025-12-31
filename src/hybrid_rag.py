"""
Hybrid RAG Pipeline:
🔹 Vector Search → FAISS (semantic relevance)
🔹 Graph Search → Neo4j (knowledge relationships)
🔹 LLM Fusion → Gemini (final answer)
"""

import os
from dotenv import load_dotenv
from typing import List

from src.vector_store import VectorStore
from src.neo4j_connector import Neo4jConnector
from src.llm_client import generate_answer


load_dotenv()

# Load configurations
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "models/text-embedding-004")


# ---------------------------------------------------------------------------
# 🔍 Hybrid Query Function
# ---------------------------------------------------------------------------

def answer_query(query: str, top_k: int = 3) -> str:
    """Run RAG pipeline and return final LLM answer."""
    
    # 1️⃣ Vector Search (Semantic)
    vs = VectorStore()
    vector_hits = vs.search(query, top_k)
    vector_texts = [hit['text'] for hit in vector_hits]

    # 2️⃣ Graph Search (Neo4j)
    graph_texts = []
    try:
        with Neo4jConnector() as db:
            records = db.run("""
                MATCH (s:Startup)
                WHERE toLower(s.name) CONTAINS toLower($q)
                   OR toLower(s.sector) CONTAINS toLower($q)
                RETURN s.name AS name, s.sector AS sector
                LIMIT 5
            """, {"q": query})

            graph_texts = [f"{r['name']} is a startup in {r['sector']} sector" for r in records]
    except:
        graph_texts.append("(Neo4j unreachable, skipping graph context)")

    # 🧩 Merge contexts
    context = "\n".join(vector_texts + graph_texts) or "No context found."

    # 3️⃣ Generate Final Answer
    final_prompt = f"""
You are a startup mentor. Use context + user query to answer clearly.

User Query: {query}

Context:
{context}

Answer:
"""
    return generate_answer(final_prompt)


# ---------------------------------------------------------------------------
# 🧪 Quick Test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("🔍 Hybrid Query Test:")
    print(answer_query("Tell me about OLA startup"))

