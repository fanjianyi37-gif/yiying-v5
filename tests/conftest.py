"""Even 'python -m pytest' from Finder/Terminal must never touch a user's library."""
import os
import tempfile

_TEST_HOME = tempfile.TemporaryDirectory(prefix="yiying-pytest-")
os.environ["YIYING_HOME"] = _TEST_HOME.name
os.environ["YIYING_RUNTIME"] = os.path.join(_TEST_HOME.name, "no-model")
