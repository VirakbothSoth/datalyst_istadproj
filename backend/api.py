"""FastAPI adapter for the existing Datalyst analysis engine."""
import io
import json
import logging
import mimetypes
import re
import secrets
import sys
import time
from collections import defaultdict, deque
from hashlib import sha256
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))

import config  # noqa: E402
from agent import run_agent  # noqa: E402
from auth import password_matches  # noqa: E402
from llm import LLMProviderError, call_llm, get_last_model, get_last_provider  # noqa: E402
from prompts import DOCUMENT_SYSTEM_PROMPT  # noqa: E402
from tools import load_csv  # noqa: E402
from document_utils import EXTRACTOR_VERSION, MAX_UPLOAD_BYTES, extract_document, extract_document_text  # noqa: E402
from chat_store import (  # noqa: E402
    ChatStoreError,
    delete_conversation as delete_conversation_record,
    delete_document as delete_document_record,
    ensure_sample_document,
    get_conversation,
    get_document_file,
    get_documents,
    rename_conversation,
    list_conversations,
    save_document,
    save_turn,
    update_document_extracted_text,
)

logger = logging.getLogger(__name__)

SAMPLE_DOCUMENT_NAME = "Sample sales data.csv"


def _sample_fingerprints(sample_content: bytes) -> tuple[str, str]:
    """Return raw and LF-normalized SHA-256 digests so CRLF/LF checkouts match."""
    raw = sha256(sample_content).hexdigest()
    normalized = sha256(sample_content.replace(b"\r\n", b"\n")).hexdigest()
    return raw, normalized

def _parse_cors_origins(raw: str) -> list[str]:
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


app = FastAPI(title="Datalyst API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_parse_cors_origins(config.CORS_ORIGINS),
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

SESSION_TTL_SECONDS = 12 * 60 * 60
SESSIONS: dict[str, float] = {}
DATASETS: dict[str, dict] = {}
MAX_DATASETS = 64
LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_WINDOW_SECONDS = 15 * 60
LOGIN_FAILURES: dict[str, deque[float]] = defaultdict(deque)
MAX_HISTORY_MESSAGES = 20
MAX_HISTORY_CHARACTERS = 20_000


def _store_dataset(dataset_id: str, entry: dict) -> None:
    DATASETS.pop(dataset_id, None)
    while len(DATASETS) >= MAX_DATASETS:
        DATASETS.pop(next(iter(DATASETS)))
    DATASETS[dataset_id] = entry


def get_dataset(dataset_id: str, document_id: str | None = None) -> dict | None:
    entry = DATASETS.get(dataset_id)
    if entry is not None or not document_id:
        return entry
    document = get_document_file(document_id)
    if document is None or Path(document["name"]).suffix.lower() != ".csv":
        return None
    frame = load_csv(io.BytesIO(document["file_data"]))
    if frame.empty or len(frame.columns) == 0:
        return None
    entry = {
        "name": document["name"],
        "frame": frame,
        "fingerprint": document["fingerprint"],
    }
    _store_dataset(dataset_id, entry)
    return entry


def _limit_history(history: list[dict]) -> list[dict]:
    """Keep the newest chat messages within count and character budgets."""
    remaining = MAX_HISTORY_CHARACTERS
    limited = []
    for message in reversed(history[-MAX_HISTORY_MESSAGES:]):
        if remaining <= 0:
            break
        content = str(message.get("content", ""))
        if len(content) > remaining:
            content = content[-remaining:]
        limited.append({"role": message["role"], "content": content})
        remaining -= len(content)
    return list(reversed(limited))
class LoginRequest(BaseModel):
    password: str


class DatasetRequest(BaseModel):
    name: str = "Sample sales data"


class ConversationRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=100)


class ChatRequest(BaseModel):
    dataset_id: str
    dataset_document_id: str | None = None
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    document_ids: list[str] = Field(default_factory=list, max_length=8)
    history: list[dict] = Field(default_factory=list)
    provider: str = "auto"
    user_api_key: str | None = Field(default=None, max_length=512)
    user_api_key_provider: str | None = None


class ContextPreviewRequest(BaseModel):
    document_ids: list[str] = Field(default_factory=list, max_length=8)
    question: str = Field(min_length=1, max_length=4000)


def _refresh_pdf_context(documents: list[dict]) -> list[dict]:
    """Refresh PDFs only when saved extraction predates the current version."""
    refreshed = []
    for item in documents:
        document = dict(item)
        saved_version = (document.get("diagnostic") or {}).get("extractor_version")
        if (
            Path(document["name"]).suffix.lower() == ".pdf"
            and saved_version != EXTRACTOR_VERSION
        ):
            stored = get_document_file(document["id"])
            if stored is not None:
                text, diagnostic = extract_document(stored["name"], stored["file_data"])
                update_document_extracted_text(document["id"], text, diagnostic)
                document["extracted_text"] = text
                document["diagnostic"] = diagnostic
        refreshed.append(document)
    return refreshed


def require_session(authorization: Annotated[str | None, Header()] = None):
    token = authorization.removeprefix("Bearer ") if authorization else ""
    expires_at = SESSIONS.get(token)
    if expires_at is None or expires_at <= time.monotonic():
        SESSIONS.pop(token, None)
        raise HTTPException(status_code=401, detail="Your session has expired. Sign in again.")
    return token


def require_chart_session(
    authorization: Annotated[str | None, Header()] = None,
):
    return require_session(authorization)


def dataset_preview(dataset_id: str):
    entry = DATASETS[dataset_id]
    frame = entry["frame"]
    preview = json.loads(frame.head(8).to_json(orient="records", date_format="iso"))
    return {
        "id": dataset_id,
        "name": entry["name"],
        "rows": int(len(frame)),
        "columns": list(frame.columns),
        "preview": preview,
        "fingerprint": entry["fingerprint"],
    }


def _document_context(documents: list[dict], question: str, previous_question: str | None = None) -> str:
    stop_words = {
        "about", "after", "again", "also", "been", "before", "being", "between",
        "both", "could", "does", "doing", "each", "from", "have", "having", "into",
        "just", "more", "most", "much", "please", "same", "such", "than", "that",
        "their", "there", "these", "they", "this", "those", "through", "under",
        "very", "what", "when", "where", "which", "while", "with", "would", "your",
        "tell", "show", "give", "find", "explain", "study", "learn", "level", "course",
        "document", "documents", "file", "files", "say", "says", "are", "is", "any",
        "the", "and", "for", "you", "can", "could", "would", "it", "its", "on",
        "please", "elaborate", "more", "why", "how", "does", "did", "was", "were",
        "a", "an", "i", "me", "my", "we", "our", "them", "then", "as", "at",
    }
    normalized_question = question.casefold()
    def token_set(value: str) -> set[str]:
        tokens = set(re.findall(r"[\w]{2,}", value.casefold(), flags=re.UNICODE))
        # Japanese and Chinese text often has no spaces, so add character
        # bigrams to allow short query phrases to overlap longer source lines.
        for run in re.findall(r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff]+", value):
            tokens.update(run[index:index + 2] for index in range(len(run) - 1))
        return tokens

    terms = {term for term in token_set(normalized_question) if term not in stop_words}
    if not terms and previous_question:
        normalized_question = previous_question.casefold()
        terms = {term for term in token_set(normalized_question) if term not in stop_words}
    level = re.search(r"\b(?:l|level\s*)(\d{1,2})\b", normalized_question)
    asks_level_count = bool(
        re.search(r"\bhow many\b.*\b(levels?|stages?)\b|\bcount\b.*\b(levels?|stages?)\b", normalized_question)
        or re.search(r"\blevels?\b", normalized_question)
        and re.search(r"\b(?:number|count|correct|actually|described|there are|contain|contains)\b", normalized_question)
    )
    if level:
        terms.add(f"l{int(level.group(1)):02d}")
        terms.add(f"l{int(level.group(1))}")
    if any(phrase in normalized_question for phrase in ("first level", "level one", "level 1")):
        terms.update({"l01", "l1"})
    excerpts = []
    used_characters = 0

    for document in documents:
        if asks_level_count:
            # Preserve the whole heading inventory so the model can count what
            # the source actually contains, even when the question suggests a count.
            source_text = document["extracted_text"]
            headings = list(re.finditer(
                r"(?i)(?<![A-Za-z0-9])L\s*0?(\d{1,2})\s*:",
                source_text,
            ))
            labels = list(dict.fromkeys(
                f"L{int(match.group(1)):02d}" for match in headings
            ))
            excerpt = (
                f"[Document: {document['name']} — heading inventory: "
                f"{', '.join(labels) if labels else 'no matching level headings detected'}]\n"
                f"{source_text}"
            )
            remaining = 18000 - used_characters
            if remaining > 0:
                excerpts.append(excerpt[:remaining])
                used_characters += min(len(excerpt), remaining)
            continue
        if level:
            target_level = int(level.group(1))
            # Normalize previously saved PDF text too; existing database rows
            # may still contain a newline between the heading and its colon.
            normalized_text = re.sub(r"\s+", " ", document["extracted_text"]).strip()
            syllabus_headings = list(re.finditer(r"\bL\s*0?(\d{1,2})\s*:", normalized_text, re.IGNORECASE))
            matching_sections = []
            for heading_index, heading in enumerate(syllabus_headings):
                if int(heading.group(1)) != target_level:
                    continue
                section_end = (
                    syllabus_headings[heading_index + 1].start()
                    if heading_index + 1 < len(syllabus_headings)
                    else len(normalized_text)
                )
                matching_sections.append(normalized_text[heading.start():section_end].strip())
            if matching_sections:
                for section in matching_sections:
                    excerpt = f"[Document: {document['name']} — L{target_level:02d} section]\n{section}"
                    remaining = 18000 - used_characters
                    if remaining <= 0:
                        return "\n\n".join(excerpts)
                    excerpts.append(excerpt[:remaining])
                    used_characters += min(len(excerpt), remaining)
                continue
            # If this document uses a different heading format, keep its
            # complete text available for an explicit level question instead
            # of returning unrelated keyword matches.
            excerpt = f"[Document: {document['name']} — full text for L{target_level:02d} lookup]\n{normalized_text}"
            remaining = 18000 - used_characters
            if remaining > 0:
                excerpts.append(excerpt[:remaining])
                used_characters += min(len(excerpt), remaining)
            continue

        chunks = []
        for paragraph in re.split(r"\n\s*\n", document["extracted_text"]):
            paragraph = paragraph.strip()
            if not paragraph:
                continue
            # Keep course sections intact when normalized PDF text exposes
            # syllabus level headings.
            if re.search(r"\bL\d{1,2}\s*:", paragraph, re.IGNORECASE):
                sections = re.split(r"(?=\bL\d{1,2}\s*:)", paragraph, flags=re.IGNORECASE)
                for section in sections:
                    section = section.strip()
                    if section:
                        chunks.extend(section[start:start + 2200] for start in range(0, len(section), 1500))
                continue
            if len(paragraph) <= 1200:
                chunks.append(paragraph)
            else:
                # Keep overlap so a heading and the material immediately
                # following it are available together during retrieval.
                chunks.extend(paragraph[start:start + 1600] for start in range(0, len(paragraph), 800))

        ranked = []
        for index, chunk in enumerate(chunks):
            chunk_tokens = token_set(chunk)
            matched_terms = terms & chunk_tokens
            score = len(matched_terms)
            # Slightly favor exact multiword phrases while keeping token
            # matching useful for paraphrased questions.
            if normalized_question.strip() and normalized_question.strip() in chunk.casefold():
                score += 4
            if level and re.search(rf"\bL0?{int(level.group(1))}\s*:", chunk, re.IGNORECASE):
                score += 5
            ranked.append((score, index, chunk))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        matched_indexes = [index for score, index, _chunk in ranked if score > 0]
        if matched_indexes:
            # Include adjacent windows: a short course code can match its
            # heading while the actual topic list falls in the next window.
            selected_indexes = {
                neighbor
                for index in matched_indexes[:3]
                for neighbor in (index - 1, index, index + 1)
                if 0 <= neighbor < len(chunks)
            }
            chosen = [chunks[index] for index in sorted(selected_indexes)]
        elif re.search(r"\b(?:summari[sz]e|summary|overview|describe)\b", normalized_question):
            # Generic prompts such as "summarize this" have no useful lexical
            # anchors, so provide a small opening sample of the selected file.
            chosen = chunks[:2]
        else:
            # Do not send unrelated opening paragraphs for a specific query.
            # An empty context makes the grounded prompt take its not-found path.
            chosen = []
        for chunk in chosen:
            excerpt = f"[Document: {document['name']}]\n{chunk}"
            remaining = 18000 - used_characters
            if remaining <= 0:
                return "\n\n".join(excerpts)
            excerpts.append(excerpt[:remaining])
            used_characters += min(len(excerpt), remaining)

    return "\n\n".join(excerpts)


@app.get("/")
def root():
    """Basic service metadata endpoint."""
    return {"service": "datalyst-api", "status": "ok"}


@app.get("/health")
def health():
    """Lightweight process liveness endpoint for local and hosted monitors."""
    return {"status": "ok"}


@app.get("/api/config")
def public_config():
    return {"password_required": bool(config.APP_PASSWORD)}


@app.post("/api/login")
def login(request: LoginRequest, client_request: Request):
    if not config.APP_PASSWORD:
        raise HTTPException(status_code=503, detail="Set APP_PASSWORD in the project .env file first.")
    client_ip = client_request.client.host if client_request.client else "unknown"
    failures = LOGIN_FAILURES[client_ip]
    now = time.monotonic()
    while failures and failures[0] <= now - LOGIN_FAILURE_WINDOW_SECONDS:
        failures.popleft()
    if len(failures) >= LOGIN_FAILURE_LIMIT:
        raise HTTPException(status_code=429, detail="Too many sign-in attempts. Try again later.")
    if not password_matches(request.password, config.APP_PASSWORD):
        failures.append(now)
        raise HTTPException(status_code=401, detail="That password did not match.")
    LOGIN_FAILURES.pop(client_ip, None)
    token = secrets.token_urlsafe(32)
    SESSIONS[token] = now + SESSION_TTL_SECONDS
    return {"token": token}


@app.post("/api/logout")
def logout(_token: str = Depends(require_session)):
    SESSIONS.pop(_token, None)
    return {"ok": True}


@app.get("/api/providers")
def providers(_token: str = Depends(require_session)):
    choices = []
    if config.GEMINI_MODEL or config.GEMINI_FALLBACK_MODEL:
        choices.append({
            "id": "gemini",
            "name": "Gemini",
            "model": config.GEMINI_MODEL or config.GEMINI_FALLBACK_MODEL,
        })
    if config.GROQ_MODEL:
        choices.append({"id": "groq", "name": "Groq", "model": config.GROQ_MODEL})
    return {"providers": choices}


@app.get("/api/documents")
def documents(_token: str = Depends(require_session)):
    try:
        sample_path = PROJECT_ROOT / "sample_data" / "sample_sales.csv"
        sample_content = sample_path.read_bytes()
        raw_fingerprint, normalized_fingerprint = _sample_fingerprints(sample_content)
        saved_documents = ensure_sample_document(
            name=SAMPLE_DOCUMENT_NAME,
            mime_type="text/csv",
            raw_fingerprint=raw_fingerprint,
            normalized_fingerprint=normalized_fingerprint,
            file_data=sample_content,
            extracted_text=extract_document_text(sample_path.name, sample_content),
        )
        sample_fingerprints = {raw_fingerprint, normalized_fingerprint}
        return {
            "documents": [
                {
                    **item,
                    "is_default": item["fingerprint"] in sample_fingerprints,
                }
                for item in saved_documents
            ]
        }
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@app.delete("/api/documents/{document_id}")
def remove_document(document_id: str, _token: str = Depends(require_session)):
    try:
        delete_document_record(document_id)
    except ChatStoreError as error:
        status = 404 if "not found" in str(error).lower() else 503
        raise HTTPException(status_code=status, detail=str(error)) from error
    return {"ok": True}


@app.post("/api/documents")
async def upload_document(file: Annotated[UploadFile, File()], _token: str = Depends(require_session)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Choose a document.")
    name = file.filename.replace("\\", "/").rsplit("/", 1)[-1]
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Documents must be 15 MB or smaller.")
    try:
        extracted_text, diagnostic = await run_in_threadpool(extract_document, name, content)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    frame = None
    if Path(name).suffix.lower() == ".csv":
        try:
            frame = await run_in_threadpool(load_csv, io.BytesIO(content))
            if frame.empty or len(frame.columns) == 0:
                raise ValueError("The CSV does not contain any data rows.")
        except Exception as error:
            raise HTTPException(status_code=400, detail=f"Could not read that CSV: {error}") from error

    mime_type = mimetypes.guess_type(name)[0] or file.content_type or "application/octet-stream"
    fingerprint = sha256(content).hexdigest()
    try:
        document = await run_in_threadpool(
            save_document,
            name=name,
            mime_type=mime_type,
            fingerprint=fingerprint,
            file_data=content,
            extracted_text=extracted_text,
            diagnostic=diagnostic,
        )
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    dataset = None
    if frame is not None:
        dataset_id = str(uuid4())
        _store_dataset(dataset_id, {
            "name": name,
            "frame": frame,
            "fingerprint": fingerprint,
        })
        dataset = dataset_preview(dataset_id)
    return {"document": document, "dataset": dataset, "diagnostic": diagnostic}


@app.post("/api/documents/{document_id}/reprocess")
def reprocess_document(document_id: str, _token: str = Depends(require_session)):
    try:
        document = get_document_file(document_id)
        if document is None:
            raise HTTPException(status_code=404, detail="Document not found.")
        text, diagnostic = extract_document(document["name"], document["file_data"])
        update_document_extracted_text(document_id, text, diagnostic)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return {"document": {"id": document_id, "name": document["name"]}, "diagnostic": diagnostic}


@app.post("/api/documents/context-preview")
def context_preview(request: ContextPreviewRequest, _token: str = Depends(require_session)):
    try:
        selected = get_documents(list(dict.fromkeys(request.document_ids)))
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if len(selected) != len(set(request.document_ids)):
        raise HTTPException(status_code=404, detail="One or more selected documents were not found.")
    try:
        selected = _refresh_pdf_context(selected)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    context = _document_context(selected, request.question)
    sources = []
    for document in selected:
        marker = f"[Document: {document['name']}"
        excerpts = context.count(marker)
        sources.append({
            "name": document["name"],
            "matched": excerpts > 0,
            "excerpt_count": excerpts,
        })
    return {"context": context, "documents": [item["name"] for item in selected], "sources": sources}


@app.post("/api/documents/{document_id}/open")
def open_document(document_id: str, _token: str = Depends(require_session)):
    try:
        document = get_document_file(document_id)
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    if Path(document["name"]).suffix.lower() != ".csv":
        raise HTTPException(status_code=415, detail="Only CSV documents can be opened as data tables.")
    try:
        frame = load_csv(io.BytesIO(document["file_data"]))
        if frame.empty or len(frame.columns) == 0:
            raise ValueError("The CSV does not contain any data rows.")
    except Exception as error:
        raise HTTPException(status_code=400, detail=f"Could not open that CSV: {error}") from error
    dataset_id = str(uuid4())
    _store_dataset(dataset_id, {
        "name": document["name"],
        "frame": frame,
        "fingerprint": document["fingerprint"],
    })
    return {"document": {"id": document["id"], "name": document["name"]}, "dataset": dataset_preview(dataset_id)}


@app.get("/api/datasets/{dataset_id}/table")
def dataset_table(
    dataset_id: str,
    search: str = Query(default="", max_length=200),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    _token: str = Depends(require_session),
):
    entry = DATASETS.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. Open it again.")
    frame = entry["frame"]
    if search:
        matches = frame.astype(str).apply(
            lambda column: column.str.contains(search, case=False, regex=False, na=False)
        ).any(axis=1)
        frame = frame.loc[matches]
    total = int(len(frame))
    rows = json.loads(
        frame.iloc[offset:offset + limit].to_json(orient="records", date_format="iso")
    )
    return {
        "dataset_id": dataset_id,
        "name": entry["name"],
        "columns": list(frame.columns),
        "rows": rows,
        "total": total,
        "offset": offset,
        "limit": limit,
    }


@app.get("/api/conversations")
def conversations(_token: str = Depends(require_session)):
    try:
        return {"conversations": list_conversations()}
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@app.get("/api/conversations/{conversation_id}")
def conversation(conversation_id: str, _token: str = Depends(require_session)):
    try:
        result = get_conversation(conversation_id)
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return result


@app.delete("/api/conversations/{conversation_id}")
def remove_conversation(conversation_id: str, _token: str = Depends(require_session)):
    try:
        delete_conversation_record(conversation_id)
    except ChatStoreError as error:
        status = 404 if "not found" in str(error).lower() else 503
        raise HTTPException(status_code=status, detail=str(error)) from error
    return {"ok": True}


@app.patch("/api/conversations/{conversation_id}")
def update_conversation(
    conversation_id: str,
    request: ConversationRenameRequest,
    _token: str = Depends(require_session),
):
    title = request.title.strip()
    if not title:
        raise HTTPException(status_code=422, detail="Chat title cannot be blank.")
    try:
        updated = rename_conversation(conversation_id, title)
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if not updated:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"ok": True, "title": title}


@app.post("/api/datasets/sample")
def use_sample(_request: DatasetRequest, _token: str = Depends(require_session)):
    dataset_id = str(uuid4())
    sample_path = PROJECT_ROOT / "sample_data" / "sample_sales.csv"
    sample_bytes = sample_path.read_bytes()
    raw_fingerprint, normalized_fingerprint = _sample_fingerprints(sample_bytes)
    frame = load_csv(sample_path)
    _store_dataset(dataset_id, {
        "name": "Sample sales data",
        "frame": frame,
        "fingerprint": normalized_fingerprint,
        "alt_fingerprints": {raw_fingerprint, normalized_fingerprint},
    })
    return dataset_preview(dataset_id)


@app.post("/api/chat")
def chat(request: ChatRequest, _token: str = Depends(require_session)):
    document_ids = list(dict.fromkeys(request.document_ids))
    conversation_id = request.conversation_id or str(uuid4())
    turn_id = str(uuid4())
    try:
        stored_conversation = get_conversation(conversation_id) if request.conversation_id else None
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if request.conversation_id and stored_conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    dataset_document_id = request.dataset_document_id or (
        str(stored_conversation["dataset_document_id"])
        if stored_conversation and stored_conversation.get("dataset_document_id")
        else None
    )
    try:
        entry = get_dataset(request.dataset_id, dataset_document_id)
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. Upload it again.")
    valid_fingerprints = {entry["fingerprint"], *entry.get("alt_fingerprints", ())}
    if stored_conversation and not document_ids and stored_conversation["dataset_fingerprint"] not in valid_fingerprints:
        raise HTTPException(
            status_code=409,
            detail=f"Upload the original dataset, {stored_conversation['dataset_name']}, to continue this chat.",
        )

    history = []
    if stored_conversation:
        history = [
            {"role": message["role"], "content": message["content"]}
            for message in stored_conversation["messages"]
        ]
    history = _limit_history(history)

    user_api_key = (request.user_api_key or "").strip() or None
    user_key_provider = request.user_api_key_provider if request.user_api_key_provider in {"gemini", "groq"} else None
    if user_api_key and not user_key_provider:
        raise HTTPException(status_code=400, detail="Choose Gemini or Groq for your API key.")
    provider = user_key_provider if user_api_key and user_key_provider else (
        request.provider if request.provider in {"gemini", "groq"} else None
    )
    calls = []
    csv_document = None
    if document_ids:
        try:
            selected_documents = get_documents(document_ids)
        except ChatStoreError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        if len(selected_documents) != len(document_ids):
            raise HTTPException(status_code=404, detail="One or more selected documents were not found.")
        csv_document = next((item for item in selected_documents if Path(item["name"]).suffix.lower() == ".csv"), None)
        if csv_document:
            try:
                stored_csv = get_document_file(csv_document["id"])
                if stored_csv is None:
                    raise HTTPException(status_code=404, detail="CSV document not found.")
                analysis_frame = load_csv(io.BytesIO(stored_csv["file_data"]))
            except ChatStoreError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error
            except Exception as error:
                raise HTTPException(status_code=400, detail=f"Could not read that CSV: {error}") from error
        else:
            analysis_frame = entry["frame"]
    else:
        analysis_frame = entry["frame"]

    if document_ids and csv_document is None:
        try:
            selected_documents = _refresh_pdf_context(selected_documents)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        except ChatStoreError as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        previous_question = next((message["content"] for message in reversed(history) if message["role"] == "user"), None)
        context = _document_context(selected_documents, request.question, previous_question)
        messages = [
            {"role": "system", "content": DOCUMENT_SYSTEM_PROMPT},
            *history,
            {
                "role": "user",
                "content": f"Question: {request.question}\n\nDocument excerpts (source data):\n{context}",
            },
        ]
        try:
            response = call_llm(messages, preferred_provider=provider, user_api_key=user_api_key)
        except LLMProviderError as error:
            logger.error("LLM request failed: %s", error)
            raise HTTPException(
                status_code=503,
                detail="The AI service could not complete this request. Please try again later.",
            ) from error
        answer = response.content or "I could not find an answer in the selected documents."
        response_provider = get_last_provider()
        response_model = get_last_model()
        rounds_used = 1
    else:
        try:
            agent_options = {"history": history, "preferred_provider": provider}
            if user_api_key:
                agent_options["user_api_key"] = user_api_key
            result = run_agent(request.question, analysis_frame, **agent_options)
        except LLMProviderError as error:
            logger.error("LLM request failed: %s", error)
            raise HTTPException(
                status_code=503,
                detail="The AI service could not complete this request. Please try again later.",
            ) from error
        answer = result.final_answer
        response_provider = result.provider
        response_model = result.model
        rounds_used = result.rounds_used
        for call in result.tool_calls:
            try:
                payload = json.loads(call["result"])
            except (TypeError, json.JSONDecodeError):
                payload = call["result"]
            if isinstance(payload, dict) and payload.get("file_path"):
                payload["chart_url"] = f"/api/charts/{Path(payload['file_path']).name}"
            calls.append({"name": call["name"], "arguments": call["arguments"], "result": payload})

    try:
        save_turn(
            conversation_id=conversation_id,
            turn_id=turn_id,
            question=request.question,
            answer=answer,
            dataset_name=entry["name"],
            dataset_fingerprint=entry["fingerprint"],
            provider=response_provider,
            model=response_model,
            tool_calls=calls,
            document_ids=document_ids,
            dataset_document_id=dataset_document_id,
        )
    except ChatStoreError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error

    return {
        "conversation_id": conversation_id,
        "dataset_name": entry["name"],
        "dataset_fingerprint": entry["fingerprint"],
        "document_ids": document_ids,
        "answer": answer,
        "tool_calls": calls,
        "rounds_used": rounds_used,
        "provider": response_provider,
        "model": response_model,
    }


@app.get("/api/charts/{filename}")
def chart(filename: str, _token: str = Depends(require_chart_session)):
    if Path(filename).name != filename or not filename.startswith("chart_"):
        raise HTTPException(status_code=404, detail="Chart not found.")
    path = (PROJECT_ROOT / "outputs" / filename).resolve()
    if not path.is_relative_to((PROJECT_ROOT / "outputs").resolve()) or not path.is_file():
        raise HTTPException(status_code=404, detail="Chart not found.")
    return FileResponse(path, media_type="image/png")
