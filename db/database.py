"""
Neo4j connector.

WARNING:
- Use least-privilege credentials stored in environment variables.
- Do not expose this connection outside trusted environments.
"""

from neo4j import GraphDatabase
from settings import NEO4J_URI, NEO4J_PASSWORD, NEO4J_USER

class Neo4jConnection:

    def __init__(self):
        self._driver = GraphDatabase.driver(
            NEO4J_URI,
            auth=(NEO4J_USER, NEO4J_PASSWORD),
            connection_timeout=15,
            max_connection_lifetime=3600,
        )

    def close(self):
        self._driver.close()

    def query(self, query, parameters=None):
        if not query or not isinstance(query, str):
            raise ValueError("query must be a non-empty string")
        with self._driver.session() as session:
            return session.run(query, parameters or {})
    
    def fetch_query(self, query, parameters=None):
        """
        Ejecuta una consulta y devuelve los resultados como una lista de diccionarios,
        asegurando que los resultados no estén consumidos.
        """
        if not query or not isinstance(query, str):
            raise ValueError("query must be a non-empty string")
        with self._driver.session() as session:
            result = session.run(query, parameters or {})
            return [record.data() for record in result]

neo4j_conn = Neo4jConnection()
