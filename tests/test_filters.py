from __future__ import annotations


def test_supplier_matches_original_supplier(repo):
    result = repo.search({"supplier": "Murata"}, page=1, page_size=50)
    assert result["total"] > 0
    assert all("murata" in (row.get("Original Supplier") or "").casefold() for row in result["rows"])


def test_supplier_fallback_to_alternative_when_original_empty(repo):
    # LRC appears in Alternative Supplier but not Original Supplier in this workbook.
    result = repo.search({"supplier": "LRC"}, page=1, page_size=50)
    assert result["total"] > 0
    for row in result["rows"]:
        original = (row.get("Original Supplier") or "").casefold()
        alternative = (row.get("Alternative Supplier") or "").casefold()
        assert "lrc" not in original
        assert "lrc" in alternative


def test_supplier_prefers_original_over_alternative(repo):
    # When Original Supplier matches, Alternative-only rows must not be mixed in.
    primary = repo.filter_rows({"supplier": "Murata"})
    assert primary
    assert all("murata" in (row.get("Original Supplier") or "").casefold() for row in primary)


def test_mpn_primary_and_fallback(repo):
    primary = repo.search({"manufacturer_part_number": "GRT033C80J224KE01D"}, page=1, page_size=20)
    assert primary["total"] > 0
    assert all(
        "grt033c80j224ke01d" in (row.get("Manufacturer Part Number") or "").casefold()
        for row in primary["rows"]
    )

    fallback = repo.search({"manufacturer_part_number": "AC0612JR-073K3L"}, page=1, page_size=20)
    assert fallback["total"] > 0
    for row in fallback["rows"]:
        assert "ac0612jr-073k3l" not in (row.get("Manufacturer Part Number") or "").casefold()
        assert "ac0612jr-073k3l" in (row.get("MPN Alternate") or "").casefold()


def test_case_insensitive_and_trim(repo):
    upper = repo.search({"supplier": "  murata  "}, page=1, page_size=10)
    lower = repo.search({"supplier": "MURATA"}, page=1, page_size=10)
    assert upper["total"] == lower["total"] > 0


def test_combined_filters_with_fallback(repo):
    # Restrict by plant first; supplier fallback must still honour plant.
    rows = repo.filter_rows({"plant": "PALMELA", "supplier": "LRC"})
    assert rows
    assert all((row.get("Plant") or "").casefold() == "palmela" for row in rows)
    assert all("lrc" in (row.get("Alternative Supplier") or "").casefold() for row in rows)


def test_empty_and_null_filters_ignored(repo):
    all_rows = repo.search({"supplier": "", "plant": None, "req": []}, page=1, page_size=25)
    assert all_rows["total"] >= 4500


def test_dates_filter(repo):
    rows = repo.filter_rows({"date_from": "2099-01-01"})
    assert rows == []


def test_dropdown_options_exclude_self_and_react(repo):
    narrow = repo.options({"req": "Q072637"})
    broad = repo.options({"req": "Q"})
    assert set(narrow["plant"]).issubset(set(broad["plant"]))
    assert "requester" in narrow and "plant" in narrow
    assert all(value.strip() for value in narrow["plant"])


def test_no_duplicate_rows_in_hierarchical_match(repo):
    rows = repo.filter_rows({"supplier": "Murata"})
    identities = [id(row) for row in rows]
    assert len(identities) == len(set(identities))


def test_pagination_consistency(repo):
    page1 = repo.search({}, page=1, page_size=25)
    page2 = repo.search({}, page=2, page_size=25)
    assert page1["total"] == page2["total"]
    assert page1["pages"] == page2["pages"]
    assert page1["rows"] != page2["rows"]
    assert len(page1["rows"]) == 25
