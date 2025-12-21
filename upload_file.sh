#!/bin/bash
# Simple script to upload a JSONL file to the embedding service

# Set your Cloud Run service URL here
# For local testing: SERVICE_URL="http://localhost:8080"
# For Cloud Run: SERVICE_URL="https://your-service-url.run.app"
SERVICE_URL="${EMBEDDING_SERVICE_URL:-http://localhost:8080}"

if [ -z "$1" ]; then
    echo "Usage: ./upload_file.sh <jsonl_file>"
    echo "Example: ./upload_file.sh opencve_cdc.jsonl"
    exit 1
fi

FILE="$1"

if [ ! -f "$FILE" ]; then
    echo "Error: File not found: $FILE"
    exit 1
fi

echo "Uploading $FILE to $SERVICE_URL..."
echo ""

curl -X POST "$SERVICE_URL/embed/file" \
  -F "file=@$FILE" \
  -o "${FILE%.jsonl}.embeddings.json"

echo ""
echo "Results saved to: ${FILE%.jsonl}.embeddings.json"

