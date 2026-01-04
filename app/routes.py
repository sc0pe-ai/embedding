import os
import json
from flask import Flask, jsonify, request
from fastembed import TextEmbedding

# Load .env file for local development
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # dotenv not available, that's okay

app = Flask(__name__)

# Configuration
MODEL_NAME = "jinaai/jina-embeddings-v2-base-code"
BATCH_SIZE = 8

# Set cache directory for Docker (optional, FastEmbed has defaults)
if os.path.exists("/app"):
    cache_path = "/app/.cache/fastembed"
    os.makedirs(cache_path, exist_ok=True)
    os.environ["FASTEMBED_CACHE_PATH"] = cache_path

# Global variable for embedding model
embedding_model = None


def initialize_model():
    """Initialize the FastEmbed model"""
    global embedding_model
    
    if embedding_model is not None:
        return  # Already initialized
    
    print(f"Loading FastEmbed model: {MODEL_NAME}...")
    cache_info = os.environ.get("FASTEMBED_CACHE_PATH", "default (~/.cache/fastembed)")
    print(f"Cache path: {cache_info}")
    
    try:
        embedding_model = TextEmbedding(model_name=MODEL_NAME)
        print("✓ Model loaded and ready")
    except Exception as e:
        print(f"ERROR: Failed to load model: {e}")
        import traceback
        traceback.print_exc()
        raise


def embed_batch(texts: list[str]) -> list[list[float]]:
    """Generate embeddings for a batch of texts using FastEmbed"""
    if not texts:
        return []
    
    if embedding_model is None:
        raise RuntimeError("Model not initialized")
    
    # FastEmbed's embed() returns an iterator of numpy arrays, convert to lists
    # It handles batching and tokenization internally
    embeddings = []
    for emb in embedding_model.embed(texts):
        # Convert numpy array to Python list for JSON serialization
        if hasattr(emb, 'tolist'):
            embeddings.append(emb.tolist())
        else:
            embeddings.append(list(emb))
    return embeddings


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
            "model_loaded": embedding_model is not None,
            "model_name": MODEL_NAME
        })
    
    # Handle POST request (embeddings)
    if embedding_model is None:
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
