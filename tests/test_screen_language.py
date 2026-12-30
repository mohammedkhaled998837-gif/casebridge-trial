"""Screen language: plain English only; Arabic data stays untouched."""

import http.client
import re
import socket
import threading
import urllib.parse

from casebridge.screen import Screen, make_server


def _screen(tmp_path):
    choices = tmp_path / "clinic-choices.json"
    choices.write_text(open("examples/workday/clinic-choices.json").read())
    return Screen(str(tmp_path / "screen.db"), str(choices))


def _token(page: str) -> str:
    match = re.search(r'name="token" value="([^"]+)"', page)
    assert match, page[:400]
    return match.group(1)


def test_screen_is_english_only_and_arabic_names_are_data(clinic, tmp_path):
    screen = _screen(tmp_path)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = make_server(screen, port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def request(method, path, form=None, origin=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        headers = {"Content-Type": "application/x-www-form-urlencoded"}
        if origin:
            headers["Origin"] = origin
        body = urllib.parse.urlencode(form or {})
        conn.request(method, path, body=body if method == "POST" else None, headers=headers)
        resp = conn.getresponse()
        text = resp.read().decode()
        conn.close()
        return resp.status, text

    try:
        status, page = request("GET", "/")
        assert status == 200
        assert 'lang="en" dir="ltr"' in page and "Clinic day" in page
        assert 'action="/language"' not in page
        # A staff member with an Arabic name: data, never rewritten.
        status, page = request(
            "POST",
            "/staff",
            {"token": _token(page), "name": "ليلى حسن", "role": "attorney", "languages": "ar,en"},
        )
        assert status == 200, page[:400]
        assert "Clinic choices" in page and "Add staff" in page
        # No Arabic UI words anywhere; only the person's name is Arabic.
        arabic = re.compile(r"[\u0600-\u06ff]")
        buttons = re.findall(r"<button>([^<]+)</button>", page)
        assert [b for b in buttons if arabic.search(b)] == [], buttons
        labels = re.findall(r"<label>(.*?)</label>", page, flags=re.S)
        ui_labels = [re.sub(r"<[^>]+>", " ", label).replace("ليلى حسن", "") for label in labels]
        assert [label for label in ui_labels if arabic.search(label)] == [], ui_labels
        placeholders = re.findall(r'placeholder="([^"]+)"', page)
        assert [p for p in placeholders if arabic.search(p)] == [], placeholders
        assert "ليلى حسن" in page  # people's names are data, untouched

        # There is no language switch to post to any more.
        status, page = request("POST", "/language", {"token": _token(page), "ui_language": "ar"})
        assert status == 400 and "unknown screen action" in page
        assert 'lang="en" dir="ltr"' in page

        # Foreign origin and bad token still rejected.
        status, _ = request(
            "POST",
            "/staff",
            {"token": screen.token, "name": "Ana", "role": "attorney", "languages": "en"},
            origin="http://evil.example",
        )
        assert status == 403
        status, _ = request("POST", "/staff", {"token": "wrong", "name": "Ana"})
        assert status == 403
        status, page = request("GET", "/")
        assert status == 200 and 'lang="en" dir="ltr"' in page and "ليلى حسن" in page
    finally:
        server.shutdown()
        screen.store.close()
