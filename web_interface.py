"""
Simple web interface for the Digital Twin Privacy System
"""

from flask import Flask, request, jsonify, render_template_string
from knowledge_graph import DigitalTwinSystem
import json

app = Flask(__name__)

# Initialize system
system = DigitalTwinSystem(
    neo4j_uri="bolt://localhost:7687",
    neo4j_user="neo4j",
    neo4j_password="password"
)

HTML_TEMPLATE = """
<!DOCTYPE html>
<html>
<head>
    <title>Digital Twin Privacy System</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 40px; }
        .container { max-width: 800px; margin: 0 auto; }
        .form-group { margin: 15px 0; }
        label { display: block; margin-bottom: 5px; font-weight: bold; }
        input, select, textarea { width: 100%; padding: 8px; margin-bottom: 10px; }
        button { background: #007cba; color: white; padding: 10px 20px; border: none; cursor: pointer; }
        button:hover { background: #005a87; }
        .result { background: #f5f5f5; padding: 15px; margin: 20px 0; border-radius: 5px; }
        .access-level { font-weight: bold; color: #007cba; }
        .error { color: red; }
        .success { color: green; }
    </style>
</head>
<body>
    <div class="container">
        <h1>🤖 Digital Twin Privacy System</h1>
        <p>Query employee digital twins with automatic privacy controls</p>
        
        <form id="queryForm">
            <div class="form-group">
                <label>Asker ID:</label>
                <select id="askerId">
                    <option value="emp_001">emp_001 - Alice Johnson (Engineering Manager)</option>
                    <option value="emp_002">emp_002 - Bob Smith (Senior Developer)</option>
                    <option value="emp_003">emp_003 - Carol Davis (Product Manager)</option>
                    <option value="emp_004">emp_004 - David Wilson (Developer)</option>
                    <option value="emp_005">emp_005 - Eve Brown (Designer)</option>
                </select>
            </div>
            
            <div class="form-group">
                <label>Owner ID (whose twin to query):</label>
                <select id="ownerId">
                    <option value="emp_001">emp_001 - Alice Johnson (Engineering Manager)</option>
                    <option value="emp_002">emp_002 - Bob Smith (Senior Developer)</option>
                    <option value="emp_003">emp_003 - Carol Davis (Product Manager)</option>
                    <option value="emp_004">emp_004 - David Wilson (Developer)</option>
                    <option value="emp_005">emp_005 - Eve Brown (Designer)</option>
                </select>
            </div>
            
            <div class="form-group">
                <label>Query:</label>
                <input type="text" id="query" placeholder="e.g., Q4_roadmap, ProjectX, salary" />
            </div>
            
            <div class="form-group">
                <label>Context (optional):</label>
                <input type="text" id="context" placeholder="e.g., meeting, project_discussion" />
            </div>
            
            <button type="submit">Query Digital Twin</button>
        </form>
        
        <div id="result"></div>
    </div>

    <script>
        document.getElementById('queryForm').addEventListener('submit', async function(e) {
            e.preventDefault();
            
            const askerId = document.getElementById('askerId').value;
            const ownerId = document.getElementById('ownerId').value;
            const query = document.getElementById('query').value;
            const context = document.getElementById('context').value;
            
            const resultDiv = document.getElementById('result');
            resultDiv.innerHTML = '<p>Processing query...</p>';
            
            try {
                const response = await fetch('/api/query', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json',
                    },
                    body: JSON.stringify({
                        asker_id: askerId,
                        owner_id: ownerId,
                        query: query,
                        context: context
                    })
                });
                
                const data = await response.json();
                
                if (data.success) {
                    const result = data.result;
                    resultDiv.innerHTML = `
                        <div class="result">
                            <h3>Query Result</h3>
                            <p><strong>Access Level:</strong> <span class="access-level">${result.access_level}/5</span></p>
                            <p><strong>Redaction Policy:</strong> ${result.redaction_policy}</p>
                            <p><strong>Authorized:</strong> <span class="${result.authorized ? 'success' : 'error'}">${result.authorized ? 'Yes' : 'No'}</span></p>
                            <div>
                                <strong>Content:</strong>
                                <textarea readonly rows="8">${result.redacted_content}</textarea>
                            </div>
                            <details>
                                <summary>Audit Trail</summary>
                                <pre>${JSON.stringify(result.audit_trail, null, 2)}</pre>
                            </details>
                        </div>
                    `;
                } else {
                    resultDiv.innerHTML = `<div class="result error"><p>Error: ${data.error}</p></div>`;
                }
            } catch (error) {
                resultDiv.innerHTML = `<div class="result error"><p>Network error: ${error.message}</p></div>`;
            }
        });
    </script>
</body>
</html>
"""

@app.route('/')
def index():
    """Serve the web interface"""
    return render_template_string(HTML_TEMPLATE)

@app.route('/api/query', methods=['POST'])
def api_query():
    """API endpoint for querying digital twins"""
    try:
        data = request.json
        asker_id = data.get('asker_id')
        owner_id = data.get('owner_id')
        query = data.get('query')
        context = data.get('context')
        
        if not all([asker_id, owner_id, query]):
            return jsonify({'success': False, 'error': 'Missing required fields'})
        
        # Query the digital twin
        result = system.query_digital_twin(asker_id, owner_id, query, context)
        
        return jsonify({
            'success': True,
            'result': {
                'authorized': result.authorized,
                'access_level': result.access_level,
                'redacted_content': result.redacted_content,
                'redaction_policy': result.redaction_policy,
                'audit_trail': result.audit_trail
            }
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/api/setup-data', methods=['POST'])
def setup_data():
    """API endpoint to setup sample data"""
    try:
        system.setup_sample_data()
        return jsonify({'success': True, 'message': 'Sample data setup complete'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

if __name__ == '__main__':
    # Setup sample data on startup
    system.setup_sample_data()
    app.run(debug=True, host='0.0.0.0', port=8000)