import os
import json
import shutil
import time
import torch
from flask import Flask, jsonify, request
from transformers import AutoTokenizer, AutoModel

try:
    from huggingface_hub.errors import HfHubHTTPError
except ImportError:
    HfHubHTTPError = Exception  # Fallback if not available

# Load .env file for local development
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv not available, that's okay

app = Flask(__name__)

# Configuration
MODEL_NAME = "jinaai/jina-embeddings-v3"
BATCH_SIZE = 8
# Use explicit cache directory in Docker, default cache locally
# Check if we're in Docker (app directory exists) or use default Hugging Face cache
if os.path.exists("/app"):
    CACHE_DIR = "/app/.cache/huggingface"
else:
    # Local development - use default Hugging Face cache location
    CACHE_DIR = None  # None means use default ~/.cache/huggingface

# Get Hugging Face token from environment or GCP Secrets Manager
def get_hf_token():
    """Get Hugging Face token from environment variable or GCP Secrets Manager"""
    # First, try environment variable (works for local .env file)
    token = os.environ.get("HF_TOKEN") or os.environ.get("HF_HTOKEN")
    
    if token:
        return token
    
    # If not found and running on GCP, try Secrets Manager
    if os.environ.get("GOOGLE_CLOUD_PROJECT") or os.path.exists("/var/run/secrets/google"):
        try:
            from google.cloud import secretmanager
            
            project_id = os.environ.get("GOOGLE_CLOUD_PROJECT")
            if not project_id:
                # Try to get from metadata server
                import requests
                try:
                    project_id = requests.get(
                        "http://metadata.google.internal/computeMetadata/v1/project/project-id",
                        headers={"Metadata-Flavor": "Google"},
                        timeout=2
                    ).text
                except:
                    return None
            
            secret_name = "HF_HTOKEN"  # Your secret name in Secrets Manager
            client = secretmanager.SecretManagerServiceClient()
            name = f"projects/{project_id}/secrets/{secret_name}/versions/latest"
            
            response = client.access_secret_version(request={"name": name})
            return response.payload.data.decode("UTF-8")
        except Exception as e:
            print(f"Warning: Could not load HF token from Secrets Manager: {e}")
            return None
    
    return None

HF_TOKEN = get_hf_token()
if HF_TOKEN:
    print("✓ Hugging Face token loaded")
    # Set as environment variable for transformers library
    os.environ["HF_TOKEN"] = HF_TOKEN
else:
    print("⚠ No Hugging Face token found (will use anonymous access)")

# Global variables for model and tokenizer
tokenizer = None
model = None
device = None

def clear_huggingface_cache(model_name: str):
    """Clear corrupted Hugging Face cache for a specific model"""
    from pathlib import Path
    
    # Use CACHE_DIR if set (Docker), otherwise use default location (local)
    if CACHE_DIR:
        cache_dir = Path(CACHE_DIR)
    else:
        cache_dir = Path.home() / ".cache" / "huggingface"
    
    model_cache = cache_dir / "hub" / f"models--{model_name.replace('/', '--')}"
    transformers_modules = cache_dir / "modules" / "transformers_modules" / model_name.replace("/", "_")
    
    print(f"Clearing cache for {model_name}...")
    print(f"Cache directory: {cache_dir}")
    
    if model_cache.exists():
        print(f"Removing model cache: {model_cache}")
        shutil.rmtree(model_cache, ignore_errors=True)
    
    if transformers_modules.exists():
        print(f"Removing transformers modules cache: {transformers_modules}")
        shutil.rmtree(transformers_modules, ignore_errors=True)
    
    print("Cache cleared. Will re-download model...")


def initialize_model():
    """Initialize the embedding model and tokenizer"""
    global tokenizer, model, device
    
    if tokenizer is not None and model is not None:
        return  # Already initialized
    
    print("Initializing device...")
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("Using device:", device)
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            # First attempt: try to load from cache only (if model was downloaded during build)
            local_files_only = (attempt == 0)
            
            # Prepare kwargs for model loading
            load_kwargs = {
                "trust_remote_code": True,
                "local_files_only": local_files_only
            }
            
            # Only set cache_dir if we have an explicit one (Docker), otherwise use default
            if CACHE_DIR:
                # Ensure cache directory exists
                os.makedirs(CACHE_DIR, exist_ok=True)
                load_kwargs["cache_dir"] = CACHE_DIR
            
            # Add token if available (helps with rate limits if download is needed)
            if HF_TOKEN and not local_files_only:
                load_kwargs["token"] = HF_TOKEN
            
            print(f"Loading tokenizer (attempt {attempt + 1}/{max_retries}, local_files_only={local_files_only})...")
            print(f"Cache directory: {CACHE_DIR or 'default (~/.cache/huggingface)'}")
            tokenizer = AutoTokenizer.from_pretrained(
                MODEL_NAME,
                **load_kwargs
            )
            
            print(f"Loading model (attempt {attempt + 1}/{max_retries}, local_files_only={local_files_only})...")
            model = AutoModel.from_pretrained(
                MODEL_NAME,
                **load_kwargs
            ).to(device).half()
            
            model.eval()
            torch.set_grad_enabled(False)
            print("Model loaded and ready")
            return  # Success!
            
        except (FileNotFoundError, OSError, ValueError, AttributeError) as e:
            # ValueError/AttributeError can occur when local_files_only=True but files aren't found
            # AttributeError can happen with 'NoneType' errors when cache isn't properly set up
            error_str = str(e)
            
            # If we tried local_files_only and it failed, retry without it
            if attempt == 0 and ("not found" in error_str.lower() or "local_files_only" in error_str.lower() or "NoneType" in error_str or "endswith" in error_str):
                print(f"Model not found in cache (error: {error_str[:100]}), will try downloading on next attempt...")
                continue  # Retry without local_files_only
            
            # Check if it's a rate limit error (429)
            if "429" in error_str or "Too Many Requests" in error_str or "rate limit" in error_str.lower():
                wait_time = (2 ** attempt) * 60  # Exponential backoff: 60s, 120s, 240s
                if attempt < max_retries - 1:
                    print(f"Rate limited (429). Waiting {wait_time}s before retry...")
                    time.sleep(wait_time)
                else:
                    print(f"Rate limited after {max_retries} attempts. Model may be cached from build.")
                    raise
            elif attempt < max_retries - 1:
                print(f"Error loading model: {e}")
                print("Clearing cache and retrying...")
                clear_huggingface_cache(MODEL_NAME)
            else:
                print(f"Failed to load model after {max_retries} attempts")
                raise
        except HfHubHTTPError as e:
            if hasattr(e, 'response') and e.response.status_code == 429:  # Rate limit
                wait_time = (2 ** attempt) * 60  # Exponential backoff: 60s, 120s, 240s
                if attempt < max_retries - 1:
                    print(f"Rate limited (429). Waiting {wait_time}s before retry...")
                    time.sleep(wait_time)
                else:
                    print(f"Rate limited after {max_retries} attempts. Model may be cached from build.")
                    raise
            else:
                raise


def embed_batch(texts: list[str]) -> list[list[float]]:
    """Generate embeddings for a batch of texts"""
    if not texts:
        return []
    
    inputs = tokenizer(
        texts,
        return_tensors="pt",
        padding=True,
        truncation=True,
        max_length=8192
    )
    
    inputs = {k: v.to(device, non_blocking=True) for k, v in inputs.items()}
    
    with torch.no_grad():
        outputs = model(**inputs)
    
    embeddings = outputs.last_hidden_state.mean(dim=1)
    return embeddings.cpu().tolist()


def normalize_cve(event: dict) -> dict:
    """Normalize CVE event data"""
    payload = event.get("payload", {})
    metrics = payload.get("metrics", {})
    
    cvss31 = (metrics.get("cvssV3_1") or {}).get("data", {})
    epss = (metrics.get("epss") or {}).get("data", {})
    
    return {
        "cve_id": payload.get("cve_id"),
        "title": payload.get("title", ""),
        "description": payload.get("description", ""),
        "vendors": payload.get("vendors") or [],
        "weaknesses": payload.get("weaknesses") or [],
        "cvss_score": cvss31.get("score"),
        "cvss_vector": cvss31.get("vector"),
        "epss_score": epss.get("score"),
        "updated_at": payload.get("updated_at"),
        "is_deleted": (event.get("source_metadata") or {}).get("is_deleted", False),
        "change_type": (event.get("source_metadata") or {}).get("change_type")
    }


def build_document(cve: dict) -> str:
    """Build a structured document string from CVE data"""
    parts = [
        f"CVE ID: {cve['cve_id']}",
        f"Title: {cve['title']}",
        f"Description: {cve['description']}",
        f"Vendors: {', '.join(cve['vendors'])}",
        f"Weaknesses: {', '.join(cve['weaknesses'])}"
    ]
    
    if cve["cvss_score"] is not None:
        parts.append(f"CVSS v3.1 Score: {cve['cvss_score']}")
    if cve["cvss_vector"]:
        parts.append(f"CVSS Vector: {cve['cvss_vector']}")
    if cve["epss_score"] is not None:
        parts.append(f"EPSS Score: {cve['epss_score']}")
    
    return "\n".join(parts)


@app.route("/", methods=["GET", "POST"])
def main():
    """Main endpoint - GET for health check, POST for all embedding processing"""
    # Handle GET request (health check)
    if request.method == "GET":
        return jsonify({
            "status": "ok",
            "message": "service is running",
            "model_loaded": model is not None
        })
    
    # Handle POST request (embeddings)
    if model is None or tokenizer is None:
        return jsonify({"error": "Model not initialized"}), 503
    
    try:
        documents = []
        cve_meta = []
        skipped = 0
        
        # Check if file was uploaded (multipart/form-data)
        if 'file' in request.files:
            file = request.files['file']
            if file.filename != '':
                # Process JSONL file
                events = []
                skipped = 0
                
                for line_num, line in enumerate(file.stream, start=1):
                    line = line.decode('utf-8').strip()
                    if not line:
                        continue
                    
                    try:
                        event = json.loads(line)
                        if event.get("source_metadata", {}).get("is_deleted", False):
                            skipped += 1
                            continue
                        if not event.get("payload", {}).get("description"):
                            skipped += 1
                            continue
                        events.append(event)
                    except json.JSONDecodeError as e:
                        print(f"Skipping malformed line {line_num}: {e}")
                        skipped += 1
                        continue
                
                if not events:
                    return jsonify({
                        "error": "No valid CVE events found in file",
                        "skipped": skipped
                    }), 400
                
                # Process CVE events from file
                for event in events:
                    cve = normalize_cve(event)
                    document = build_document(cve)
                    documents.append(document)
                    cve_meta.append({
                        "cve_id": cve["cve_id"],
                        "title": cve["title"]
                    })
        
        # Check for JSON data
        elif request.is_json:
            data = request.get_json()
            
            if not data:
                return jsonify({"error": "No data provided"}), 400
            
            # Handle plain text embeddings
            if "text" in data:
                texts = [data["text"]]
                embeddings = embed_batch(texts)
                return jsonify({
                    "embeddings": embeddings,
                    "count": len(embeddings),
                    "dimension": len(embeddings[0]) if embeddings else 0
                }), 200
            
            elif "texts" in data:
                texts = data["texts"]
                if not isinstance(texts, list):
                    return jsonify({"error": "texts must be a list"}), 400
                embeddings = embed_batch(texts)
                return jsonify({
                    "embeddings": embeddings,
                    "count": len(embeddings),
                    "dimension": len(embeddings[0]) if embeddings else 0
                }), 200
            
            # Handle CVE events (single or batch)
            elif "payload" in data or "events" in data:
                if "events" in data:
                    # Batch CVE events
                    events = data["events"]
                    if not isinstance(events, list):
                        return jsonify({"error": "events must be a list"}), 400
                else:
                    # Single CVE event
                    events = [data]
                
                for event in events:
                    cve = normalize_cve(event)
                    if cve["is_deleted"]:
                        continue
                    if not cve["description"]:
                        continue
                    document = build_document(cve)
                    documents.append(document)
                    cve_meta.append({
                        "cve_id": cve["cve_id"],
                        "title": cve["title"]
                    })
                
                if not documents:
                    return jsonify({"error": "No valid CVE documents to process"}), 400
            else:
                return jsonify({
                    "error": "Invalid request. Provide: 'file' (multipart), 'text'/'texts' (JSON), or CVE events (JSON)"
                }), 400
        else:
            return jsonify({
                "error": "No file or JSON data provided. Use multipart/form-data with 'file' field or JSON with 'text'/'texts'/'events'"
            }), 400
        
        # Process documents in batches (for CVE events from file or JSON)
        if documents:
            all_embeddings = []
            for i in range(0, len(documents), BATCH_SIZE):
                batch = documents[i:i + BATCH_SIZE]
                embeddings = embed_batch(batch)
                all_embeddings.extend(embeddings)
            
            response = {
                "results": [
                    {
                        "cve_id": meta["cve_id"],
                        "title": meta["title"],
                        "embedding": emb,
                        "dimension": len(emb)
                    }
                    for meta, emb in zip(cve_meta, all_embeddings)
                ],
                "count": len(all_embeddings)
            }
            
            if skipped > 0:
                response["skipped"] = skipped
            
            return jsonify(response), 200
        
        return jsonify({"error": "No data to process"}), 400
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Initialize model at server startup
# This runs when the module is imported (works for both direct execution and WSGI servers)
print("Starting model initialization at server startup...")
try:
    initialize_model()
    print("Model initialization completed successfully!")
except Exception as e:
    print(f"ERROR: Model initialization failed: {e}")
    print("Server will start but embedding endpoints will not work until model is loaded.")
    # Don't raise - allow server to start and retry later
    # The model may be in cache from Docker build, so it should work on next request


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8080))
    print(f"Starting Flask server on port {port}...")
    app.run(host="0.0.0.0", port=port)

