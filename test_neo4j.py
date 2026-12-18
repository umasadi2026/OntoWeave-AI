import os
from dotenv import load_dotenv
from neo4j import GraphDatabase

# Step 1: Load database credentials
load_dotenv(override=True)

uri = os.getenv("NEO4J_URI")
username = os.getenv("NEO4J_USERNAME")
password = os.getenv("NEO4J_PASSWORD")
database = os.getenv("NEO4J_DATABASE")

# Step 2: Establish a connection
with GraphDatabase.driver(
    uri,
    auth=(username, password)
) as driver:

    # Step 3: Verify connectivity
    driver.verify_connectivity()
    print("Neo4j connection successful!")

    # Step 4: Connect to our database
    with driver.session(database=database) as session:

        # Step 5: Execute our first Cypher query
        result = session.run(
            "RETURN 'OntoWeave AI is ready!' AS message"
        )

        print("Database:", database)
        print("Response:", result.single()["message"])

        # Step 6: Count existing nodes
        result = session.run(
            "MATCH (n) RETURN count(n) AS total_nodes"
        )

        print("Total nodes:", result.single()["total_nodes"])

print("Neo4j connectivity test completed.")