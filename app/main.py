"""
FastAPI application entry point.
"""
import os
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from dotenv import load_dotenv

from app.api.entities import router as entities_router
from app.api.queries import router as queries_router
from app.api.graph import router as graph_router
from app.api.chat import router as chat_router
from app.api.seed import router as seed_router
from app.database.neo4j_client import Neo4jClient

load_dotenv()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

db_client = Neo4jClient()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup
    try:
        db_client.connect()
        db_client.init_schema()
        log.info("Neo4j connected and schema initialised.")
    except Exception as e:
        log.warning(f"Neo4j startup warning: {e}")
    yield
    # shutdown
    db_client.close()


app = FastAPI(
    title="Graph-Based Business Data System",
    description=(
        "Unifies fragmented business data (Orders, Deliveries, Invoices, Payments, "
        "Customers, Products, Addresses) into a graph and exposes a conversational "
        "query interface backed by real data."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# ── CORS (allow the React dev server) ────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(entities_router)
app.include_router(queries_router)
app.include_router(graph_router)
app.include_router(chat_router)
app.include_router(seed_router)


# ── Health ────────────────────────────────────────────────────────────────────
@app.get("/health", tags=["System"])
async def health():
    try:
        stats = db_client.get_graph_stats()
        return {"status": "ok", "graph": stats}
    except Exception as e:
        return {"status": "degraded", "error": str(e)}


@app.get("/", tags=["System"])
async def root():
    return {
        "message": "Graph-Based Business Data System API",
        "docs": "/docs",
        "graph_data": "/api/graph/full",
        "chat": "/api/chat",
        "seed": "/api/seed",
    }
