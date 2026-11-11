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
