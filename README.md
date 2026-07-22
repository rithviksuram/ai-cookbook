# 🍳 AI Cookbook

An AI-powered recipe generator that takes a list of ingredients and returns a recipe summary + image. Built with Flask, Exa (search), and Gemini (AI).

---

## How It Works

1. You POST a list of ingredients to the API
2. Exa searches AllRecipes for a matching recipe
3. Gemini summarizes the recipe into title, ingredients, and steps
4. The app scrapes the recipe's image and returns everything together

---

## Prerequisites

- Python 3.11.9 (see `runtime.txt`)
- API keys for:
  - **Exa** → [exa.ai](https://exa.ai)
  - **Gemini** → [Google AI Studio](https://aistudio.google.com)

---

## Setup

### 1. Clone the repo

```bash
git clone <your-repo-url>
cd <repo-folder>
```

### 2. Create and activate a virtual environment

```bash
python -m venv venv
source venv/bin/activate       # Mac/Linux
venv\Scripts\activate          # Windows
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Set up environment variables

Create a `.env` file in the root of the project:

```env
EXA_API_KEY=your_exa_key_here
GEMINI_API_KEY=your_gemini_key_here
```

> ⚠️ Never commit your `.env` file. Add it to `.gitignore`.

---

## Running Locally

```bash
python app.py
```

The server starts at `http://localhost:5000`.

To enable debug logging:

```bash
LOG=1 python app.py
```

---

## API Endpoints

### `POST /generate_recipe`
Main endpoint. Returns summary, image URL, and source recipe URL.

**Request:**
```json
{
  "ingredients": ["chicken", "garlic", "lemon"]
}
```

**Response (200):**
```json
{
  "summary": "Title: Lemon Garlic Chicken\n\nIngredients:\n- ...\n\nSteps:\n1. ...",
  "image_url": "https://...",
  "recipe_url": "https://www.allrecipes.com/..."
}
```

---

### `GET /health`
Returns `{"ok": true}` — useful for deployment health checks.

### `GET /version`
Returns the current build ID.

### `POST /recipe_image`
Returns only the image URL for a set of ingredients.

### `POST /generate_recipe_text`
Returns only the text summary (no image).

### `GET /_diag/exa?ings=chicken,garlic`
Debug endpoint — shows how many AllRecipes results Exa found for given ingredients.

---

## Deploying

The app uses `gunicorn` (included in `requirements.txt`). To run in production:

```bash
gunicorn app:app
```

Most platforms (Render, Railway, Heroku) will pick this up automatically if you add a `Procfile`:

```
web: gunicorn app:app
```

Make sure your environment variables (`EXA_API_KEY`, `GEMINI_API_KEY`) are set in your platform's dashboard — **not** in the repo.

---

## Project Structure

```
├── app.py           # Flask routes
├── ai_logic.py      # Core logic: Exa search, Gemini summarization, image scraping
├── main.py          # Original CLI prototype (Exa + Mistral, not used by the app)
├── requirements.txt
├── runtime.txt      # Python version
└── .env             # Your API keys (do not commit)
```

---

## .gitignore Recommendations

Make sure your `.gitignore` includes at least:

```
.env
venv/
__pycache__/
*.pyc
```
