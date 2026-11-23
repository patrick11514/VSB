"""
registry.py - Automatické vyhledávání a líné (lazy) cachované načítání modelů napříč DU01-DU07.
"""

from collections import OrderedDict
from dataclasses import dataclass
import glob
import os

from common.adapters import BaseParkingAdapter, load_adapter
from common.paths import PROJECT_ROOT

MODEL_EXTENSIONS = (".joblib", ".pt", ".pth", ".onnx", ".json")
ALL_DUS = ["DU01", "DU02", "DU03", "DU04", "DU05", "DU06", "DU07"]


@dataclass
class ModelEntry:
    id: str
    du: str
    filename: str
    filepath: str
    ext: str


def _is_loadable_model_file(path: str) -> bool:
    name = os.path.basename(path)
    if not os.path.isfile(path):
        return False
    if name.endswith(".meta.json"):
        return False
    if name.startswith("dcgan_"):  # Checkpointy generátoru nejsou klasifikátory obsazenosti
        return False
    ext = os.path.splitext(name)[1].lower()
    return ext in MODEL_EXTENSIONS


def _infer_du(filepath: str) -> str:
    norm = os.path.abspath(filepath).replace("\\", "/")
    for part in norm.split("/"):
        if part in ALL_DUS:
            return part
    return "CUSTOM"


class ModelRegistry:
    """Vyhledává modely v DU01-DU07 nebo ze zadaných souborů/složek s LRU cache."""

    def __init__(self, max_cached: int = 8):
        self.max_cached = max_cached
        self._cache: OrderedDict[str, BaseParkingAdapter] = OrderedDict()

    def discover(self, inputs=None, dus=None) -> list:
        """
        Vyhledá dostupné modely.
        - Pokud jsou zadány inputs (soubory a/nebo složky z --model), rozbalí složky a zachová pořadí.
        - Jinak projde DU01/models .. DU07/models (s volitelným filtrem dus).
        """
        entries = []
        seen_paths = set()

        def add_file(fpath):
            ap = os.path.abspath(fpath)
            if ap in seen_paths or not _is_loadable_model_file(ap):
                return
            seen_paths.add(ap)
            du = _infer_du(ap)
            fname = os.path.basename(ap)
            entries.append(
                ModelEntry(
                    id=f"{du}/{fname}",
                    du=du,
                    filename=fname,
                    filepath=ap,
                    ext=os.path.splitext(fname)[1].lower(),
                )
            )

        if inputs:
            for item in inputs:
                if os.path.isdir(item):
                    files = []
                    for ext in MODEL_EXTENSIONS:
                        files.extend(glob.glob(os.path.join(item, f"*{ext}")))
                    for f in sorted(files):
                        add_file(f)
                elif os.path.isfile(item):
                    add_file(item)
                else:
                    raise FileNotFoundError(f"Specified model path does not exist: '{item}'")
        else:
            target_dus = [d.upper() for d in dus] if dus else ALL_DUS
            for du in target_dus:
                mdir = os.path.join(PROJECT_ROOT, du, "models")
                if not os.path.isdir(mdir):
                    continue
                files = []
                for ext in MODEL_EXTENSIONS:
                    files.extend(glob.glob(os.path.join(mdir, f"*{ext}")))
                for f in sorted(files):
                    add_file(f)

        return entries

    def load(self, entry_or_path, device: str = "auto") -> BaseParkingAdapter:
        fpath = entry_or_path.filepath if isinstance(entry_or_path, ModelEntry) else os.path.abspath(entry_or_path)
        if fpath in self._cache:
            self._cache.move_to_end(fpath)
            return self._cache[fpath]

        adapter = load_adapter(fpath, device=device)
        self._cache[fpath] = adapter
        while len(self._cache) > self.max_cached:
            _, evicted = self._cache.popitem(last=False)
            try:
                evicted.release()
            except Exception:
                pass
        return adapter

    def clear(self):
        for adapter in self._cache.values():
            try:
                adapter.release()
            except Exception:
                pass
        self._cache.clear()
