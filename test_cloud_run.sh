#!/bin/bash

# Get service URL
SERVICE_URL=$(gcloud run services describe embedding-service \
  --region us-central1 \
  --format 'value(status.url)')

echo "Testing service at: $SERVICE_URL"
echo ""

# Health check
echo "1. Health check:"
curl -s $SERVICE_URL/ | python3 -m json.tool
echo ""

# Test single text embedding
echo "2. Testing single text embedding:"
curl -s -X POST "$SERVICE_URL/embed" \
  -H "Content-Type: application/json" \
  -d '{"text": "Test sentence for embedding"}' | python3 -m json.tool | head -10
echo ""

# Upload file (if it exists)
if [ -f "opencve_cdc.jsonl" ]; then
    echo "3. Uploading file (this may take a few minutes)..."
    curl -X POST "$SERVICE_URL/embed/file" \
      -F "file=@opencve_cdc.jsonl" \
      -o embeddings.json
    
    echo "Results saved to embeddings.json"
    echo "First result:"
    cat embeddings.json | python3 -m json.tool | head -30
else
    echo "3. File opencve_cdc.jsonl not found. Upload it first."
fi

