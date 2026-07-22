from __future__ import annotations

import hashlib
import os
import re
from datetime import date
from typing import Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse, quote

from dotenv import load_dotenv

load_dotenv()

ALLRECIPES_DOMAIN = "www.allrecipes.com"
DEFAULT_GEMINI_MODELS = [
    "gemini-2.5-flash",
    "gemini-flash-latest",
    "gemini-2.5-flash-lite",
    "gemini-1.5-flash",
]


def _log(*a):
    if os.getenv("LOG") == "1":
        print("[ai_logic]", *a)


def _ensure_list(ingredients) -> List[str]:
    if ingredients is None:
        return []
    if isinstance(ingredients, list):
        return [str(x).strip() for x in ingredients if str(x).strip()]
    s = str(ingredients).strip()
    return [s] if s else []


def _normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if not parsed.scheme:
        return f"https://{url.strip()}"
    if parsed.scheme == "http":
        return url.replace("http://", "https://", 1)
    return url


def _is_allrecipes_url(url: Optional[str]) -> bool:
    if not url:
        return False
    try:
        host = (urlparse(_normalize_url(url)).hostname or "").lower()
    except Exception:
        return False
    return host == ALLRECIPES_DOMAIN


def _choose_consistent_allrecipes_url(results, ingredients) -> Optional[str]:
    """Pick an Allrecipes URL consistently for the same ingredients (daily rotation)."""
    urls: List[str] = []
    for r in results or []:
        u = getattr(r, "url", None) or getattr(r, "link", None)
        if _is_allrecipes_url(u):
            urls.append(_normalize_url(u))
    if not urls:
        return None
    ings = _ensure_list(ingredients)
    key = ",".join(x.lower() for x in ings) + "|" + date.today().isoformat()
    idx = int(hashlib.sha256(key.encode()).hexdigest(), 16) % len(urls)
    return urls[idx]


def _exa_allrecipes_candidates(ings: List[str]):
    """Return Exa results restricted to www.allrecipes.com with safe fallbacks."""
    try:
        from exa_py import Exa
    except Exception:
        _log("Exa import failed")
        return []

    exa_key = os.getenv("EXA_API_KEY")
    if not exa_key:
        _log("Missing EXA_API_KEY")
        return []

    exa = Exa(api_key=exa_key)
    query_core = f"{' '.join(ings)} recipe"
    attempts = [
        {
            "query": f"site:{ALLRECIPES_DOMAIN} {query_core}",
            "num_results": 10,
            "type": "neural",
            "include_domains": [ALLRECIPES_DOMAIN],
        },
        {
            "query": f"simple recipe using {', '.join(ings)}",
            "num_results": 10,
            "type": "keyword",
            "include_domains": [ALLRECIPES_DOMAIN],
        },
        {
            "query": f"site:{ALLRECIPES_DOMAIN} simple recipe using {', '.join(ings)}",
            "num_results": 10,
            "type": "keyword",
            "include_domains": [ALLRECIPES_DOMAIN],
        },
    ]

    for i, params in enumerate(attempts, 1):
        try:
            res = exa.search(**params)
            raw = getattr(res, "results", None) or []
            filtered = [r for r in raw if _is_allrecipes_url(getattr(r, "url", None) or getattr(r, "link", None))]
            if filtered:
                _log(f"Exa OK on attempt {i}, {len(filtered)} filtered results")
                return filtered
            _log(f"Exa attempt {i}: 0 filtered results")
        except Exception as e:
            _log(f"Exa attempt {i} error: {e}")

    return []


def _gemini_api_key() -> Optional[str]:
    return os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")


def _candidate_gemini_models() -> List[str]:
    explicit = os.getenv("GEMINI_MODEL", "").strip()
    if explicit:
        return [explicit] + [m for m in DEFAULT_GEMINI_MODELS if m != explicit]
    return list(DEFAULT_GEMINI_MODELS)


def _gemini_generate(prompt: str) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Returns: (text, model_used, error)"""
    try:
        import google.generativeai as genai
    except Exception as e:
        return None, None, f"Gemini SDK import failed: {e}"

    key = _gemini_api_key()
    if not key:
        return None, None, "Missing GEMINI_API_KEY (or GOOGLE_API_KEY)"

    genai.configure(api_key=key)
    last_error = None

    for model_name in _candidate_gemini_models():
        try:
            model = genai.GenerativeModel(model_name)
            resp = model.generate_content(prompt)
            text = getattr(resp, "text", "") or ""
            text = re.sub(r"(?im)^\s*url:\s*\S+\s*$", "", text)
            text = re.sub(r"https?://\S+", "", text)
            text = re.sub(r"\n{3,}", "\n\n", text).strip()
            if text:
                return text, model_name, None
            last_error = f"Empty response text from model {model_name}"
        except Exception as e:
            last_error = f"{model_name}: {e}"
            _log("Gemini model attempt failed:", last_error)

    return None, None, last_error or "Unknown Gemini generation error"


def _gemini_summarize_url(recipe_url: str) -> Tuple[Optional[str], Optional[str]]:
    """Summarize a recipe webpage into Title/Ingredients/Steps using Gemini."""
    prompt = (
        "Summarize this recipe webpage into ingredients and steps only, "
        "using this exact format:\n"
        "Title: <short title>\n\n"
        "Ingredients:\n- item\n- item\n\n"
        "Steps:\n1. step\n2. step\n\n"
        "Do not include any URLs in your output.\n"
        f"URL: {recipe_url}"
    )
    text, model_used, err = _gemini_generate(prompt)
    if err:
        _log("Gemini summarize error:", err)
    if text and model_used:
        _log(f"Gemini summarize success using {model_used}")
    return text, err


def _gemini_from_ingredients(ings: List[str]) -> Tuple[Optional[str], Optional[str]]:
    """Fallback recipe if Exa is empty or page summary fails."""
    prompt = (
        "Create a concise recipe using ONLY these ingredients when possible: "
        f"{', '.join(ings)}.\n"
        "Use EXACTLY this format:\n"
        "Title: <short title>\n\n"
        "Ingredients:\n- item\n- item\n\n"
        "Steps:\n1. step\n2. step\n\n"
        "Do not include any URLs."
    )
    text, model_used, err = _gemini_generate(prompt)
    if err:
        _log("Gemini fallback error:", err)
    if text and model_used:
        _log(f"Gemini fallback success using {model_used}")
    return text, err


def _fetch_og_image(page_url: str) -> Optional[str]:
    """Return og:image / twitter:image as absolute https URL."""
    try:
        import requests
        from bs4 import BeautifulSoup

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
        }
        r = requests.get(page_url, headers=headers, timeout=8)
        r.raise_for_status()

        soup = BeautifulSoup(r.text, "html.parser")
        tag = (
            soup.find("meta", property="og:image")
            or soup.find("meta", attrs={"name": "og:image"})
            or soup.find("meta", property="twitter:image")
            or soup.find("meta", attrs={"name": "twitter:image"})
        )
        if not tag or not tag.get("content"):
            return None

        raw = tag["content"].strip()
        abs_url = _normalize_url(urljoin(page_url, raw))
        return abs_url
    except Exception as e:
        _log("fetch_og_image error:", e)
        return None


def _pollinations_image_url(title: str, ings: List[str]) -> str:
    """
    Build a Pollinations.ai URL that generates a food photo.
    No API key needed — completely free.
    """
    ingredients_str = ", ".join(ings[:5])  # keep prompt short
    prompt = f"professional food photography of {title} made with {ingredients_str}, warm natural lighting, rustic wooden table, appetizing"
    encoded = quote(prompt)
    # Add a seed based on title so same recipe always gets same image
    seed = int(hashlib.sha256(title.encode()).hexdigest(), 16) % 99999
    return f"https://image.pollinations.ai/prompt/{encoded}?width=800&height=600&seed={seed}&nologo=true"


def _parse_title_from_summary(summary: str) -> str:
    """Extract the title line from a Gemini summary."""
    for line in summary.split("\n"):
        clean = line.strip()
        if clean.lower().startswith("title:"):
            return clean[6:].strip()
    return "recipe"


def _missing_required_keys() -> List[str]:
    missing = []
    if not os.getenv("EXA_API_KEY"):
        missing.append("EXA_API_KEY")
    if not _gemini_api_key():
        missing.append("GEMINI_API_KEY (or GOOGLE_API_KEY)")
    return missing


def generate_recipe_bundle(ingredients) -> Dict[str, Optional[str]]:
    """Single source of truth for recipe summary + matching image URL."""
    ings = _ensure_list(ingredients)
    if not ings:
        return {
            "ok": False,
            "error": "ingredients must be a non-empty list of strings",
            "summary": None,
            "image_url": None,
            "recipe_url": None,
        }

    missing = _missing_required_keys()
    if missing:
        return {
            "ok": False,
            "error": f"Missing required API key(s): {', '.join(missing)}",
            "summary": None,
            "image_url": None,
            "recipe_url": None,
        }

    results = _exa_allrecipes_candidates(ings)
    recipe_url = _choose_consistent_allrecipes_url(results, ings)
    if not recipe_url:
        return {
            "ok": False,
            "error": f"No {ALLRECIPES_DOMAIN} recipe found for those ingredients",
            "summary": None,
            "image_url": None,
            "recipe_url": None,
        }

    summary, summarize_err = _gemini_summarize_url(recipe_url)
    if not summary:
        summary, fallback_err = _gemini_from_ingredients(ings)
        summarize_err = fallback_err or summarize_err

    if not summary:
        detail = f" ({summarize_err})" if summarize_err else ""
        return {
            "ok": False,
            "error": f"Gemini could not generate a recipe summary{detail}",
            "summary": None,
            "image_url": None,
            "recipe_url": recipe_url,
        }

    # Try AllRecipes image first, fall back to Pollinations AI-generated image
    image_url = _fetch_og_image(recipe_url)
    if not image_url:
        _log("AllRecipes image blocked, falling back to Pollinations")
        title = _parse_title_from_summary(summary)
        image_url = _pollinations_image_url(title, ings)
        _log(f"Pollinations image URL: {image_url}")

    return {
        "ok": True,
        "error": None,
        "summary": summary,
        "image_url": image_url,
        "recipe_url": recipe_url,
    }


def generate_ai_recipe(ingredients) -> str:
    """Backward-compatible text-only helper."""
    bundle = generate_recipe_bundle(ingredients)
    if bundle["ok"] and bundle["summary"]:
        return bundle["summary"]
    return bundle["error"] or "Recipe generation failed"


def get_recipe_image_url(ingredients) -> Optional[str]:
    """Backward-compatible image-only helper."""
    bundle = generate_recipe_bundle(ingredients)
    return bundle.get("image_url")