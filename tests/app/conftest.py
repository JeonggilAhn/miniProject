"""Screen tests use the fake backend: no Kakao calls, no key file reads."""
import os

os.environ["SITE_FAKE_BACKEND"] = "1"
