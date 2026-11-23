"""Tenký obalovací modul pro zpětnou kompatibilitu s common.dataset."""
from common.dataset import (
    order_points,
    extract_rectangle,
    load_coordinates,
    load_train_data,
    load_test_data,
)

__all__ = [
    "order_points",
    "extract_rectangle",
    "load_coordinates",
    "load_train_data",
    "load_test_data",
]
