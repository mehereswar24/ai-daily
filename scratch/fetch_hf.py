import sys
import os

# Set up paths so we can import project files
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fetchers.huggingface import HuggingFaceFetcher
from db import init_db, save_items, total_items
from pipeline import classify_pending

def main():
    init_db()
    print("=" * 60)
    print("MASSIVE HUGGING FACE MODEL FETCH")
    print("=" * 60)
    
    # Instantiate fetcher with our expanded defaults
    fetcher = HuggingFaceFetcher()
    
    print("\n1. Fetching models from Hugging Face Hub (this might take a minute)...")
    try:
        items = fetcher.fetch()
    except Exception as e:
        print(f"Error during fetch: {e}")
        return
        
    print(f"Fetched {len(items)} models from Hugging Face.")
    
    print("\n2. Saving models to local database...")
    new_count, dup_count = save_items(items)
    print(f"Database update complete: new={new_count}, duplicates/updated={dup_count}")
    print(f"Total items in DB now: {total_items()}")
    
    print("\n3. Classifying newly fetched models using rule-based taxonomy...")
    classify_stats = classify_pending()
    print(f"Classification stats: total={classify_stats['total']}  rule_based={classify_stats['rule_based']}  llm_used={classify_stats['llm_used']}  failed={classify_stats['llm_failed']}")
    
    print("\nDone!")

if __name__ == "__main__":
    main()
