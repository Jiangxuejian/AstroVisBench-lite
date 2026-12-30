import hashlib
import json
import runpy
import sys
from pathlib import Path


def read(p):
    return json.loads(Path(p).read_text())


def save(p, obj):
    Path(p).write_text(json.dumps(obj))


def sha(p):
    # Tasks 30 and 31 share a ~2 GB FITS seed. Do not buffer it just to hash it.
    h = hashlib.sha256()
    with Path(p).open("rb") as source:
        for block in iter(lambda: source.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def kernel_entry():
    replay = Path("/replay").is_dir()
    if replay:
        sys.path.insert(0, "/replay-adapter")
        from fairness_http_replay import install

        install("/replay", "replay", "/events/http.jsonl")
        from contributor_gap_services import configure

        configure("/replay")
        from frozen_four_gap_services import install

        install("/replay")
        from live_hcv_v3 import install as install_live_hcv

        install_live_hcv()
        cfg = read("/replay/profile.json") if Path("/replay/profile.json").is_file() else {}
        if cfg.get("catalogue"):
            from frozen_catalog import install_datalab

            install_datalab("/catalogue")
        if cfg.get("observations"):
            from reference_lazy_import import install_deferred

            install_deferred(
                "lightkurve",
                "frozen_observations",
                "/observations",
                "ASTROVIS_FROZEN_OBSERVATIONS_ACTIVE",
            )
        if cfg.get("iers_auxiliary") or cfg.get("ifu_auxiliary"):
            from astropy.utils import iers

            pins = read("/replay-adapter/aux-inputs.json")
            assert sha(iers.IERS_B_FILE) == pins["iers_b_sha256"]
            iers.conf.auto_download = False
        if cfg.get("ifu_auxiliary"):
            import importlib

            about = importlib.import_module("jdaviz.configs.default.plugins.about.about")
            assert sha(about.__file__) == pins["jdaviz_about_module_sha256"]
            about.latest_version_from_pypi = lambda_package_unused
        if cfg.get("seeds"):
            from astropy.utils.data import import_file_to_cache

            for seed in cfg["seeds"]:
                asset = Path("/seed") / seed["filename"]
                assert asset.stat().st_size == seed["bytes"] and sha(asset) == seed["sha256"]
                import_file_to_cache(seed["url"], asset, remove_original=False)
    save("/events/kernel-bootstrap.json", {"replay": replay})
    sys.argv.pop(1)
    runpy.run_module("ipykernel_launcher", run_name="__main__")


def lambda_package_unused(package_name):
    return None  # Disable only the UI's PyPI update notice, as in the pinned reference run.


if __name__ == "__main__":
    kernel_entry()
