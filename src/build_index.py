"""
Convert Neo4j data → FAISS embeddings index
Run:
    python src/build_index.py --recreate
"""

import argparse
from neo4j_connector import Neo4jConnector
from vector_store import VectorStore

def fetch_graph_data():
    with Neo4jConnector() as db:
        query = """
        MATCH (s:Startup)-[r:RAISED_FROM]->(i:Investor)
        RETURN
            s.name AS startup,
            s.sector AS sector,
            s.city AS city,
            i.name AS investor,
            r.amount AS amount
        """
        return db.run(query)


def prepare_documents(rows):
    docs = []
    for row in rows:
        text = f"{row['startup']} in {row['city']} ({row['sector']}) raised {row['amount']} from {row['investor']}"
        docs.append({
            "text": text,
            "source": row,
            "meta": row
        })
    return docs


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--recreate", action="store_true")
    args = parser.parse_args()

    rows = fetch_graph_data()
    if not rows:
        print("❌ No data found. Load data first: python src/load_sample_data.py")
        exit()

    docs = prepare_documents(rows)
    store = VectorStore()

    if args.recreate:
        print("🧨 Rebuilding FAISS index...")
        store.build(docs)
    else:
        print("ℹ️ Using existing index (or build with --recreate).")

    print("\n🎉 DONE — Vector index ready!\n")

