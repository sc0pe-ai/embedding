#!/usr/bin/env python3
"""
Pre-download the FastEmbed model during Docker build
"""
import os
import sys
from fastembed import TextEmbedding

MODEL_NAME = "jinaai/jina-embeddings-v2-base-code"

# Set cache directory for Docker (optional, FastEmbed has defaults)
if os.path.exists("/app"):
    # In Docker, use explicit cache path
    cache_path = "/app/.cache/fastembed"
    os.makedirs(cache_path, exist_ok=True)
    # FastEmbed will use this if we set the environment variable
    os.environ["FASTEMBED_CACHE_PATH"] = cache_path

print(f"Pre-loading FastEmbed model: {MODEL_NAME}")
print(f"Cache path: {os.environ.get('FASTEMBED_CACHE_PATH', 'default (~/.cache/fastembed)')}")
print("This will download the model files if not cached...")
print("This may take several minutes...")

try:
    # Initialize model - this will download if needed
    # FastEmbed handles caching automatically
    model = TextEmbedding(model_name=MODEL_NAME)
    
    # Test embedding to ensure model works
    test_text = "Test embedding for model verification"
    print("Testing model with sample text...")
    test_emb = list(model.embed([test_text]))
    
    if test_emb and len(test_emb) > 0:
        print(f"✓ Model loaded successfully")
        print(f"✓ Test embedding dimension: {len(test_emb[0])}")
        print(f"✓ Model is ready for use")
        sys.exit(0)
    else:
        print("ERROR: Model loaded but test embedding failed")
        sys.exit(1)
        
except Exception as e:
    print(f"ERROR: Failed to load model: {e}")
    import traceback
    traceback.print_exc()
    print("The Docker build will fail. Model must be downloaded during build.")
    sys.exit(1)
