"""
Chat API – processes natural-language questions and returns data-backed answers.
"""
import json
import time
import uuid
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, List, Dict, Any

from ..services.sap_nlp_processor import SAPNLPProcessor
from ..database.neo4j_client import Neo4jClient

router = APIRouter(prefix="/api/chat", tags=["Chat"])
db = Neo4jClient()
nlp = SAPNLPProcessor(db)

_SESSIONS: Dict[str, Dict[str, Any]] = {}


def _get_session(session_id: str) -> Dict[str, Any]:
    s = _SESSIONS.get(session_id)
    if s is None:
        s = {"entities": {}, "updated_at": time.time()}
        _SESSIONS[session_id] = s
    s["updated_at"] = time.time()
    return s


def _resolve_followup(message: str, entities: Dict[str, Any]) -> str:
    low = message.lower().strip()
    if not entities:
        return message

    bd_id = entities.get("billing_document_id")
    so_id = entities.get("sales_order_id")
    bp_id = entities.get("business_partner_id")

    if bd_id and ("trace it" in low or low in {"trace", "trace flow", "trace the flow"}):
        return f"Trace the full flow of billing document {bd_id}"
    if bd_id and ("that billing" in low or "that invoice" in low) and "billing document" in low and not any(ch.isdigit() for ch in low):
        return f"{message} {bd_id}"
    if so_id and ("lifecycle" in low or "life cycle" in low) and "sales order" in low and not any(ch.isdigit() for ch in low):
        return f"What is the lifecycle of sales order {so_id}?"
    if bp_id and ("orders" in low or "sales orders" in low) and "customer" in low and not any(ch.isdigit() for ch in low):
        return f"Show sales orders for customer {bp_id}"

    return message


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    mode: Optional[str] = "answer"

    class Config:
        json_schema_extra = {
            "example": {
                "message": "Which products are associated with the highest number of billing documents?"
            }
        }


class ChatResponse(BaseModel):
    success: bool
    rejected: bool = False
    question: str
    answer: str
    session_id: Optional[str] = None
    intent: Optional[str] = None
    cypher_query: Optional[str] = None
    sql_query: Optional[str] = None
    result_count: Optional[int] = None
    results: Optional[List] = None
    suggestions: Optional[List] = None
    highlight_nodes: Optional[List[Dict[str, str]]] = None
    entities: Optional[Dict[str, Any]] = None
    elapsed_ms: Optional[int] = None


@router.post("", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Submit a natural-language question about the business dataset.

    The system will:
    1. Check if the question is domain-relevant (guardrail).
    2. Translate it to a Cypher query dynamically.
    3. Execute the query against the graph.
    4. Return a data-backed natural-language answer.

    Out-of-scope questions are rejected gracefully.
    """
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    session_id = request.session_id or str(uuid.uuid4())
    session = _get_session(session_id)
    message = _resolve_followup(request.message, session.get("entities") or {})

    t0 = time.perf_counter()
    result = nlp.process_query(message)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    entities = result.get("entities") or {}
    if isinstance(entities, dict) and entities:
        session["entities"] = {**(session.get("entities") or {}), **entities}

    mode = (request.mode or "answer").lower().strip()
    sql_query = None
    cypher_query = result.get("cypher_query")
    if mode in {"sql", "both"}:
        sql_query = nlp.to_sql(result.get("intent") or "", result.get("parameters") or {})
    if mode == "cypher":
        answer = f"```cypher\n{cypher_query or ''}\n```"
    elif mode == "sql":
        answer = f"```sql\n{sql_query or ''}\n```" if sql_query else "SQL translation is not available for this intent."
    elif mode == "both":
        answer = (
            f"```cypher\n{cypher_query or ''}\n```\n\n"
            f"```sql\n{sql_query or ''}\n```"
        )
    else:
        answer = result.get("answer", result.get("error", "An error occurred"))

    return ChatResponse(
        success=result.get("success", False),
        rejected=result.get("rejected", False),
        question=result.get("question", message),
        answer=answer,
        session_id=session_id,
        intent=result.get("intent"),
        cypher_query=cypher_query,
        sql_query=sql_query,
        result_count=result.get("result_count"),
        results=result.get("results"),
        suggestions=result.get("suggestions"),
        highlight_nodes=result.get("highlight_nodes"),
        entities=result.get("entities"),
        elapsed_ms=elapsed_ms,
    )

@router.post("/stream")
async def chat_stream(request: ChatRequest):
    if not request.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    session_id = request.session_id or str(uuid.uuid4())
    session = _get_session(session_id)
    message = _resolve_followup(request.message, session.get("entities") or {})

    t0 = time.perf_counter()
    result = nlp.process_query(message)
    elapsed_ms = int((time.perf_counter() - t0) * 1000)

    entities = result.get("entities") or {}
    if isinstance(entities, dict) and entities:
        session["entities"] = {**(session.get("entities") or {}), **entities}

    mode = (request.mode or "answer").lower().strip()
    sql_query = None
    cypher_query = result.get("cypher_query")
    if mode in {"sql", "both"}:
        sql_query = nlp.to_sql(result.get("intent") or "", result.get("parameters") or {})

    if mode == "cypher":
        answer_text = f"```cypher\n{cypher_query or ''}\n```"
    elif mode == "sql":
        answer_text = f"```sql\n{sql_query or ''}\n```" if sql_query else "SQL translation is not available for this intent."
    elif mode == "both":
        answer_text = (
            f"```cypher\n{cypher_query or ''}\n```\n\n"
            f"```sql\n{sql_query or ''}\n```"
        )
    else:
        answer_text = result.get("answer", result.get("error", "An error occurred"))

    meta = {
        "success": result.get("success", False),
        "rejected": result.get("rejected", False),
        "question": result.get("question", message),
        "session_id": session_id,
        "intent": result.get("intent"),
        "cypher_query": cypher_query,
        "sql_query": sql_query,
        "result_count": result.get("result_count"),
        "highlight_nodes": result.get("highlight_nodes"),
        "entities": result.get("entities"),
        "elapsed_ms": elapsed_ms,
    }

    def sse():
        yield f"event: meta\ndata: {json.dumps(meta)}\n\n"
        chunk_size = 60
        for i in range(0, len(answer_text), chunk_size):
            chunk = answer_text[i:i + chunk_size]
            yield f"event: chunk\ndata: {json.dumps({'text': chunk})}\n\n"
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(sse(), media_type="text/event-stream")


@router.post("/session/clear")
async def clear_session(session_id: str = Query(..., min_length=1)):
    _SESSIONS.pop(session_id, None)
    return {"success": True}


@router.get("/suggestions")
async def get_suggestions():
    """Get example queries to help users get started."""
    return {"suggestions": nlp.get_suggestions()}
