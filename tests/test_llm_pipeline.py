"""
This module contains the integration and unit tests for validating the 
conversational natural language (NL) chatbot pipeline (`nl_pipeline.py`).

Verifications Covered:
- test_parse_intent_skills_for_role() - Validates classification of roles query requests.
- test_parse_intent_fastest_path()    - Asserts extraction of current skills and target roles.
- test_parse_intent_transferability() - Verifies parsing of source and target economy tokens.
- test_full_pipeline_skills_for_role() - Asserts full run success on raw skill search questions.
- test_full_pipeline_fastest_path()    - Validates execution of customized gap analytics routes.
- test_fastest_path_result_contains_gaps_not_path() - Ensures fastest path questions route 
  to gap analyses instead of direct learning paths.
- test_full_pipeline_transferability() - Asserts execution of cross-economy queries.
- test_unknown_role()                 - Verifies that unresolved roles return clean warnings.
- test_invalid_economy_returns_helpful_error() - Validates validation checks for economy terms.
- test_bad_llm_json_is_handled_gracefully()    - Ensures the parser handles broken JSON gracefully.
"""

from __future__ import annotations

import json
 
import pytest
 
from skillsgraph.graph.models import DatasetLoader
from skillsgraph.queries.queries import GraphData
from skillsgraph.nl.nl_pipeline import parse_intent, run
from skillsgraph.config import DATASET_PATH

DATA = DATASET_PATH
 
 
@pytest.fixture(scope="module")
def g() -> GraphData:
    return GraphData.from_dataset(DatasetLoader(DATA).load())

# Function for testing the whole pipeline without using LLM tokens
def _parse_fake(intent_json: dict):
    calls = []
    def fake(messages, temperature=0.0):
        calls.append(messages)
        # first call = intent parse (system prompt contains "Return ONLY valid JSON")
        if any("Return ONLY valid JSON" in m.get("content", "") for m in messages):
            return json.dumps(intent_json)
        # second call = formatting — return a simple stand-in
        return "Here is your answer based on the graph data."
    fake.calls = calls
    return fake

def test_parse_intent_skills_for_role(g):
    fake = _parse_fake({"intent": "skills_for_role",
                        "target_role": "Data Scientist",
                        "current_skills": [],
                        "source_economy": None,
                        "target_economy": None})
    result = parse_intent("What skills do I need to become a Data Scientist", llm=fake)
    assert result["intent"] == "skills_for_role"
    assert result["target_role"] == "Data Scientist"

def test_parse_intent_fastest_path(g):
    fake = _parse_fake({"intent": "fastest_path", "target_role": "AI / Machine Learning Engineer",
                        "current_skills": ["Python Programming", "SQL"],
                        "source_economy": None, "target_economy": None}
                        )
    result = parse_intent("I know Python and SQL. What's the fastest path to becoming an AI engineer", llm=fake)
    assert result["intent"] == "fastest_path"
    assert "Python Programming" in result["current_skills"]

def test_parse_intent_transferability(g):
    fake = _parse_fake({"intent": "transferability", "target_role": None,
                        "current_skills": [], "source_economy": "Digital",
                        "target_economy": "Green"}
                        )
    result = parse_intent("Which digital skills are most transferable to Green?", llm=fake)
    assert result["intent"] == "transferability"
    assert result["source_economy"] == "Digital"
    assert result["target_economy"] == "Green"

# Test to test full pipelines
def test_full_pipeline_skills_for_role(g):
    fake = _parse_fake({"intent": "skills_for_role", 
                        "target_role": "Data Scientist",
                        "current_skills": [], "source_economy": None, 
                        "target_economy": None
                        })
    result = run("What skills do I need to become a Data Scientist?", g, llm=fake)
    assert isinstance(result, str) and len(result) > 0
    assert "answer" in result.lower() or "graph" in result.lower()

def test_full_pipeline_fastest_path(g):
    fake = _parse_fake({"intent": "fastest_path",
                        "target_role": "Data Scientist",
                        "current_skills": ["Python Programming", "Data Analytics"],
                        "source_economy": None, "target_economy": None
                        })
    result = run("I know Python and Data Analytics. Fastest path to Data Scientist?", g, llm=fake)
    assert isinstance(result, str) and len(result) > 0

# Testing whether the run query returns the gaps key not the path
def test_fastest_path_result_contains_gaps_not_path(g):
    from skillsgraph.nl.nl_pipeline import _run_query
    intent = {"intent": "fastest_path", "target_role": "Data Scientist",
              "current_skills": ["Python Programming"], "source_economy": None,
              "target_economy": None}
    result = _run_query(g, intent)
    assert "gaps" in result, "fastest_path intent must dispatch to gap_analysis (key: 'gaps')"
    assert "path" not in result, "fastest_path intent must NOT dispatch to learning_path (key: 'path')"

def test_full_pipeline_transferability(g):
    fake = _parse_fake({"intent": "transferability", "target_role": None,
                        "current_skills": [], "source_economy": "Digital",
                        "target_economy": "Green"
                        })
    result = run("Which Digital skills transfer to Green?", g, llm=fake)
    assert isinstance(result, str) and len(result) > 0

def test_unknown_role(g):
    fake = _parse_fake({"intent": "skills_for_role",
                        "target_role": "Badminton Player",
                        "current_skills": [], "source_economy": None, "target_economy": None})
    answer = run("What skills do I need to become a professional badminton player?", g, llm=fake)
    # should get an error response, not crash, and not call the format LLM
    assert isinstance(answer, str)
    assert any(word in answer.lower() for word in ["could not", "find", "match"])

def test_invalid_economy_returns_helpful_error(g):
    fake = _parse_fake({"intent": "transferability", "target_role": None,
                        "current_skills": [], "source_economy": "Fire",
                        "target_economy": "Green"})
    answer = run("Which Fire skills transfer to Green?", g, llm=fake)
    assert "economies" in answer.lower() or "valid" in answer.lower()

# Test if the LLM returns trash instead of JSON, it must not crash
def test_bad_llm_json_is_handled_gracefully(g):
    def broken_llm(messages, temperature=0.0):
        return "Sorry, I cannot help with that today!"   # not JSON
    answer = run("What is the meaning of life?", g, llm=broken_llm)
    assert isinstance(answer, str)
    assert "trouble" in answer.lower()
 