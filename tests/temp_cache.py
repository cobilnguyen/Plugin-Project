"""Give this test run its own temporary Drop Finder cache, deleted when the run ends, so tests
never add files to the real cache (~/Library/Caches/drop-finder).

Import it before any module from Program/: paths.CACHE is read once, at import.

A test then reads each video's audio afresh (about 35 s for HeTheySet.mp4). To reuse a cache on
purpose, set DROP_FINDER_CACHE to a folder yourself; it's then left as it is.
"""
import atexit
import os
import shutil
import tempfile

if not os.environ.get("DROP_FINDER_CACHE"):
    FOLDER = tempfile.mkdtemp(prefix="drop-finder-test-cache-")
    os.environ["DROP_FINDER_CACHE"] = FOLDER  # subprocesses get it too
    atexit.register(shutil.rmtree, FOLDER, True)
else:
    FOLDER = os.environ["DROP_FINDER_CACHE"]
