import io

import pytest

import app
import config


def scripted(*answers):
    it = iter(answers)

    def input_fn(prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError from None

    return input_fn


def run(argv, *answers):
    out = io.StringIO()
    code = app.main(argv, input_fn=scripted(*answers), out=out)
    return code, out.getvalue()


def test_flags_only_shows_every_required_output():
    code, text = run(["--start", "lm_S", "--dest", "lm_G", "--hill", "high"])
    assert code == 0
    for label in ("Path:", "Total distance:", "Elevation gain:", "Max sustained grade:",
                  "Steep-segment share:", "Expert-system difficulty", "Score:", "Category:",
                  "Explanation:", "Distance-only baseline", "shortest-distance route"):
        assert label in text
    assert "w = 5" in text
    assert "S -> " in text and text.count("-> G") >= 1


@pytest.mark.parametrize("number, name", [("1", "distance_only"), ("2", "low"), ("3", "high")])
def test_each_hill_setting_selectable_by_prompt(number, name):
    code, text = run(["--start", "lm_S", "--dest", "lm_G"], number)
    assert code == 0
    assert f"Hill setting: {name} (w = {config.HILL_WEIGHTS[name]:g})" in text


def test_hill_selectable_by_name():
    code, text = run(["--start", "lm_S", "--dest", "lm_G"], "low")
    assert code == 0 and "Hill setting: low" in text


def test_fully_interactive_with_invalid_answers_reprompts():
    # start: junk, out of range, blank, then #1; dest: by id; hill: junk then 3
    code, text = run([], "abc", "99", "", "1", "lm_G", "x", "3")
    assert code == 0
    assert text.count("Invalid choice") == 4
    assert "Route: Toy node S -> Toy node G" in text


def test_destination_same_as_start_is_rejected():
    code, text = run(["--hill", "low"], "lm_S", "lm_S", "lm_G")
    assert code == 0
    assert "must differ from the start" in text


def test_invalid_flag_landmark_lists_valid_ids():
    code, text = run(["--start", "nowhere", "--dest", "lm_G", "--hill", "low"])
    assert code == 2
    assert "Invalid --start 'nowhere'" in text and "lm_S" in text


def test_same_start_and_dest_flags_rejected():
    code, text = run(["--start", "lm_S", "--dest", "lm_S", "--hill", "low"])
    assert code == 2 and "must be different" in text


def test_unreachable_destination_message():
    code, text = run(["--start", "lm_S", "--dest", "lm_X", "--hill", "low"])
    assert code == 1
    assert "No route between Toy node S and Toy node X" in text


def test_input_ended_at_prompt_cancels_cleanly():
    code, text = run([])
    assert code == 1 and "Cancelled" in text


def test_missing_mintal_graph_gives_build_hint(monkeypatch):
    def missing(area, activity, strict=True):
        raise FileNotFoundError("no file")

    monkeypatch.setattr(app.data_loader, "load_processed", missing)
    code, text = run(["--area", "mintal"])
    assert code == 1
    assert "python -m src.data_loader mintal running" in text


def test_long_path_is_shortened_unless_full_path():
    path = list(range(20))
    assert "12 more" in app.format_path(path, full=False)
    assert app.format_path(path, full=True).count("->") == 19
