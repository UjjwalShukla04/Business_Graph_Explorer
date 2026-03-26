from neo4j import GraphDatabase, Driver
from neo4j.exceptions import ServiceUnavailable
from typing import List, Dict, Any, Optional, Tuple
import os
from contextlib import contextmanager
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Neo4jClient:
    """Client for interacting with Neo4j graph database"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._driver = None
        return cls._instance
    
    def __init__(self):
        self.uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.user = os.getenv("NEO4J_USER", "neo4j")
        self.password = os.getenv("NEO4J_PASSWORD", "password")
    
    def connect(self) -> Driver:
        """Initialize the Neo4j driver connection"""
        if self._driver is None:
            try:
                self._driver = GraphDatabase.driver(
                    self.uri, 
                    auth=(self.user, self.password)
                )
                # Verify connectivity
                self._driver.verify_connectivity()
                logger.info(f"Successfully connected to Neo4j at {self.uri}")
            except ServiceUnavailable as e:
                msg = (
                    f"Neo4j is not reachable at {self.uri}. "
                    f"Start Neo4j (Neo4j Desktop or Docker) and ensure Bolt is enabled on port 7687."
                )
                logger.error(f"{msg} ({e})")
                raise RuntimeError(msg) from e
            except Exception as e:
                logger.error(f"Failed to connect to Neo4j: {e}")
                raise
        return self._driver
    
    def close(self):
        """Close the Neo4j driver connection"""
        if self._driver:
            self._driver.close()
            self._driver = None
            logger.info("Neo4j connection closed")
    
    @contextmanager
    def session(self):
        """Context manager for database sessions"""
        driver = self.connect()
        session = driver.session()
        try:
            yield session
        finally:
            session.close()
    
    def execute_query(self, query: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        """Execute a Cypher query and return results"""
        parameters = parameters or {}
        with self.session() as session:
            result = session.run(query, parameters)
            return [record.data() for record in result]
    
    def execute_write(self, query: str, parameters: Dict[str, Any] = None) -> Dict[str, Any]:
        """Execute a write query within a transaction"""
        parameters = parameters or {}
        with self.session() as session:
            result = session.execute_write(self._run_transaction, query, parameters)
            return result
    
    @staticmethod
    def _run_transaction(tx, query: str, parameters: Dict[str, Any]):
        """Helper method for executing transactions"""
        result = tx.run(query, parameters)
        return result.data()
    
    # ============== Schema Management ==============
    
    def create_constraints(self):
        """Create unique constraints for all entity types"""
        constraints = [
            "CREATE CONSTRAINT customer_id IF NOT EXISTS FOR (c:Customer) REQUIRE c.id IS UNIQUE",
            "CREATE CONSTRAINT order_id IF NOT EXISTS FOR (o:Order) REQUIRE o.id IS UNIQUE",
            "CREATE CONSTRAINT product_id IF NOT EXISTS FOR (p:Product) REQUIRE p.id IS UNIQUE",
            "CREATE CONSTRAINT delivery_id IF NOT EXISTS FOR (d:Delivery) REQUIRE d.id IS UNIQUE",
            "CREATE CONSTRAINT invoice_id IF NOT EXISTS FOR (i:Invoice) REQUIRE i.id IS UNIQUE",
            "CREATE CONSTRAINT payment_id IF NOT EXISTS FOR (pay:Payment) REQUIRE pay.id IS UNIQUE",
        ]
        
        with self.session() as session:
            for constraint in constraints:
                try:
                    session.run(constraint)
                    logger.info(f"Created constraint: {constraint}")
                except Exception as e:
                    logger.warning(f"Constraint may already exist: {e}")
    
    def create_indexes(self):
        """Create indexes for frequently queried properties"""
        indexes = [
            "CREATE INDEX customer_email IF NOT EXISTS FOR (c:Customer) ON (c.email)",
            "CREATE INDEX order_date IF NOT EXISTS FOR (o:Order) ON (o.order_date)",
            "CREATE INDEX order_status IF NOT EXISTS FOR (o:Order) ON (o.status)",
            "CREATE INDEX invoice_status IF NOT EXISTS FOR (i:Invoice) ON (i.status)",
            "CREATE INDEX payment_date IF NOT EXISTS FOR (p:Payment) ON (p.payment_date)",
            "CREATE INDEX delivery_status IF NOT EXISTS FOR (d:Delivery) ON (d.status)",
        ]
        
        with self.session() as session:
            for index in indexes:
                try:
                    session.run(index)
                    logger.info(f"Created index: {index}")
                except Exception as e:
                    logger.warning(f"Index may already exist: {e}")
    
    def init_schema(self):
        """Initialize the complete database schema"""
        self.create_constraints()
        self.create_indexes()
        logger.info("Database schema initialized")
    
    # ============== CRUD Operations ==============
    
    def create_node(self, label: str, properties: Dict[str, Any]) -> Dict[str, Any]:
        """Create a single node with given label and properties"""
        # Convert datetime objects to ISO format strings for Neo4j
        props = self._prepare_properties(properties)
        
        query = f"""
        CREATE (n:{label} $properties)
        RETURN n
        """
        result = self.execute_write(query, {"properties": props})
        return result[0] if result else None
    
    def create_relationship(self, from_label: str, from_id: str,
                           to_label: str, to_id: str,
                           rel_type: str, properties: Dict[str, Any] = None) -> Dict[str, Any]:
        """Create a relationship between two nodes"""
        properties = properties or {}
        props = self._prepare_properties(properties)

        query = f"""
        MATCH (a:{from_label} {{id: $from_id}}), (b:{to_label} {{id: $to_id}})
        MERGE (a)-[r:{rel_type}]->(b)
        SET r += $properties
        RETURN r
        """
        result = self.execute_write(query, {
            "from_id": from_id,
            "to_id": to_id,
            "properties": props
        })
        return result[0] if result else None
    
    def get_node(self, label: str, node_id: str) -> Optional[Dict[str, Any]]:
        """Get a single node by ID"""
        query = f"""
        MATCH (n:{label} {{id: $node_id}})
        RETURN n
        """
        result = self.execute_query(query, {"node_id": node_id})
        return result[0]["n"] if result else None
    
    def get_node_with_relationships(self, label: str, node_id: str) -> Dict[str, Any]:
        """Get a node with all its relationships"""
        query = f"""
        MATCH (n:{label} {{id: $node_id}})
        OPTIONAL MATCH (n)-[r]->(related)
        OPTIONAL MATCH (other)-[r2]->(n)
        RETURN n, 
               collect(DISTINCT {{rel: r, node: related, direction: 'out'}}) as outgoing,
               collect(DISTINCT {{rel: r2, node: other, direction: 'in'}}) as incoming
        """
        result = self.execute_query(query, {"node_id": node_id})
        if not result:
            return None
        
        data = result[0]
        return {
            "node": data["n"],
            "relationships": {
                "outgoing": [r for r in data["outgoing"] if r["rel"] is not None],
                "incoming": [r for r in data["incoming"] if r["rel"] is not None]
            }
        }
    
    def update_node(self, label: str, node_id: str, properties: Dict[str, Any]) -> Dict[str, Any]:
        """Update properties of a node"""
        props = self._prepare_properties(properties)
        
        query = f"""
        MATCH (n:{label} {{id: $node_id}})
        SET n += $properties
        RETURN n
        """
        result = self.execute_write(query, {
            "node_id": node_id,
            "properties": props
        })
        return result[0] if result else None
    
    def delete_node(self, label: str, node_id: str) -> bool:
        """Delete a node and all its relationships"""
        query = f"""
        MATCH (n:{label} {{id: $node_id}})
        DETACH DELETE n
        RETURN count(n) as deleted
        """
        result = self.execute_write(query, {"node_id": node_id})
        return result[0]["deleted"] > 0 if result else False
    
    def search_nodes(self, label: str, filters: Dict[str, Any] = None, 
                     limit: int = 100) -> List[Dict[str, Any]]:
        """Search nodes with optional filters"""
        filters = filters or {}
        
        if filters:
            conditions = " AND ".join([f"n.{k} = ${k}" for k in filters.keys()])
            query = f"""
            MATCH (n:{label})
            WHERE {conditions}
            RETURN n
            LIMIT $limit
            """
            params = {**filters, "limit": limit}
        else:
            query = f"""
            MATCH (n:{label})
            RETURN n
            LIMIT $limit
            """
            params = {"limit": limit}
        
        result = self.execute_query(query, params)
        return [r["n"] for r in result]
    
    def _prepare_properties(self, properties: Dict[str, Any]) -> Dict[str, Any]:
        """Prepare properties for Neo4j (convert datetime, etc.)"""
        from datetime import datetime
        prepared = {}
        for key, value in properties.items():
            if isinstance(value, datetime):
                prepared[key] = value.isoformat()
            else:
                prepared[key] = value
        return prepared
    
    # ============== Graph Analytics ==============
    
    def get_graph_stats(self) -> Dict[str, Any]:
        """Get statistics about the graph"""
        queries = {
            "nodes": "MATCH (n) RETURN count(n) as count",
            "relationships": "MATCH ()-[r]->() RETURN count(r) as count",
            "node_labels": "MATCH (n) RETURN labels(n)[0] as label, count(*) as count",
            "rel_types": "MATCH ()-[r]->() RETURN type(r) as type, count(*) as count"
        }
        
        stats = {}
        for key, query in queries.items():
            result = self.execute_query(query)
            if key in ["node_labels", "rel_types"]:
                stats[key] = {r.get("label", r.get("type")): r["count"] for r in result}
            else:
                stats[key] = result[0]["count"] if result else 0
        
        return stats
    
    def clear_database(self):
        """Clear all data from the database (use with caution!)"""
        query = "MATCH (n) DETACH DELETE n"
        with self.session() as session:
            session.run(query)
        logger.warning("Database cleared!")
