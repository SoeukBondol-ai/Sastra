import pytest

CORPUS = {
    "farming.pdf": [
        "Rice farming in Cambodia depends on monsoon rainfall.",
        "Irrigation canals support dry season harvests.",
    ],
    "សង្គម.pdf": [
        "ការអប់រំ នៅកម្ពុជា បានកែលម្អ គុណភាពសាលារៀន។",
        "សុខភាពសាធារណៈ និងមន្ទីរពេទ្យ ក្នុងខេត្ត។",
    ],
    "heritage.pdf": [
        "Angkor Wat ប្រាសាទអង្គរវត្ត history and temple architecture.",
        "Mekong River ទន្លេមេគង្គ fisheries feed many families.",
    ],
}


@pytest.fixture
def corpus(api, text_pdf):
    ids = {}
    for name, pages in CORPUS.items():
        response = api.upload(text_pdf(pages), name)
        assert response.status_code == 200
        ids[name] = response.json()["document_id"]
    return ids


def search(api, q, **params):
    return api.request("GET", url="/api/v1/search", params={"q": q, **params})


@pytest.mark.parametrize(
    "query,filename,page_number",
    [
        ("monsoon rainfall", "farming.pdf", 1),
        ("IRRIGATION", "farming.pdf", 2),
        ("ការអប់រំ", "សង្គម.pdf", 1),
        ("មន្ទីរពេទ្យ", "សង្គម.pdf", 2),
        ("Angkor history", "heritage.pdf", 1),
        ("ទន្លេមេគង្គ fisheries", "heritage.pdf", 2),
        ("ប្រាសាទអង្គរវត្ត", "heritage.pdf", 1),
    ],
)
def test_english_khmer_and_mixed_queries_find_the_source_page(
    api, corpus, query, filename, page_number
):
    response = search(api, query)

    assert response.status_code == 200
    best = response.json()["results"][0]
    assert (best["filename"], best["page_number"]) == (filename, page_number)
    assert best["document_id"] == corpus[filename]
    assert best["score"] > 0


def test_results_point_into_the_stored_page_text(api, corpus):
    result = search(api, "Mekong fisheries").json()["results"][0]

    page = api.request(
        "GET",
        url=f"/api/v1/documents/{result['document_id']}/pages/{result['page_number']}",
    ).json()
    assert page["text"][result["char_start"] : result["char_end"]] == result["text"]


def test_results_are_ranked_and_limited(api, corpus):
    results = search(api, "Cambodia កម្ពុជា", limit=1).json()["results"]
    assert len(results) == 1

    results = search(api, "Cambodia កម្ពុជា").json()["results"]
    assert {r["filename"] for r in results} == {"farming.pdf", "សង្គម.pdf"}
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)


def test_unmatched_query_returns_no_results(api, corpus):
    response = search(api, "volcano")
    assert response.status_code == 200
    assert response.json() == {"query": "volcano", "results": []}


def test_search_with_no_documents_is_empty(api):
    assert search(api, "anything").json()["results"] == []


@pytest.mark.parametrize(
    "params",
    [
        {"q": ""},
        {"q": "?! ។"},
        {"q": "x" * 501},
        {"q": "rice", "limit": 0},
        {"q": "rice", "limit": 51},
    ],
)
def test_invalid_queries_are_rejected(api, params):
    response = api.request("GET", url="/api/v1/search", params=params)
    assert response.status_code == 422


def test_missing_query_is_rejected(api):
    assert api.request("GET", url="/api/v1/search").status_code == 422


def test_search_without_storage_is_unavailable(make_api):
    api = make_api(repository=None)
    assert search(api, "rice").status_code == 503
