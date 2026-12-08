import os
import sys

# The modules under test are scripts in the folder above, not an installed package.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
