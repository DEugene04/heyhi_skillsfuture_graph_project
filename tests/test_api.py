"""
This module tests for verifying the FastAPI endpoint interfaces. 
It uses pytest and the FastAPI TestClient to validate payload payloads, 
response schemas, and exception routing safely without requiring a running Neo4j database.

Verifications Covered:
- test_health()             - Validates overall endpoint health and readiness status (200 OK).
- test_list_roles()         - Confirms expected job role collections and entry models.
- test_list_skills()        - Asserts skill categorization counts and field types.
- test_learning_path()      - Validates topological pathing steps and ordering assertions.
- test_gap_analysis()       - Ensures returned gaps are sorted correctly by priority weight.
- test_unknown_role()       - Confirms 404 handler responses on missing target roles.
- test_invalid_strategy()   - Verifies 422 validation errors on unsupported strategy keywords.
- test_missing_target_role() - Asserts missing payload fields trigger appropriate JSON schema rejections.
"""

from __future__ import annotations
from fastapi.testclient import TestClient
import pytest

from skillsgraph.api.app import app, get_graph
from skillsgraph.graph.models import DatasetLoader
from skillsgraph.queries.queries import GraphData
from skillsgraph.config import DATASET_PATH

DATA = DATASET_PATH

@pytest.fixture(scope="module")
def client() -> TestClient:
    g = GraphData.from_dataset(DatasetLoader(DATA).load())
    app.dependency_overrides[get_graph] = lambda: g
    yield TestClient(app)            
    app.dependency_overrides.clear()
 

# Tests for the API endpoints
def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

def test_list_roles(client):
    response = client.get("/roles")
    assert response.status_code == 200
    roles = response.json()
    assert len(roles) == 18
    assert {"id": "ROL-01", "name": "Data Scientist"} in roles
    assert {"id": "ROL-18", "name": "Smart Manufacturing Engineer"} in roles

def test_list_skills(client):
    response = client.get("/skills")
    assert response.status_code == 200
    skills = response.json()
    assert len(skills) == 52
    assert {"id": "SKL-01", "name": "Python Programming", "difficulty": "Foundation"} in skills
    assert {"id": "SKL-04", "name": "Machine Learning", "difficulty": "Intermediate"} in skills

def test_learning_path(client):
    response = client.post("/learning-path", json={
        "current_skills": ["SKL-02", "SKL-51", "SKL-20"], # Current skills: Data Analytics, Data Visualization, Agile Project Management
        "target_role": "ROL-01", # Role Data Scientist
        "strategy": "default"
    })
    assert response.status_code == 200
    data = response.json()
    assert data["target_role"] == "ROL-01"
    assert data["role_name"] == "Data Scientist"
    ids = [s['id'] for s in data["steps"]]
    assert ids.index("SKL-04") > ids.index("SKL-01") # Machine Learning should come after Python Programming
    assert data['number of skills'] == len(data["steps"])

def test_gap_analysis(client):
    response = client.post("/gap-analysis", json={
        "current_skills": ["SKL-02", "SKL-51", "SKL-20"], # Current skills: Data Analytics, Data Visualization, Agile Project Management
        "target_role": "ROL-01", # Role Data Scientist
    })
    assert response.status_code == 200
    data = response.json()
    assert data["target_role"] == "ROL-01"
    assert data["role_name"] == "Data Scientist"
    gaps = data['gaps']
    priority_score = [g['priority_score'] for g in gaps]
    assert priority_score == sorted(priority_score, reverse=True) # Gaps should be sorted by priority score

def test_unknown_role(client):
    response = client.post("/learning-path", json={
        "current_skills": ["SKL-02", "SKL-51", "SKL-20"],
        "target_role": "ROL-864", # Non-existent role
    })
    data = response.json()
    assert response.status_code == 404
    assert "Unknown role" in data["detail"]

def test_invalid_strategy(client):
    response = client.post("/learning-path", json={
        "current_skills": ["SKL-02", "SKL-51", "SKL-20"],
        "target_role": "ROL-01",
        "strategy": "unknown_strategy" # Invalid strategy
    })
    assert response.status_code == 422

def test_missing_target_role(client):
    response = client.post("/learning-path", json={
        "current_skills": ["SKL-02", "SKL-51", "SKL-20"],
        # Missing target_role
    })
    assert response.status_code == 422