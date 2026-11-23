from app.net import listen_host, listen_port, public_urls


def test_default_bind_is_all_interfaces():
    assert listen_host() == "0.0.0.0"
    assert listen_port() == 8080


def test_public_urls_localhost_and_optional_lan():
    urls = public_urls(8080)
    assert urls["localhost"] == "http://127.0.0.1:8080"
    if urls["lan"]:
        assert urls["lan"].startswith("http://")
        assert urls["lan"].endswith(":8080")
        assert "127.0.0.1" not in urls["lan"]
