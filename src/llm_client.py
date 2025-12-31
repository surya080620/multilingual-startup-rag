"""
Gemini API client using google.genai (latest)
"""

import os
from dotenv import load_dotenv
import google.genai as genai

# Load environment variables
load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "models/gemini-2.5-flash")

if not API_KEY:
    raise ValueError("❌ GEMINI_API_KEY missing in .env")

# Configure client
client = genai.Client(api_key=API_KEY)

def generate_answer(prompt: str) -> str:
    """
    Generate response from Gemini model.
    """
    try:
        response = client.models.generate_content(
            model=MODEL,
            contents=prompt  # 👈 correct argument name
        )
        # response may have .text or .candidates[0].content
        return getattr(response, "text", str(response))
    except Exception as e:
        return f"⚠️ Gemini Error: {e}"

