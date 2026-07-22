# ------------------------------------------------------------
# PROTOTYPE / ARCHIVE — not used by the Flask app
# This was the original CLI proof-of-concept.
# The production app uses ai_logic.py + app.py with Gemini.
# ------------------------------------------------------------

from exa_py import Exa
from dotenv import load_dotenv
import os

load_dotenv()
exa = Exa(os.getenv("EXA_API_KEY"))

query = input("Search here: ")
response = exa.search(
    query,
    num_results=5,
    type="keyword",
    include_domains=["https://www.allrecipes.com"],
)

for i, result in enumerate(response.results):
    print(f"{i+1}. {result.title}  {result.url}\n")