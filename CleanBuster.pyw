# Clean Buster launcher: double-click to start without a console window.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cleanbuster.gui import main

main()
