# src/ingest_pdf.py
import os
import argparse
import logging
import re
from typing import List, Dict
from pathlib import Path

# PDF libs
import fitz  # PyMuPDF
try:
    import pytesseract
    from PIL import Image
    TESSERACT_AVAILABLE = True
except Exception:
    TESSERACT_AVAILABLE = False

# local imports (try package-relative or plain)
try:
    from src.neo4j_connector import Neo4jConnector
except Exception:
    from neo4j_connector import Neo4jConnector

# optional: rebuild vectors after ingest
BUILD_INDEX_CMD = "python src/build_index.py --recreate"

logging.basicConfig(level=logging.INFO, format="%(asctime)s — %(levelname)s — %(message)s")
log = logging.getLogger("ingest_pdf")


# ---------------- PDF extraction ----------------
def extract_text_from_pdf(path: str, ocr_if_empty: bool = True) -> str:
    """Extract text from a PDF using PyMuPDF. Optionally fallback to OCR if result is very short."""
    doc = fitz.open(path)
    pages_text = []
    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text") or ""
        pages_text.append(text)

    full_text = "\n\n".join(pages_text).strip()

    if (not full_text or len(full_text) < 100) and ocr_if_empty and TESSERACT_AVAILABLE:
        log.info("No/low text found — running OCR fallback using pytesseract")
        ocr_pages = []
        for i in range(len(doc)):
            pix = doc.load_page(i).get_pixmap(dpi=200)
            img = Image.frombytes("RGBA", [pix.width, pix.height], pix.tobytes())
            ocr_pages.append(pytesseract.image_to_string(img))
        full_text = "\n\n".join(ocr_pages).strip()

    return full_text


# ---------------- text -> structured records ----------------
def split_into_records(text: str) -> List[str]:
    """
    Heuristics: split on double blank lines or common section headings like 'Company:' or 'Startup:'.
    """
    # If explicit headers exist, split by them
    if re.search(r"\b(Company|Startup|Organization)\s*[:\-]", text, re.I):
        # Prepend a delimiter so first chunk also gets captured
        chunks = re.split(r"\n\s*(?=(?:Company|Startup|Organization)\s*[:\-])", text)
    else:
        # fallback: split on two or more line breaks
        chunks = re.split(r"\n\s*\n", text)
    # clean and return non-empty blocks
    return [c.strip() for c in chunks if len(c.strip()) > 20]


def parse_record(block: str) -> Dict:
    """
    Extract fields from one textual block.
    Fields attempted: name, sector, headquarters, funding_round, amount, investors, source_text
    """
    out = {"name": None, "sector": None, "headquarters": None, "funding_round": None,
           "amount": None, "investors": [], "source_text": block}

    # Find explicit labels
    patterns = {
        "name": r"(?:Company|Startup|Organization)\s*[:\-]\s*(.+)",
        "sector": r"(?:Sector)\s*[:\-]\s*(.+)",
        "headquarters": r"(?:Headquarters|HQ|City)\s*[:\-]\s*(.+)",
        "funding_round": r"(?:Funding Round|Round)\s*[:\-]\s*(.+)",
        "amount": r"(?:Amount Raised|Amount|Funding)\s*[:\-]\s*([^\n,]+)",
        "investors": r"(?:Lead Investors|Investors|Investor)\s*[:\-]\s*(.+)",
    }

    for k, pat in patterns.items():
        m = re.search(pat, block, re.I)
        if m:
            val = m.group(1).strip()
            if k == "investors":
                # split by comma/and
                invs = re.split(r",| and | & ", val)
                out["investors"] = [i.strip() for i in invs if i.strip()]
            else:
                out[k] = val

    # If no explicit name found, try to find a prominent line (first line with Title Case)
    if not out["name"]:
        first_lines = [l.strip() for l in block.split("\n") if l.strip()]
        if first_lines:
            candidate = first_lines[0]
            # keep if it's short and looks like a name
            if 2 <= len(candidate.split()) <= 6 and re.match(r"^[A-Z][A-Za-z0-9&\-\s\.]{2,}$", candidate):
                out["name"] = candidate

    # Normalize amounts: try to capture $/₹ / million / crore forms
    if out["amount"]:
        a = out["amount"]
        a = re.sub(r"\s+", " ", a)
        out["amount_normalized"] = a

    return out


# ---------------- Neo4j ingestion helpers ----------------
def ensure_constraints(db: Neo4jConnector):
    """
    Create unique constraints (if supported). Safe to run multiple times.
    """
    # Use IF NOT EXISTS style available in Neo4j 4.3+ / 5.x
    stmts = [
        "CREATE CONSTRAINT IF NOT EXISTS FOR (s:Startup) REQUIRE (s.name) IS UNIQUE",
        "CREATE CONSTRAINT IF NOT EXISTS FOR (i:Investor) REQUIRE (i.name) IS UNIQUE",
    ]
    for q in stmts:
        try:
            db.write(q)
        except Exception as e:
            log.warning("Constraint creation warning (may already exist or older server): %s", e)


def build_write_statements(records: List[Dict]) -> List[Dict]:
    """
    Build a list of {cypher, params} statements to be executed in a single transaction.
    """
    stmts = []
    for rec in records:
        name = rec.get("name")
        if not name:
            continue
        params = {
            "name": name,
            "sector": rec.get("sector"),
            "hq": rec.get("headquarters"),
            "round": rec.get("funding_round"),
            "amount": rec.get("amount_normalized") or rec.get("amount"),
            "source": "pdf",
        }
        # Create/MERGE startup
        stmts.append({
            "cypher": """
MERGE (s:Startup {name:$name})
SET s.sector = $sector, s.headquarters = $hq,
    s.funding_round = $round, s.amount = $amount, s.source = $source
""",
            "params": params
        })

        # Create investor nodes and relationships
        for inv in rec.get("investors", []):
            stmts.append({
                "cypher": """
MERGE (i:Investor {name:$inv})
WITH i
MATCH (s:Startup {name:$name})
MERGE (s)-[r:RAISED_FROM]->(i)
SET r.amount = $amount
""",
                "params": {"name": name, "inv": inv, "amount": params["amount"]}
            })
    return stmts


# ---------------- main pipeline ----------------
def ingest(pdf_path: str, rebuild_vectors: bool = True):
    pdf_path = str(pdf_path)
    log.info("Ingesting PDF: %s", pdf_path)

    text = extract_text_from_pdf(pdf_path)
    if not text or len(text) < 20:
        log.error("No text extracted from PDF. Aborting.")
        return False

    # split and parse
    blocks = split_into_records(text)
    log.info("Found %d candidate blocks to parse", len(blocks))

    records = []
    for b in blocks:
        parsed = parse_record(b)
        # skip garbage
        if parsed.get("name"):
            records.append(parsed)

    if not records:
        log.error("No structured records parsed. Aborting.")
        return False

    log.info("Parsed %d structured records (sample): %s", len(records), records[:2])

    # write to Neo4j
    db = Neo4jConnector()
    try:
        ensure_constraints(db)
        stmts = build_write_statements(records)
        log.info("Prepared %d Cypher write statements", len(stmts))
        db.write_many(stmts)
        log.info("Wrote structured records to Neo4j")
    except Exception as e:
        log.exception("Failed to write to Neo4j: %s", e)
        db.close()
        return False
    db.close()

    # optionally update vector index by launching your build_index script
    if rebuild_vectors:
        log.info("Rebuilding vector index (this may take a moment)...")
        rc = os.system(BUILD_INDEX_CMD)
        if rc == 0:
            log.info("Vector index rebuild triggered successfully.")
        else:
            log.warning("Vector index rebuild failed or exited with code %s (check logs).", rc)

    log.info("Ingestion complete.")
    return True


# ---------------- CLI ----------------
def main():
    parser = argparse.ArgumentParser(description="Ingest PDF into Neo4j + vectors")
    parser.add_argument("--file", "-f", required=True, help="Path to PDF file")
    parser.add_argument("--no-rebuild", action="store_true", help="Don't rebuild vector index after ingest")
    args = parser.parse_args()
    ok = ingest(args.file, rebuild_vectors=not args.no_rebuild)
    if not ok:
        raise SystemExit(2)


if __name__ == "__main__":
    main()

