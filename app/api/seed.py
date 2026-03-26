"""
Seed API – load/reset SAP O2C data via HTTP.
"""
from fastapi import APIRouter, HTTPException, Query
from ..data.sap_seeder import seed_sap
from ..database.neo4j_client import Neo4jClient

router = APIRouter(prefix="/api/seed", tags=["Data"])
db = Neo4jClient()


@router.post("")
async def seed_database(clear: bool = Query(default=False, description="Clear existing data before seeding")):
    """
    Seed the graph database with SAP O2C data from sap-o2c-data/.
    Set clear=true to reset all data first.
    """
    try:
        stats = seed_sap(clear=clear)
        return {
            "message": "SAP O2C data seeded successfully",
            "stats": stats,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/status")
async def seed_status():
    """Check current data counts."""
    try:
        stats = db.get_graph_stats()
        return {"status": "ok", "stats": stats}
    except Exception as e:
        return {"status": "error", "error": str(e)}
