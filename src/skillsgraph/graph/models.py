""" 
This module serves as the data validation and object-relational mapping 
layer for the SkillsFuture dataset. It parses raw JSON database files, 
instantiates strongly typed Pydantic models, and derives graph topology.

Key Responsibilities:
1. Data Modeling: Implements Pydantic schemas for graph nodes (Sectors, SkillTracks, 
   Skills, JobRoles, Courses) and edges (Relationships).
2. Relationship Derivation: Automatically extracts implicit, embedded structural 
   relationships from nested list values (e.g., matching courses to skills).
3. Referential Integrity Analysis: Scans all explicit and derived edges to detect 
   and flag dangling pointers (sources or targets missing definition records).
4. Cross-Reference Sanity Check: Audits explicit edge relationship against derived relationship
   (such as track sector alignments) to catch internal data discrepancies.
5. Topological Verification: Executes Kahn's algorithm (indegree-based sorting) to 
   guarantee that skill prerequisites form a Directed Acyclic Graph (DAG).
"""
from __future__ import annotations


from collections import defaultdict
import json
from enum import Enum
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, field_validator, Field

# Controlled vocabularies for the fields with limited set of values. (It is validated against the JSON data, not the README)
# Enum restricts values to a predefned set of values, while str allows the Enum to behave like a string not an object
class Economy(str, Enum):
    DIGITAL = "Digital"
    CARE = "Care"
    GREEN = "Green"

class Difficulty(str, Enum):
    FOUNDATION = "Foundation"
    INTERMEDIATE = "Intermediate"
    ADVANCED = "Advanced"

class Transferability(str, Enum):
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"

# Uses literal because "Mid-Senior" is not a valid Python identifier, so it cannot be an Enum member
Seniority = Literal["Mid", "Mid-Senior", "Senior"]

# Node Models
class Sector(BaseModel):
    id: str
    name: str
    economy: Economy
    description: str = "" # Default value of an empty string

class SkillTrack(BaseModel):
    id: str
    name: str
    sector_id: str
    description: str = "" # Default value of an empty string

class Skill(BaseModel):
    id: str
    name: str
    track_ids: list[str] = Field(default_factory=list) # Creates a new list for every instance of Skill, preventing shared mutable default value
    difficulty: Difficulty
    economy: Economy
    transferability: Transferability
    sdfe_priority: bool

class JobRole(BaseModel):
    id: str
    name: str
    sector_id: str
    seniority: Seniority
    economy: Economy

class Course(BaseModel):
    id: str
    name: str
    provider: str
    duration_hours: int
    skill_ids: list[str] = Field(default_factory=list)
    difficulty: Difficulty
    sfc_funded: bool

    @field_validator("duration_hours")
    @classmethod
    def positive_hours(cls, v: int) -> int:
        if v <= 0:
            raise ValueError("duration_hours must be a positive integer")
        return v


# Edge Models (The 3 explicit edges has uniform shape, except for note in prerequisite edge)
class Edge(BaseModel):
    source: str
    target: str
    note: str | None = None # Optional field, can be None or a string since not all edges have a note


class Dataset(BaseModel):
    # The validated dataset, with all nodes and edges. Including the derived edges relationships.
    sectors: list[Sector]
    skill_tracks: list[SkillTrack]
    skills: list[Skill]
    job_roles: list[JobRole]
    courses: list[Course]

    sector_has_track: list[Edge]
    track_contains_skill: list[Edge]
    skill_required_by_role: list[Edge]
    skill_prerequisite_of: list[Edge]
    course_teaches_skill: list[Edge]
    role_in_sector: list[Edge]

    # convenience id lookups (STILL NOT SURE WHAT THESE DO, MAYBE NOT NEEDED)
    def _ids(self, items) -> set[str]:
        return {i.id for i in items}

class DatasetValidationError(Exception):
    pass

class DatasetLoader:
    # Loads and validates the dataset from JSON into a `Dataset`
    def __init__(self, path: str | Path):
        self.path = Path(path)

    def load(self) -> Dataset:
        raw = json.loads(self.path.read_text())

        # Create Pydantic models for nodes
        # The ** operator unpacks the dictionary into keyword arguments
        sectors = [Sector(**s) for s in raw["sectors"]]
        skill_tracks = [SkillTrack(**st) for st in raw["skill_tracks"]]
        skills = [Skill(**s) for s in raw["skills"]]
        job_roles = [JobRole(**jr) for jr in raw["job_roles"]]
        courses = [Course(**c) for c in raw["courses"]]

        sector_ids = {s.id for s in sectors}
        track_ids = {t.id for t in skill_tracks}
        skill_ids = {s.id for s in skills}
        role_ids = {r.id for r in job_roles}

        # Explicit edges from JSON
        sector_has_track = [Edge(**e) for e in raw['edges']['sector_has_track']]
        skill_required_by_role = [Edge(**e) for e in raw['edges']['skill_required_by_role']]
        skill_prerequisite_of = [Edge(**e) for e in raw['edges']['skill_prerequisite_of']]

        # Derived embedded edges
        track_contains_skill = [
            Edge(source=tid, target=s.id) for s in skills for tid in s.track_ids
        ]
        course_teaches_skill = [
            Edge(source=c.id, target=sid) for c in courses for sid in c.skill_ids
        ]
        role_in_sector = [
            Edge(source=r.id, target=r.sector_id) for r in job_roles
        ]
        sector_has_track_from_track = [  
            # also derivable from track.sector_id, will cross-check below
            Edge(source=t.sector_id, target=t.id) for t in skill_tracks
        ]

        # Check to see if every source and target matches a corresponding node. Useful for scalability and maintainability in the future.
        errors: list[str] = []

        def check(edges, src_ok, tgt_ok, label):
            for e in edges:
                if e.source not in src_ok:
                    errors.append(f"{label}: dangling source {e.source}")
                if e.target not in tgt_ok:
                    errors.append(f"{label}: dangling target {e.target}")
 
        check(sector_has_track, sector_ids, track_ids, "sector_has_track")
        check(track_contains_skill, track_ids, skill_ids, "track_contains_skill")
        check(skill_required_by_role, skill_ids, role_ids, "skill_required_by_role")
        check(skill_prerequisite_of, skill_ids, skill_ids, "skill_prerequisite_of")
        check(course_teaches_skill, {c.id for c in courses}, skill_ids, "course_teaches_skill")
        check(role_in_sector, role_ids, sector_ids, "role_in_sector")

        # cross-check, because relationship between sector and track is represented both explicitly in edges and implicitly in track.sector_id, they must be consistent with each other.
        # This is a sanity check to catch any discrepancies between the explicit and derived relationships.
        explicit = {(e.source, e.target) for e in sector_has_track}
        derived = {(e.source, e.target) for e in sector_has_track_from_track}
        if explicit != derived:
            only_explicit = explicit - derived
            only_derived = derived - explicit
            if only_explicit:
                errors.append(f"sector_has_track in edges but not in track.sector_id: {only_explicit}")
            if only_derived:
                errors.append(f"track.sector_id implies edges missing from sector_has_track: {only_derived}")

        if errors:
            raise DatasetValidationError(
                f"{len(errors)} integrity error(s):\n  " + "\n  ".join(errors)
            )
        
        # prerequisite graph must be acyclic, because a learning path cannot be cyclical — there must be a well-defined starting point and ending point.
        self._assert_acyclic(skill_prerequisite_of)

        return Dataset(
            sectors=sectors,
            skill_tracks=skill_tracks,
            skills=skills,
            job_roles=job_roles,
            courses=courses,
            sector_has_track=sector_has_track,
            track_contains_skill=track_contains_skill,
            skill_required_by_role=skill_required_by_role,
            skill_prerequisite_of=skill_prerequisite_of,
            course_teaches_skill=course_teaches_skill,
            role_in_sector=role_in_sector,
        )
    
    # A method that checks whether the prerequisite path forms a valid learning path.
    @staticmethod
    def _assert_acyclic(prereq_edges: list[Edge]) -> None:
        adj: dict[str, list[str]] = defaultdict(list) # What can I reach from here? (source -> list of targets)
        indeg: dict[str, int] = defaultdict(int) # How many prereqs do I have? (target -> count of sources)
        nodes: set[str] = set() # All nodes that appear in the prereq graph
        
        # Fill the adjacency list and indegree count based on the edges. While also keeping track of all unique nodes.
        for e in prereq_edges:
            adj[e.source].append(e.target)
            indeg[e.target] += 1
            nodes.update((e.source, e.target))
        queue = [n for n in nodes if indeg[n] == 0] # Starting point -> Finding skills with no prereqs
        # Creates a learning path by repeatedly taking skills with no remaining prereqs, and "removing" them from the graph by decrementing the indegree of their dependent skills
        visited = 0
        while queue:
            n = queue.pop()
            visited += 1
            for m in adj[n]:
                indeg[m] -= 1
                if indeg[m] == 0:
                    queue.append(m)
        # If there are no skill with 0 prerequisites, means there is a cycle in the graph, and the learning path is not valid. If visited count does not equal total nodes, means there are nodes that are part of a cycle and were never visited.
        if visited != len(nodes):
            raise DatasetValidationError(
                "PREREQUISITE_OF graph contains a cycle — Learning Path topo sort would not terminate"
            )