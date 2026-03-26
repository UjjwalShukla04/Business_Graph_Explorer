"""
Graph API – returns nodes and edges in a format ready for visualization.
Supports full graph, subgraph expansion from a node, and node inspection.
"""
from fastapi import APIRouter, HTTPException, Query
import math
import re
from difflib import SequenceMatcher
from typing import Optional, List, Dict, Any

from ..database.neo4j_client import Neo4jClient

router = APIRouter(prefix="/api/graph", tags=["Graph"])
db = Neo4jClient()

# Colour map for node labels
LABEL_COLORS = {
    "Customer":  "#4f86f7",
    "Order":     "#f7b731",
    "OrderItem": "#fd9644",
    "Product":   "#26de81",
    "Plant":     "#a29bfe",
    "Address":   "#b2bec3",
    "Delivery":  "#00cec9",
    "Invoice":   "#e17055",
    "Payment":   "#55efc4",
}

NODE_ICONS = {
    "Customer":  "👤",
    "Order":     "📦",
    "OrderItem": "🔖",
    "Product":   "⚙️",
    "Plant":     "🏭",
    "Address":   "📍",
    "Delivery":  "🚚",
    "Invoice":   "🧾",
    "Payment":   "💳",
}


def _node(record, label_key="label", props_key="n") -> Dict:
    n = record.get(props_key, record)
    label = record.get(label_key) or (n.get("labels") or [label_key])[0] if isinstance(n, dict) else label_key
    nid = n.get("id", str(n))
    return {
        "id": nid,
        "label": label,
        "color": LABEL_COLORS.get(label, "#dfe6e9"),
        "icon": NODE_ICONS.get(label, "●"),
        "properties": dict(n),
    }


@router.get("/full")
async def get_full_graph(limit: int = Query(default=300, le=500)):
    """
    Return the entire graph as {nodes, edges} for D3 / react-force-graph.
    """
    # Nodes
    node_q = """
    MATCH (n)
    RETURN labels(n)[0] AS label, n
    LIMIT $limit
    """
    node_rows = db.execute_query(node_q, {"limit": limit})

    # Relationships
    rel_q = """
    MATCH (a)-[r]->(b)
    RETURN a.id AS source, b.id AS target, type(r) AS rel_type,
           labels(a)[0] AS source_label, labels(b)[0] AS target_label
    LIMIT $limit
    """
    rel_rows = db.execute_query(rel_q, {"limit": limit * 3})

    nodes = []
    seen_ids = set()
    for row in node_rows:
        n = row.get("n", {})
        nid = n.get("id")
        if nid and nid not in seen_ids:
            seen_ids.add(nid)
            label = row.get("label", "Unknown")
            nodes.append({
                "id": nid,
                "label": label,
                "color": LABEL_COLORS.get(label, "#dfe6e9"),
                "icon": NODE_ICONS.get(label, "●"),
                "properties": dict(n),
            })

    edges = []
    for row in rel_rows:
        if row.get("source") and row.get("target"):
            edges.append({
                "id": f"{row['source']}__{row['rel_type']}__{row['target']}",
                "source": row["source"],
                "target": row["target"],
                "label": row["rel_type"],
                "source_label": row.get("source_label"),
                "target_label": row.get("target_label"),
            })

    return {"nodes": nodes, "edges": edges,
            "node_count": len(nodes), "edge_count": len(edges)}


@router.get("/node/{node_id}")
async def get_node_detail(node_id: str):
    """Inspect a single node – properties + all neighbours."""
    q = """
    MATCH (n {id: $nid})
    OPTIONAL MATCH (n)-[r]->(m)
    OPTIONAL MATCH (p)-[r2]->(n)
    RETURN n, labels(n)[0] AS label,
           collect(DISTINCT {rel: type(r), node_id: m.id, node_label: labels(m)[0], direction: 'out', props: properties(r)}) AS outgoing,
           collect(DISTINCT {rel: type(r2), node_id: p.id, node_label: labels(p)[0], direction: 'in', props: properties(r2)}) AS incoming
    """
    result = db.execute_query(q, {"nid": node_id})
    if not result:
        raise HTTPException(status_code=404, detail=f"Node {node_id} not found")
    row = result[0]
    return {
        "id": node_id,
        "label": row.get("label"),
        "properties": dict(row["n"]),
        "relationships": {
            "outgoing": [r for r in row["outgoing"] if r.get("node_id")],
            "incoming": [r for r in row["incoming"] if r.get("node_id")],
        }
    }


@router.get("/expand/{node_id}")
async def expand_node(node_id: str, depth: int = Query(default=1, le=3)):
    """
    Expand a node up to `depth` hops – returns subgraph nodes + edges.
    """
    q = f"""
    MATCH path = (n {{id: $nid}})-[*1..{depth}]-(m)
    WITH nodes(path) AS ns, relationships(path) AS rs
    UNWIND ns AS node
    WITH collect(DISTINCT node) AS all_nodes, rs
    UNWIND rs AS rel
    WITH all_nodes, collect(DISTINCT rel) AS all_rels
    RETURN all_nodes, all_rels
    """
    result = db.execute_query(q, {"nid": node_id})
    if not result:
        return {"nodes": [], "edges": []}

    row = result[0]
    nodes = []
    seen = set()
    for n in row.get("all_nodes", []):
        nid = n.get("id")
        if nid and nid not in seen:
            seen.add(nid)
            # derive label from properties heuristic
            label = _infer_label(n)
            nodes.append({
                "id": nid,
                "label": label,
                "color": LABEL_COLORS.get(label, "#dfe6e9"),
                "icon": NODE_ICONS.get(label, "●"),
                "properties": dict(n),
            })

    edges = []
    for r in row.get("all_rels", []):
        # Neo4j relationship objects carry start/end node element IDs – use property ids instead
        src = r.get("start_node_element_id") or ""
        tgt = r.get("end_node_element_id") or ""
        edges.append({
            "source": src,
            "target": tgt,
            "label": r.get("type", ""),
        })

    # Better: re-query with explicit IDs
    q2 = f"""
    MATCH (a {{id: $nid}})-[r*1..{depth}]-(b)
    WITH a, r, b
    UNWIND r AS rel
    MATCH (x)-[rel]->(y)
    RETURN DISTINCT x.id AS source, y.id AS target, type(rel) AS rel_type,
           labels(x)[0] AS src_label, labels(y)[0] AS tgt_label
    """
    rel_rows = db.execute_query(q2, {"nid": node_id})
    edges2 = []
    for row in rel_rows:
        if row.get("source") and row.get("target"):
            edges2.append({
                "id": f"{row['source']}__{row['rel_type']}__{row['target']}",
                "source": row["source"],
                "target": row["target"],
                "label": row["rel_type"],
            })

    return {"nodes": nodes, "edges": edges2}


@router.get("/schema")
async def get_schema():
    """Return the graph schema: node labels and relationship types."""
    label_q = "CALL db.labels() YIELD label RETURN label ORDER BY label"
    rel_q = "CALL db.relationshipTypes() YIELD relationshipType RETURN relationshipType ORDER BY relationshipType"

    labels = [r["label"] for r in db.execute_query(label_q)]
    rel_types = [r["relationshipType"] for r in db.execute_query(rel_q)]

    return {
        "node_labels": labels,
        "relationship_types": rel_types,
        "label_colors": LABEL_COLORS,
        "label_icons": NODE_ICONS,
    }


@router.get("/stats")
async def get_graph_stats():
    return db.get_graph_stats()


def _infer_label(props: dict) -> str:
    pid = props.get("id", "")
    if str(pid).startswith("CUST"): return "Customer"
    if str(pid).startswith("ORD") and "-" not in str(pid): return "Order"
    if str(pid).startswith("ORD") and "-" in str(pid): return "OrderItem"
    if str(pid).startswith("PROD"): return "Product"
    if str(pid).startswith("PLANT"): return "Plant"
    if str(pid).startswith("ADDR"): return "Address"
    if str(pid).startswith("DEL"): return "Delivery"
    if str(pid).startswith("INV"): return "Invoice"
    if str(pid).startswith("PAY"): return "Payment"
    return "Unknown"


_SEMANTIC_MODEL = None


def _tokenize(s: str) -> List[str]:
    return [t for t in re.split(r"[^a-z0-9]+", (s or "").lower()) if t]


def _node_text(label: str, props: Dict[str, Any]) -> str:
    preferred_keys = [
        "id",
        "businessPartnerName",
        "customer_name",
        "name",
        "productName",
        "materialDescription",
        "cityName",
        "companyName",
        "accountingDocument",
        "glAccount",
    ]
    parts = [label]
    for k in preferred_keys:
        if k in props and props.get(k) is not None:
            parts.append(str(props.get(k)))
    for k, v in props.items():
        if k in preferred_keys or v is None:
            continue
        if isinstance(v, (dict, list)):
            continue
        parts.append(str(v))
        if len(parts) > 25:
            break
    return " ".join(parts)


def _hybrid_score(query: str, text: str) -> float:
    q = (query or "").lower().strip()
    t = (text or "").lower()
    if not q or not t:
        return 0.0
    ratio = SequenceMatcher(None, q, t[:2000]).ratio()
    q_tokens = set(_tokenize(q))
    t_tokens = set(_tokenize(t))
    overlap = (len(q_tokens & t_tokens) / max(1, len(q_tokens))) if q_tokens else 0.0
    return 0.55 * ratio + 0.45 * overlap


def _try_semantic_scores(query: str, texts: List[str]) -> Optional[List[float]]:
    global _SEMANTIC_MODEL
    try:
        from sentence_transformers import SentenceTransformer, util  # type: ignore
        if _SEMANTIC_MODEL is None:
            _SEMANTIC_MODEL = SentenceTransformer("all-MiniLM-L6-v2")
        q_emb = _SEMANTIC_MODEL.encode([query], normalize_embeddings=True)
        t_emb = _SEMANTIC_MODEL.encode(texts, normalize_embeddings=True)
        sims = util.cos_sim(q_emb, t_emb)[0].tolist()
        return [float(s) for s in sims]
    except Exception:
        return None


@router.get("/search")
async def search_entities(
    query: str = Query(..., min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
    mode: str = Query(default="hybrid", pattern="^(lex|hybrid|semantic)$"),
):
    cand_limit = min(max(limit * 8, 80), 500)
    cypher = """
    MATCH (n)
    WHERE any(k IN keys(n) WHERE toLower(toString(n[k])) CONTAINS toLower($q))
    RETURN labels(n)[0] AS label, n
    LIMIT $limit
    """
    rows = db.execute_query(cypher, {"q": query, "limit": cand_limit})

    candidates = []
    for r in rows:
        n = r.get("n") or {}
        if not isinstance(n, dict):
            continue
        nid = n.get("id")
        if not nid:
            continue
        label = r.get("label") or "Node"
        text = _node_text(str(label), n)
        candidates.append({"id": str(nid), "label": str(label), "properties": n, "text": text})

    if not candidates:
        return {"query": query, "mode": mode, "results": []}

    if mode == "lex":
        scored = [(c, _hybrid_score(query, c["text"])) for c in candidates]
    elif mode == "semantic":
        sims = _try_semantic_scores(query, [c["text"] for c in candidates])
        if sims is None:
            scored = [(c, _hybrid_score(query, c["text"])) for c in candidates]
            mode = "hybrid"
        else:
            scored = list(zip(candidates, sims))
    else:
        lex = [_hybrid_score(query, c["text"]) for c in candidates]
        sem = _try_semantic_scores(query, [c["text"] for c in candidates])
        if sem is None:
            scored = list(zip(candidates, lex))
        else:
            scored = [(c, 0.55 * float(sem_i) + 0.45 * float(lex_i)) for c, sem_i, lex_i in zip(candidates, sem, lex)]

    scored.sort(key=lambda x: x[1], reverse=True)
    results = []
    for c, s in scored[:limit]:
        results.append({
            "id": c["id"],
            "label": c["label"],
            "score": round(float(s), 4),
            "preview": c["text"][:160],
        })

    return {"query": query, "mode": mode, "results": results}


@router.get("/analysis/degree")
async def degree_centrality(top: int = Query(default=20, ge=1, le=100)):
    q = """
    MATCH (n)
    RETURN n.id AS id, labels(n)[0] AS label, size((n)--()) AS degree
    ORDER BY degree DESC
    LIMIT $top
    """
    rows = db.execute_query(q, {"top": top})
    return {"top": top, "results": rows}


@router.get("/analysis/components")
async def connected_components(max_edges: int = Query(default=10000, ge=1000, le=50000)):
    nodes_q = "MATCH (n) RETURN n.id AS id, labels(n)[0] AS label"
    edges_q = """
    MATCH (a)-[r]-(b)
    RETURN a.id AS source, b.id AS target
    LIMIT $limit
    """
    node_rows = db.execute_query(nodes_q)
    edge_rows = db.execute_query(edges_q, {"limit": max_edges})

    node_ids = [str(r["id"]) for r in node_rows if r.get("id")]
    label_by_id = {str(r["id"]): (r.get("label") or "Node") for r in node_rows if r.get("id")}

    adj: Dict[str, List[str]] = {nid: [] for nid in node_ids}
    for e in edge_rows:
        s = e.get("source")
        t = e.get("target")
        if not s or not t:
            continue
        s = str(s)
        t = str(t)
        if s in adj and t in adj:
            adj[s].append(t)
            adj[t].append(s)

    comp_by_node: Dict[str, int] = {}
    components: List[List[str]] = []

    for nid in node_ids:
        if nid in comp_by_node:
            continue
        q = [nid]
        comp = []
        comp_id = len(components)
        comp_by_node[nid] = comp_id
        while q:
            cur = q.pop()
            comp.append(cur)
            for nb in adj.get(cur, []):
                if nb not in comp_by_node:
                    comp_by_node[nb] = comp_id
                    q.append(nb)
        components.append(comp)

    comps_summary = []
    for cid, comp in enumerate(sorted(components, key=len, reverse=True)[:20]):
        comps_summary.append({
            "component_id": cid,
            "size": len(comp),
            "sample": [{"id": n, "label": label_by_id.get(n, "Node")} for n in comp[:10]],
        })

    return {
        "node_count": len(node_ids),
        "edge_count": len(edge_rows),
        "component_count": len(components),
        "top_components": comps_summary,
        "node_component": comp_by_node,
    }
