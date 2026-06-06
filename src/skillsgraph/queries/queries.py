"""
This module contains the query computations and graph logic for learning path 
generation, gap analysis, and cross-economy transferability.

Design:
1. In-Memory Graph Snapshots: Computations execute against `GraphData`, a read-only 
   representation containing nodes and relationships. This avoids hitting Neo4j 
   repeatedly during recursive traversal loops.
2. Dual Data Sources:
   - `from_neo4j(conn)` : For production API environments.
   - `from_dataset(ds)` : For deterministic mock testing environments (runs test suites 
                          without databases).
3. Pure Python Algorithms: Pathfinding and topological sorting logic stay isolated 
   from Cypher/persistence layers, making the code testable and easy to maintain.

Primary Algorithmic Engines:
- _needed_skills()     - Recursively extracts required skills (including deep prerequisites).
- _topo_order()        - Runs Kahn's topological sort with strategy-driven sorting.
- learning_path()      - Formulates custom-ordered roadmaps for job roles.
- gap_analysis()       - Tallies direct skill deltas, scoring skills based on how blocking they are.
- transferable_skills() - Gauges how skills cross from a source economy to a target economy.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

# ---- difficulty ordering, used for the "foundation_first" strategy ----
_DIFF_RANK = {"Foundation": 0, "Intermediate": 1, "Advanced": 2}


# Creating the graph data structure that the queries will operate on, built from either the Neo4j database (for production) or directly from the dataset (for testing) 
@dataclass
class SkillInfo:
    id: str
    name: str
    difficulty: str
    sdfe_priority: bool
    economy: str
    transferability:str

@dataclass
class CourseInfo:
    id: str
    name: str
    provider: str
    duration_hours: int
    sfc_funded: bool

@dataclass
class GraphData:
    skills: dict[str, SkillInfo] = field(default_factory=dict)
    roles: dict[str, str] = field(default_factory=dict)            
    required_by: dict[str, set[str]] = field(default_factory=dict)  
    prereqs: dict[str, set[str]] = field(default_factory=dict)      
    courses: dict[str, CourseInfo] = field(default_factory=dict)
    course_teaches: dict[str, set[str]] = field(default_factory=dict)
    role_economy: dict[str, str] = field(default_factory=dict)

    # Build the GraphData from the validated dataset (JSON) directly, use for testing
    @classmethod
    def from_dataset(cls, ds) -> "GraphData":
        g = cls() # Make a new graph data object
        # For each node, create the corresponding needed properties under its "id" in the graph data.
        for s in ds.skills:
            g.skills[s.id] = SkillInfo(s.id, s.name, s.difficulty.value, s.sdfe_priority, s.economy.value, s.transferability.value)
        for r in ds.job_roles:
            g.roles[r.id] = r.name
            g.role_economy[r.id] = r.economy.value
        for c in ds.courses:
            g.courses[c.id] = CourseInfo(c.id, c.name, c.provider, c.duration_hours, c.sfc_funded)
        
        # For each relationship, set the source and target inside the GraphData
        for e in ds.skill_required_by_role:
            g.required_by.setdefault(e.target, set()).add(e.source)
        for e in ds.skill_prerequisite_of:
            g.prereqs.setdefault(e.target, set()).add(e.source)
        for e in ds.course_teaches_skill:
            g.course_teaches.setdefault(e.target, set()).add(e.source)
        return g

    # Build the GraphData from the live Neo4j database, use for production
    @classmethod
    def from_neo4j(cls, conn) -> "GraphData":
        g = cls() # Make a new graph data object
        # For each node, create the corresponding needed properties under its "id" in the graph data.
        for row in conn.run("MATCH (s:Skill) RETURN s.id AS id, s.name AS name, "
                            "s.difficulty AS difficulty, s.sdfe_priority AS sdfe, s.economy AS economy, s.transferability AS transferability"):
            g.skills[row["id"]] = SkillInfo(row["id"], row["name"], row["difficulty"],
                                            bool(row["sdfe"]), row["economy"], row["transferability"])
        for row in conn.run("MATCH (r:JobRole) RETURN r.id AS id, r.name AS name"):
            g.roles[row["id"]] = row["name"]
        for row in conn.run("MATCH (c:Course) RETURN c.id AS id, c.name AS name, c.provider AS provider, "
                            "c.duration_hours AS hours, c.sfc_funded AS funded"):
            g.courses[row["id"]] = CourseInfo(row["id"], row["name"], row["provider"],
                                              int(row["hours"]), bool(row["funded"]))
        
        # For each relationship, set the source and target inside the GraphData
        for row in conn.run("MATCH (s:Skill)-[:REQUIRED_BY]->(r:JobRole) "
                            "RETURN r.id AS role, collect(s.id) AS skills"):
            g.required_by[row["role"]] = set(row["skills"])
        for row in conn.run("MATCH (a:Skill)-[:PREREQUISITE_OF]->(b:Skill) "
                            "RETURN b.id AS skill, collect(a.id) AS prereqs"):
            g.prereqs[row["skill"]] = set(row["prereqs"])
        for row in conn.run("MATCH (c:Course)-[:TEACHES]->(s:Skill) "
                            "RETURN s.id AS skill, collect(c.id) AS courses"):
            g.course_teaches[row["skill"]] = set(row["courses"])
        return g


class UnknownRoleError(KeyError):
    pass

# A function that computes the full set of needed skills (including prerequisites) to reach the target role, given the current skills of the learner.
def _needed_skills(g: GraphData, current: set[str], target_role: str) -> set[str]:
    if target_role not in g.required_by: # If the target role is not in the graph data, it means it's an unknown role, so we raise an error
        raise UnknownRoleError(target_role)
    needed: set[str] = set() # Use set() so there is no duplicate skill
    stack = [s for s in g.required_by[target_role] if s not in current] # Find all the skills that are directly required by the target role but not in the current skills
    while stack:
        s = stack.pop()
        if s in needed or s in current:
            continue
        needed.add(s)
        for p in g.prereqs.get(s, ()):
            if p not in current:
                stack.append(p)
    return needed


def _topo_order(g: GraphData, skill_ids: set[str], strategy: str) -> list[str]:
    """Kahn's algorithm over the prerequisite edges *within* `skill_ids`, with a
    strategy-driven tie-break among skills that are simultaneously ready."""
    # restrict prereq edges to the subgraph of skills we care about
    indeg: dict[str, int] = {s: 0 for s in skill_ids}
    children: dict[str, list[str]] = defaultdict(list)
    for s in skill_ids:
        for p in g.prereqs.get(s, ()):
            if p in skill_ids:               # p -> s edge within the set
                indeg[s] += 1
                children[p].append(s)

    # Sort the ready skills based on the strategy:
    # - "default": stable, deterministic order (by skill id)
    # - "foundation_first": easier skills first, then SDFE priority, then by name
    # - "priority_first": SDFE priority first, then easier skills, then
    def sort_key(sid: str):
        info = g.skills.get(sid)
        diff = _DIFF_RANK.get(info.difficulty, 1) if info else 1
        sdfe = info.sdfe_priority if info else False
        name = info.name if info else sid
        # Use "not sdfe" because Python sorts False before True.
        if strategy == "foundation_first":
            return (diff, not sdfe, name)
        if strategy == "priority_first":
            return (not sdfe, diff, name)
        return (name,)

    ready = sorted([s for s in skill_ids if indeg[s] == 0], key=sort_key)
    order: list[str] = []
    while ready:
        n = ready.pop(0)
        order.append(n)
        newly = []
        for c in children[n]:
            indeg[c] -= 1
            if indeg[c] == 0:
                newly.append(c)
        if newly:
            ready = sorted(ready + newly, key=sort_key) # re-sort the newly ready skills based on the strategy
    return order


# Transform ordered skill in form of id into the output format with skill name, difficulty, whether it's directly required by the role, 
# and the reason for why it's needed (directly required or prerequisite for a required skill)
def learning_path(g: GraphData, current_skills, target_role: str, strategy: str = "default") -> list[dict]:
    current = set(current_skills) # Change to set to remove duplicates
    needed = _needed_skills(g, current, target_role)
    ordered = _topo_order(g, needed, strategy)
    required_set = g.required_by.get(target_role, set())
    out = []
    for sid in ordered:
        info = g.skills.get(sid)
        out.append({
            "id": sid,
            "name": info.name if info else sid,
            "difficulty": info.difficulty if info else None,
            "sdfe_priority": info.sdfe_priority if info else False,
            "directly_required": sid in required_set,
            "reason": "Required by the target role" if sid in required_set
                      else "Prerequisite for a required skill",
        })
    return out


# Still on hold for requirement check
def gap_analysis(g: GraphData, current_skills, target_role: str) -> list[dict]:
    """Missing skills the role directly requires, ranked by a DERIVED priority,
    each with suggested courses.

    Priority is derived (the dataset has no Core/Supporting `importance` field):
        score = (2 if SDFE priority) + (number of other gap skills that depend
                on this one, i.e. how foundational/blocking it is)
    Ties broken by difficulty (Foundation first, since those unblock more).
    """
    current = set(current_skills)
    if target_role not in g.required_by:
        raise UnknownRoleError(target_role)
    gaps = {s for s in g.required_by[target_role] if s not in current}

    # fan-out: how many OTHER gap skills list this skill as a (direct) prerequisite
    fan_out = {s: 0 for s in gaps}
    for s in gaps:
        for p in g.prereqs.get(s, ()):
            if p in gaps:
                fan_out[p] += 1

    ranked = []
    for sid in gaps:
        info = g.skills.get(sid)
        sdfe = info.sdfe_priority if info else False
        score = (2 if sdfe else 0) + fan_out.get(sid, 0)
        reasons = []
        if sdfe:
            reasons.append("SDFE priority skill")
        if fan_out.get(sid, 0):
            reasons.append(f"unlocks {fan_out[sid]} other required skill(s)")
        if not reasons:
            reasons.append("required by the role")
        # courses that teach this skill, SFC-funded and shorter first
        course_ids = g.course_teaches.get(sid, set())
        course_list = sorted(
            (g.courses[c] for c in course_ids if c in g.courses),
            key=lambda c: (not c.sfc_funded, c.duration_hours),
        )
        ranked.append({
            "id": sid,
            "name": info.name if info else sid,
            "difficulty": info.difficulty if info else None,
            "priority_score": score,
            "reasons": reasons,
            "courses": [
                {"id": c.id, "name": c.name, "provider": c.provider,
                 "duration_hours": c.duration_hours, "sfc_funded": c.sfc_funded}
                for c in course_list
            ],
        })
    ranked.sort(key=lambda r: (-r["priority_score"], _DIFF_RANK.get(r["difficulty"], 1), r["name"]))
    return ranked

# Query for cross-economy transferability
_TRANSFER_RANK = {"High": 3, "Medium": 2, "Low": 1}

def transferable_skills(g: GraphData, source_economy: str, target_economy:str, limit: int | None = 10) -> list[dict]:
    # Skills demanded by roles in the targeted economy
    skills_in_target: set[str] = set()
    for role_id, economy in g.role_economy.items():
        if economy == target_economy:
            skills_in_target.update(g.required_by.get(role_id, set()))

    ranked = []
    # Loop through each skills and only consider those needed in the source economy, then rank them by transferability and whether they are directly demanded in the target economy
    for s in g.skills.values():
        if s.economy != source_economy:
            continue
        crosses = s.id in skills_in_target
        score = _TRANSFER_RANK.get(s.transferability, 0) + (1 if crosses else 0)
        reasons = [f"{s.transferability} transferability"]
        if crosses:
            reasons.append("Directly demanded in the target economy")
        ranked.append({
            "id": s.id,
            "name": s.name,
            "difficulty": s.difficulty,
            "transferability": s.transferability,
            "crosses_into_target_economy": crosses,
            "score": score,
            "reasons": reasons,
        })
    # Sort by score (higher first),  then name
    ranked.sort(key=lambda r: (-r["score"], r["name"]))
    return ranked if limit is None else ranked[:limit]