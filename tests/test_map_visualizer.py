import pytest
from shapely.geometry import LineString

import config
from src import map_visualizer as mv
from src.route_analyzer import analyze_route
from src.cost_function import make_cost_fn
from src.route_service import RouteRequest, run_route_service


def result_for(G, data, start="lm_S", dest="lm_G", hill="high"):
    return run_route_service(G, RouteRequest(start, dest, hill), data)


def names_of(data):
    return {lm["id"]: lm["name"] for lm in data["landmarks"]}


@pytest.mark.parametrize("label", ["elevation_aware", "shortest_distance"])
def test_polyline_runs_from_start_to_goal(toy, toy_landmarks, label):
    result = result_for(toy, toy_landmarks)
    route = getattr(result, label)
    coords = mv.route_coords(toy, route.path, mv.route_edges(toy, result, route))
    assert coords[0] == (toy.nodes["S"]["y"], toy.nodes["S"]["x"])
    assert coords[-1] == (toy.nodes["G"]["y"], toy.nodes["G"]["x"])
    assert len(coords) == len(route.path)  # no geometry on toy edges: one point per node


@pytest.mark.parametrize("label", ["elevation_aware", "shortest_distance"])
def test_drawn_edges_match_reported_distance(toy, toy_landmarks, label):
    result = result_for(toy, toy_landmarks)
    route = getattr(result, label)
    drawn_m = sum(e["length"] for e in mv.route_edges(toy, result, route))
    assert drawn_m == pytest.approx(route.features.distance_km * 1000)


def test_parallel_edge_choice_follows_router_cost(toy, toy_landmarks):
    # A shorter but steep parallel S->H1 edge: shortest-distance picks it, A* at w=5
    # avoids it, and the visualizer must agree with the analyzer for each.
    base = dict(next(iter(toy.get_edge_data("S", "H1").values())))
    toy.add_edge("S", "H1", **{**base, "length": base["length"] - 1, "grade": 0.30})
    path = ["S", "H1"]
    result = result_for(toy, toy_landmarks, hill="high")
    route = result.elevation_aware
    route.path = path
    [chosen] = mv.route_edges(toy, result, route)
    features = analyze_route(toy, path, cost_fn=make_cost_fn(result.w))
    assert chosen["length"] == pytest.approx(features.distance_km * 1000)
    assert chosen["grade"] != 0.30


def test_edge_geometry_is_followed_and_reoriented(toy):
    u, v = "S", "H1"
    (ulat, ulon), (vlat, vlon) = ((toy.nodes[n]["y"], toy.nodes[n]["x"]) for n in (u, v))
    mid = (ulat + 0.0005, (ulon + vlon) / 2)
    forward = LineString([(ulon, ulat), (mid[1], mid[0]), (vlon, vlat)])
    backward = LineString(list(forward.coords)[::-1])
    for geom in (forward, backward):
        pts = mv.edge_coords(toy, u, v, {"geometry": geom})
        assert pts == [(ulat, ulon), mid, (vlat, vlon)]


def test_steep_segments_only_cover_steep_edges(toy, toy_landmarks):
    result = result_for(toy, toy_landmarks, hill="distance_only")
    route = result.elevation_aware
    edges = mv.route_edges(toy, result, route)
    runs = mv.steep_segments(toy, route.path, edges)
    steep_hops = sum(e["grade"] >= config.STEEP_GRADE for e in edges)
    assert sum(len(r) - 1 for r in runs) == steep_hops


@pytest.mark.parametrize("hill", ["distance_only", "low", "high"])
def test_saved_html_shows_markers_routes_and_features(toy, toy_landmarks, tmp_path, hill):
    result = result_for(toy, toy_landmarks, hill=hill)
    m = mv.build_map(toy, result, names_of(toy_landmarks))
    path = mv.save_map(m, tmp_path / "nested" / "dir" / "map.html")
    assert path.exists()
    text = path.read_text()
    assert "leaflet" in text.lower()
    for needle in ("Start: Toy node S", "Destination: Toy node G",
                   mv.ROUTE_LABELS["elevation_aware"], mv.ROUTE_LABELS["shortest_distance"],
                   "Elevation gain", "Max sustained grade", "Steep share",
                   "hill-yeah-summary", f"w = {result.w:g}"):
        assert needle in text, needle
    for route in (result.elevation_aware, result.shortest_distance):
        f = route.features
        assert f"{f.distance_km:.2f} km" in text
        assert f"{f.elevation_gain_m:.0f} m" in text
        assert route.expert.category in text


def test_zero_length_route_builds(toy, toy_landmarks, tmp_path):
    result = result_for(toy, toy_landmarks, start="lm_S", dest="lm_S")
    path = mv.save_map(mv.build_map(toy, result), tmp_path / "same.html")
    assert "Start: lm_S" in path.read_text()  # no names given: ids are shown


def test_default_map_path(toy, toy_landmarks, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "MAPS_DIR", tmp_path)
    result = result_for(toy, toy_landmarks, hill="low")
    assert mv.default_map_path(result) == tmp_path / "lm_S_to_lm_G_low.html"


# --- OSM tile usage policy -------------------------------------------------------------

def saved_html(toy, toy_landmarks, tmp_path):
    result = result_for(toy, toy_landmarks)
    return mv.save_map(mv.build_map(toy, result), tmp_path / "map.html").read_text()


def test_tiles_use_policy_url_and_attribution(toy, toy_landmarks, tmp_path):
    text = saved_html(toy, toy_landmarks, tmp_path)
    assert '"https://tile.openstreetmap.org/{z}/{x}/{y}.png"' in text
    assert "openstreetmap.org/copyright" in text and "contributors" in text
    assert "openstreetmap.org/fixthemap" in text
    assert "subdomains" not in text and "{s}.tile" not in text


def test_tiles_only_load_over_http(toy, toy_landmarks, tmp_path):
    text = saved_html(toy, toy_landmarks, tmp_path)
    # The only tile layer is created inside the http(s) guard; file:// gets a notice.
    assert text.count("L.tileLayer(") == 1
    guard = text.index('location.protocol === "http:"')
    assert guard < text.index("L.tileLayer(")
    assert "hill-yeah-file-notice" in text and "src.map_visualizer serve" in text


def test_referrer_is_not_suppressed(toy, toy_landmarks, tmp_path):
    text = saved_html(toy, toy_landmarks, tmp_path)
    assert '<meta name="referrer" content="strict-origin-when-cross-origin">' in text
    assert "no-referrer" not in text


def test_layer_control_does_not_cover_attribution(toy, toy_landmarks, tmp_path):
    text = saved_html(toy, toy_landmarks, tmp_path)
    assert '"position": "bottomleft"' in text and '"position": "bottomright"' not in text


def test_local_server_serves_map_folder_on_loopback(toy, toy_landmarks, tmp_path):
    # Checks the server set-up without network I/O, which some sandboxes block.
    saved_html(toy, toy_landmarks, tmp_path)
    server, url = mv.make_server(tmp_path / "map.html")
    try:
        host, port = server.server_address[:2]
        assert host == "127.0.0.1"
        assert url == f"http://127.0.0.1:{port}/map.html"
        assert server.RequestHandlerClass.keywords["directory"] == str(tmp_path.resolve())
    finally:
        server.server_close()


def test_local_server_defaults_to_maps_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "MAPS_DIR", tmp_path)
    server, url = mv.make_server()
    server.server_close()
    assert url.endswith("/")


def test_server_rejects_missing_map(tmp_path):
    with pytest.raises(FileNotFoundError):
        mv.make_server(tmp_path / "nope.html")
