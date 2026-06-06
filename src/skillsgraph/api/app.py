"""
This module serves as the primary entry point and controller layer for the 
FastAPI backend application. It establishes an interface to interact with a Neo4j knowledge graph

Key Responsibilities:
1. Loads a read-optimized, in-memory snapshot of the Neo4j graph dataset upon 
   application startup to ensure fast request handling.
2. Exposes endpoints to browse metadata for all tracked skills and operational roles.
3. Powers specialized endpoints for customized learning path recommendations and gap analyses.
4. Incorporates an NL pipeline to handle unstructured, conversational queries regarding skills data.
5. Facilitates interactive graph visual frontend rendering

Primary Endpoints:
- GET  /health          - System health and readiness check.
- GET  /roles, /skills  - Get information for available skill nodes
- POST /learning-path   - Step-by-step skill progression toward a target career role (respecting prerequisites).
- POST /gap-analysis    - Delta report identifying missing skills for a specified role.
- POST /query           - Natural language parser executing queries against graph data.
- GET  /graph           - Graph network schema structural data (formatted for UI mapping).
- GET  /visualize       - Serves the frontend interactive visualization HTML layer.
"""

from __future__ import annotations
 
from contextlib import asynccontextmanager
from typing import Literal
 
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
 
from skillsgraph.queries.queries import GraphData, UnknownRoleError, gap_analysis, learning_path
from skillsgraph.nl.nl_pipeline import run
from collections import defaultdict

# Lifespan is a special FastAPI feature that allows us to run code once when the server starts, and once when it stops.
# Build the in-memory graph snapshot once when the server starts.
@asynccontextmanager
async def lifespan(app: FastAPI):
    from skillsgraph.graph.connection import Neo4jConnection  # imported lazily so tests need no driver
    with Neo4jConnection() as conn:
        conn.verify()
        app.state.graph = GraphData.from_neo4j(conn)
    yield
    # Pause the function and let web traffic
 
app = FastAPI(
    title="Skill & Competency Graph API",
    version="0.1.0",
    description="Learning-path and gap-analysis over the SkillsFuture graph.",
    lifespan=lifespan, # Make sures the API knows to call our lifespan function when starting up and shutting down
)

app.mount("/static", StaticFiles(directory="front-end", check_dir=False), name="static")


def get_graph() -> GraphData:
    return app.state.graph

# Defines what the JSON expects for the learning path and gap analysis endpoints. FastAPI will use these models to validate incoming requests and to generate API documentation.
class LearningPathRequest(BaseModel):
    current_skills: list[str] = Field(default_factory=list,
                                      description="Skill IDs that the learner already has")
    target_role: str = Field(description="Target job_role ID'")
    strategy: Literal["default", "foundation_first", "priority_first"] = "default"

class GapAnalysisRequest(BaseModel):
    current_skills: list[str] = Field(default_factory=list,
                                      description="Skill IDs that the learner already has")
    target_role: str = Field(description="Target job_role ID, e.g. 'ROL-01'")
 
 
# The following are the API endpoints.
## Use to check if the server is running and healthy
@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
 
## List all roles in the graph, sorted by ID
@app.get("/roles")
def list_roles(g: GraphData = Depends(get_graph)) -> list[dict]:
    return [{"id": rid, "name": name} for rid, name in sorted(g.roles.items())]
 
## List all skills in the graph, sorted by ID
@app.get("/skills")
def list_skills(g: GraphData = Depends(get_graph)) -> list[dict]:
    return [{"id": s.id, "name": s.name, "difficulty": s.difficulty}
            for s in sorted(g.skills.values(), key=lambda s: s.id)]
 
## Returns a learning path based on the current skills, target role, and strategy
@app.post("/learning-path")
def post_learning_path(req: LearningPathRequest,
                       g: GraphData = Depends(get_graph)) -> dict: ### Use Depends to inject the graph data into the endpoint function, this allows to use 'fakegraph' when testing without changing API logic.
    try:
        path = learning_path(g, req.current_skills, req.target_role, strategy=req.strategy)
    except UnknownRoleError:
        raise HTTPException(status_code=404, detail=f"Unknown role: {req.target_role}")
    return {
        "target_role": req.target_role,
        "role_name": g.roles.get(req.target_role),
        "strategy": req.strategy,
        "steps": path,
        "number of skills": len(path),
    }
 
## Returns a gap analysis based on the current skills and target role
@app.post("/gap-analysis")
def post_gap_analysis(req: GapAnalysisRequest,
                      g: GraphData = Depends(get_graph)) -> dict:
    try:
        gaps = gap_analysis(g, req.current_skills, req.target_role)
    except UnknownRoleError:
        raise HTTPException(status_code=404, detail=f"Unknown role: {req.target_role}")
    return {
        "target_role": req.target_role,
        "role_name": g.roles.get(req.target_role),
        "gaps": gaps,
        "number of gaps": len(gaps),
    }
 
class NLQueryRequest(BaseModel):
    question: str = Field(description="A natural language question about skills or roles")

@app.post("/query")
def post_nl_query(req: NLQueryRequest, g: GraphData = Depends(get_graph)) -> dict:
    result = run(req.question, g)
    return {"question": req.question, "answer": result}

@app.get("/graph")
def get_graph_data() -> dict:
    try:
        from skillsgraph.graph.connection import Neo4jConnection
        with Neo4jConnection() as conn:
            node_rows = conn.run(
                "MATCH (n) RETURN "
                "n.id AS id, labels(n)[0] AS type, n.name AS name, "
                "n.economy AS economy, n.difficulty AS difficulty, "
                "n.transferability AS transferability, "
                "n.sdfe_priority AS sdfe, "
                "n.duration_hours AS hours, "
                "n.provider AS provider, "
                "n.sfc_funded AS funded"
            )
            edge_rows = conn.run(
                "MATCH (a)-[r]->(b) "
                "RETURN a.id AS source_id, b.id AS target_id, type(r) AS rel"
            )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Neo4j unavailable: {exc}")
    
    # Loop for counting the number of connections per node
    degree: dict[str, int] = defaultdict(int)
    for e in edge_rows:
        degree[e["source_id"]] += 1
        degree[e["target_id"]] += 1

    nodes = []
    for r in node_rows:
        nid = r["id"]
        name = r["name"] or nid
        parts = [f"<b>{name}</b>", f"<i>{r['type']}</i>"]
        if r.get("economy"):         
            parts.append(f"Economy: {r['economy']}")
        if r.get("difficulty"):      
            parts.append(f"Difficulty: {r['difficulty']}")
        if r.get("transferability"): 
            parts.append(f"Transferability: {r['transferability']}")
        if r.get("sdfe"):            
            parts.append("SDFE Priority")
        if r.get("hours"):           
            parts.append(f"Duration: {r['hours']}h")
        if r.get("provider"):        
            parts.append(f"Provider: {r['provider']}")
        if r.get("funded"):
            labels = "SFC Funded" if r["funded"] else "Not SFC Funded"
            parts.append(labels)

        nodes.append({
            "id": nid,
            "label": name if len(name) <= 25 else name[:19] + "...", # If the text is too long, truncate to "..."
            "title": "<br>".join(parts),
            "group": r["type"],
            "value": max(degree.get(nid, 1), 1), # The nodes size count, the max function ensures that each node has at least size 1
            "full_name": name,
            # Use to populate the detail panel on the graph
            "meta": {
                k: v for k, v in r.items() if v is not None and k not in ("id", "name")
            }
        })

    edges = []
    for i, e in enumerate(edge_rows):
        edges.append({
            "id": i,
            "from": e["source_id"],
            "to": e["target_id"],
            "title": e["rel"].replace("_", " "),
        })
    return {"nodes": nodes, "edges": edges}
    
@app.get("/visualize", response_class=HTMLResponse)
def visualize():
    try:
        return FileResponse("front-end/graph.html")
    except Exception:
        raise HTTPException(status_code=404, detail="graph.html not found")