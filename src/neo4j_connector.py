"""
Robust Neo4j connector with context-manager support.
Place in: src/neo4j_connector.py
"""

import os, logging, time
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv
from neo4j import GraphDatabase, basic_auth

load_dotenv()

# ------------ CONFIG ---------------
NEO4J_URI = os.getenv("NEO4J_URI", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "test1234")
# ------------------------------------

logging.basicConfig(level=logging.INFO, format="%(asctime)s — %(levelname)s — %(message)s")
logger = logging.getLogger("neo4j_connector")


class Neo4jConnector:
    def __init__(self, uri: str = NEO4J_URI, user: str = NEO4J_USER, password: str = NEO4J_PASSWORD, max_retry: int = 3):
        self._uri = uri
        self._user = user
        self._password = password
        self._driver = None
        logger.info(f"🔌 Connecting → Neo4j @ {self._uri} (user={self._user})")
        self._connect(max_retry)

    # ----------------------------------------------------------------
    # ⭐ CONNECTOR
    # ----------------------------------------------------------------
    def _connect(self, max_retry: int = 3):
        for attempt in range(1, max_retry + 1):
            try:
                self._driver = GraphDatabase.driver(
                    self._uri, auth=basic_auth(self._user, self._password)
                )
                with self._driver.session() as s:
                    s.run("RETURN 1").consume()
                logger.info("🟢 Connected to Neo4j!")
                return
            except Exception as e:
                logger.error(f"⚠️ Attempt {attempt}/{max_retry} failed: {e}")
                time.sleep(attempt * 0.5)

        raise ConnectionError(f"❌ Could not connect to Neo4j at {self._uri}")

    # ----------------------------------------------------------------
    # ⭐ CONTEXT MANAGER
    # ----------------------------------------------------------------
    def __enter__(self):
        if not self._driver:
            self._connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    # ----------------------------------------------------------------
    # ⭐ READ OPERATIONS
    # ----------------------------------------------------------------
    def run(self, cypher: str, params: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        if self._driver is None:
            self._connect()
        params = params or {}
        with self._driver.session() as session:
            return [record.data() for record in session.run(cypher, params)]

    def run_one(self, cypher: str, params=None) -> Optional[Dict[str, Any]]:
        rows = self.run(cypher, params)
        return rows[0] if rows else None

    # ----------------------------------------------------------------
    # ⭐ WRITE OPERATIONS
    # ----------------------------------------------------------------
    def write(self, cypher: str, params=None):
        params = params or {}
        if self._driver is None:
            self._connect()
        with self._driver.session() as session:
            session.run(cypher, params).consume()

    def write_many(self, statements: List[Dict]):
        if self._driver is None:
            self._connect()

        def tx_fn(tx):
            for st in statements:
                cypher = st.get("cypher")
                params = st.get("params", {})
                tx.run(cypher, params)

        with self._driver.session() as session:
            try:
                session.execute_write(tx_fn)  # Neo4j v5+
            except AttributeError:
                session.write_transaction(tx_fn)  # fallback

    # ----------------------------------------------------------------
    # ⭐ HEALTH CHECK
    # ----------------------------------------------------------------
    def check(self) -> bool:
        try:
            with self._driver.session() as s:
                s.run("RETURN 1")
            return True
        except:
            return False

    # ----------------------------------------------------------------
    # ⭐ CLOSE CONNECTION
    # ----------------------------------------------------------------
    def close(self):
        if self._driver:
            try:
                self._driver.close()
                logger.info("🔻 Neo4j driver closed.")
            except Exception as e:
                logger.error(f"⚠️ Error closing driver: {e}")

