# Embedding Service

A Flask-based embedding service using FastEmbed with Jina AI embeddings v2-base-code model, designed to run on GCP Cloud Run.

## Local Development Setup

### 1. Create and activate virtual environment

```bash
# Create virtual environment
python3 -m venv venv

# Activate virtual environment
# On macOS/Linux:
source venv/bin/activate
# On Windows:
# venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

**Note:** The first installation will download FastEmbed and its dependencies. The model will be downloaded on first use (or during Docker build).

### 3. Run the Flask server

```bash
python app/routes.py
```

The server will start on `http://localhost:8080`. 

**Important:** On the first request, the model will be downloaded and cached (this may take a few minutes). Subsequent requests will be faster as the model is cached. The model uses FastEmbed which is optimized for fast inference with ONNX Runtime.

### 4. Test the service

#### Option A: Use the test script

```bash
# Install requests if not already installed
pip install requests

# Run the test script
python test_local.py
```

#### Option B: Use curl commands

**Health check:**
```bash
curl http://localhost:8080/
```

**Embed single text:**
```bash
curl -X POST http://localhost:8080/embed \
  -H "Content-Type: application/json" \
  -d '{"text": "This is a test sentence."}'
```

**Embed multiple texts:**
```bash
curl -X POST http://localhost:8080/embed \
  -H "Content-Type: application/json" \
  -d '{"texts": ["First sentence.", "Second sentence."]}'
```

**Embed CVE event:**
```bash
curl -X POST http://localhost:8080/embed/cve \
  -H "Content-Type: application/json" \
  -d '{
    "payload": {
      "cve_id": "CVE-2024-0001",
      "title": "Test CVE",
      "description": "Test description",
      "vendors": ["vendor1"],
      "weaknesses": ["CWE-79"]
    },
    "source_metadata": {
      "is_deleted": false
    }
  }'
```

## API Endpoints

- `GET /` - Health check
- `POST /embed` - Embed single text or batch of texts
- `POST /embed/cve` - Embed a single CVE event
- `POST /embed/batch-cve` - Embed multiple CVE events
- `POST /embed/file` - Upload and process a JSONL file (multipart/form-data)

## Docker Build (for Cloud Run)

```bash
# Build the Docker image
docker build -t embedding-service .

# Run locally with Docker
docker run -p 8080:8080 embedding-service
```

## Processing JSONL Files

### Option 1: File Upload Endpoint (Recommended for Cloud Run)

**Using curl:**
```bash
# Local
curl -X POST http://localhost:8080/embed/file \
  -F "file=@opencve_cdc.jsonl" \
  -o embeddings.json

# Cloud Run (replace with your service URL)
curl -X POST https://your-service-url.run.app/embed/file \
  -F "file=@opencve_cdc.jsonl" \
  -o embeddings.json
```

**Using the upload script:**
```bash
# Set your service URL
export EMBEDDING_SERVICE_URL="https://your-service-url.run.app"

# Make script executable
chmod +x upload_file.sh

# Upload file
./upload_file.sh opencve_cdc.jsonl
```

**Using Python script:**
```bash
# Set service URL
export EMBEDDING_SERVICE_URL="https://your-service-url.run.app"

# Use upload mode
python3 scripts/process_jsonl.py opencve_cdc.jsonl --upload
```

### Option 2: Batch Processing (for large files or custom batching)

```bash
# Set service URL for Cloud Run
export EMBEDDING_SERVICE_URL="https://your-service-url.run.app"

# Process file in batches
python3 scripts/process_jsonl.py opencve_cdc.jsonl

# Process limited items
python3 scripts/process_jsonl.py opencve_cdc.jsonl 10
```

## Deployment to GCP Cloud Run

The `cloudbuild.yaml` file is configured for automatic deployment via Cloud Build. The service will be deployed with:
- 4GB memory
- 2 CPUs
- 300s timeout
- Up to 10 instances

### Using the Service on Cloud Run

After deployment, get your service URL:
```bash
gcloud run services describe embedding-service --region us-central1 --format 'value(status.url)'
```

Then use it to process files:
```bash
# Set the service URL
export EMBEDDING_SERVICE_URL="https://your-service-url.run.app"

# Upload and process a file
curl -X POST "$EMBEDDING_SERVICE_URL/embed/file" \
  -F "file=@opencve_cdc.jsonl" \
  -o embeddings.json
```
