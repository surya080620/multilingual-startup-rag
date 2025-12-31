"""
Tamil/Hinglish → Normalized English query preprocessor.

Handles:
- Tanglish (saas la enna funding irukku)
- Hinglish (investors kaun hai)
- Misspellings
"""

import re

TANGLISH_MAP = {
    r"\bsaas\b": "SaaS",
    r"\bsaas la\b": "SaaS in",
    r"\bla\b": "in",
    r"\benaa\b|\benna\b": "what",
    r"\birukku\b": "is there",
    r"\bkaun\b": "who",
    r"\bhai\b": "",
    r"\bpanam\b|\bcash\b": "funding",
    r"\bfunding irukku\b": "funding available",
    r"\bepdi\b": "how",
    r"\birukkanga\b": "are there",
    r"\banga\b": "there"
}

def normalize_query(query: str) -> str:
    """Apply basic mapping to convert mixed-language → English intent."""
    q = query.lower()
    for tamil, eng in TANGLISH_MAP.items():
        q = re.sub(tamil, eng, q)
    return q.strip()

