from flask import Flask, request, jsonify
from flask_cors import CORS
from ai_logic import (
    generate_ai_recipe,
    get_recipe_image_url,
    generate_recipe_bundle,
    _exa_allrecipes_candidates,
    _ensure_list,
)

app = Flask(__name__)
CORS(app)

BUILD_ID = "build-006"


@app.get("/")
def home():
    return "Hello from the AI Cookbook backend v006!"


@app.get("/health")
def health():
    return jsonify({"ok": True}), 200


@app.get("/version")
def version():
    return jsonify({"build": BUILD_ID}), 200


@app.get("/_diag/routes")
def diag_routes():
    return jsonify(sorted([str(r) for r in app.url_map.iter_rules()])), 200


@app.get("/_diag/exa")
def diag_exa():
    """Diagnostics endpoint for Exa result count and sample URLs."""
    try:
        ings_str = request.args.get("ings", "")
        ings = _ensure_list([s.strip() for s in ings_str.split(",") if s.strip()])
        results = _exa_allrecipes_candidates(ings)
        sample = []
        for r in (results or [])[:5]:
            u = getattr(r, "url", None) or getattr(r, "link", None)
            sample.append(u)
        return jsonify({"ingredients": ings, "count": len(results or []), "sample_urls": sample}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.post("/generate_recipe")
def generate_recipe_route():
    """Primary endpoint: always return both summary and image URL."""
    try:
        data = request.get_json(force=True) or {}
        ingredients = data.get("ingredients", [])

        clean = [i.strip() for i in ingredients if isinstance(i, str) and i.strip()]
        if not isinstance(ingredients, list) or not clean:
            return jsonify({"error": "ingredients must be a non-empty list of strings"}), 400
        ingredients = clean

        bundle = generate_recipe_bundle(ingredients)
        if not bundle["ok"]:
            return jsonify({
                "error": bundle["error"],
                "summary": bundle["summary"],
                "image_url": bundle["image_url"],
                "recipe_url": bundle["recipe_url"],
            }), 502

        return jsonify({
            "summary": bundle["summary"],
            "image_url": bundle["image_url"],
            "recipe_url": bundle["recipe_url"],
        }), 200
    except Exception:
        app.logger.exception("Error in /generate_recipe")
        return jsonify({"error": "server error"}), 500


@app.post("/recipe_image")
def recipe_image_route():
    """Backward-compatible endpoint for clients that request only image."""
    try:
        data = request.get_json(force=True) or {}
        ingredients = data.get("ingredients", [])
        url = get_recipe_image_url(ingredients)
        if not url:
            return jsonify({"error": "image generation failed", "image_url": None}), 502
        return jsonify({"image_url": url}), 200
    except Exception:
        app.logger.exception("Error in /recipe_image")
        return jsonify({"error": "server error", "image_url": None}), 500


@app.post("/generate_recipe_text")
def generate_recipe_text_route():
    """Backward-compatible endpoint for clients that request only text."""
    try:
        data = request.get_json(force=True) or {}
        ingredients = data.get("ingredients", [])
        summary = generate_ai_recipe(ingredients)
        return jsonify({"summary": summary}), 200
    except Exception:
        app.logger.exception("Error in /generate_recipe_text")
        return jsonify({"error": "server error"}), 500


if __name__ == "__main__":
    app.run(debug=True)