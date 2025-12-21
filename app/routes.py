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

app = Flask(__name__)

# Configuration
MODEL_NAME = "jinaai/jina-embeddings-v3"
BATCH_SIZE = 8

# Global variables for model and tokenizer
tokenizer = None
model = None
device = None

def clear_huggingface_cache(model_name: str):
    """Clear corrupted Hugging Face cache for a specific model"""
    import os
    from pathlib import Path
    
    cache_dir = Path.home() / ".cache" / "huggingface"
    model_cache = cache_dir / "hub" / f"models--{model_name.replace('/', '--')}"
    transformers_modules = cache_dir / "modules" / "transformers_modules" / model_name.replace("/", "_")
    
    print(f"Clearing cache for {model_name}...")
    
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
            print(f"Loading tokenizer (attempt {attempt + 1}/{max_retries})...")
            tokenizer = AutoTokenizer.from_pretrained(
                MODEL_NAME,
                trust_remote_code=True
            )
            
            print(f"Loading model (attempt {attempt + 1}/{max_retries})...")
            model = AutoModel.from_pretrained(
                MODEL_NAME,
                trust_remote_code=True
            ).to(device).half()
            
            model.eval()
            torch.set_grad_enabled(False)
            print("Model loaded and ready")
            return  # Success!
            
        except (FileNotFoundError, OSError) as e:
            error_str = str(e)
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


@app.route("/", methods=["GET"])
def health_check():
    """Health check endpoint"""
    return jsonify({
        "status": "ok",
        "message": "service is running",
        "model_loaded": model is not None
    })


@app.route("/embed", methods=["POST"])
def embed_text():
    """Embed a single text or batch of texts"""
    if model is None or tokenizer is None:
        return jsonify({"error": "Model not initialized"}), 503
    
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({"error": "No JSON data provided"}), 400
        
        # Handle single text
        if "text" in data:
            texts = [data["text"]]
        # Handle batch of texts
        elif "texts" in data:
            texts = data["texts"]
            if not isinstance(texts, list):
                return jsonify({"error": "texts must be a list"}), 400
        else:
            return jsonify({"error": "Must provide 'text' or 'texts' field"}), 400
        
        if not texts:
            return jsonify({"error": "No texts provided"}), 400
        
        # Generate embeddings
        embeddings = embed_batch(texts)
        
        response = {
            "embeddings": embeddings,
            "count": len(embeddings),
            "dimension": len(embeddings[0]) if embeddings else 0
        }
        
        return jsonify(response), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/embed/cve", methods=["POST"])
def embed_cve():
    """Embed a CVE event (normalized and structured)"""
    if model is None or tokenizer is None:
        return jsonify({"error": "Model not initialized"}), 503
    
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({"error": "No JSON data provided"}), 400
        
        # Normalize CVE data
        cve = normalize_cve(data)
        
        if cve["is_deleted"]:
            return jsonify({"error": "CVE is marked as deleted"}), 400
        
        if not cve["description"]:
            return jsonify({"error": "CVE description is required"}), 400
        
        # Build document and embed
        document = build_document(cve)
        embeddings = embed_batch([document])
        
        response = {
            "cve_id": cve["cve_id"],
            "document": document,
            "embedding": embeddings[0],
            "dimension": len(embeddings[0]) if embeddings else 0
        }
        
        return jsonify(response), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/embed/batch-cve", methods=["POST"])
def embed_batch_cve():
    """Embed a batch of CVE events"""
    if model is None or tokenizer is None:
        return jsonify({"error": "Model not initialized"}), 503
    
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({"error": "No JSON data provided"}), 400
        
        if "events" not in data or not isinstance(data["events"], list):
            return jsonify({"error": "Must provide 'events' as a list"}), 400
        
        documents = []
        cve_meta = []
        
        for event in data["events"]:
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
        
        # Process in batches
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
        
        return jsonify(response), 200
        
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/embed/file", methods=["POST"])
def embed_file():
    """Process a JSONL file upload and return embeddings"""
    if model is None or tokenizer is None:
        return jsonify({"error": "Model not initialized"}), 503
    
    try:
        # Check if file was uploaded
        if 'file' not in request.files:
            return jsonify({"error": "No file provided. Use 'file' field in multipart/form-data"}), 400
        
        file = request.files['file']
        
        if file.filename == '':
            return jsonify({"error": "No file selected"}), 400
        
        # Read JSONL file
        events = []
        skipped = 0
        
        for line_num, line in enumerate(file.stream, start=1):
            line = line.decode('utf-8').strip()
            if not line:
                continue
            
            try:
                event = json.loads(line)
                
                # Skip deleted events
                if event.get("source_metadata", {}).get("is_deleted", False):
                    skipped += 1
                    continue
                
                # Skip events without description
                payload = event.get("payload", {})
                if not payload.get("description"):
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
        
        # Process events using existing batch logic
        documents = []
        cve_meta = []
        
        for event in events:
            cve = normalize_cve(event)
            document = build_document(cve)
            documents.append(document)
            cve_meta.append({
                "cve_id": cve["cve_id"],
                "title": cve["title"]
            })
        
        # Process in batches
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
            "count": len(all_embeddings),
            "skipped": skipped
        }
        
        return jsonify(response), 200
        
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

