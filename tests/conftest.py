import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.data_loader import load_toy_graph  # noqa: E402
from src.preprocessing import prepare_graph  # noqa: E402


@pytest.fixture
def toy():
    G, _ = prepare_graph(load_toy_graph())
    return G


@pytest.fixture
def toy_landmarks(toy):
    """One landmark (id "lm_<node>") exactly on every toy node, including unreachable X."""
    return {
        "landmarks": [
            {
                "id": f"lm_{node}",
                "name": f"Landmark at {node}",
                "area": "toy",
                "lat": data["y"],
                "lon": data["x"],
                "node_ids": {"running": node},
            }
            for node, data in toy.nodes(data=True)
        ],
        "pairs": {},
    }
