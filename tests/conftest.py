import os
import sys

SCRIPTS_DIR = os.path.normpath(
    os.path.join(
        os.path.dirname(__file__),
        "..",
        ".opencode",
        "skills",
        "fetching-test-reference-data",
        "scripts",
    )
)
sys.path.insert(0, SCRIPTS_DIR)
