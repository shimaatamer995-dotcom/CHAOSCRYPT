"""Security/performance metrics, experiment runner and results manager."""
import math

import numpy as np
import pandas as pd
import pytest

from analysis import correlation as cor
from analysis import entropy as ent
from analysis import npcr_uaci as dif
from analysis import performance as perf
from analysis import visualization as viz
from core import chaos_encryption as ce
from experiments import experiment_runner as er
from experiments import results_manager as rm


def test_entropy_known_values():
    assert ent.shannon_entropy(np.zeros((8, 8), np.uint8)) == 0.0
    assert ent.shannon_entropy(np.arange(256, dtype=np.uint8).reshape(16, 16)) == pytest.approx(8.0)
    two = np.array([[0, 255]] * 8, np.uint8)
    assert ent.shannon_entropy(two) == pytest.approx(1.0)


def test_correlation_extremes():
    grad = np.tile(np.arange(64, dtype=np.uint8), (64, 1))
    assert cor.correlations(grad)["horizontal"] > 0.99
    rnd = np.random.default_rng(0).integers(0, 256, (128, 128), dtype=np.uint8)
    assert all(abs(v) < 0.1 for v in cor.correlations(rnd).values())
    assert cor.correlation_coefficient(np.ones(10), np.arange(10.0)) == 0.0


def test_npcr_uaci_known_values():
    a = np.zeros((10, 10), np.uint8)
    b = a.copy()
    b[0, 0] = 255
    assert dif.npcr(a, b) == pytest.approx(1.0)
    assert dif.uaci(a, b) == pytest.approx(1.0 / 1.0 * 100 / 100)
    assert dif.npcr(a, a) == 0.0 and dif.uaci(a, a) == 0.0
    with pytest.raises(ValueError):
        dif.npcr(a, np.zeros((5, 5), np.uint8))


def test_pixel_difference_identical_and_not():
    a = np.arange(16, dtype=np.uint8).reshape(4, 4)
    assert dif.pixel_difference_stats(a, a)["identical"]
    b = a.copy()
    b[0, 0] = 9
    s = dif.pixel_difference_stats(a, b)
    assert not s["identical"] and s["differing_pixels"] == 1 and s["max_abs_diff"] == 9


def test_chaos_cipher_statistics_are_reasonable(ckey):
    from core.image_processor import make_synthetic
    img = make_synthetic("texture", 128, 3, seed=9)
    c = ce.encrypt_array(img, ckey)
    assert ent.shannon_entropy(c) > 7.98
    assert cor.mean_abs_correlation(c) < 0.05
    assert cor.mean_abs_correlation(img) > 0.9


def test_differential_metrics_chaos(ckey):
    from core.image_processor import make_synthetic
    img = make_synthetic("texture", 64, 3, seed=4)
    m = dif.differential_metrics(lambda im: ce.encrypt_array(im, ckey), img, trials=3)
    assert m["npcr"] > 99.0


def test_summarize_and_throughput():
    s = perf.summarize([1.0, 2.0, 3.0])
    assert s["mean"] == 2.0 and s["min"] == 1.0 and s["max"] == 3.0 and s["std"] == pytest.approx(1.0)
    assert perf.summarize([2.0])["std"] == 0.0
    assert perf.throughput_mb_s(1024 * 1024, 0.5) == pytest.approx(2.0)


def test_run_one_records_all_fields():
    from core.image_processor import make_synthetic
    img = make_synthetic("shapes", 64, 3, seed=1)
    for algo in er.ALGORITHMS:
        row = er.run_one("t", img, algo, trials=2, diff_trials=2)
        assert row["recovered_exact"] == 1
        for k in ("enc_time_mean", "enc_time_std", "dec_time_min", "throughput_enc_mb_s", "cipher_bytes",
                  "entropy_cipher", "corr_h", "npcr", "uaci", "ks_npcr", "peak_mem_mb", "keygen_time_ms"):
            assert k in row and math.isfinite(row[k])


def test_aes_has_integrity_overhead_chaos_has_container_overhead():
    from core.image_processor import make_synthetic
    img = make_synthetic("shapes", 32, 3)
    a, c = (er.run_one("t", img, x, 2, 1) for x in ("AES-256-GCM", "Chaos"))
    assert a["overhead_bytes"] == 41 and c["overhead_bytes"] == 38


def test_results_manager_roundtrip_and_exports(tmp_path, monkeypatch):
    monkeypatch.setattr(rm, "EXPERIMENTS_CSV", tmp_path / "e.csv")
    monkeypatch.setattr(rm, "ENV_JSON", tmp_path / "env.json")
    df = er.run_experiment(er.benchmark_images((32, 48), ("texture",)), trials=2)
    rm.save_experiment(df, {"python": "x"}, path=tmp_path / "e.csv")
    rm.save_experiment(df, path=tmp_path / "e.csv")
    loaded = rm.load_experiments(tmp_path / "e.csv")
    assert len(loaded) == 2 * len(df)
    assert not rm.summary_table(loaded).empty and not rm.comparison_table(loaded).empty
    csv = rm.export_csv(loaded, tmp_path / "out" / "r.csv")
    assert len(pd.read_csv(csv)) == len(loaded)
    pdf = rm.export_pdf(loaded, tmp_path / "r.pdf", {"python": "x"})
    assert pdf.read_bytes()[:4] == b"%PDF"


def test_all_eight_charts_render_from_data_and_when_empty():
    df = er.run_experiment(er.benchmark_images((32, 64), ("texture",)), trials=2)
    assert len(viz.CHARTS) == 8
    for name, fn in viz.CHARTS.items():
        assert fn(df).axes, name
        assert fn(pd.DataFrame()).axes, name


def test_histogram_figure(rgb, gray):
    assert viz.histogram_figure({"a": rgb, "b": gray}).axes


def test_operation_log_and_dashboard(tmp_path, monkeypatch):
    monkeypatch.setattr(rm, "OPERATIONS_CSV", tmp_path / "ops.csv")
    assert rm.dashboard_stats()["encrypted"] == 0 and rm.dashboard_stats()["avg_enc"] is None
    rm.log_operation("encrypt", "Chaos", "a.png", 10, 10, 0.5)
    rm.log_operation("encrypt", "AES-256-GCM", "a.png", 10, 10, 1.5)
    rm.log_operation("decrypt", "Chaos", "a.png", 10, 10, 0.25)
    rm.log_operation("decrypt", "Chaos", "a.png", 10, 10, 0.1, ok=False, note="wrong key")
    s = rm.dashboard_stats()
    assert s["encrypted"] == 2 and s["decrypted"] == 1 and s["failed"] == 1
    assert s["avg_enc"] == pytest.approx(1.0) and s["avg_dec"] == pytest.approx(0.25)
