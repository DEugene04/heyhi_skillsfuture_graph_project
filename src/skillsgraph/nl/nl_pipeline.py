"""
This module acts as a pipeline that handles incoming natural language 
user queries about skills, career roadmaps, and cross-economy transferability.

The chatbot lifecycle executes across three distinct stages:
1. Intent Classification & Named Entity Recognition: Utilizes an LLM 
   structured prompt to interpret user intent.
2. Dispatches extracted tokens to entity resolution wrappers and invokes targeted 
   underlying database graph algorithm scripts (e.g., gap analysis or learning path calculations).
3. Conversational Synthesis: Feeds the compiled graph database query results 
   back into a fine-tuned, contextual persona prompt ("SkillsFuture Career Advisor") 
   to output natural, supportive, and specific counseling prose.

Primary Entry Points:
- run()             - Orchestrates the absolute start-to-finish parsing, execution, and synthesis.
- parse_intent()    - Iscretely handles raw user input classification via the system prompt.
- format_response() - Wraps graph-structured results into a human-friendly narrative.
"""
from __future__ import annotations

import json
import re
from typing import Callable
 
from skillsgraph.nl.entity_resolution import resolve_role, resolve_skills
from skillsgraph.queries.queries import (
    GraphData,
    UnknownRoleError,
    gap_analysis,
    learning_path,
    transferable_skills,
)

# Prompting the system's task and role
_INTENT_SYSTEM = """\
You are a parser for a skills-graph query system. Your ONLY job is to extract
structured parameters from a user's question. You do NOT answer the question;
you classify it and extract entities.
 
Return ONLY valid JSON — no prose, no markdown, no code fences. Use exactly
this schema:
 
{
  "intent": "skills_for_role" | "fastest_path" | "transferability",
  "target_role": "<role name or null>",
  "current_skills": ["<skill name>", ...],
  "source_economy": "Digital" | "Care" | "Green" | null,
  "target_economy": "Digital" | "Care" | "Green" | null
}
 
Intent rules:
- skills_for_role  : user asks what skills a role requires, with NO current skills stated.
                     Example: "What skills do I need to become a Data Scientist?"
- fastest_path     : user has current skills AND asks for the fastest path to a role.
                     OR explicity mentions that they no skills and want the fastest/quickest path.
                     NOTE: Everytime the user asks about duration, fastest path, fastest time. Always fallback to
                     FASTEST PATH intent.
                     Example: "I know Python and SQL. What is the fastest path to AI Engineer?"
- transferability  : user asks which skills from one economy transfer to another.
                     Example: "Which Digital skills are most transferable to Green?"
 
If a field is not mentioned, set it to null or [].
"Expand abbreviations where needed (e.g. 'ML' -> 'Machine Learning'), "
"but otherwise preserve skill names EXACTLY as the user stated them — "
"do not paraphrase or substitute synonyms (e.g. keep 'Data Analytics', "
"not 'Data Analysis').
"""

# A function to take user's prompt and ask the LLM to figure out their intent and return a clean Python dictionary
def parse_intent(question: str, llm: Callable = None) -> dict:
    # Allows for injecting fake llm for testing the JSON parsing and cleaning logic
    if llm is None:
        from skillsgraph.nl.llm_client import call_llm as llm

    raw = llm([
        {"role": "system", "content": _INTENT_SYSTEM},
        {"role": "user", "content": question},
    ], temperature=0.0)
    
    # Removes the ``` and only return the JSON
    cleaned = re.sub(r"```(?:json)?|```", "", raw).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM did not return valid JSON. \n Raw output: {raw}") from exc
    
# A function that provides the route of success and errors for the LLM's response
def _resolve_role_or_error(g: GraphData, raw_name: str | None) -> tuple[str | None, str | None]:
    if not raw_name:
        return None, "I could not identify a target role in your message. Could you be more specific?"
    r = resolve_role(g, raw_name)
    if r.status == "matched":
        return r.matched_id, None
    if r.status == "ambiguous":
        options = ", ".join(c["name"] for c in r.candidates[:4])
        return None, f'"{raw_name}" matches several roles: {options}. Which did you mean?'
    return None, f'I could not find a role matching "{raw_name}".'

def _run_query(g: GraphData, intent: dict) -> dict:
    name = intent.get("intent")
    if name == "skills_for_role":
        role_id, err = _resolve_role_or_error(g, intent.get("target_role"))
        if err:
            return {"error": err}
        path = learning_path(g, [], role_id)
        return {"intent": name, "role_id": role_id,
                "role_name": g.roles[role_id], "path": path}
        
    if name == "fastest_path":
        role_id, err = _resolve_role_or_error(g, intent.get("target_role"))
        if err:
            return {"error": err}
        raw_skills = intent.get("current_skills") or []
        matched, unresolved = resolve_skills(g, raw_skills)
        gaps = gap_analysis(g, matched, role_id)
        return {"intent": name, 
                "role_id": role_id, 
                "role_name": g.roles[role_id],
                "current_skill_ids": matched,
                "unresolved_skills": [u.query for u in unresolved],
                "gaps": gaps,
                "note": ("Gaps are ranked by priority. Within each gap, courses are ordered.")
                }
    
    if name == "transferability":
        source = (intent.get("source_economy") or "").strip()
        target = (intent.get("target_economy") or "").strip()
        valid = {"Digital", "Care", "Green"}
        if source not in valid or target not in valid:
            return {"error": f'Please specify valid economies ({", ".join(sorted(valid))}).'}
        rows = transferable_skills(g, source, target)
        return {"intent": name, "source_economy": source,
                "target_economy": target, "skills": rows}
    
    return {"error": f'I did not understand the intent "{name}" Try asking about skills for a role, a learning path, or cross-economy transferability.'}
    

# Response Formating
_FORMAT_RESPONSE = """\
You are a friendly, knowledgeable careers advisor for Singapore's SkillsFuture
programme. You receive structured data from a skills graph and write a clear,
helpful, encouraging response tailored to the user's situation.
 
Rules:
- Base your answer ONLY on the data provided. Do not invent skills, roles,
  courses, or facts not present in the data.
- Be specific: name the actual skills and courses from the data.
- Be concise but warm — 150-250 words is ideal.
- If there is an "unresolved_skills" list, gently note those skills were not
  found and the user may want to check the spelling.
- Format as readable prose, not bullet lists.
- If the intent is "fastest_path" (fastest path query): the user wants the
  quickest route. Highlight the shortest-duration courses from the data. Total
  up the hours where possible to give a concrete time estimate.
- If the intent is "skills_for_role" (skills overview): the user wants to
  understand what the role requires. Present the skills in the learning order
  the data provides without over-emphasising courses. If the skills are prerequisites
  explicitly mention it so that the user knows that some skills are essential in unlocking
  others. IMPORTANT: If the user wrote a skill outside of the skills required for the targeted role, explicitly 
  mention that that skill is not needed/ essential for the targeted role. Example: Data Analytics is not
  skill is not essential for becoming an AI Engineer.
- If the intent is "transferability": the user wants to know which skills are 
  highly transferable between economies. Present the skills and tell the user
  to which economies is this skill transferable to.
- Never mention the score to the user, it's something for you to decide whether its
  low, medium or high. The user wouldn't understand what score 3 or 5 means and it would
  confuse them.
"""

# Function to convert structured query results into natural language for users
def format_response(question: str, query_result:dict, llm:Callable = None) -> str:
    if llm is None:
        from skillsgraph.nl.llm_client import call_llm as llm

    prompt = (
        f"User question: {question}\n\n"
        f"Data from the skills graph:\n{json.dumps(query_result, indent=2)}"
    )
    
    return llm([
        {"role": "system", "content": _FORMAT_RESPONSE},
        {"role": "user", "content": prompt},
    ], temperature=0.3)

# Function that serves as the entire chatbot pipeline
def run(question: str, g:GraphData, llm: Callable = None) -> str:
    # Part 1 (Parsing)
    try:
        intent = parse_intent(question, llm=llm)
    except ValueError as exc:
        return f"Sorry, I had trouble understanding that question. ({exc})"
    
    # Part 2 (Resolving entities)
    result = _run_query(g, intent)

    if "error" in result:
        return result["error"]
    
    # Part 3 (Format the structured response as a natural language)
    try:
        return format_response(question, result, llm=llm)
    except Exception as exc:
        return (
            "I found the answer but had trouble formatting it. "
            f"Raw result: {json.dumps(result, indent=2)}"
        )