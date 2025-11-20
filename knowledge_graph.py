"""
Knowledge Graph with Pairwise Privacy Implementation
Complete pipeline for digital twin privacy system
"""

import json
import re
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import uuid
from neo4j import GraphDatabase
import openai
from sentence_transformers import SentenceTransformer
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

@dataclass
class Document:
    doc_id: str
    content: str
    owner_id: str
    source_type: str
    sensitivity: str
    topics: List[str]
    created_at: datetime
    uri: str = ""

@dataclass
class Employee:
    employee_id: str
    name: str
    role: str
    department: str
    email: str

@dataclass
class AccessResult:
    authorized: bool
    access_level: int
    redacted_content: str
    redaction_policy: str
    audit_trail: Dict

class KnowledgeGraphDB:
    """Neo4j Knowledge Graph Database Handler"""
    
    def __init__(self, uri: str, user: str, password: str):
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self.setup_schema()
    
    def setup_schema(self):
        """Initialize the complete knowledge graph schema"""
        with self.driver.session() as session:
            # Create constraints
            constraints = [
                "CREATE CONSTRAINT employee_unique IF NOT EXISTS FOR (e:Employee) REQUIRE e.employee_id IS UNIQUE",
                "CREATE CONSTRAINT document_unique IF NOT EXISTS FOR (d:Document) REQUIRE d.doc_id IS UNIQUE",
                "CREATE CONSTRAINT group_unique IF NOT EXISTS FOR (g:Group) REQUIRE g.group_id IS UNIQUE",
                "CREATE CONSTRAINT topic_unique IF NOT EXISTS FOR (t:Topic) REQUIRE t.topic_name IS UNIQUE",
                "CREATE CONSTRAINT privacy_unique IF NOT EXISTS FOR (p:PrivacyLevel) REQUIRE p.level_id IS UNIQUE"
            ]
            
            for constraint in constraints:
                try:
                    session.run(constraint)
                except Exception as e:
                    print(f"Constraint already exists or error: {e}")
            
            # Create indexes for performance
            indexes = [
                "CREATE INDEX employee_name IF NOT EXISTS FOR (e:Employee) ON (e.name)",
                "CREATE INDEX document_topics IF NOT EXISTS FOR (d:Document) ON (d.topics)",
                "CREATE INDEX document_sensitivity IF NOT EXISTS FOR (d:Document) ON (d.sensitivity)"
            ]
            
            for index in indexes:
                try:
                    session.run(index)
                except Exception as e:
                    print(f"Index already exists or error: {e}")
    
    def bootstrap_privacy_levels(self):
        """Initialize privacy levels and access policies"""
        privacy_levels = [
            {'level_id': 1, 'name': 'public', 'description': 'Accessible to all', 'rank': 1},
            {'level_id': 2, 'name': 'internal', 'description': 'Company employees only', 'rank': 2},
            {'level_id': 3, 'name': 'team', 'description': 'Team members and above', 'rank': 3},
            {'level_id': 4, 'name': 'confidential', 'description': 'Direct reports and trusted only', 'rank': 4},
            {'level_id': 5, 'name': 'personal', 'description': 'Owner only', 'rank': 5}
        ]
        
        with self.driver.session() as session:
            for level in privacy_levels:
                session.run(
                    "MERGE (p:PrivacyLevel {level_id: $level_id}) "
                    "SET p.name = $name, p.description = $description, p.rank = $rank",
                    **level
                )
    
    def add_employee(self, employee: Employee):
        """Add employee to knowledge graph"""
        with self.driver.session() as session:
            session.run(
                """
                MERGE (e:Employee {employee_id: $employee_id})
                SET e.name = $name, e.role = $role, e.department = $department, e.email = $email
                """,
                employee_id=employee.employee_id,
                name=employee.name,
                role=employee.role,
                department=employee.department,
                email=employee.email
            )
    
    def add_document(self, document: Document):
        """Add document with privacy settings to knowledge graph"""
        with self.driver.session() as session:
            # Add document
            session.run(
                """
                MERGE (d:Document {doc_id: $doc_id})
                SET d.content = $content, d.source_type = $source_type, 
                    d.sensitivity = $sensitivity, d.topics = $topics,
                    d.created_at = $created_at, d.uri = $uri
                """,
                doc_id=document.doc_id,
                content=document.content,
                source_type=document.source_type,
                sensitivity=document.sensitivity,
                topics=document.topics,
                created_at=document.created_at.isoformat(),
                uri=document.uri
            )
            
            # Link to owner
            session.run(
                """
                MATCH (e:Employee {employee_id: $owner_id})
                MATCH (d:Document {doc_id: $doc_id})
                MERGE (e)-[:OWNS]->(d)
                """,
                owner_id=document.owner_id,
                doc_id=document.doc_id
            )
            
            # Add topics and link
            for topic in document.topics:
                session.run(
                    """
                    MERGE (t:Topic {topic_name: $topic_name})
                    WITH t
                    MATCH (d:Document {doc_id: $doc_id})
                    MERGE (d)-[:HAS_TOPIC]->(t)
                    """,
                    topic_name=topic,
                    doc_id=document.doc_id
                )
            
            # Link to privacy level based on sensitivity
            privacy_mapping = {
                'public': 1, 'internal': 2, 'team': 3, 
                'confidential': 4, 'personal': 5
            }
            privacy_level = privacy_mapping.get(document.sensitivity, 2)
            
            session.run(
                """
                MATCH (d:Document {doc_id: $doc_id})
                MATCH (p:PrivacyLevel {level_id: $privacy_level})
                MERGE (d)-[:REQUIRES_CLEARANCE]->(p)
                """,
                doc_id=document.doc_id,
                privacy_level=privacy_level
            )
    
    def add_relationship(self, from_employee: str, to_employee: str, 
                        relationship_type: str, properties: Dict = None):
        """Add relationship between employees"""
        properties = properties or {}
        
        with self.driver.session() as session:
            if relationship_type == "REPORTS_TO":
                session.run(
                    """
                    MATCH (e1:Employee {employee_id: $from_id})
                    MATCH (e2:Employee {employee_id: $to_id})
                    MERGE (e1)-[r:REPORTS_TO]->(e2)
                    SET r += $properties
                    """,
                    from_id=from_employee,
                    to_id=to_employee,
                    properties=properties
                )
            elif relationship_type == "COLLABORATES_WITH":
                session.run(
                    """
                    MATCH (e1:Employee {employee_id: $from_id})
                    MATCH (e2:Employee {employee_id: $to_id})
                    MERGE (e1)-[r:COLLABORATES_WITH]-(e2)
                    SET r += $properties
                    """,
                    from_id=from_employee,
                    to_id=to_employee,
                    properties=properties
                )
            elif relationship_type == "TRUSTS":
                session.run(
                    """
                    MATCH (e1:Employee {employee_id: $from_id})
                    MATCH (e2:Employee {employee_id: $to_id})
                    MERGE (e1)-[r:TRUSTS]->(e2)
                    SET r += $properties
                    """,
                    from_id=from_employee,
                    to_id=to_employee,
                    properties=properties
                )

    def close(self):
        """Close database connection"""
        self.driver.close()

class RedactionEngine:
    """Handles content redaction based on access levels"""
    
    def __init__(self, llm_client=None):
        self.llm_client = llm_client
        self.sensitive_patterns = {
            'email': r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
            'phone': r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b',
            'ssn': r'\b\d{3}-\d{2}-\d{4}\b',
            'salary': r'\$\d{1,3}(?:,\d{3})*(?:\.\d{2})?',
            'personal_address': r'\d+\s+\w+\s+\w+.*(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr)',
        }
    
    def apply_redaction(self, content: str, access_level: int, 
                       document_metadata: Dict) -> Tuple[str, str]:
        """Apply tiered redaction based on access level"""
        if access_level >= 4:  # Full access
            return content, "full_access"
        elif access_level == 3:  # Team level - field redaction
            return self._field_level_redaction(content), "field_redacted"
        elif access_level == 2:  # Summary only
            return self._generate_summary(content), "summary_only"
        elif access_level == 1:  # Minimal context
            return self._minimal_context(content), "minimal_context"
        else:
            return "", "no_access"
    
    def _field_level_redaction(self, content: str) -> str:
        """Remove sensitive personal information"""
        redacted_content = content
        
        for field_type, pattern in self.sensitive_patterns.items():
            redacted_content = re.sub(
                pattern, 
                f"[{field_type.upper()}_REDACTED]", 
                redacted_content, 
                flags=re.IGNORECASE
            )
        
        return redacted_content
    
    def _generate_summary(self, content: str) -> str:
        """Generate sanitized summary"""
        if self.llm_client:
            try:
                prompt = f"""
                Generate a professional summary of the following content, removing any:
                - Personal information (emails, phones, addresses)
                - Sensitive financial data
                - Private opinions or personal matters
                
                Content: {content[:2000]}
                
                Summary:
                """
                response = self.llm_client.chat.completions.create(
                    model="gpt-3.5-turbo",
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=200
                )
                return response.choices[0].message.content
            except Exception as e:
                print(f"LLM summary failed: {e}")
        
        # Fallback to simple truncation
        return content[:200] + "... [SUMMARIZED]"
    
    def _minimal_context(self, content: str) -> str:
        """Provide minimal context only"""
        return f"Document exists related to the query. Access level insufficient for details."

class PairwisePrivacyEngine:
    """Core engine for pairwise privacy control"""
    
    def __init__(self, graph_db: KnowledgeGraphDB, redaction_engine: RedactionEngine):
        self.graph_db = graph_db
        self.redaction_engine = redaction_engine
        self.embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
    
    def query_with_privacy(self, asker_id: str, owner_id: str, 
                          query_topic: str, context: str = None) -> AccessResult:
        """Main entry point for privacy-aware querying"""
        
        # Find candidate documents
        candidate_docs = self._find_relevant_documents(owner_id, query_topic)
        
        if not candidate_docs:
            return AccessResult(
                authorized=False,
                access_level=0,
                redacted_content="No relevant documents found.",
                redaction_policy="no_documents",
                audit_trail={
                    "query_id": str(uuid.uuid4()),
                    "asker_id": asker_id,
                    "owner_id": owner_id,
                    "query_topic": query_topic,
                    "timestamp": datetime.now().isoformat(),
                    "result": "no_documents_found"
                }
            )
        
        # Apply pairwise privacy filter
        authorized_docs = []
        for doc in candidate_docs:
            access_level = self._check_pairwise_access(asker_id, owner_id, doc, context)
            if access_level > 0:
                redacted_content, redaction_policy = self.redaction_engine.apply_redaction(
                    doc['content'], access_level, doc
                )
                authorized_docs.append({
                    'doc': doc,
                    'access_level': access_level,
                    'redacted_content': redacted_content,
                    'redaction_policy': redaction_policy
                })
        
        if not authorized_docs:
            return AccessResult(
                authorized=False,
                access_level=0,
                redacted_content="Access denied based on relationship and privacy settings.",
                redaction_policy="access_denied",
                audit_trail=self._create_audit_trail(asker_id, owner_id, query_topic, "access_denied")
            )
        
        # Synthesize response from authorized documents
        synthesized_content = self._synthesize_response(authorized_docs, query_topic)
        max_access_level = max(doc['access_level'] for doc in authorized_docs)
        
        return AccessResult(
            authorized=True,
            access_level=max_access_level,
            redacted_content=synthesized_content,
            redaction_policy=f"synthesized_from_{len(authorized_docs)}_docs",
            audit_trail=self._create_audit_trail(asker_id, owner_id, query_topic, "success", authorized_docs)
        )
    
    def _find_relevant_documents(self, owner_id: str, query_topic: str) -> List[Dict]:
        """Find documents owned by owner related to query topic"""
        with self.graph_db.driver.session() as session:
            result = session.run(
                """
                MATCH (owner:Employee {employee_id: $owner_id})-[:OWNS]->(doc:Document)
                WHERE ANY(topic IN doc.topics WHERE topic CONTAINS $query_topic)
                   OR doc.content CONTAINS $query_topic
                RETURN doc.doc_id as doc_id, doc.content as content, 
                       doc.sensitivity as sensitivity, doc.topics as topics,
                       doc.source_type as source_type
                """,
                owner_id=owner_id,
                query_topic=query_topic.lower()
            )
            
            return [dict(record) for record in result]
    
    def _check_pairwise_access(self, asker_id: str, owner_id: str, 
                              document: Dict, context: str = None) -> int:
        """Core pairwise privacy logic using graph traversal"""
        
        if asker_id == owner_id:
            return 5  # Owner has full access
        
        with self.graph_db.driver.session() as session:
            # Check direct access and relationship strength
            result = session.run(
                """
                MATCH (asker:Employee {employee_id: $asker_id})
                MATCH (owner:Employee {employee_id: $owner_id})
                MATCH (doc:Document {doc_id: $doc_id})
                MATCH (doc)-[:REQUIRES_CLEARANCE]->(privacy:PrivacyLevel)
                
                // Check for explicit access
                OPTIONAL MATCH (asker)-[explicit:CAN_ACCESS]->(doc)
                
                // Check direct reporting relationship
                OPTIONAL MATCH (asker)-[:REPORTS_TO]->(owner)
                OPTIONAL MATCH (owner)-[:REPORTS_TO]->(asker)
                
                // Check collaboration relationship
                OPTIONAL MATCH (asker)-[collab:COLLABORATES_WITH]-(owner)
                
                // Check trust relationship
                OPTIONAL MATCH (asker)-[trust:TRUSTS]->(owner)
                
                // Check shared team/department
                OPTIONAL MATCH (asker)-[:MEMBER_OF]->(group:Group)<-[:MEMBER_OF]-(owner)
                
                WITH asker, owner, doc, privacy, explicit, collab, trust, group,
                     CASE 
                         WHEN explicit IS NOT NULL THEN 4
                         WHEN EXISTS((asker)-[:REPORTS_TO]->(owner)) THEN 4
                         WHEN EXISTS((owner)-[:REPORTS_TO]->(asker)) THEN 3
                         WHEN trust IS NOT NULL AND trust.level >= 3 THEN 3
                         WHEN collab IS NOT NULL AND collab.frequency > 5 THEN 2
                         WHEN group IS NOT NULL THEN 2
                         WHEN asker.department = owner.department THEN 1
                         ELSE 0
                     END as relationship_strength
                
                RETURN CASE 
                    WHEN relationship_strength >= privacy.rank THEN relationship_strength
                    ELSE 0
                END as access_level
                """,
                asker_id=asker_id,
                owner_id=owner_id,
                doc_id=document['doc_id']
            )
            
            record = result.single()
            return record['access_level'] if record else 0
    
    def _synthesize_response(self, authorized_docs: List[Dict], query_topic: str) -> str:
        """Synthesize response from multiple authorized documents"""
        if not authorized_docs:
            return "No authorized content available."
        
        # Simple concatenation for POC - in production, use LLM for better synthesis
        synthesized = f"Information about '{query_topic}':\n\n"
        
        for i, doc_info in enumerate(authorized_docs, 1):
            synthesized += f"Source {i} (Access Level {doc_info['access_level']}):\n"
            synthesized += f"{doc_info['redacted_content']}\n\n"
        
        return synthesized
    
    def _create_audit_trail(self, asker_id: str, owner_id: str, query_topic: str, 
                           result: str, authorized_docs: List = None) -> Dict:
        """Create comprehensive audit trail"""
        return {
            "query_id": str(uuid.uuid4()),
            "asker_id": asker_id,
            "owner_id": owner_id,
            "query_topic": query_topic,
            "timestamp": datetime.now().isoformat(),
            "result": result,
            "documents_accessed": len(authorized_docs) if authorized_docs else 0,
            "document_ids": [doc['doc']['doc_id'] for doc in authorized_docs] if authorized_docs else [],
            "access_levels": [doc['access_level'] for doc in authorized_docs] if authorized_docs else []
        }

class DigitalTwinSystem:
    """Complete Digital Twin System with Pairwise Privacy"""
    
    def __init__(self, neo4j_uri: str, neo4j_user: str, neo4j_password: str, 
                 openai_api_key: str = None):
        self.graph_db = KnowledgeGraphDB(neo4j_uri, neo4j_user, neo4j_password)
        self.redaction_engine = RedactionEngine()
        self.privacy_engine = PairwisePrivacyEngine(self.graph_db, self.redaction_engine)
        
        # Initialize system
        self.graph_db.bootstrap_privacy_levels()
        
        if openai_api_key:
            openai.api_key = openai_api_key
    
    def setup_sample_data(self):
        """Setup sample data for testing"""
        
        # Add employees
        employees = [
            Employee("emp_001", "Alice Johnson", "Engineering Manager", "Engineering", "alice@company.com"),
            Employee("emp_002", "Bob Smith", "Senior Developer", "Engineering", "bob@company.com"),
            Employee("emp_003", "Carol Davis", "Product Manager", "Product", "carol@company.com"),
            Employee("emp_004", "David Wilson", "Developer", "Engineering", "david@company.com"),
            Employee("emp_005", "Eve Brown", "Designer", "Design", "eve@company.com")
        ]
        
        for emp in employees:
            self.graph_db.add_employee(emp)
        
        # Add relationships
        relationships = [
            ("emp_002", "emp_001", "REPORTS_TO", {"since": "2023-01-01"}),
            ("emp_004", "emp_001", "REPORTS_TO", {"since": "2023-03-01"}),
            ("emp_002", "emp_003", "COLLABORATES_WITH", {"projects": ["ProjectX"], "frequency": 8}),
            ("emp_002", "emp_004", "COLLABORATES_WITH", {"projects": ["ProjectX", "ProjectY"], "frequency": 10}),
            ("emp_001", "emp_003", "TRUSTS", {"level": 4, "context": "product_decisions"})
        ]
        
        for rel in relationships:
            self.graph_db.add_relationship(rel[0], rel[1], rel[2], rel[3])
        
        # Add sample documents
        documents = [
            Document(
                doc_id="doc_001",
                content="Q4 Engineering roadmap includes new AI features and performance improvements. Budget allocated: $500,000. Team lead: Alice Johnson (alice@company.com). Personal note: Alice mentioned she's considering a role change.",
                owner_id="emp_001",
                source_type="gdoc",
                sensitivity="team",
                topics=["Q4_roadmap", "AI_features", "budget"],
                created_at=datetime.now()
            ),
            Document(
                doc_id="doc_002", 
                content="ProjectX technical specs - using microservices architecture. Bob's implementation strategy looks solid. Meeting notes from 1-1 with Bob: he's doing great but mentioned personal stress.",
                owner_id="emp_002",
                source_type="slack",
                sensitivity="confidential", 
                topics=["ProjectX", "microservices", "technical_specs"],
                created_at=datetime.now()
            ),
            Document(
                doc_id="doc_003",
                content="Product launch strategy for Q1. Market analysis shows 40% growth potential. Competitive analysis attached. Carol's salary: $120,000.",
                owner_id="emp_003",
                source_type="email",
                sensitivity="internal",
                topics=["product_launch", "Q1_strategy", "market_analysis"],
                created_at=datetime.now()
            )
        ]
        
        for doc in documents:
            self.graph_db.add_document(doc)
    
    def query_digital_twin(self, asker_id: str, owner_id: str, query: str, context: str = None) -> AccessResult:
        """Query someone's digital twin with privacy controls"""
        return self.privacy_engine.query_with_privacy(asker_id, owner_id, query, context)
    
    def get_query_history(self, employee_id: str) -> List[Dict]:
        """Get audit trail for transparency (queries made about this employee)"""
        # In production, this would query an audit log database
        return []
    
    def close(self):
        """Cleanup resources"""
        self.graph_db.close()

def main():
    """Demo the complete system"""
    
    # Initialize system (adjust connection details as needed)
    system = DigitalTwinSystem(
        neo4j_uri="bolt://localhost:7687",
        neo4j_user="neo4j",
        neo4j_password="password"
    )
    
    try:
        # Setup sample data
        print("Setting up sample data...")
        system.setup_sample_data()
        
        # Test scenarios
        print("\n=== Digital Twin Privacy System Demo ===\n")
        
        # Scenario 1: Team member asking manager about roadmap (should get team-level access)
        print("Scenario 1: Bob (developer) asking Alice (manager) about Q4 roadmap")
        result1 = system.query_digital_twin("emp_002", "emp_001", "Q4_roadmap")
        print(f"Access Level: {result1.access_level}")
        print(f"Redaction Policy: {result1.redaction_policy}")
        print(f"Content: {result1.redacted_content[:200]}...")
        print()
        
        # Scenario 2: Cross-team query (should get limited access)
        print("Scenario 2: Eve (designer) asking Alice (eng manager) about technical specs")
        result2 = system.query_digital_twin("emp_005", "emp_001", "technical_specs")
        print(f"Access Level: {result2.access_level}")
        print(f"Redaction Policy: {result2.redaction_policy}")
        print(f"Content: {result2.redacted_content}")
        print()
        
        # Scenario 3: Collaborator asking about project (should get good access)
        print("Scenario 3: Carol (PM) asking Bob (dev) about ProjectX")
        result3 = system.query_digital_twin("emp_003", "emp_002", "ProjectX")
        print(f"Access Level: {result3.access_level}")
        print(f"Redaction Policy: {result3.redaction_policy}")
        print(f"Content: {result3.redacted_content[:200]}...")
        print()
        
        # Scenario 4: Unauthorized access attempt
        print("Scenario 4: David asking about Carol's salary information")
        result4 = system.query_digital_twin("emp_004", "emp_003", "salary")
        print(f"Access Level: {result4.access_level}")
        print(f"Redaction Policy: {result4.redaction_policy}")
        print(f"Content: {result4.redacted_content}")
        print()
        
        print("Demo completed successfully!")
        
    finally:
        system.close()

if __name__ == "__main__":
    main()