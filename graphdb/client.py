import os

import neo4j

DEFAULT_URI = "bolt://localhost:7687"
DEFAULT_USER = "neo4j"
DEFAULT_PASSWORD = "changeme"  # matches docker-compose.yml's NEO4J_AUTH; local dev only


def get_driver() -> neo4j.Driver:
    uri = os.environ.get("NEO4J_URI", DEFAULT_URI)
    user = os.environ.get("NEO4J_USER", DEFAULT_USER)
    password = os.environ.get("NEO4J_PASSWORD", DEFAULT_PASSWORD)
    return neo4j.GraphDatabase.driver(uri, auth=(user, password))
