"""
This module defines the structural blueprint, entity constraints, and index 
configurations for the SkillsFuture Skill & Competency Graph. It acts as a 
declarative reference layer utilized by the data ingestion pipeline to enforce 
database integrity.

Node labels: Sector, SkillTrack, Skill, JobRole, Course

Relationship types (all five required by the brief, plus one derived helper)
(Sector)    -[:HAS_TRACK]->      (SkillTrack)      required
(SkillTrack)-[:CONTAINS_SKILL]-> (Skill)           required (derived from track_ids)
(Skill)     -[:REQUIRED_BY]->    (JobRole)         required
(Skill)     -[:PREREQUISITE_OF]->(Skill)  {note}   required (should be acyclic)
(Course)    -[:TEACHES]->        (Skill)           required (derived from skill_ids)
(JobRole)   -[:IN_SECTOR]->      (Sector)          extra (from sector_id; aids sector queries)
"""
from __future__ import annotations

NODE_LABELS = ["Sector", "SkillTrack", "Skill", "JobRole", "Course"]

# Ensures that every id is unique within its label, so we can use it as an identifier for the graph relationships.
CONSTRAINTS = [
    f"CREATE CONSTRAINT {label.lower()}_id IF NOT EXISTS "
    f"FOR (n:{label}) REQUIRE n.id IS UNIQUE"
    for label in NODE_LABELS
]

# Property indexes for the fields we filter/sort on most in queries.
# Done for scalability, even though not strictly needed for the small dataset in this assignment.
INDEXES = [
    "CREATE INDEX skill_name IF NOT EXISTS FOR (s:Skill) ON (s.name)",
    "CREATE INDEX role_name IF NOT EXISTS FOR (r:JobRole) ON (r.name)",
    "CREATE INDEX skill_economy IF NOT EXISTS FOR (s:Skill) ON (s.economy)",
]

# Maps each Dataset edge attribute -> (start label, REL_TYPE, end label).
# Used by the ingestion pipeline so edge writing is declarative, not hand-rolled.
EDGE_SPEC = {
    "sector_has_track":       ("Sector",     "HAS_TRACK",       "SkillTrack"),
    "track_contains_skill":   ("SkillTrack", "CONTAINS_SKILL",  "Skill"),
    "skill_required_by_role": ("Skill",      "REQUIRED_BY",     "JobRole"),
    "skill_prerequisite_of":  ("Skill",      "PREREQUISITE_OF", "Skill"),
    "course_teaches_skill":   ("Course",     "TEACHES",         "Skill"),
    "role_in_sector":         ("JobRole",    "IN_SECTOR",       "Sector"),
}
