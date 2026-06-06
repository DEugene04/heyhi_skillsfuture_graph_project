## Quick start

bash

# 1. Start Neo4j

docker compose up -d

# 2. Install the package (inside your conda/venv environment)

pip install -e ".[dev]"

# 3. Configure (defaults already match docker-compose)

cp .env.example .env

# 4. Ingest the dataset into Neo4j

python ingest.py

# 5. Run the tests (in root)

pytest
uvicorn app:app --reload

# 6. Open and check Neo4j

After step 4 you can browse the graph at <http://localhost:7474>
(user `neo4j`, password `skillsgraph`).

# 7. Run the LLM (change questions in run_template functions in demo_nl.py file)

python demo_nl.py

# 8. Open the visualization

browse <http://localhost:8000/visualize>

## Architecture

skillsfuture_dataset.json
│
▼
models.py Pydantic models + DatasetLoader
│ validates records, derives embedded edges, asserts DAG
▼
ingest.py loads validated Dataset into Neo4j (idempotent)
│
▼
Neo4j 5 node labels, 6 relationship types

        │
        ▼

queries.py GraphData snapshot + 3 query functions
(no DB calls learning_path / gap_analysis / transferable_skills
per request)
│
▼
app.py FastAPI — 6 endpoints including /query (NL entry point)
│
▼
nl_pipeline.py 3-stage NL pipeline
│ Stage 1: LLM parses intent + extracts entities
│ Stage 2: fuzzy entity resolution (names → graph IDs)
│ Stage 3: graph query + LLM formats rich prose response
▼
llm_client.py thin Groq seam (swap providers by changing this file only)

## Project Structure

takehome_heyhi_assignment/
├── README.md
├── pyproject.toml
├── docker-compose.yml
├── .env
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

## Design Decision

- In-memory GraphData snapshot: Graph fetched once at the beginning, store it in memory; queries run against the snapshot, not per-request Cypher.
- Validation against actual data, not the README: There are some inconsistencies between README and dataset, however validation is done based on the real data not the README.
- Template-to-query mapping: skills_for_role → learning_path([], role) (overview, prereq-ordered, no courses); fastest_path → gap_analysis(current_skills, role) (missing skills with course durations); transferability → transferable_skills. Trade-off: gap_analysis returns direct requirements only, so fastest_path doesn't respects prerequisites
- Intent names describe the user's question, not the query function: fastest_path is answered by gap_analysis; the names deliberately don't match. This is done to avoid leaking internal function names to the user facing layer.
- Defined the rank score for transferability.transferability_rank + 1 if required by a target-economy role.
- Manipulate importance field: The dataset does not have any importance field so priority = 2×SDFE + prerequisite fan-out
- Entity resolution: Use rapidfuzz token_set_ratio with case/punctuation normalisation; accept above 85 only if it beats the runner-up by ≥10, else return candidates and ask.
- LLM Decision: Groq/Llama for a free tier + reliable structured output
- Used temperature of 0.3 to keep it from going to far from instruction but still keeps that natural response.
- Course Order Assumption: SFC Funded first then shortest duration, assuming that user's main decision factor are time and money.
- Front end structure: Decides to use simple HTML, CSS and JS, knowingly forgoes React/Vite/TypeScript component architecture since the toolchain overhead isn't justified for a backend-focused assignment
