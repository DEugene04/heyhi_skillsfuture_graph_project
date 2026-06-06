"""
This module handles runtime configuration settings for the SkillsFuture application. 
It loads configuration variables from environment variables or local fallback files, 
supporting optional `.env` local file integration.

Key Responsibilities:
1. Environment Loading: Safely boots environment parameters using `python-dotenv` 
   if installed, gracefully falling back if it is absent in production.
2. Cross-Platform Root Resolution: Uses absolute path resolution with Python's 
   built-in `pathlib` library to locate dataset files safely across Unix and Windows environments.
3. Strongly Typed Configurations: Implements an immutable, frozen Pydantic-like 
   `Settings` dataclass to house configuration parameters, preventing accidental runtime edits.
4. Default Fallbacks: Configures safe local developer default strings for database 
   connections (e.g. Neo4j bolt URIs) and dataset file paths.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:  # dotenv is optional
    pass

ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = ROOT / "data" / "skillsfuture_dataset.json"

@dataclass(frozen=True)
class Settings:
    neo4j_uri: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    neo4j_user: str = os.getenv("NEO4J_USER", "neo4j")
    neo4j_password: str = os.getenv("NEO4J_PASSWORD", "skillsgraph")
    dataset_path: str = os.getenv(
        "DATASET_PATH", str(ROOT / "data" / "skillsfuture_dataset.json")
    )

settings = Settings()
