from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed


def test_concurrent_searches(client):
    def run_search(seed: int):
        response = client.post(
            "/api/search",
            json={"filters": {"supplier": "Murata"}, "page": 1, "page_size": 25},
        )
        return seed, response.status_code, response.json()["total"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(run_search, i) for i in range(16)]
        results = [future.result() for future in as_completed(futures)]

    assert all(status == 200 for _, status, _ in results)
    totals = {total for _, _, total in results}
    assert len(totals) == 1
    assert next(iter(totals)) > 0


def test_concurrent_refresh_and_search(client):
    def refresh():
        return client.post("/api/refresh").status_code

    def search():
        return client.post("/api/search", json={"filters": {}, "page": 1, "page_size": 25}).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(refresh) for _ in range(3)] + [pool.submit(search) for _ in range(6)]
        codes = [future.result() for future in as_completed(futures)]

    assert all(code == 200 for code in codes)
