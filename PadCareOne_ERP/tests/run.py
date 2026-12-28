#!/usr/bin/env python
"""PadCareOne ERP test-suite runner.

Usage (from the project root):
    python tests/run.py                 # start a throw-away server on a free port + temp DB
    python tests/run.py -v              # same, verbose unittest output
    python tests/run.py --url http://127.0.0.1:8069   # run against an already running server
    python tests/run.py test_03         # only matching test modules

Without --url the harness launches `python -m server.main` with a fresh seeded SQLite
database (PADCARE_DB + PADCARE_PORT pointing at temp files) and tears it down afterwards.
With --url the tests run against that server and MODIFY its data (use a throw-away DB).
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)


def main(argv):
    url = None
    pattern = "test_*.py"
    verbose = 2
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--url" and i + 1 < len(argv):
            url = argv[i + 1]
            i += 2
            continue
        if a.startswith("--url="):
            url = a.split("=", 1)[1]
        elif a in ("-v", "--verbose"):
            verbose = 2
        elif a in ("-q", "--quiet"):
            verbose = 1
        elif not a.startswith("-"):
            pattern = a if a.endswith(".py") else a + "*.py"
        i += 1
    if url:
        os.environ["PADCARE_TEST_URL"] = url.rstrip("/")
    suite = unittest.TestLoader().discover(HERE, pattern=pattern, top_level_dir=HERE)
    if suite.countTestCases() == 0:
        print("No tests matched pattern %r in %s" % (pattern, HERE))
        return 1
    print("PadCareOne ERP test-suite: %d test(s)%s" % (suite.countTestCases(), (" against " + url) if url else " (throw-away server + temp DB)"))
    if not url:
        import harness
        info = harness.server_info()
        print("Test server:", info["url"])
    result = unittest.TextTestRunner(verbosity=verbose).run(suite)
    print("\nRESULT: ran=%d failures=%d errors=%d skipped=%d -> %s" % (
        result.testsRun, len(result.failures), len(result.errors), len(result.skipped),
        "PASS" if result.wasSuccessful() else "FAIL"))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
