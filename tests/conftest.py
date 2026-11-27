import httpx
import pytest


@pytest.fixture(autouse=True)
def block_real_network(monkeypatch):
    def reject(*args, **kwargs):
        raise AssertionError("Tests must use MockTransport, not the network")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", reject)
    monkeypatch.setattr("src.network.sleep", lambda seconds: None)
