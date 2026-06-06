"""
This module serves as a comprehensive demonstration and testing utility for the 
SkillsFuture Natural Language (NL) pipeline. This is where users can write query and interact 
with the skills graph database using two distinct approaches:
1. Direct Python Pipeline execution (bypassing HTTP overhead).
2. Local API Endpoints via HTTP POST requests.
"""

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from skillsgraph.config import DATASET_PATH
 
SEPARATOR = "=" * 65

API_BASE = "http://localhost:8000"
 
def load_graph():
    # Tries Neo4j first, if fail fallback to JSON data
    try:
        from skillsgraph.graph.connection import Neo4jConnection
        from skillsgraph.queries.queries import GraphData
        with Neo4jConnection() as conn:
            conn.verify()
            g = GraphData.from_neo4j(conn)
            print("Graph loaded from Neo4j.\n")
            return g
    except Exception as e:
        print(f"Neo4j not reachable ({e}). Falling back to JSON dataset.\n")
        from skillsgraph.graph.models import DatasetLoader
        from skillsgraph.queries.queries import GraphData
        data = DATASET_PATH
        return GraphData.from_dataset(DatasetLoader(data).load())
 
 
def run_template(g, label: str, question: str) -> None:
    # Calls from Python, no HTTP involved
    from skillsgraph.nl.nl_pipeline import run
    print(SEPARATOR)
    print(f"TEMPLATE: {label}")
    print(f"QUESTION: {question}")
    print(SEPARATOR)
    try:
        result = run(question, g)
        print(result)
    except Exception as e:
        print(f"[ERROR] {e}")
    print()

def run_via_api(label, question):
    try:
        import requests as req
    except ImportError:
        print("[SKIP] conda install requests\n") # bnran ada ga conda install requests?
        return
    
    print(SEPARATOR)
    print(f"TEMPLATE    : {label}")
    print(f"QUESTION    : {question}")
    print(f"PATH        : HTTP POST to {API_BASE}/query")
    print(SEPARATOR)

    try:
        r = req.post(
            f"{API_BASE}/query",
            json={"question": question},
            timeout=60
        )
        if r.ok:
            print(f"Status : {r.status_code} OK")
            print(r.json()["answer"])
        else:
            print(f"Status : {r.status_code} - {r.text}")
    except req.exceptions.ConnectionError:
        print(f"[ERROR] Could not reach {API_BASE}.")
        print("Don't forget to star the server run 'uvicorn app:app --reload' on root directory")

    except Exception as e:
        print(f"[ERROR] {e}")

# Proving that the API works, but for this case, its a better option
# to directly call the function and not via API because it does not
# add any benefit but increase latency and network risk
def run_gap_analysis_via_api(label, role, skills):
    try:
        import requests as req
    except ImportError:
        return
 
    print(SEPARATOR)
    print(f"STRUCTURED ENDPOINT : {label}")
    print(f"PATH : POST {API_BASE}/gap-analysis  (no LLM — direct graph query)")
    print(SEPARATOR)
    try:
        r = req.post(
            f"{API_BASE}/gap-analysis",
            json={"current_skills": skills, "target_role": role},
            timeout=10,
        )
        if r.ok:
            body = r.json()
            print(f"Status : {r.status_code} OK")
            print(f"Role   : {body['role_name']}")
            print(f"Gaps   : {body['number of gaps']} skill(s) missing")
            for gap in body["gaps"][:3]:
                course = gap["courses"][0]["name"] if gap["courses"] else "no course"
                print(f"  [{gap['priority_score']}] {gap['name']:30} → {course}")
            if body["number of gaps"] > 3:
                print(f"  ... and {body['number of gaps'] - 3} more")
        else:
            print(f"Status : {r.status_code} — {r.text}")
    except req.exceptions.ConnectionError:
        print(f"[ERROR] Server not running at {API_BASE}")
    except Exception as e:
        print(f"[ERROR] {e}")
 
def main():
    print(SEPARATOR)
    print("\nSkillsFuture NL Pipeline — Live Demo (through direct pipeline)\n")
    print(SEPARATOR)
    g = load_graph()
 
    # Template 1 — skills overview for a role (no current skills)
    run_template(
        g,
        label="T1 — Skills for a role",
        question="What skills do I need to become a Green Building Engineer",
    )
 
    # Template 2 — fastest path given current skills
    run_template(
        g,
        label="T2 — Fastest path from current skills",
        question=(
            "I know Python and SQL, what is the fastest path to becoming a Sustainability Consultant"
        ),
    )
 
    # Template 3 — cross-economy transferability
    run_template(
        g,
        label="T3 — Cross-economy transferability",
        question="Which digital skills are most transferable to the green economy?",
    )
 
    # Bonus: ambiguous entity test (should ask for clarification)
    run_template(
        g,
        label="BONUS — Ambiguous entity (should ask, not guess)",
        question="What is the fastest path to becoming an analyst?",
    )
 
    # Bonus: unknown role (should fail gracefully)
    run_template(
        g,
        label="BONUS — Unknown role (should fail gracefully)",
        question="What skills do I need to become a scuba diver?",
    )

    print(SEPARATOR)
    print("\nSkillsFuture NL Pipeline — Live Demo (through API calls)\n")
    print(SEPARATOR)

    run_via_api("Run via HTTP POST /query",
                "What skills do I need to become a Data Scientist?"
                )
    
    run_gap_analysis_via_api("Gap Analysis via HTTP POST /gap-analysis",
                             role="ROL-01",
                             skills=["SKL-02", "SKL-51", "SKL-20"],
                             )
 
if __name__ == "__main__":
    main()