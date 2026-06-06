# Quick start

```bash

## 1. Start Neo4j
docker compose up -d

## 2. Install the package (inside your conda/venv environment)
pip install -e ".[dev]"

## 3. Configure (defaults already match docker-compose)
cp .env.example .env

## 4. Ingest the dataset into Neo4j
python src/skillsgraph/graph/ingest.py

## 5. Start the API
uvicorn skillsgraph.api.app:app --reload --app-dir src
Browse the API at <http://localhost:8000/docs>

## 6. Run the tests (in root)
pytest

## 7. Open and check Neo4j
browse the graph at <http://localhost:7474>
(user `neo4j`, password `skillsgraph`).

## 8. Run the LLM (change questions in run_template functions in demo_nl.py file)
python demo_nl.py

## 9. Open the visualization
browse <http://localhost:8000/visualize>
```

# Architecture

![alt text](assets/Architecture.png)

# Project Structure

```text
takehome_heyhi_assignment/
├── README.md
├── pyproject.toml
├── docker-compose.yml
├── .env
├── .env.example
├── demo_nl.py
│
├── assets/
│ └── Architecture.png
│
├── data/
│ └── skillsfuture_dataset.json
│
├── src/
│ └── skillsgraph/
│ ├── **init**.py
│ │
│ ├── config.py
│ │
│ ├── graph/
│ │ ├── **init**.py
│ │ ├── connection.py
│ │ ├── schema.py
│ │ ├── models.py
│ │ └── ingest.py
│ │
│ ├── queries/
│ │ ├── **init**.py
│ │ ├── graph_data.py
│ │ └── queries.py
│ │
│ ├── nl/
│ │ ├── **init**.py
│ │ ├── llm_client.py
│ │ ├── entity_resolution.py
│ │ └── nl_pipeline.py
│ │
│ └── api/
│ ├── **init**.py
│ └── app.py
│
├── front-end/
│ ├── graph.html
│ ├── graph.css
│ └── graph.js
│ └── input.css
│ └── output.css
│
└── tests/
├── **init**.py
├── test_integrity.py
├── test_queries.py
├── test_api.py
├── test_entity_resolution.py
└── test_llm_pipeline.py
```

# Design Decision

- In-memory GraphData snapshot: Graph fetched once at the beginning, store it in memory; queries run against the snapshot, not per-request Cypher.
- Validation against actual data, not the README: There are some inconsistencies between README and dataset, however validation is done based on the real data not the README.
- Template-to-query mapping: skills_for_role → learning_path([], role) (overview, prereq-ordered, no courses); fastest_path → gap_analysis(current_skills, role) (missing skills with course durations); transferability → transferable_skills. Trade-off: gap_analysis returns direct requirements only, so fastest_path doesn't respects prerequisites
- Intent names describe the user's question, not the query function: fastest_path is answered by gap_analysis; the names deliberately don't match. This is done to avoid leaking internal function names to the user facing layer. If the role is ambiguous, the Llm verifies to user instead of guessing.
- Defined the rank score for transferability.transferability_rank + 1 if required by a target-economy role.
- Manipulate importance field: The dataset does not have any importance field so priority = 2×SDFE + prerequisite fan-out
- Entity resolution: Use rapidfuzz token_set_ratio with case/punctuation normalisation; accept above 85 only if it beats the runner-up by ≥10, else return candidates and ask.
- LLM Decision: Groq/Llama for a free tier + reliable structured output
- Used temperature of 0.3 to keep it from going to far from instruction but still keeps that natural response.
- Course Order Assumption: SFC Funded first then shortest duration, assuming that user's main decision factor are time and money.
- Front end structure: Decides to use simple HTML, CSS and JS, knowingly forgoes React/Vite/TypeScript component architecture since the toolchain overhead isn't justified for a backend-focused assignment
- The NL calls query functions directly instead of through the API: The query functions and the natural-language pipeline run inside the same program, so the pipeline just calls those functions directly. Calling functions through an endpoint, would mean packaging the request up, sending it out over the network to localhost, and unpacking it again, just to reach a function sitting right there in the same process. Which can be slower, adds a point of failure, and requires the server to be running. The REST API exists for the visualisation, or a reviewer testing via /docs. Both routes run the exact same query logic.
