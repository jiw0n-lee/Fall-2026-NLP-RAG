"""Legacy entry point for exporting the shared Ewha passages."""
import sys

sys.path.insert(0, ".")
from preprocessing.build_passages import main


if __name__ == "__main__":
    main()
