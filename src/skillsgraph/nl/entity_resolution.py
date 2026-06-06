"""
This module handles entity resolution for the SkillsFuture dataset. It maps 
unstructured, imperfect natural language strings typed by users to exact 
Skill or JobRole entity records in the knowledge graph.

Key Responsibilities:
1. Uses `rapidfuzz` (Token Set Ratio scoring) to handle artial, misspelled, out-of-order, or incomplete text queries.
2. Automates matching logic based on 
   configured confidence bounds:
   - Auto-Accept Mode: Automatic match if above threshold and clear runner-up separation.
   - Ambiguous Mode  : Captures partial candidates for manual review/user selection.
   - Drop Mode       : Discards variations falling below basement confidence bounds.
"""
from __future__ import annotations

from dataclasses import dataclass

from rapidfuzz import process, fuzz, utils

# Above this score we can consider it as a candidate
ACCEPT_THRESHOLD = 85

# Between ambiguous and accept we return candidates to users instead of guessing
AMBIGUOUS_THRESHOLD = 55

# The top match must beat the runner up by at least this margin to be auto-accepted, otherwise we return candidates to users
TIE_MARGIN = 10

@dataclass
class Resolution:
    query:str
    matched_id:str | None
    matched_name:str | None
    score:float
    status: str
    candidates: list[dict]

# Function that matched the user's query to possible choices from the database
def _resolve(query: str, choices: dict[str, str]) -> Resolution:
    if not query or not choices:
        return Resolution(query, None, None, 0.0, "no_match", [])
    
    # Will return a list of name, score and id for the top 5 matches
    # Use token_set_ratio because user's input are often partial and out of order
    results = process.extract(query, choices, scorer=fuzz.token_set_ratio, processor=utils.default_process, limit=5)

    ranked = [{"id": rid, "name": name, "score": score} for name, score, rid in results]
    best = ranked[0]

    if best["score"] >= ACCEPT_THRESHOLD:
        second = ranked[1]['score'] if len(ranked) > 1 else 0.0
        if best['score'] - second >= TIE_MARGIN:
            return Resolution(query, best['id'], best['name'], best['score'], 'matched', ranked)
        return Resolution(query, None, None, best['score'], "ambiguous", ranked)
    
    if best['score'] >= AMBIGUOUS_THRESHOLD:
        return Resolution(query, None, None, best['score'], 'ambiguous', ranked)
    return Resolution(query, None, None, best['score'], 'not_found', ranked)

# Use the resolve function to find matching roles from user's query
def resolve_role(g, name:str) -> Resolution:
    return _resolve(name, dict(g.roles))

# Use the resolve function to find matching skill from user's query (Single skill)
def resolve_skill(g, name: str) -> Resolution:
    return _resolve(name, {sid: s.name for sid, s in g.skills.items()})

# Use the resolve function to find matching multiple skills from user's query (loop single skill function)
def resolve_skills(g, names: list[str]) -> tuple[list[str], list[Resolution]]:
    matched_ids: list[str] = []
    unresolved: list[Resolution] = []
    for n in names:
        r = resolve_skill(g, n)
        if r.status == "matched":
            matched_ids.append(r.matched_id)
        else:
            unresolved.append(r)
    return matched_ids, unresolved