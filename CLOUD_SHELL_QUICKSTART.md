# Quick Test in Cloud Shell (File from Repo)

Since your `opencve_cdc.jsonl` is in the code repository, here's how to test:

## Method 1: Clone the Repo in Cloud Shell

```bash
# Clone your repository
git clone <your-repo-url>
cd <repo-directory>

# Get your service URL
SERVICE_URL=$(gcloud run services describe embedding-service \
  --region us-central1 \
  --format 'value(status.url)')

# Test with the file from repo
curl -X POST "$SERVICE_URL/embed/file" \
  -F "file=@opencve_cdc.jsonl" \
  -o embeddings.json

# View results
head -50 embeddings.json
```

## Method 2: Download File from Repo (if public)

If your repo is public on GitHub/GitLab:

```bash
# Download the file directly
curl -O https://raw.githubusercontent.com/<user>/<repo>/<branch>/opencve_cdc.jsonl

# Then test
SERVICE_URL=$(gcloud run services describe embedding-service \
  --region us-central1 \
  --format 'value(status.url)')

curl -X POST "$SERVICE_URL/embed/file" \
  -F "file=@opencve_cdc.jsonl" \
  -o embeddings.json
```

## Method 3: Use the Test Script

1. Clone your repo in Cloud Shell
2. Run the test script:

```bash
chmod +x test_from_repo.sh
./test_from_repo.sh
```

## Method 4: Quick Health Check + Small Test

If you just want to verify the service works:

```bash
# Get service URL
SERVICE_URL=$(gcloud run services describe embedding-service \
  --region us-central1 \
  --format 'value(status.url)')

# Health check
curl $SERVICE_URL/

# Test with a simple text
curl -X POST "$SERVICE_URL/embed" \
  -H "Content-Type: application/json" \
  -d '{"text": "Test CVE vulnerability"}'
```

## All-in-One Command

```bash
# Clone, get URL, and test (replace with your repo URL)
git clone <your-repo-url> && \
cd <repo-name> && \
SERVICE_URL=$(gcloud run services describe embedding-service --region us-central1 --format 'value(status.url)') && \
curl -X POST "$SERVICE_URL/embed/file" -F "file=@opencve_cdc.jsonl" -o embeddings.json && \
echo "Done! Check embeddings.json"
```

