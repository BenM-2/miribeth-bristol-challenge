"""Sphinx configuration for the heatmap documentation.

Build from this folder with ``make html`` (output in ``_build/html``).
Only Sphinx itself is needed (``pip install sphinx``); the bundled
``alabaster`` theme is used so there are no extra dependencies.
"""

import os
import sys

# Make `import flaskapp` work.  This folder is flaskapp/docs, so the folder that
# *contains* the flaskapp package is two levels up.
sys.path.insert(0, os.path.abspath("../.."))

project = "Bristol property heatmap"
author = "Project team"
release = "1.0"

extensions = [
    "sphinx.ext.autodoc",      # pull documentation from docstrings
    "sphinx.ext.viewcode",     # "[source]" links beside each function
    "sphinx.ext.autosectionlabel",
]

autosectionlabel_prefix_document = True  # avoids clashes between pages
autodoc_member_order = "bysource"        # keep the order used in the code
autodoc_typehints = "description"

html_theme = "alabaster"
exclude_patterns = ["_build"]
