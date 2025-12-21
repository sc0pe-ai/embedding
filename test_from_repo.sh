#!/bin/bash
# Test script for Cloud Shell - assumes the repo is cloned or file is accessible

echo "Testing Embedding Service with file from repo"
echo ""

# Get service URL
SERVICE_URL=$(gcloud run services describe embedding-service \
  --region us-central1 \
  --format 'value(status.url)')

echo "Service URL: $SERVICE_URL"
echo ""

# Option 1: If you cloned the repo in Cloud Shell
if [ -f "opencve_cdc.jsonl" ]; then
    echo "Found opencve_cdc.jsonl in current directory"
    echo "Uploading to service..."
    curl -X POST "$SERVICE_URL/embed/file" \
      -F "file=@opencve_cdc.jsonl" \
      -o embeddings.json
    
    echo "✓ Processing complete!"
    echo "Results saved to embeddings.json"
    echo ""
    echo "First result preview:"
    cat embeddings.json | python3 -m json.tool | head -30

# Option 2: Clone the repo first
else
    echo "File not found. Options:"
    echo ""
    echo "1. Clone your repo:"
    echo "   git clone <your-repo-url>"
    echo "   cd <repo-name>"
    echo "   ./test_from_repo.sh"
    echo ""
    echo "2. Or download from GitHub/GitLab if public:"
    echo "   curl -O https://raw.githubusercontent.com/<user>/<repo>/main/opencve_cdc.jsonl"
    echo ""
    echo "3. Or test with a small sample first:"
    echo "   curl -X POST \"$SERVICE_URL/embed\" \\"
    echo "     -H \"Content-Type: application/json\" \\"
    echo "     -d '{\"text\": \"Test sentence\"}'"
fi

