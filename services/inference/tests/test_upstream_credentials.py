from config import Settings
from main import upstream_headers

SETTINGS = Settings(modal_proxy_key="wk-test", modal_proxy_secret="ws-test")


def test_modal_credentials_go_only_to_modal():
    assert upstream_headers("https://x--generate.modal.run", SETTINGS)["Modal-Key"] == "wk-test"
    assert upstream_headers("https://x--generate.modal.run", SETTINGS)["Modal-Secret"] == "ws-test"
    for other in ("https://example.com", "https://modal.run.example.com", "https://example.com/?u=a.modal.run"):
        assert "Modal-Key" not in upstream_headers(other, SETTINGS)
    assert "Modal-Key" not in upstream_headers("https://x.modal.run", Settings(modal_proxy_key="wk-test"))
