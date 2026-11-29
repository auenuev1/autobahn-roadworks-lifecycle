import gzip
import json

import httpx

from roadworks_lifecycle.collector import collect_snapshot


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("/autobahn/"):
        return httpx.Response(200, json={"roads": ["A1", "A2"]})
    if "/A1/" in path:
        return httpx.Response(200, json={"roadworks": [{"identifier": "x"}]})
    return httpx.Response(500)


def test_collect_snapshot_records_success_and_failure(tmp_path):
    client = httpx.Client(transport=httpx.MockTransport(handler))
    snapshot = collect_snapshot(client, tmp_path, pause=0, max_retries=1)

    manifest = json.loads((snapshot / "_manifest.json").read_text())
    assert manifest["roads"]["A1"] == "ok"
    assert manifest["roads"]["A2"].startswith("error")
    assert not (snapshot / "A2.json.gz").exists()

    with gzip.open(snapshot / "A1.json.gz", "rt") as f:
        assert json.load(f)["roadworks"][0]["identifier"] == "x"
