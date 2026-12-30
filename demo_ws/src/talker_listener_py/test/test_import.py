import importlib.util

import pytest


@pytest.mark.skipif(importlib.util.find_spec("rclpy") is None, reason="rclpy not installed")
def test_nodes_import():
    from talker_listener_py import listener, talker  # noqa: F401
