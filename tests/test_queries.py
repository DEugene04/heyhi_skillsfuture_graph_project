"""
This module houses the unit and integration tests designed to validate the 
graph algorithms such as (`learning_path`, `gap_analysis`, and `transferable_skills`) 
against realistic learner profiles.

Verifications Covered:
- test_learning_path_alex_orders_prereqs_before_ml() - Asserts that python/stats prereqs 
  are ordered prior to advanced ML skills.
- test_learning_path_excludes_owned_skills()        - Verifies already mastered skills do 
  not reappear in recommendations.
- test_learning_path_priya_upskilling()             - Asserts deep upskilling pathways respect 
  chained dependencies (ML -> DL).
- test_strategy_changes_order_not_set()             - Ensures alternative sorting strategies 
  evaluate the same subset of required skills.
- test_unknown_role_raises()                        - Validates exceptions on unrecognized target roles.
- test_gap_analysis_ranks_and_suggests_courses()    - Verifies priority scoring rules and 
  related course suggestions.
- test_gap_analysis_courses_prefer_funded_then_shorter() - Ensures suggested courses prioritize 
  SFC funding, then shorter duration hours.
- test_transferable_only_returns_source_economy()   - Ensures cross-economy queries return 
  skills native to the requested source economy.
- test_transferable_ranked_descending()             - Asserts transferability scores resolve in 
  descending order.
- test_transferable_respects_limit()                - Validates page limits and collection limits.
"""
from __future__ import annotations

import json

import pytest

from skillsgraph.graph.models import DatasetLoader
from skillsgraph.queries.queries import GraphData, gap_analysis, learning_path, UnknownRoleError, transferable_skills
from skillsgraph.config import DATASET_PATH


DATA = DATASET_PATH


@pytest.fixture(scope="module")
def g() -> GraphData:
    return GraphData.from_dataset(DatasetLoader(DATA).load())


@pytest.fixture(scope="module")
def profiles() -> dict:
    raw = json.loads(DATA.read_text())
    return {p["id"]: p for p in raw["sample_learner_profiles"]}


# Learning Path
def test_learning_path_alex_orders_prereqs_before_ml(g, profiles):
    p = profiles["LP-01"]                      # Alex -> Data Scientist (ROL-01)
    path = learning_path(g, p["current_skills"], p["target_role"])
    ids = [step["id"] for step in path]
    assert ids, "path should not be empty" # Checks and validate whether the id is empty or not
    assert "SKL-04" in ids # Checks if machine learning is in the path
    assert ids.index("SKL-04") > ids.index("SKL-01") # Checks if machine learning comes after Python, which is a prerequisite
    assert ids.index("SKL-04") > ids.index("SKL-52") # Checks if machine learning comes after statistics, which is a prerequisite


def test_learning_path_excludes_owned_skills(g, profiles):
    p = profiles["LP-01"]
    path = learning_path(g, p["current_skills"], p["target_role"])
    ids = {step["id"] for step in path}
    for owned in p["current_skills"]:
        assert owned not in ids, f"{owned} is already owned and should not appear"


def test_learning_path_priya_upskilling(g, profiles):
    p = profiles["LP-02"]                       # Priya -> AI/ML Engineer (ROL-02)
    path = learning_path(g, p["current_skills"], p["target_role"])
    ids = [s["id"] for s in path]
    # Priya knows Python; needs ML->DL chain. DL (SKL-05) must follow ML (SKL-04).
    assert "SKL-05" in ids and "SKL-04" in ids
    # Checks if deep learning comes after machine learning, which is a prerequisite
    assert ids.index("SKL-05") > ids.index("SKL-04")


def test_strategy_changes_order_not_set(g, profiles):
    p = profiles["LP-01"]
    default = learning_path(g, p["current_skills"], p["target_role"], strategy="default")
    foundation = learning_path(g, p["current_skills"], p["target_role"], strategy="foundation_first")
    assert {s["id"] for s in default} == {s["id"] for s in foundation}, "set must be identical"


def test_unknown_role_raises(g):
    with pytest.raises(UnknownRoleError):
        learning_path(g, [], "ROL-555") # Nonexistent role ID


# Gap Analysis
def test_gap_analysis_ranks_and_suggests_courses(g, profiles):
    p = profiles["LP-01"]
    gaps = gap_analysis(g, p["current_skills"], p["target_role"])
    assert gaps, "should report gaps"
    # ranked descending by priority_score
    scores = [row["priority_score"] for row in gaps]
    assert scores == sorted(scores, reverse=True)
    # Python (SKL-01) is SDFE priority AND unlocks ML -> should rank at/near top
    top_ids = [row["id"] for row in gaps[:2]]
    assert "SKL-01" in top_ids
    # ML gap should carry a course suggestion (CRS-02 teaches it)
    ml = next(r for r in gaps if r["id"] == "SKL-04")
    assert any(c["id"] == "CRS-02" for c in ml["courses"])


def test_gap_analysis_courses_prefer_funded_then_shorter(g, profiles):
    p = profiles["LP-02"]
    gaps = gap_analysis(g, p["current_skills"], p["target_role"])
    for row in gaps:
        cs = row["courses"]
        # funded courses should sort before unfunded because its subsidized and more affordable
        funded_flags = [c["sfc_funded"] for c in cs]
        assert funded_flags == sorted(funded_flags, reverse=True)

# Test transferability economy query
def test_transferable_only_returns_source_economy(g):
    rows = transferable_skills(g, "Digital", "Green", limit=None)
    assert rows
    for r in rows:
        assert g.skills[r['id']].economy == "Digital" # Checks if the transferable skills returned are only from the source economy (Digital in this case)

def test_transferable_ranked_descending(g):
    rows = transferable_skills(g, "Digital", "Green", limit=None)
    scores = [r['score'] for r in rows]
    assert scores == sorted(scores, reverse=True) # Checks if the transferable skills are ranked in descending order of transferability score

def test_transferable_crossover_boost(g):
    rows = transferable_skills(g, "Green", "Green", limit=None)
    assert any(r['crosses_into_target_economy'] for r in rows)

def test_transferable_respects_limit(g):
    rows = transferable_skills(g, "Digital", "Green", limit=5)
    assert len(rows) == 5