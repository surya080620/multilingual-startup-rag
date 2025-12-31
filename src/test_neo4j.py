from neo4j_connector import Neo4jConnector

print("🔍 Testing Neo4j connection...")

with Neo4jConnector() as db:
    ok = db.check_connectivity()
    print("🟢 Connectivity:", ok)

    # sample test query
    rows = db.run("MATCH (n) RETURN labels(n) AS labels LIMIT 5")
    print("📄 Sample nodes:", rows)

print("🔌 Done.")

