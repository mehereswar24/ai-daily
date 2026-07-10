import sys
import os

# Set up paths so we can import project files
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from digest import build_digest, render_digest_to_file, build_index

def main():
    print("Re-rendering digest and index HTML pages with the new database entries...")
    ctx = build_digest(window_hours=336)
    html_path = render_digest_to_file(ctx)
    print(f"Successfully rendered digest to: {html_path}")
    idx_path = build_index()
    print(f"Successfully updated index at: {idx_path}")
    print("Web pages update complete!")

if __name__ == "__main__":
    main()
