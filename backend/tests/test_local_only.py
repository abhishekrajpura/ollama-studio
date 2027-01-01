"""Other websites open in the same browser must not reach the local API."""

import pytest

UPLOAD = {"files": ("planted.txt", b"planted text", "text/plain")}


@pytest.mark.parametrize("origin", ["https://evil.example", "http://localhost.evil.example", "null"])
def test_upload_from_another_website_is_refused(client, origin):
    r = client.post("/api/documents/upload", files=UPLOAD, headers={"Origin": origin})
    assert r.status_code == 403
    assert client.get("/api/documents").json() == []


@pytest.mark.parametrize(
    "headers",
    [
        {},  # curl and other local tools send no Origin
        {"Origin": "http://localhost:5173"},
        {"Origin": "http://127.0.0.1:5174"},  # Vite moves port when 5173 is taken
    ],
)
def test_upload_from_this_computer_works(client, headers):
    r = client.post("/api/documents/upload", files=UPLOAD, headers=headers)
    assert r.status_code == 200


def test_unknown_host_name_is_refused(client):
    r = client.get("/api/conversations", headers={"Host": "evil.example:8000"})
    assert r.status_code == 400
