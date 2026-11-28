"""Interactive HTML map of a route-service result (Folium / Leaflet).

    result = run_route_service(G, RouteRequest(...))
    m = build_map(G, result, names={"lm_S": "Toy node S", ...})
    path = save_map(m, default_map_path(result))   # outputs/maps/<start>_to_<dest>_<hill>.html

The map shows both routes of a RouteResult in toggleable layers: the elevation-aware A*
route (solid) and the shortest-distance route (dashed). Steep edges
(grade >= config.STEEP_GRADE) get their own red overlay. There are start and destination
markers, a popup on each route with its features and ratings, and a fixed summary panel
comparing the two routes.

Each hop is drawn with the parallel edge the router chose, picked with the same cost
function as route_analyzer, so the line matches the reported features. An edge with an
OSMnx ``geometry`` is drawn along that geometry; otherwise it is a straight node-to-node
segment.

Background tiles come from tile.openstreetmap.org under the OSMF tile usage policy (see
config.OSM_TILE_URL). The policy requires a valid Referer, which browsers do not send for
file:// pages. View maps through the local server instead:

    python -m src.map_visualizer serve outputs/maps/<file>.html

A map opened as a file shows the routes without tiles, plus a note on how to serve it.
"""
from __future__ import annotations

import argparse
import functools
import html
import sys
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

import folium
from branca.element import Element, MacroElement
from jinja2 import Template

import config
from src.cost_function import make_cost_fn
from src.graph_builder import path_edges

ROUTE_LABELS = {
    "elevation_aware": "Elevation-aware route (A*)",
    "shortest_distance": "Shortest-distance route",
}
STEEP_LABEL = "Steep segments"
DEFAULT_ZOOM = 16


def _edge_length(edge) -> float:
    return edge["length"]


def route_edges(G, result, route):
    """Edge attributes per hop, chosen the way the router and analyzer chose them."""
    if route.label == "elevation_aware":
        cost_fn = make_cost_fn(result.w)
    else:
        cost_fn = _edge_length
    return path_edges(G, route.path, cost_fn)


def _node_latlon(G, node):
    return (G.nodes[node]["y"], G.nodes[node]["x"])


def _sq_dist(a, b) -> float:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def edge_coords(G, u, v, edge):
    """(lat, lon) points from u to v, following the edge geometry when it has one."""
    start, end = _node_latlon(G, u), _node_latlon(G, v)
    geometry = edge.get("geometry")
    coords = getattr(geometry, "coords", None)
    if not coords:
        return [start, end]
    points = [(lat, lon) for lon, lat in coords]  # shapely stores (x=lon, y=lat)
    # OSMnx may store the geometry of a reversed edge in the u <- v direction.
    if _sq_dist(points[0], end) + _sq_dist(points[-1], start) < (
        _sq_dist(points[0], start) + _sq_dist(points[-1], end)
    ):
        points.reverse()
    return points


def route_coords(G, path, edges):
    """One (lat, lon) polyline for the whole path. A single-node path gives one point."""
    if len(path) == 1:
        return [_node_latlon(G, path[0])]
    coords = []
    for (u, v), edge in zip(zip(path[:-1], path[1:]), edges):
        points = edge_coords(G, u, v, edge)
        coords.extend(points if not coords else points[1:])
    return coords


def steep_segments(G, path, edges, threshold=config.STEEP_GRADE):
    """Polylines for each run of consecutive edges with grade >= threshold."""
    runs, current = [], []
    for (u, v), edge in zip(zip(path[:-1], path[1:]), edges):
        if edge["grade"] >= threshold:
            points = edge_coords(G, u, v, edge)
            current.extend(points if not current else points[1:])
        elif current:
            runs.append(current)
            current = []
    if current:
        runs.append(current)
    return runs


FILE_NOTICE = (
    "Map tiles are off because this page was opened as a local file. OpenStreetMap "
    "requires a Referer header, which browsers do not send for local files. View it with: "
    "<code>python -m src.map_visualizer serve outputs/maps/{name}</code>"
)


class PolicyTileLayer(MacroElement):
    """OSM tile layer that is only added when the page is served over http(s).

    From a file:// page every tile request would lack a Referer and break the OSM tile
    policy, so none are made; a notice explains how to serve the map instead.
    """

    _template = Template("""
{% macro script(this, kwargs) %}
(function () {
    var map = {{ this._parent.get_name() }};
    if (location.protocol === "http:" || location.protocol === "https:") {
        L.tileLayer({{ this.url|tojson }}, {{ this.options|tojson }}).addTo(map);
        return;
    }
    var name = decodeURIComponent(location.pathname.split("/").pop());
    var note = document.createElement("div");
    note.id = "hill-yeah-file-notice";
    note.style.cssText = "position:fixed;left:50%;bottom:28px;transform:translateX(-50%);" +
        "z-index:10000;max-width:520px;background:#fef3c7;color:#78350f;" +
        "border:1px solid #f59e0b;border-radius:6px;padding:8px 12px;font:13px/1.4 sans-serif;";
    note.innerHTML = {{ this.notice|tojson }}.replace("{name}", name);
    document.body.appendChild(note);
})();
{% endmacro %}
""")

    def __init__(self, url=config.OSM_TILE_URL, attribution=config.OSM_ATTRIBUTION,
                 max_zoom=config.OSM_TILE_MAX_ZOOM):
        super().__init__()
        self._name = "PolicyTileLayer"
        self.url = url
        self.options = {"attribution": attribution, "maxZoom": max_zoom, "minZoom": 0}
        self.notice = FILE_NOTICE


def _feature_rows(route):
    f = route.features
    return [
        ("Distance", f"{f.distance_km:.2f} km"),
        ("Elevation gain", f"{f.elevation_gain_m:.0f} m"),
        ("Max sustained grade", f"{f.max_sustained_grade:.1%}"),
        ("Steep share", f"{f.steep_share:.0%}"),
        ("Expert rating", f"{route.expert.category} ({route.expert.score:.1f}/5)"),
        ("Distance-only baseline",
         f"{route.baseline.category} ({route.baseline.score:.1f}/5)"),
        ("Nodes", f"{len(route.path)}"),
    ]


def _popup_html(route):
    rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td><b>{html.escape(v)}</b></td></tr>"
        for k, v in _feature_rows(route)
    )
    return (f"<b>{html.escape(ROUTE_LABELS[route.label])}</b>"
            f"<table style='font-size:12px'>{rows}</table>")


def _summary_html(result, start_name, dest_name):
    ea, sd = result.elevation_aware, result.shortest_distance
    rows = "".join(
        f"<tr><td>{html.escape(k)}</td><td>{html.escape(a)}</td><td>{html.escape(b)}</td></tr>"
        for (k, a), (_, b) in zip(_feature_rows(ea), _feature_rows(sd))
    )
    explanation = html.escape(ea.expert.explanation).replace("\n", "<br>")
    req = result.request
    return f"""
<div id="hill-yeah-summary" style="position: fixed; top: 10px; right: 60px; z-index: 9999;
     max-width: 380px; max-height: 80vh; overflow-y: auto; background: #ffffff;
     color: #111827; padding: 10px 12px; border: 1px solid #d1d5db; border-radius: 6px;
     box-shadow: 0 1px 4px rgba(0,0,0,.2); font: 12px/1.4 sans-serif;">
  <div style="font-size: 14px; font-weight: bold;">{html.escape(start_name)} &rarr;
       {html.escape(dest_name)}</div>
  <div>Hill setting: {html.escape(str(req.hill_setting))} (w = {result.w:g})</div>
  <table style="margin-top: 6px; border-collapse: collapse;">
    <tr><th></th>
        <th style="color: {config.MAP_COLORS['elevation_aware']}; padding: 0 6px;">Elevation-aware</th>
        <th style="color: {config.MAP_COLORS['shortest_distance']}; padding: 0 6px;">Shortest</th></tr>
    {rows}
  </table>
  <details style="margin-top: 6px;"><summary>Why this rating</summary>
    <div style="margin-top: 4px;">{explanation}</div></details>
</div>
"""


def build_map(G, result, names=None) -> folium.Map:
    """Folium map of both routes in `result`, with markers, popups and a summary panel.

    names maps landmark id -> display name; ids are shown for any id it lacks.
    """
    names = names or {}
    req = result.request
    start_name = names.get(req.start, req.start)
    dest_name = names.get(req.destination, req.destination)
    start_pt = _node_latlon(G, result.start_node)
    goal_pt = _node_latlon(G, result.goal_node)

    m = folium.Map(location=start_pt, zoom_start=DEFAULT_ZOOM, tiles=None,
                   max_zoom=config.OSM_TILE_MAX_ZOOM)
    # Explicit, so the browser always sends the Referer the OSM tile policy requires.
    m.get_root().header.add_child(
        Element('<meta name="referrer" content="strict-origin-when-cross-origin">'))
    PolicyTileLayer().add_to(m)

    all_points = [start_pt, goal_pt]
    # Shortest first so the elevation-aware line is drawn on top where they overlap.
    for route, dash in ((result.shortest_distance, "8 8"), (result.elevation_aware, None)):
        edges = route_edges(G, result, route)
        coords = route_coords(G, route.path, edges)
        all_points.extend(coords)
        layer = folium.FeatureGroup(name=ROUTE_LABELS[route.label])
        if len(coords) > 1:
            folium.PolyLine(
                coords,
                color=config.MAP_COLORS[route.label],
                weight=6 if dash is None else 4,
                opacity=0.85,
                dash_array=dash,
                tooltip=ROUTE_LABELS[route.label],
                popup=folium.Popup(_popup_html(route), max_width=320),
            ).add_to(layer)
        layer.add_to(m)

    ea = result.elevation_aware
    steep = folium.FeatureGroup(name=f"{STEEP_LABEL} (grade >= {config.STEEP_GRADE:.0%})")
    for run in steep_segments(G, ea.path, route_edges(G, result, ea)):
        folium.PolyLine(run, color=config.MAP_COLORS["steep"], weight=8, opacity=0.9,
                        tooltip=STEEP_LABEL).add_to(steep)
    steep.add_to(m)

    folium.Marker(start_pt, tooltip=f"Start: {start_name}",
                  popup=folium.Popup(f"<b>Start</b><br>{html.escape(start_name)}"),
                  icon=folium.Icon(color="green", icon="play")).add_to(m)
    folium.Marker(goal_pt, tooltip=f"Destination: {dest_name}",
                  popup=folium.Popup(f"<b>Destination</b><br>{html.escape(dest_name)}"),
                  icon=folium.Icon(color="red", icon="flag")).add_to(m)

    # Bottom left: the OSM attribution owns the bottom-right corner and must stay visible.
    folium.LayerControl(collapsed=False, position="bottomleft").add_to(m)
    m.get_root().html.add_child(Element(_summary_html(result, start_name, dest_name)))

    lats = [p[0] for p in all_points]
    lons = [p[1] for p in all_points]
    if max(lats) > min(lats) or max(lons) > min(lons):
        m.fit_bounds([(min(lats), min(lons)), (max(lats), max(lons))], padding=(30, 30))
    return m


def default_map_path(result) -> Path:
    """outputs/maps/<start>_to_<destination>_<hill setting>.html"""
    req = result.request
    hill = str(req.hill_setting).replace(".", "p")
    return config.MAPS_DIR / f"{req.start}_to_{req.destination}_{hill}.html"


def save_map(m: folium.Map, path) -> Path:
    """Write the map as a standalone HTML file, creating parent folders. Returns the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(path))
    return path


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # noqa: A002 - keep the terminal readable
        pass


def make_server(path=None, port=0):
    """Local HTTP server for a map file (or the maps folder). Returns (server, url).

    Binds to 127.0.0.1 only. Serving over http lets the browser send the Referer that the
    OSM tile policy requires.
    """
    path = Path(path).resolve() if path is not None else config.MAPS_DIR.resolve()
    if not path.exists():
        raise FileNotFoundError(f"no map at {path}")
    folder, name = (path, "") if path.is_dir() else (path.parent, path.name)
    handler = functools.partial(_QuietHandler, directory=str(folder))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    url = f"http://127.0.0.1:{server.server_address[1]}/{quote(name)}"
    return server, url


def serve_map(path=None, port=0, open_browser=True, out=sys.stdout):
    """Serve a map on localhost until Ctrl-C, optionally opening it in the browser."""
    server, url = make_server(path, port)
    with server:
        print(f"Serving map at {url}\nPress Ctrl-C to stop.", file=out)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.", file=out)
    return url


def main(argv=None):
    parser = argparse.ArgumentParser(description="Serve saved route maps on localhost.")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="serve a map file (default: the maps folder)")
    serve.add_argument("path", nargs="?", help="map .html file or folder")
    serve.add_argument("--port", type=int, default=0, help="port (default: any free one)")
    serve.add_argument("--no-browser", action="store_true", help="do not open a browser")
    args = parser.parse_args(argv)
    try:
        serve_map(args.path, args.port, not args.no_browser)
    except (FileNotFoundError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
