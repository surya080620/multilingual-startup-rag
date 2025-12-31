"""
Load sample startup-investor data into Neo4j.
Run:
    python src/load_sample_data.py --reset
"""

import argparse
from neo4j_connector import Neo4jConnector

SAMPLE_DATA = [
    # Cities
    {"cypher": "MERGE (:City {name:$name})", "params": {"name": "Chennai"}},
    {"cypher": "MERGE (:City {name:$name})", "params": {"name": "Bangalore"}},
    {"cypher": "MERGE (:City {name:$name})", "params": {"name": "Coimbatore"}},

    # Sectors
    {"cypher": "MERGE (:Sector {name:$name})", "params": {"name": "SaaS"}},
    {"cypher": "MERGE (:Sector {name:$name})", "params": {"name": "EV"}},
    {"cypher": "MERGE (:Sector {name:$name})", "params": {"name": "Fintech"}},

    # Startups
    {"cypher": """
        MERGE (s:Startup {name:$name})
        SET s.sector=$sector, s.city=$city, s.sample=true
    """, "params": {"name": "Zoho", "sector": "SaaS", "city": "Chennai"}},
    {"cypher": """
        MERGE (s:Startup {name:$name})
        SET s.sector=$sector, s.city=$city, s.sample=true
    """, "params": {"name": "Ather Energy", "sector": "EV", "city": "Bangalore"}},
    {"cypher": """
        MERGE (s:Startup {name:$name})
        SET s.sector=$sector, s.city=$city, s.sample=true
    """, "params": {"name": "Razorpay", "sector": "Fintech", "city": "Bangalore"}},

    # Investors
    {"cypher": "MERGE (i:Investor {name:$name})", "params": {"name": "Accel"}},
    {"cypher": "MERGE (i:Investor {name:$name})", "params": {"name": "Sequoia"}},
    {"cypher": "MERGE (i:Investor {name:$name})", "params": {"name": "Tiger Global"}},

    # Funding relationships
    {"cypher": """
        MATCH (s:Startup {name:'Zoho'}), (i:Investor {name:'Accel'})
        MERGE (s)-[:RAISED_FROM {amount:5000000, sample:true}]->(i)
    """},
    {"cypher": """
        MATCH (s:Startup {name:'Ather Energy'}), (i:Investor {name:'Tiger Global'})
        MERGE (s)-[:RAISED_FROM {amount:12000000, sample:true}]->(i)
    """},
    {"cypher": """
        MATCH (s:Startup {name:'Razorpay'}), (i:Investor {name:'Sequoia'})
        MERGE (s)-[:RAISED_FROM {amount:9000000, sample:true}]->(i)
    """},
]


def reset_data(db: Neo4jConnector):
    print("🧹 Clearing old sample data...")
    db.write("""
        MATCH (n)
        WHERE n.sample = true
        DETACH DELETE n
    """)


def load_data(db: Neo4jConnector):
    print("📌 Loading fresh sample data...")
    db.write_many(SAMPLE_DATA)
    print("🎉 Sample data inserted!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reset", action="store_true", help="Reset & reload sample data")
    args = parser.parse_args()

    with Neo4jConnector() as db:
        if args.reset:
            reset_data(db)
        load_data(db)

    print("\n🚀 DONE — Sample data ready in Neo4j!\n")

