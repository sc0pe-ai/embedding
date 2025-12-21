#!/bin/bash
# Test the local server running in Cloud Shell

echo "Testing local embedding service..."
echo ""

# Test health check
echo "1. Health check:"
curl -s http://localhost:8080/ | python3 -m json.tool
echo ""

# Test with the JSONL file from repo
if [ -f "opencve_cdc.jsonl" ]; then
    echo "2. Uploading opencve_cdc.jsonl (this may take a few minutes)..."
    curl -X POST http://localhost:8080/embed/file \
      -F "file=@opencve_cdc.jsonl" \
      -o embeddings.json
    
    echo ""
    echo "✓ Processing complete!"
    echo "Results saved to embeddings.json"
    echo ""
    echo "First result preview:"
    cat embeddings.json | python3 -m json.tool | head -30
else
    echo "2. File opencve_cdc.jsonl not found in current directory"
fi

