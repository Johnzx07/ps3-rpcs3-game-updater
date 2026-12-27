"""Pytest configuration for the updater's two test styles.

test_bugs.py and test_v203.py are standalone executable bug-hunt scripts. They
run their checks at module import and finish with sys.exit(), so pytest must not
import them during collection. Run them directly as documented in README.md;
test_regressions.py is the normal pytest suite.
"""
collect_ignore = ["test_bugs.py", "test_v203.py"]
