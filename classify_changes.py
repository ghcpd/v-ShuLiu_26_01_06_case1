#!/usr/bin/env python3
"""
Command-line entrypoint for API change classification.

Usage:
    python classify_changes.py <input_file> [output_file]

Example:
    python classify_changes.py api_changes.json classification_report.json
"""

import sys
import json
from pathlib import Path
from api_classifier import APIChangeClassifier, load_changes, save_report, print_summary


def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print("Usage: python classify_changes.py <input_file> [output_file]")
        print("\nExample:")
        print("  python classify_changes.py api_changes.json classification_report.json")
        sys.exit(1)

    input_file = Path(sys.argv[1])
    output_file = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("classification_report.json")

    # Validate input file
    if not input_file.exists():
        print(f"Error: Input file '{input_file}' not found", file=sys.stderr)
        sys.exit(1)

    try:
        # Load changes
        print(f"Loading API changes from {input_file}...")
        changes = load_changes(input_file)
        print(f"Loaded {len(changes)} changes")

        # Classify
        print("Running classification rules...")
        classifier = APIChangeClassifier()
        for change in changes:
            classifier.classify(change)

        # Save report
        print(f"Saving report to {output_file}...")
        save_report(output_file, classifier.results)

        # Print summary
        print_summary(classifier.results)

        print(f"✓ Report saved to {output_file}")
        sys.exit(0)

    except json.JSONDecodeError as e:
        print(f"Error: Invalid JSON in '{input_file}': {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
