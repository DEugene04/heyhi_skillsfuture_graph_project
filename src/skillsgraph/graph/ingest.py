"""
This module serves as the data pipeline that defines the extraction, transformation, and loading (ETL) pipeline 
responsible for parsing a validated SkillsFuture dataset and importing its schema, 
nodes, and relationships into a Neo4j graph database.

Execution Context:
* Run as a module: `python -m skillsgraph.ingest`
* Run as a script: `python ingest.py [--dataset PATH] [--keep]`

Key Characteristics & Architecture:
1. Enforces required Neo4j constraints and indexes prior to ingestion.
2. Automatically strips relational metadata attributes from raw node 
   objects, delegating them strictly to graph edge attributes during ingestion.
   
Primary Pipeline Operations:
* apply_schema()  - Applies standard constraints and indexes to the target instance.
* wipe()          - Truncates existing graph nodes and edges via a detached delete sequence.
* load_nodes()    - Iterates through dataset models and batches node entity placement.
* load_edges()    - Resolves node targets and establishes directed graph edges.
* verify_counts() - Audits and returns final database element tallies by label and type.
* ingest()        - Orchestrates the full lifecycle (Load -> Match/Wipe -> Schema -> Write -> Audit).
"""
from __future__ import annotations

import argparse

from skillsgraph.config import settings
from skillsgraph.graph.connection import Neo4jConnection
from skillsgraph.graph.models import Dataset, DatasetLoader
from skillsgraph.graph.schema import CONSTRAINTS, EDGE_SPEC, INDEXES, NODE_LABELS

# node attribute on Dataset -> label
NODE_SOURCES = {
    "sectors": "Sector",
    "skill_tracks": "SkillTrack",
    "skills": "Skill",
    "job_roles": "JobRole",
    "courses": "Course",
}

# Remove these properties from nodes because relationships are presented on arrows not as node properties.
_SKIP_PROPS = {"track_ids", "skill_ids", "sector_id"}

# Private function
def _node_props(model) -> dict:
    d = model.model_dump() # Convert Pydantic model to dictionary
    return {key: value for key, value in d.items() if key not in _SKIP_PROPS}

# Public functions
## A function that sends constraints and indexes to the database
def apply_schema(conn: Neo4jConnection) -> None:
    for stmt in CONSTRAINTS + INDEXES:
        conn.write(stmt)

## A function that wipes clean nodes and relationship but not schema, schema integrity is done through IF NOT EXISTS in the schema statements
def wipe(conn: Neo4jConnection) -> None:
    conn.write("MATCH (n) DETACH DELETE n") # Need to detach relationship before deleting nodes

## A function that loads all the nodes and its properties into the graph
def load_nodes(conn: Neo4jConnection, ds: Dataset) -> None:
    for attr, label in NODE_SOURCES.items():
        rows = [_node_props(m) for m in getattr(ds, attr)]
        conn.write(f"UNWIND $rows AS row MERGE (n:{label} {{id: row.id}}) SET n += row", # Adds in all other properties from the model
            rows=rows,
        )

## A function that loads the relationship between nodes
def load_edges(conn: Neo4jConnection, ds: Dataset) -> None:
    for attr, (start, rel, end) in EDGE_SPEC.items():
        edges = [e.model_dump() for e in getattr(ds, attr)]
        conn.write(
            f"UNWIND $edges AS e "
            f"MATCH (a:{start} {{id: e.source}}), (b:{end} {{id: e.target}}) "
            f"MERGE (a)-[r:{rel}]->(b) "
            f"SET r.note = e.note", # `note` only exists on PREREQUISITE_OF
            edges=edges,
        )

## A function that verifies the counts of nodes and relationships in the graph, to cross check with the document counts to ensure all nodes and relationships are ingested properly
def verify_counts(conn: Neo4jConnection, ds: Dataset) -> dict:
    counts = {}
    for label in NODE_LABELS:
        counts[label] = conn.run(f"MATCH (n:{label}) RETURN count(n) AS c")[0]["c"]
    for attr, (_, rel, _) in EDGE_SPEC.items():
        counts[rel] = conn.run(f"MATCH ()-[r:{rel}]->() RETURN count(r) AS c")[0]["c"]
    return counts

## Main function that serves as a pipeline to run the whole ingestion process
def ingest(dataset_path: str | None = None, wipe_first: bool = True) -> dict:
    ds = DatasetLoader(dataset_path or settings.dataset_path).load()
    with Neo4jConnection() as conn:
        conn.verify()
        apply_schema(conn)
        if wipe_first:
            wipe(conn)
        load_nodes(conn, ds)
        load_edges(conn, ds)
        return verify_counts(conn, ds)

# The ingestion pipeline that can be run as a script
# python ingest.py --dataset skills.json -> if want to wipe old database and insert new one
# python ingest.py --dataset skills.json --keep -> if want to keep old database and insert new one, will update existing nodes and relationships based on id
def main() -> None:
    ap = argparse.ArgumentParser(description="Ingest SkillsFuture dataset into Neo4j")
    ap.add_argument("--dataset", default=None, help="path to dataset JSON")
    ap.add_argument("--keep", action="store_true", help="do not wipe existing graph")
    args = ap.parse_args()
    counts = ingest(args.dataset, wipe_first=not args.keep)
    print("Ingestion complete. Graph contents:")
    for k, v in counts.items():
        print(f"  {k} {v}")

# Checks if the script is run correctly as a module, and if so, runs the main function. This allows the script to be imported without executing the main function, which is useful for testing or if we want to call the ingest function from another part of the codebase.
if __name__ == "__main__":
    main()
