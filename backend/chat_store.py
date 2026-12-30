"""Small Neon-backed store for React chat history."""
from __future__ import annotations

import time
from typing import Any, Callable
from uuid import UUID, uuid4

import config
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


class ChatStoreError(RuntimeError):
    """Raised when persistent chat history cannot be read or written."""


_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS datalyst_conversations (
        id UUID PRIMARY KEY,
        title TEXT NOT NULL,
        dataset_name TEXT NOT NULL,
        dataset_fingerprint TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS datalyst_messages (
        id BIGSERIAL PRIMARY KEY,
        conversation_id UUID NOT NULL REFERENCES datalyst_conversations(id) ON DELETE CASCADE,
        turn_id UUID NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
        content TEXT NOT NULL,
        provider TEXT,
        model TEXT,
        tool_calls JSONB NOT NULL DEFAULT '[]'::jsonb,
        document_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
        UNIQUE (turn_id, role)
    )
    """,
    "ALTER TABLE datalyst_messages ADD COLUMN IF NOT EXISTS document_ids JSONB NOT NULL DEFAULT '[]'::jsonb",
    """
    CREATE TABLE IF NOT EXISTS datalyst_documents (
        id UUID PRIMARY KEY,
        name TEXT NOT NULL,
        mime_type TEXT NOT NULL,
        fingerprint TEXT NOT NULL UNIQUE,
        file_data BYTEA NOT NULL,
        extracted_text TEXT NOT NULL,
        diagnostic JSONB NOT NULL DEFAULT '{}'::jsonb,
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    )
    """,
    "ALTER TABLE datalyst_documents ADD COLUMN IF NOT EXISTS diagnostic JSONB NOT NULL DEFAULT '{}'::jsonb",
    "CREATE INDEX IF NOT EXISTS datalyst_conversations_updated_idx ON datalyst_conversations (updated_at DESC)",
    "CREATE INDEX IF NOT EXISTS datalyst_messages_conversation_idx ON datalyst_messages (conversation_id, id)",
)


def _run(operation: Callable[[Any], Any]) -> Any:
    if not config.DATABASE_URL:
        raise ChatStoreError("DATABASE_URL is not configured for chat history.")

    last_error: Exception | None = None
    for attempt in range(2):
        try:
            with psycopg.connect(
                config.DATABASE_URL,
                connect_timeout=10,
                prepare_threshold=None,
                row_factory=dict_row,
            ) as connection:
                with connection.cursor() as cursor:
                    for statement in _SCHEMA:
                        cursor.execute(statement)
                    result = operation(cursor)
                return result
        except (psycopg.OperationalError, psycopg.InterfaceError) as error:
            last_error = error
            if attempt == 0:
                time.sleep(0.35)
                continue
        except psycopg.Error as error:
            raise ChatStoreError("Could not access chat history in Neon.") from error

    raise ChatStoreError("Could not connect to Neon chat history. Try again.") from last_error


def list_documents() -> list[dict[str, Any]]:
    def query(cursor):
        cursor.execute(
            """
            SELECT id, name, mime_type, fingerprint, diagnostic, octet_length(file_data) AS size_bytes, created_at
            FROM datalyst_documents
            ORDER BY created_at DESC
            LIMIT 200
            """
        )
        rows = cursor.fetchall()
        for row in rows:
            row["id"] = str(row["id"])
        return rows

    return _run(query)


def get_documents(document_ids: list[str]) -> list[dict[str, Any]]:
    try:
        parsed_ids = [UUID(document_id) for document_id in document_ids]
    except (ValueError, TypeError, AttributeError):
        return []
    if not parsed_ids:
        return []

    def query(cursor):
        cursor.execute(
            """
            SELECT id, name, extracted_text
            FROM datalyst_documents
            WHERE id = ANY(%s)
            """,
            (parsed_ids,),
        )
        rows = cursor.fetchall()
        for row in rows:
            row["id"] = str(row["id"])
        return rows

    return _run(query)


def get_document_file(document_id: str) -> dict[str, Any] | None:
    try:
        parsed_id = UUID(document_id)
    except (ValueError, TypeError, AttributeError):
        return None

    def query(cursor):
        cursor.execute(
            """
            SELECT id, name, mime_type, fingerprint, file_data, extracted_text
            FROM datalyst_documents
            WHERE id = %s
            """,
            (parsed_id,),
        )
        result = cursor.fetchone()
        if result is not None:
            result["id"] = str(result["id"])
        return result

    return _run(query)


def update_document_extracted_text(document_id: str, extracted_text: str, diagnostic: dict[str, Any]) -> None:
    try:
        parsed_id = UUID(document_id)
    except (ValueError, TypeError, AttributeError):
        raise ChatStoreError("Document not found.")

    def update(cursor):
        cursor.execute(
            "UPDATE datalyst_documents SET extracted_text = %s, diagnostic = %s WHERE id = %s",
            (extracted_text, Jsonb(diagnostic), parsed_id),
        )
        if cursor.rowcount == 0:
            raise ChatStoreError("Document not found.")

    _run(update)


def save_document(*, name: str, mime_type: str, fingerprint: str, file_data: bytes, extracted_text: str, diagnostic: dict[str, Any]) -> dict[str, Any]:
    document_id = uuid4()

    def save(cursor):
        cursor.execute(
            """
            INSERT INTO datalyst_documents (id, name, mime_type, fingerprint, file_data, extracted_text, diagnostic)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (fingerprint) DO UPDATE SET
                name = EXCLUDED.name,
                extracted_text = EXCLUDED.extracted_text,
                diagnostic = EXCLUDED.diagnostic
            RETURNING id, name, mime_type, diagnostic, octet_length(file_data) AS size_bytes, created_at
            """,
            (document_id, name, mime_type, fingerprint, file_data, extracted_text, Jsonb(diagnostic)),
        )
        result = cursor.fetchone()
        result["id"] = str(result["id"])
        return result

    return _run(save)


SAMPLE_DOCUMENT_NAMES = ("Sample sales data.csv", "sample_sales.csv")


def ensure_sample_document(
    *,
    name: str,
    mime_type: str,
    raw_fingerprint: str,
    normalized_fingerprint: str,
    file_data: bytes,
    extracted_text: str,
) -> list[dict[str, Any]]:
    """Seed the default sample CSV once and remove any duplicate sample rows."""
    document_id = uuid4()

    def ensure(cursor):
        cursor.execute(
            """
            SELECT id, name
            FROM datalyst_documents
            WHERE fingerprint = ANY(%s) OR name = ANY(%s)
            ORDER BY created_at ASC, id ASC
            """,
            ([raw_fingerprint, normalized_fingerprint], list(SAMPLE_DOCUMENT_NAMES)),
        )
        matches = cursor.fetchall()
        if matches:
            keeper = matches[0]
            if keeper["name"] != name:
                cursor.execute(
                    "UPDATE datalyst_documents SET name = %s WHERE id = %s",
                    (name, keeper["id"]),
                )
            duplicate_ids = [row["id"] for row in matches[1:]]
            if duplicate_ids:
                cursor.execute(
                    "DELETE FROM datalyst_documents WHERE id = ANY(%s)",
                    (duplicate_ids,),
                )
        else:
            cursor.execute(
                """
                INSERT INTO datalyst_documents (id, name, mime_type, fingerprint, file_data, extracted_text)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (fingerprint) DO UPDATE SET name = EXCLUDED.name
                """,
                (document_id, name, mime_type, normalized_fingerprint, file_data, extracted_text),
            )

        cursor.execute(
            """
            SELECT id, name, mime_type, fingerprint, octet_length(file_data) AS size_bytes, created_at
            FROM datalyst_documents
            ORDER BY created_at DESC
            LIMIT 200
            """
        )
        rows = cursor.fetchall()
        for row in rows:
            row["id"] = str(row["id"])
        return rows

    return _run(ensure)


def list_conversations() -> list[dict[str, Any]]:
    def query(cursor):
        cursor.execute(
            """
            SELECT id, title, dataset_name, dataset_fingerprint, created_at, updated_at
            FROM datalyst_conversations
            ORDER BY updated_at DESC
            LIMIT 100
            """
        )
        rows = cursor.fetchall()
        for row in rows:
            row["id"] = str(row["id"])
        return rows

    return _run(query)


def get_conversation(conversation_id: str) -> dict[str, Any] | None:
    try:
        parsed_id = UUID(conversation_id)
    except (ValueError, TypeError, AttributeError):
        return None

    def query(cursor):
        cursor.execute(
            """
            SELECT id, title, dataset_name, dataset_fingerprint, created_at, updated_at
            FROM datalyst_conversations
            WHERE id = %s
            """,
            (parsed_id,),
        )
        conversation = cursor.fetchone()
        if conversation is None:
            return None
        cursor.execute(
            """
            SELECT role, content, provider, model, tool_calls, document_ids, created_at
            FROM datalyst_messages
            WHERE conversation_id = %s
            ORDER BY id
            """,
            (parsed_id,),
        )
        conversation["id"] = str(conversation["id"])
        conversation["messages"] = cursor.fetchall()
        return conversation

    return _run(query)


def save_turn(
    *,
    conversation_id: str,
    turn_id: str,
    question: str,
    answer: str,
    dataset_name: str,
    dataset_fingerprint: str,
    provider: str | None,
    model: str | None,
    tool_calls: list[dict[str, Any]],
    document_ids: list[str],
) -> str:
    parsed_conversation_id = UUID(conversation_id)
    parsed_turn_id = UUID(turn_id)

    def save(cursor):
        title = " ".join(question.split())[:100] or "New Chat"
        cursor.execute(
            """
            INSERT INTO datalyst_conversations (id, title, dataset_name, dataset_fingerprint)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (id) DO NOTHING
            """,
            (parsed_conversation_id, title, dataset_name, dataset_fingerprint),
        )
        cursor.execute(
            """
            INSERT INTO datalyst_messages (conversation_id, turn_id, role, content, document_ids)
            VALUES (%s, %s, 'user', %s, %s)
            ON CONFLICT (turn_id, role) DO NOTHING
            """,
            (parsed_conversation_id, parsed_turn_id, question, Jsonb(document_ids)),
        )
        cursor.execute(
            """
            INSERT INTO datalyst_messages
                (conversation_id, turn_id, role, content, provider, model, tool_calls, document_ids)
            VALUES (%s, %s, 'assistant', %s, %s, %s, %s, %s)
            ON CONFLICT (turn_id, role) DO NOTHING
            """,
            (parsed_conversation_id, parsed_turn_id, answer, provider, model, Jsonb(tool_calls), Jsonb(document_ids)),
        )
        cursor.execute(
            "UPDATE datalyst_conversations SET updated_at = now() WHERE id = %s",
            (parsed_conversation_id,),
        )
        return str(parsed_conversation_id)

    return _run(save)
