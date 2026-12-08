"""Headless tests for the application controller and dataset manager."""
import numpy as np
import pytest

from core.errors import ChaosCryptError, ContainerError, WrongKeyError, AuthenticationError
from core.image_processor import save_image
from core.key_manager import AESKey, ChaosKey
from experiments import dataset_manager as dm
from experiments import results_manager as rm
from gui import controller as ctl


@pytest.fixture(autouse=True)
def isolated_log(tmp_path, monkeypatch):
    monkeypatch.setattr(rm, "OPERATIONS_CSV", tmp_path / "ops.csv")


@pytest.mark.parametrize("algo", ctl.ALGORITHMS)
def test_full_pipeline_via_files(tmp_path, rgb, algo):
    src = save_image(tmp_path / "in.png", rgb)
    s = ctl.Session()
    s.load_original(src)
    res = s.encrypt_current(algo)
    assert res.recovered and res.diff["identical"] and res.key_created
    enc = s.save_encrypted(tmp_path / "out", res)
    assert enc.suffix == ctl.EXT[algo] and not list(tmp_path.glob("*.tmp"))
    img, detected, secs = s.decrypt_file(enc)
    assert detected == algo and np.array_equal(img, rgb) and secs >= 0
    st = rm.dashboard_stats()
    assert st["encrypted"] == 1 and st["decrypted"] == 1 and st["avg_enc"] > 0


def test_encrypt_without_image_errors():
    with pytest.raises(ChaosCryptError):
        ctl.Session().encrypt_current()


def test_wrong_key_logged_as_failure(tmp_path, rgb):
    s = ctl.Session()
    s.load_original(save_image(tmp_path / "a.png", rgb))
    s.encrypt_current(ctl.ALGO_CHAOS)
    enc = s.save_encrypted(tmp_path / "e")
    with pytest.raises(WrongKeyError):
        s.decrypt_file(enc, ChaosKey.generate())
    s.encrypt_current(ctl.ALGO_AES)
    enc2 = s.save_encrypted(tmp_path / "e2")
    with pytest.raises(AuthenticationError):
        s.decrypt_file(enc2, AESKey.generate())
    assert rm.dashboard_stats()["failed"] == 2


def test_key_type_mismatch_and_missing_key(tmp_path, rgb):
    s = ctl.Session()
    s.load_original(save_image(tmp_path / "a.png", rgb))
    s.encrypt_current(ctl.ALGO_CHAOS)
    enc = s.save_encrypted(tmp_path / "e")
    with pytest.raises(ChaosCryptError):
        s.decrypt_file(enc, AESKey.generate())
    with pytest.raises(ChaosCryptError):
        ctl.Session().decrypt_file(enc)


def test_bad_files(tmp_path):
    s = ctl.Session()
    (tmp_path / "empty.ccenc").write_bytes(b"")
    (tmp_path / "junk.ccenc").write_bytes(b"junkjunkjunk")
    for name in ("empty.ccenc", "junk.ccenc", "missing.ccenc"):
        with pytest.raises(ContainerError):
            s.decrypt_file(tmp_path / name, ChaosKey.generate())


def test_tampered_aes_file_rejected(tmp_path, rgb):
    s = ctl.Session()
    s.load_original(save_image(tmp_path / "a.png", rgb))
    s.encrypt_current(ctl.ALGO_AES)
    p = s.save_encrypted(tmp_path / "e")
    data = bytearray(p.read_bytes())
    data[100] ^= 1
    p.write_bytes(bytes(data))
    with pytest.raises(AuthenticationError):
        s.decrypt_file(p)


def test_listeners_notified(tmp_path, rgb):
    s, calls = ctl.Session(), []
    s.listeners.append(lambda: calls.append(1))
    s.load_original(save_image(tmp_path / "a.png", rgb))
    s.encrypt_current()
    assert len(calls) >= 3


@pytest.mark.parametrize("algo", ctl.ALGORITHMS)
def test_security_report_fields(rgb, algo):
    key = ChaosKey.generate() if algo == ctl.ALGO_CHAOS else AESKey.generate()
    r = ctl.security_report(rgb, algo, key, diff_trials=2)
    assert r["entropy_cipher"] > 7.9 and set(r["corr_cipher"]) == {"horizontal", "vertical", "diagonal"}
    assert 0 <= r["npcr"] <= 100 and r["key_sensitivity"]


def test_dataset_manager(tmp_path, rgb):
    folder = tmp_path / "ds"
    good = save_image(tmp_path / "good.png", rgb)
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"nope")
    added, errors = dm.add_images([good, good, bad], folder)
    assert len(added) == 2 and len(errors) == 1
    assert len(dm.list_images(folder)) == 2 and (folder / "README.md").exists()
    synth = dm.generate_synthetic(folder, sizes=(32,))
    assert synth and all(p.exists() for p in synth)
