#!/usr/bin/env python3
"""
Process a JSONL file and send CVE events to the embedding service
"""
import json
import os
import requests
import sys
from pathlib import Path

# Set BASE_URL to your Cloud Run service URL or localhost for testing
# Example: BASE_URL = "https://your-service-url.run.app"
BASE_URL = os.environ.get("EMBEDDING_SERVICE_URL", "http://localhost:8080")
BATCH_SIZE = 8  # Process in batches to avoid overwhelming the server


def read_jsonl(file_path: str):
    """Read JSONL file line by line"""
    with open(file_path, "r") as f:
        for line_num, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError as e:
                print(f"Skipping malformed line {line_num}: {e}")


def process_file(jsonl_path: str, max_items: int = None):
    """Process JSONL file and send to embedding service"""
    file_path = Path(jsonl_path)
    
    if not file_path.exists():
        print(f"Error: File not found: {jsonl_path}")
        return
    
    print(f"Processing file: {jsonl_path}")
    print(f"Batch size: {BATCH_SIZE}")
    print()
    
    # First, check if server is running
    try:
        response = requests.get(f"{BASE_URL}/")
        if response.status_code != 200:
            print(f"Error: Server returned status {response.status_code}")
            return
        health = response.json()
        if not health.get("model_loaded"):
            print("Warning: Model is not loaded yet. Waiting for first request...")
    except requests.exceptions.ConnectionError:
        print("Error: Could not connect to the server.")
        print("Make sure the Flask app is running on http://localhost:8080")
        return
    
    # Collect events
    events = []
    processed = 0
    skipped = 0
    
    print("Reading JSONL file...")
    for event in read_jsonl(jsonl_path):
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
        processed += 1
        
        if max_items and processed >= max_items:
            break
    
    print(f"Found {processed} valid CVE events (skipped {skipped})")
    print()
    
    if not events:
        print("No valid events to process.")
        return
    
    # Process in batches
    total_batches = (len(events) + BATCH_SIZE - 1) // BATCH_SIZE
    all_results = []
    
    for batch_num in range(0, len(events), BATCH_SIZE):
        batch = events[batch_num:batch_num + BATCH_SIZE]
        current_batch = (batch_num // BATCH_SIZE) + 1
        
        print(f"Processing batch {current_batch}/{total_batches} ({len(batch)} events)...")
        
        try:
            response = requests.post(
                f"{BASE_URL}/embed/batch-cve",
                json={"events": batch},
                timeout=300  # 5 minute timeout for large batches
            )
            
            if response.status_code == 200:
                data = response.json()
                results = data.get("results", [])
                all_results.extend(results)
                print(f"  ✓ Successfully embedded {len(results)} CVEs")
                
                # Show first result as example
                if results:
                    first = results[0]
                    print(f"    Example: {first['cve_id']} - {first['title'][:50]}...")
                    print(f"    Embedding dimension: {first['dimension']}")
            else:
                print(f"  ✗ Error: {response.status_code} - {response.text}")
        
        except requests.exceptions.Timeout:
            print(f"  ✗ Timeout processing batch {current_batch}")
        except Exception as e:
            print(f"  ✗ Error: {e}")
        
        print()
    
    # Summary
    print("=" * 50)
    print("Processing Summary")
    print("=" * 50)
    print(f"Total events processed: {len(all_results)}")
    print(f"Total events skipped: {skipped}")
    
    # Save results to file
    output_file = file_path.with_suffix('.embeddings.json')
    with open(output_file, 'w') as f:
        json.dump(all_results, f, indent=2)
    print(f"Results saved to: {output_file}")
    
    return all_results


def process_file_upload(jsonl_path: str):
    """Process JSONL file by uploading to server (simpler, works with Cloud Run)"""
    file_path = Path(jsonl_path)
    
    if not file_path.exists():
        print(f"Error: File not found: {jsonl_path}")
        return
    
    print(f"Uploading and processing file: {jsonl_path}")
    print(f"Server URL: {BASE_URL}")
    print()
    
    # Check if server is running
    try:
        response = requests.get(f"{BASE_URL}/")
        if response.status_code != 200:
            print(f"Error: Server returned status {response.status_code}")
            return
        health = response.json()
        if not health.get("model_loaded"):
            print("Warning: Model is not loaded yet.")
    except requests.exceptions.ConnectionError:
        print("Error: Could not connect to the server.")
        print(f"Make sure the service is running at {BASE_URL}")
        return
    
    # Upload file
    try:
        print("Uploading file to server...")
        with open(file_path, 'rb') as f:
            files = {'file': (file_path.name, f, 'application/x-ndjson')}
            response = requests.post(
                f"{BASE_URL}/embed/file",
                files=files,
                timeout=600  # 10 minute timeout for large files
            )
        
        if response.status_code == 200:
            data = response.json()
            results = data.get("results", [])
            count = data.get("count", 0)
            skipped = data.get("skipped", 0)
            
            print(f"✓ Successfully processed {count} CVEs (skipped {skipped})")
            print()
            
            # Save results
            output_file = file_path.with_suffix('.embeddings.json')
            with open(output_file, 'w') as f:
                json.dump(results, f, indent=2)
            print(f"Results saved to: {output_file}")
            
            # Show first result as example
            if results:
                first = results[0]
                print()
                print("Example result:")
                print(f"  CVE ID: {first['cve_id']}")
                print(f"  Title: {first['title'][:60]}...")
                print(f"  Embedding dimension: {first['dimension']}")
            
            return results
        else:
            print(f"✗ Error: {response.status_code} - {response.text}")
            return None
    
    except requests.exceptions.Timeout:
        print("✗ Timeout: File processing took too long")
        return None
    except Exception as e:
        print(f"✗ Error: {e}")
        return None


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python process_jsonl.py <jsonl_file> [--upload] [max_items]")
        print("  --upload: Use file upload endpoint (recommended for Cloud Run)")
        print("  max_items: Limit number of items to process (only for batch mode)")
        print()
        print("Examples:")
        print("  python process_jsonl.py opencve_cdc.jsonl --upload")
        print("  python process_jsonl.py opencve_cdc.jsonl 10  # Process first 10 items (batch mode)")
        sys.exit(1)
    
    jsonl_file = sys.argv[1]
    
    # Check if --upload flag is used
    if "--upload" in sys.argv:
        process_file_upload(jsonl_file)
    else:
        max_items = None
        for arg in sys.argv[2:]:
            if arg.isdigit():
                max_items = int(arg)
                break
        
        process_file(jsonl_file, max_items)

