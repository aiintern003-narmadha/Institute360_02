"""Institute360 RAG API: ingestion -> embedding -> retrieval -> answer."""
from pathlib import Path

import numpy as np
import requests
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer

DOCS = Path(__file__).parent / "docs"
DOCS.mkdir(exist_ok=True)
OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
LLM_MODEL = "qwen2.5:3b"
MIN_SCORE = 0.30

app = FastAPI(title="Institute360 API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500", "http://localhost:5500"],
    allow_methods=["*"],
    allow_headers=["*"],
)

embedder = SentenceTransformer("all-MiniLM-L6-v2")
chunks: list[dict] = []
vectors = None


def split(text: str, size: int = 800, overlap: int = 150):
    text = " ".join(text.split())
    for start in range(0, len(text), size - overlap):
        yield text[start:start + size]


def ingest():
    """Read every PDF in docs/, chunk it and embed the chunks."""
    global chunks, vectors
    new = []
    for pdf in DOCS.glob("*.pdf"):
        try:
            for number, page in enumerate(PdfReader(pdf).pages, 1):
                for piece in split(page.extract_text() or ""):
                    new.append({"text": piece, "source": f"{pdf.name} p.{number}"})
        except Exception as error:
            print(f"Skipped {pdf.name}: {error}")
    new_vectors = (
        embedder.encode([c["text"] for c in new], normalize_embeddings=True)
        if new else None
    )
    chunks, vectors = new, new_vectors


def retrieve(question: str, k: int = 4):
    if vectors is None:
        return []
    query = embedder.encode([question], normalize_embeddings=True)[0]
    scores = vectors @ query
    best = np.argsort(scores)[::-1][:k]
    return [chunks[i] for i in best if scores[i] >= MIN_SCORE]


class Question(BaseModel):
    question: str


@app.get("/health")
def health():
    return {"status": "ok", "chunks": len(chunks)}


@app.post("/ingest")
def upload(file: UploadFile = File(...)):
    name = Path(file.filename or "").name
    if not name.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are allowed")
    (DOCS / name).write_bytes(file.file.read())
    ingest()
    return {"file": name, "chunks": len(chunks)}


@app.post("/ask")
def ask(body: Question):
    question = body.question.strip()
    if not question:
        raise HTTPException(400, "Question is empty")
    found = retrieve(question)
    system = "You are the Institute360 assistant. Answer clearly and briefly."
    if found:
        context = "\n\n".join(c["text"] for c in found)
        system += (
            " Use the context below when it is relevant. Do not invent "
            "institute facts such as fees or dates.\n\nContext:\n" + context
        )
    else:
        system = (
        "You are the Institute360 assistant. Questions about fees, refunds, "
        "courses, timings or admission are about this institute, not shops "
        "or other businesses. Answer clearly and briefly."
    )
    if found:
        context = "\n\n".join(c["text"] for c in found)
        system += (
            " For institute questions, answer only from the context below. "
            "If the answer is not there, say you don't have that information. "
            "You may answer general knowledge questions normally."
            "\n\nContext:\n" + context
        )
    else:
        system += (
            " No institute document matched. For institute questions, say you "
            "don't have that information. Answer general questions normally."
        )
    try:
        reply = requests.post(
            OLLAMA_URL,
            json={
                "model": LLM_MODEL,
                "stream": False,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": question},
                ],
            },
            timeout=180,
        )
        reply.raise_for_status()
        answer = reply.json()["message"]["content"]
    except (requests.RequestException, KeyError, ValueError) as error:
        raise HTTPException(503, f"Language model unavailable: {error}")
    return {"answer": answer, "sources": sorted({c["source"] for c in found})}


ingest()