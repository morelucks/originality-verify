"""Run tests against a throwaway database, not the dev one."""
import os
import pathlib

TEST_DB = pathlib.Path(__file__).parent / "_test.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
