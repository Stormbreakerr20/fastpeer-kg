"""
Test suite for the Digital Twin Privacy System
"""

import unittest
from datetime import datetime
from knowledge_graph import DigitalTwinSystem, Document, Employee

class TestDigitalTwinSystem(unittest.TestCase):
    
    @classmethod
    def setUpClass(cls):
        """Setup test system"""
        cls.system = DigitalTwinSystem(
            neo4j_uri="bolt://localhost:7687",
            neo4j_user="neo4j", 
            neo4j_password="password"
        )
        cls.system.setup_sample_data()
    
    @classmethod
    def tearDownClass(cls):
        """Cleanup"""
        cls.system.close()
    
    def test_owner_full_access(self):
        """Test that document owner has full access"""
        result = self.system.query_digital_twin("emp_001", "emp_001", "Q4_roadmap")
        self.assertTrue(result.authorized)
        self.assertEqual(result.access_level, 5)
        self.assertEqual(result.redaction_policy, "full_access")
    
    def test_direct_report_access(self):
        """Test direct report has good access to manager's documents"""
        result = self.system.query_digital_twin("emp_002", "emp_001", "Q4_roadmap") 
        self.assertTrue(result.authorized)
        self.assertGreaterEqual(result.access_level, 3)
    
    def test_cross_team_limited_access(self):
        """Test cross-team queries get limited access"""
        result = self.system.query_digital_twin("emp_005", "emp_001", "Q4_roadmap")
        # Designer asking engineering manager - should get minimal access
        self.assertLessEqual(result.access_level, 2)
    
    def test_sensitive_content_redaction(self):
        """Test that sensitive content is properly redacted"""
        result = self.system.query_digital_twin("emp_004", "emp_003", "salary")
        # Should redact salary information for unauthorized access
        self.assertNotIn("$120,000", result.redacted_content)
    
    def test_collaboration_access(self):
        """Test that collaborators get appropriate access"""
        result = self.system.query_digital_twin("emp_003", "emp_002", "ProjectX")
        # PM asking developer about shared project
        self.assertTrue(result.authorized)
        self.assertGreaterEqual(result.access_level, 2)
    
    def test_audit_trail_creation(self):
        """Test that audit trails are properly created"""
        result = self.system.query_digital_twin("emp_002", "emp_001", "Q4_roadmap")
        self.assertIn("query_id", result.audit_trail)
        self.assertIn("timestamp", result.audit_trail)
        self.assertEqual(result.audit_trail["asker_id"], "emp_002")
        self.assertEqual(result.audit_trail["owner_id"], "emp_001")

if __name__ == "__main__":
    unittest.main()