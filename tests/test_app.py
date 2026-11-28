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


def test_map_flag_saves_html_to_given_path(tmp_path):
    target = tmp_path / "maps" / "route.html"
    code, text = run(["--start", "lm_S", "--dest", "lm_G", "--hill", "high",
                      "--map", str(target)])
    assert code == 0
    assert f"Map saved to {target}" in text
    assert "Toy node S" in target.read_text()


def test_bare_map_flag_uses_default_path(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MAPS_DIR", tmp_path)
    code, text = run(["--start", "lm_S", "--dest", "lm_G", "--hill", "low", "--map"])
    assert code == 0
    assert (tmp_path / "lm_S_to_lm_G_low.html").exists()


def test_no_map_without_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MAPS_DIR", tmp_path)
    code, text = run(["--start", "lm_S", "--dest", "lm_G", "--hill", "low"])
    assert code == 0
    assert "Map saved" not in text and not any(tmp_path.iterdir())


def test_open_flag_serves_map_over_http_not_file(tmp_path, monkeypatch):
    from src import map_visualizer

    monkeypatch.setattr(config, "MAPS_DIR", tmp_path)
    served = []
    monkeypatch.setattr(map_visualizer, "serve_map",
                        lambda path, out=None: served.append(path))
    code, _ = run(["--start", "lm_S", "--dest", "lm_G", "--hill", "low", "--open"])
    assert code == 0
    assert served == [tmp_path / "lm_S_to_lm_G_low.html"]


def test_map_flag_tells_how_to_view(tmp_path):
    code, text = run(["--start", "lm_S", "--dest", "lm_G", "--hill", "low",
                      "--map", str(tmp_path / "m.html")])
    assert code == 0
    assert "python -m src.map_visualizer serve" in text


def test_unwritable_map_path_returns_1(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("not a directory")
    code, text = run(["--start", "lm_S", "--dest", "lm_G", "--hill", "low",
                      "--map", str(blocker / "map.html")])
    assert code == 1
    assert "Could not save the map" in text
