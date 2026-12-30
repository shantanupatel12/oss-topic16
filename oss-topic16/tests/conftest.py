import pytest

from osm.client import Client
from osm.config import load
from osm.fake import Fake
from osm.trace import Tracer


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("OSM_OUTPUT_DIR", str(tmp_path))
    for name in ("LOCAL_BASE_URL", "LOCAL_MODEL", "LOCAL_GRAMMAR", "OPENAI_API_KEY", "LLM_TIMEOUT_S"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def make():
    servers = []

    def build(*script, **changes):
        fake = Fake(*script).__enter__()
        servers.append(fake)
        s = load().with_(local_url=fake.url, hosted_url=fake.url, hosted_key="placeholder", **changes)
        client = Client(s, Tracer("test", "rehearsal"), sleep=lambda _: None)
        client.fake = fake
        return client

    yield build
    for fake in servers:
        fake.__exit__()
