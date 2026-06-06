"""
This module contains offline unit tests designed to validate the schema, structural 
rules, and relational consistency of the SkillsFuture JSON dataset. 

Verifications Covered:
- test_node_counts()                 - Asserts node definitions match expected census figures.
- test_explicit_edge_counts()        - Validates explicit edge relationship counts.
- test_derived_edges_nonempty()      - Checks derived and implicit embedded mappings.
- test_no_dangling_references()      - Scans for relational integrity (missing source/target pointers).
- test_prerequisite_graph_is_acyclic() - Verifies that the dataset contains no loops.
- test_cycle_is_rejected()           - Validates that custom cycles fail parsing.
- test_invalid_enum_is_rejected()    - Ensures unauthorized vocabulary terms fail Pydantic parsing.
- test_negative_duration_is_rejected() - Asserts duration values must be positive integers.
"""
from __future__ import annotations

import pytest

from skillsgraph.graph.models import (
    Course,
    Dataset,
    DatasetLoader,
    DatasetValidationError,
    Edge,
)
from skillsgraph.config import DATASET_PATH


DATA = DATASET_PATH


@pytest.fixture(scope="module")
def ds() -> Dataset:
    return DatasetLoader(DATA).load()


def test_node_counts(ds: Dataset) -> None:
    assert len(ds.sectors) == 8
    assert len(ds.skill_tracks) == 12
    assert len(ds.skills) == 52
    assert len(ds.job_roles) == 18
    assert len(ds.courses) == 30


def test_explicit_edge_counts(ds: Dataset) -> None:
    assert len(ds.sector_has_track) == 12
    assert len(ds.skill_required_by_role) == 74
    assert len(ds.skill_prerequisite_of) == 30


def test_derived_edges_nonempty(ds: Dataset) -> None:
    # every skill belongs to >=1 track, every course teaches >=1 skill
    assert len(ds.track_contains_skill) >= len(ds.skills)
    assert len(ds.course_teaches_skill) >= len(ds.courses)
    assert len(ds.role_in_sector) == len(ds.job_roles)


def test_no_dangling_references(ds: Dataset) -> None:
    skill_ids = {s.id for s in ds.skills}
    role_ids = {r.id for r in ds.job_roles}
    for e in ds.skill_required_by_role:
        assert e.source in skill_ids and e.target in role_ids
    for e in ds.skill_prerequisite_of:
        assert e.source in skill_ids and e.target in skill_ids


def test_prerequisite_graph_is_acyclic(ds: Dataset) -> None:
    # If load() succeeded, the DAG check already passed. Re-assert explicitly.
    DatasetLoader._assert_acyclic(ds.skill_prerequisite_of)


def test_cycle_is_rejected() -> None:
    bad = [Edge(source="A", target="B"), Edge(source="B", target="A")]
    with pytest.raises(DatasetValidationError, match="cycle"):
        DatasetLoader._assert_acyclic(bad)


def test_invalid_enum_is_rejected() -> None:
    with pytest.raises(Exception):
        Course(
            id="X", name="bad", provider="p", duration_hours=10,
            skill_ids=[], difficulty="Expert", sfc_funded=True,  # Expert not allowed
        )


def test_negative_duration_is_rejected() -> None:
    with pytest.raises(Exception):
        Course(
            id="X", name="bad", provider="p", duration_hours=-5,
            skill_ids=[], difficulty="Foundation", sfc_funded=True,
        )
