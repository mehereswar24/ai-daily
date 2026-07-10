import sys
import os
import time

# Set up paths so we can import project files
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db import conn
from pipeline import classify_pending
from pipeline.ollama import ping

def get_pending_count():
    with conn() as c:
        return c.execute(
            "SELECT COUNT(*) FROM items WHERE source_kind='model' AND category IS NULL"
        ).fetchone()[0]

def main():
    print("=" * 60)
    print("MASSIVE HUGGING FACE MODEL CLASSIFICATION (RUNNING ON GPU)")
    print("=" * 60)
    
    if not ping():
        print("ERROR: Ollama server is not running. Please start Ollama first.")
        return
        
    pending = get_pending_count()
    if pending == 0:
        print("No unclassified models found in the database.")
        return
        
    print(f"Total unclassified models found: {pending}")
    print("Starting classification loop...")
    
    total_processed = 0
    total_rule_based = 0
    total_llm_used = 0
    total_llm_failed = 0
    
    start_time = time.time()
    
    while True:
        pending_now = get_pending_count()
        if pending_now == 0:
            break
            
        print(f"\nProcessing next batch (Remaining: {pending_now})...")
        batch_start = time.time()
        
        stats = classify_pending()
        
        batch_time = time.time() - batch_start
        total_processed += stats["total"]
        total_rule_based += stats["rule_based"]
        total_llm_used += stats["llm_used"]
        total_llm_failed += stats["llm_failed"]
        
        rate = stats["total"] / batch_time if batch_time > 0 else 0
        print(f"Batch completed in {batch_time:.2f}s ({rate:.2f} items/sec)")
        print(f"  Rule-based: {stats['rule_based']} | LLM used: {stats['llm_used']} (Failed: {stats['llm_failed']})")
        
        if stats["total"] == 0:
            break
            
    total_time = time.time() - start_time
    print("\n" + "=" * 60)
    print("CLASSIFICATION COMPLETE!")
    print("=" * 60)
    print(f"Total processed: {total_processed}")
    if total_processed > 0:
        print(f"  Rule-based: {total_rule_based} ({total_rule_based/total_processed*100:.1f}%)")
        print(f"  LLM-based (Ollama GPU): {total_llm_used} ({total_llm_used/total_processed*100:.1f}%)")
        print(f"  LLM failed/Other: {total_llm_failed}")
    print(f"Total elapsed time: {total_time:.2f}s")

if __name__ == "__main__":
    main()
