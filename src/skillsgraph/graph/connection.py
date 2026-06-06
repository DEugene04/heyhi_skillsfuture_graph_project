"""
This module provides a synchronized, high-level wrapper interface around the official 
Neo4j Python driver. It centralizes connection management, session handling, 
and query execution configuration for the application's knowledge graph.

Key Responsibilities:
1. Establishes and securely maintains the lifecycle of the 
   Neo4j driver using configured URI and authentication credentials.
2. Implements standard Python context manager protocols 
   (`__enter__` and `__exit__`) to guarantee that database connections are always 
   cleanly closed, preventing resource leaks.
3. Read/Write Extraction: Exposes straightforward abstractions (`run` and `write`) 
   to handle parameterized Cypher queries, automatically transforming raw graph 
   results into native Python dictionaries.
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from neo4j import Driver, GraphDatabase

from skillsgraph.config import settings


class Neo4jConnection:
    def __init__(self, uri: str | None = None, user: str | None = None,
                 password: str | None = None):
        self._driver: Driver = GraphDatabase.driver(
            uri or settings.neo4j_uri,
            auth=(user or settings.neo4j_user, password or settings.neo4j_password),
        ) # Connect to the database using URI, user and password

    # Function to close connection to the database
    def close(self) -> None:
        self._driver.close()

    # Function to verify connection to the database
    def verify(self) -> None:
        self._driver.verify_connectivity()

    # A function that provide a session to run query
    @contextmanager
    def session(self) -> Iterator[Any]:
        session = self._driver.session()
        try:
            yield session
        finally:
            session.close()

    # Opens a session and sends Cypher to Neo4j (Use for reading data from DB)
    def run(self, cypher: str, **params) -> list[dict]:
        with self.session() as s:
            return [r.data() for r in s.run(cypher, **params)]
        
    # Use to write or update data in DB
    def write(self, cypher: str, **params) -> None:
        with self.session() as s:
            s.run(cypher, **params).consume()

    # (enter and exit) turns this class into a Synchronous Context Manager
    def __enter__(self) -> "Neo4jConnection":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
