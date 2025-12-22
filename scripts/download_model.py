#!/usr/bin/env python3
"""
Pre-download the model during Docker build to avoid rate limits at runtime
"""
import os
import sys
from transformers import AutoTokenizer, AutoModel

MODEL_NAME = "jinaai/jina-embeddings-v3"
# Use explicit cache directory that will be accessible at runtime
CACHE_DIR = "/app/.cache/huggingface"

# Get HF token from environment (can be set in Cloud Build)
HF_TOKEN = os.environ.get("HF_TOKEN") or os.environ.get("HF_HTOKEN")

print(f"Downloading model: {MODEL_NAME}")
print(f"Using cache directory: {CACHE_DIR}")
if HF_TOKEN:
    print("✓ Using HF token for authentication")
else:
    print("⚠ No HF token found, using anonymous access")
print("This may take several minutes...")

# Ensure cache directory exists
os.makedirs(CACHE_DIR, exist_ok=True)

# Prepare load kwargs
load_kwargs = {
    "trust_remote_code": True,
    "cache_dir": CACHE_DIR
}
if HF_TOKEN:
    load_kwargs["token"] = HF_TOKEN

try:
    # Download tokenizer
    print("Downloading tokenizer...")
    tokenizer = AutoTokenizer.from_pretrained(
        MODEL_NAME,
        **load_kwargs
    )
    print("✓ Tokenizer downloaded")
    
    # Download model
    print("Downloading model...")
    model = AutoModel.from_pretrained(
        MODEL_NAME,
        **load_kwargs
    )
    print("✓ Model downloaded")
    
    print("✓ Model download complete!")
    sys.exit(0)
    
except Exception as e:
    print(f"Error downloading model: {e}")
    print("This is okay - model will be downloaded at runtime if needed")
    sys.exit(0)  # Don't fail the build, allow runtime download

