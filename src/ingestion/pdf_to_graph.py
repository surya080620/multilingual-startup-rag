import fitz  # PyMuPDF
import re
from src.neo4j_connector import Neo4jConnector
from src.vector_store import VectorStore

# ----------- EXTRACT TEXT -----------
def extract_text(pdf_path: str) -> str:
    doc = fitz.open(pdf_path)
    full_text = ""
    for page in doc:
        full_text += page.get_text("text") + " "
    return full_text

# ----------- SIMPLE ENTITY EXTRACTORS -----------
def extract_startups(text):
    """Find startup names by capitalized word patterns."""
    pattern = r"\b([A-Z][a-zA-Z0-9]+(?:\s[A-Z][a-zA-Z0-9]+)*)\b"
    candidates = set(re.findall(pattern, text))
    common_words = {"The", "And", "For", "With", "This"}
    return [c for c in candidates if c not in common_words and len(c) > 2]

def extract_investments(text):
    """Find funding amounts like $10M / ₹50 crore / 5 million."""
    amounts = re.findall(r"\b[$₹]?[0-9]+(?:\s?(?:crore|million|M|Lac)?)\b", text, re.I)
    return list(set(amounts))


# ----------- STORE TO NEO4J -----------
def save_to_neo4j(startups, amounts):
    with Neo4jConnector() as db:
        for s in startups:
            db.write("MERGE (:Startup {name:$name})", {"name": s})

        for amt in amounts:
            db.write("MERGE (:Funding {value:$val})", {"val": amt})

    print(f"✨ Saved {len(startups)} startups + {len(amounts)} fundings to Neo4j")


# ----------- SAVE TEXT TO VECTOR STORE -----------
def save_to_vector(text):
    vs = VectorStore()
    vs.add_text(text)
    vs.save()
    print("🧠 Text embedded into FAISS!")

# ----------- MAIN PIPELINE -----------
def ingest_pdf(pdf_path):
    print("\n📄 Extracting text from PDF...")
    text = extract_text(pdf_path)

    print("🔎 Extracting entities...")
    startups = extract_startups(text)
    funds = extract_investments(text)

    print("📌 Inserting into Neo4j...")
    save_to_neo4j(startups, funds)

    print("🔗 Sending text to embeddings...")
    save_to_vector(text)

    print("\n🚀 Ingestion Complete!")


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("❌ Usage: python src/ingestion/pdf_to_graph.py <file.pdf>")
    else:
        ingest_pdf(sys.argv[1])

