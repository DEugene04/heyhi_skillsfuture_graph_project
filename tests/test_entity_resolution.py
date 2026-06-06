"""
This module contains the unit tests for verifying the fuzzy text matching and 
entity resolution capabilities of the conversational pipeline. It validates 
exact matches, case insensitivity, ambiguity limits, and unmatched queries.

Verifications Covered:
- test_exact_role_matches()      - Validates perfect text matches for role names.
- test_case_insensitive_match()   - Ensures mixed capitalization maps cleanly.
- test_partial_skill_name_matches() - Asserts partial strings resolve to exact IDs.
- test_ambiguous_name_does_not_guess() - Verifies close ties trigger the "ambiguous" state.
- test_handling_notfound_role()   - Ensures basement-tier inputs trigger "not_found".
- test_resolve_skills_splits_matched_and_unresolved() - Validates batch-processing 
  and unresolved tracking.
"""

from __future__ import annotations

from skillsgraph.nl.entity_resolution import resolve_role, resolve_skills, resolve_skill
from skillsgraph.queries.queries import GraphData
from skillsgraph.graph.models import DatasetLoader

import pytest

from skillsgraph.config import DATASET_PATH

DATA = DATASET_PATH

@pytest.fixture(scope="module")
def g() -> GraphData:
    return GraphData.from_dataset(DatasetLoader(DATA).load())

def test_exact_role_matches(g):
    r = resolve_role(g, "Data Scientist")
    assert r.status == "matched" and r.matched_id == "ROL-01"

def test_case_insensitive_match(g):
    r = resolve_role(g, "data scieNtiSt")
    assert r.status == "matched" and r.matched_id == "ROL-01"

def test_partial_skill_name_matches(g):
    # BISA PAKE yang resolve_skills kah
    r = resolve_skill(g, "cloud")
    assert r.status == "matched" and r.matched_id == "SKL-21"

def test_ambiguous_name_does_not_guess(g):
    r = resolve_role(g, "analyst")
    assert r.status == "ambiguous"
    assert r.matched_id is None
    assert len(r.candidates) >= 2

def test_handling_notfound_role(g):
    r = resolve_role(g, "nonsense")
    assert r.status == "not_found"
    assert r.matched_id is None

def test_resolve_skills_splits_matched_and_unresolved(g):
    matched, unresolved = resolve_skills(g, ["python", "sql", "zzzzSleeping"])
    assert "SKL-01" in matched
    assert "SKL-03" in matched
    assert any(u.query == "zzzzSleeping" for u in unresolved)