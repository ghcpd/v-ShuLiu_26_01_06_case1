#!/usr/bin/env python3
"""
Command-line entrypoint for API change classification.
"""

import sys
import os

# Add current directory to path to import api_classifier
sys.path.insert(0, os.path.dirname(__file__))

from api_classifier import main

if __name__ == '__main__':
    main()