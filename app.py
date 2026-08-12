import math
import re

import numpy as np
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastembed import TextEmbedding
from pydantic import BaseModel

from scraper import extract_phrases, run_async

EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEBATE_THRESHOLD = 0.32
JAPANESE_TOKEN_FACTOR = 1.6
CHARS_PER_TOKEN = 4.0


def estimate_tokens(text: str) -> int:
    return max(1, math.ceil(len(text) / CHARS_PER_TOKEN))


def clean_tags(tags: str) -> list[str]:
    raw = tags.replace("Tags:", "").strip()
    return [t for t in raw.split() if t]


app = FastAPI(title="El B\u00fal de las Frases")


class SearchRequest(BaseModel):
    query: str


class DebateRequest(BaseModel):
    question: str


class BatchRequest(BaseModel):
    limit_tokens: int = 500
    simulate_translation: bool = True
    include_history: bool = False


def _load_phrases():
    try:
        return run_async(extract_phrases())
    except Exception:
        import requests
        from bs4 import BeautifulSoup

        phrases = []
        counter = 1
        while True:
            resp = requests.get(f"https://quotes.toscrape.com/page/{counter}", timeout=15)
            soup = BeautifulSoup(resp.text, "html.parser")
            quotes = soup.select(".quote")
            if not quotes:
                break
            for q in quotes:
                phrase = q.select_one(".text").get_text().strip().replace("\u201c", "").replace("\u201d", "")
                author = q.select_one(".author").get_text().strip()
                tags = q.select_one(".tags").get_text().strip()
                phrases.append({"author": author, "phrase": phrase, "tags": tags})
            counter += 1
        return phrases


@app.on_event("startup")
def startup():
    app.state.phrases = _load_phrases()
    app.state.model = TextEmbedding(model_name=EMBEDDING_MODEL)
    vectors = list(app.state.model.embed([p["phrase"] for p in app.state.phrases]))
    app.state.vectors = np.stack(vectors)


def _scores(query: str, top_k: int | None = None):
    vec = next(iter(app.state.model.embed([query])))
    vec /= np.linalg.norm(vec)
    mat = app.state.vectors / np.linalg.norm(app.state.vectors, axis=1, keepdims=True)
    scores = mat @ vec
    order = np.argsort(-scores)
    results = []
    for i in order:
        p = app.state.phrases[int(i)]
        results.append({
            "author": p["author"],
            "phrase": p["phrase"],
            "tags": clean_tags(p["tags"]),
            "score": round(float(scores[int(i)]), 4),
        })
        if top_k is not None and len(results) >= top_k:
            break
    return results


@app.get("/")
def index():
    return FileResponse("static/index.html")


@app.get("/api/phrases")
def api_phrases():
    return {
        "total": len(app.state.phrases),
        "phrases": [
            {"author": p["author"], "phrase": p["phrase"], "tags": clean_tags(p["tags"])}
            for p in app.state.phrases
        ],
    }


@app.post("/api/search")
def api_search(req: SearchRequest):
    query = req.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Escribe una emoci\u00f3n, situaci\u00f3n o pensamiento.")
    hits = _scores(query, top_k=3)
    return {
        "query": query,
        "results": [{"rank": n + 1, **hits[n]} for n in range(len(hits))],
    }


@app.post("/api/debate")
def api_debate(req: DebateRequest):
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Escribe una pregunta filos\u00f3fica o compleja.")
    hits = _scores(question, top_k=5)
    sources = [h for h in hits if h["score"] >= DEBATE_THRESHOLD]

    if not sources:
        return {
            "question": question,
            "has_sources": False,
            "paragraphs": [],
            "sources": [],
            "message": "No tengo fuentes en mi base de datos con suficiente relaci\u00f3n para debatir este tema con rigurosidad. Prueba con otra pregunta.",
        }

    first, second, third = sources[0], sources[1], sources[2]
    themes = first["tags"][:3]
    themes_txt = ", ".join(themes) if themes else "este asunto"

    p1 = (
        f"Tu pregunta \u00ab{question}\u00bb toca un tema que atraviesa gran parte del pensamiento humano: {themes_txt}. "
        f"Frente a ella, {first['author']} plantea una posici\u00f3n contundente: \u00ab{first['phrase']}\u00bb. "
        f"Si leemos esa afirmaci\u00f3n con atenci\u00f3n, no aparece como una opin\u00f3n suelta, sino como una toma de postura "
        f"que exige definir desde qu\u00e9 valores nos paramos antes de responder."
    )

    p2 = (
        f"La discusi\u00f3n no se agota ah\u00ed. {second['author']} apunta en una direcci\u00f3n complementaria al recordar que "
        f"\u00ab{second['phrase']}\u00bb. Y en la misma l\u00ednea, {third['author']} cierra el argumento: \u00ab{third['phrase']}\u00bb. "
        f"En s\u00edntesis, las voces que respalda esta base de datos no entregan una \u00fanica respuesta, sino un marco: "
        f"la posici\u00f3n m\u00e1s honesta ante \u00ab{question}\u00bb se construye citando lo que otros ya pensaron \u2014 y decidiendo con ellos."
    )

    return {
        "question": question,
        "has_sources": True,
        "paragraphs": [p1, p2],
        "sources": [
            {"author": h["author"], "phrase": h["phrase"], "score": h["score"]}
            for h in sources
        ],
        "message": None,
    }


@app.post("/api/batch")
def api_batch(req: BatchRequest):
    if req.limit_tokens < 1:
        raise HTTPException(status_code=400, detail="El l\u00edmite por petici\u00f3n debe ser al menos 1.")

    items = []
    total_input_units = 0
    total_output_units = 0

    for idx, p in enumerate(app.state.phrases):
        phrase_units = estimate_tokens(p["phrase"])
        if req.include_history:
            context = f"Contexto hist\u00f3rico aproximado: {p['author']} \u2014 temas: {', '.join(clean_tags(p['tags']))}."
            context_units = estimate_tokens(context)
            context_text = context
        else:
            context_units = 0
            context_text = ""
        input_units = phrase_units + context_units
        output_units = math.ceil(input_units * JAPANESE_TOKEN_FACTOR) if req.simulate_translation else 0

        total_input_units += input_units
        total_output_units += output_units
        items.append({
            "index": idx,
            "phrase": p["phrase"],
            "author": p["author"],
            "input_units": input_units,
            "output_units": output_units,
            "context": context_text,
        })

    items.sort(key=lambda i: i["input_units"], reverse=True)
    batches = []
    for it in items:
        placed = False
        for b in batches:
            if b["units"] + it["input_units"] <= req.limit_tokens:
                b["phrases"].append(it["index"])
                b["units"] += it["input_units"]
                placed = True
                break
        if not placed:
            batches.append({"phrases": [it["index"]], "units": it["input_units"]})

    response_batches = []
    over_limit_items = 0
    for n, b in enumerate(batches, start=1):
        overflow = b["units"] > req.limit_tokens
        if overflow:
            over_limit_items += 1
        response_batches.append({
            "id": n,
            "phrases_count": len(b["phrases"]),
            "units": b["units"],
            "over_limit": overflow,
            "fill_pct": round(min(100.0, b["units"] / req.limit_tokens * 100), 1),
        })

    return {
        "total_phrases": len(items),
        "limit_tokens_per_request": req.limit_tokens,
        "simulate_translation": req.simulate_translation,
        "include_history": req.include_history,
        "japanese_token_factor": JAPANESE_TOKEN_FACTOR if req.simulate_translation else 1.0,
        "total_input_units": total_input_units,
        "total_output_units": total_output_units,
        "total_units": total_input_units + total_output_units,
        "total_requests": len(batches),
        "over_limit_items": over_limit_items,
        "packing_method": "empacado perfecto (first-fit decreasing)",
        "batches": response_batches,
    }


app.mount("/static", StaticFiles(directory="static"), name="static")