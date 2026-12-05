"""Issues #22/#23: route ids, Google Forms parsing and agreement statistics."""
import csv

import pytest

from src import human_validation as hv

KEY = {
    "R01": {"expert_category": "Easy", "baseline_category": "Easy"},
    "R02": {"expert_category": "Moderate", "baseline_category": "Easy"},
    "R03": {"expert_category": "Very Hard", "baseline_category": "Hard"},
}


def write_export(path, rows):
    """A CSV shaped like a Google Forms export: timestamp, name, one column per question."""
    header = ["Timestamp", "Name or initials", "R01: How hard is this route?",
              "R02: How hard is this route?", "R03: How hard is this route?"]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def test_route_ids_are_stable_unique_and_cover_every_route():
    ids = hv.route_ids()
    assert ids == hv.route_ids()  # seeded, so the form and the key always agree
    assert sorted(ids.values()) == [f"R{i:02d}" for i in range(1, len(hv.ROUTES) + 1)]
    assert set(ids) == set(hv.ROUTES)
    assert 10 <= len(hv.ROUTES) <= 12


def test_load_responses_reads_a_forms_export(tmp_path):
    path = write_export(tmp_path / "r.csv", [
        ["2026/12/10", "AB", "Easy", "Moderate", "Hard"],
        ["2026/12/10", "", "Easy", "", "Very Hard"],  # no name, one question skipped
    ])
    ratings = hv.load_responses(path, set(KEY))
    assert ("AB", "R02", "Moderate") in ratings
    assert ("rater 2", "R03", "Very Hard") in ratings
    assert len(ratings) == 5


def test_load_responses_rejects_unknown_answers(tmp_path):
    path = write_export(tmp_path / "r.csv", [["t", "AB", "Easy", "Medium", "Hard"]])
    with pytest.raises(ValueError, match="'Medium'"):
        hv.load_responses(path, set(KEY))


def test_agreement_and_confusion_matrix():
    ratings = [("A", "R01", "Easy"), ("A", "R02", "Moderate"), ("A", "R03", "Hard"),
               ("B", "R01", "Moderate"), ("B", "R02", "Easy"), ("B", "R03", "Very Hard")]
    expert = hv.compare(ratings, KEY, "expert")
    # expert: Easy, Moderate, Very Hard -> exact on R01(A), R02(A), R03(B)
    assert expert["exact_pct"] == 50.0
    assert expert["within_one_pct"] == 100.0
    assert expert["overestimates"] == 2 and expert["underestimates"] == 1
    assert sum(map(sum, expert["confusion_matrix"])) == 6
    assert expert["confusion_matrix"][2][3] == 1  # human Hard, expert Very Hard

    baseline = hv.compare(ratings, KEY, "baseline")
    # baseline: Easy, Easy, Hard -> exact on R01(A), R03(A), R02(B)
    assert baseline["exact_pct"] == 50.0
    assert baseline["underestimates"] == 3  # A on R02, B on R01 and R03


def test_consensus_uses_the_lower_median():
    ratings = [("A", "R01", "Easy"), ("B", "R01", "Hard"), ("C", "R01", "Moderate"),
               ("A", "R02", "Easy"), ("B", "R02", "Hard")]
    assert hv.consensus(ratings) == [("consensus", "R01", "Moderate"), ("consensus", "R02", "Easy")]


def test_analyze_writes_both_groups():
    ratings = [("A", "R01", "Easy"), ("A", "R02", "Moderate")]
    report = hv.analyze(ratings, KEY)
    assert report["raters"] == ["A"] and report["routes_rated"] == 2
    assert report["consensus"]["expert"]["exact_pct"] == 100.0


def test_answer_key_matches_the_route_list():
    key = hv.load_key()
    ids = hv.route_ids()
    assert {(row["start"], row["dest"]): rid for rid, row in key.items()} == ids
    for row in key.values():
        assert row["expert_category"] in hv.CATEGORIES
