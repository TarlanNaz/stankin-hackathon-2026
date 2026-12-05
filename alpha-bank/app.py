"""Start the local process analysis application."""
from pathlib import Path
import sys

# Keep the original launch command working from any directory.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.server import main

if __name__ == "__main__":
    main()
