"""Chaos cipher: decryption, exact recovery, wrong keys, tampering, key files."""
import numpy as np
import pytest

from core import chaos_decryption as cd
from core import chaos_encryption as ce
from core.errors import ContainerError, WrongKeyError
from core.image_processor import load_image, save_image
from core.key_manager import (AESKey, ChaosKey, KeyFormatError, load_key, save_key, save_key_plaintext,
                              fingerprint)


def test_exact_recovery_rgb(rgb, ckey):
    assert np.array_equal(cd.decrypt_array(ce.encrypt_array(rgb, ckey), ckey), rgb)


def test_exact_recovery_gray(gray, ckey):
    assert np.array_equal(cd.decrypt_array(ce.encrypt_array(gray, ckey), ckey), gray)


@pytest.mark.parametrize("shape", [(1, 1, 3), (1, 9), (5, 1, 3), (17, 31, 3), (64, 48), (3, 3, 4)])
def test_exact_recovery_many_shapes(shape, ckey):
    img = np.random.default_rng(5).integers(0, 256, shape, dtype=np.uint8)
    assert np.array_equal(cd.decrypt_array(ce.encrypt_array(img, ckey), ckey), img)


def test_extreme_pixel_values(ckey):
    for v in (0, 255):
        img = np.full((20, 20, 3), v, np.uint8)
        assert np.array_equal(cd.decrypt_array(ce.encrypt_array(img, ckey), ckey), img)


def test_container_roundtrip(rgb, gray, ckey):
    for img in (rgb, gray):
        out = cd.decrypt_bytes(ce.encrypt_to_bytes(img, ckey), ckey)
        assert out.shape == img.shape and np.array_equal(out, img)


def test_wrong_key_detected_in_container(rgb, ckey):
    blob = ce.encrypt_to_bytes(rgb, ckey)
    with pytest.raises(WrongKeyError):
        cd.decrypt_bytes(blob, ChaosKey.generate())


def test_wrong_key_array_gives_noise(rgb, ckey):
    c = ce.encrypt_array(rgb, ckey)
    out = cd.decrypt_array(c, ChaosKey.generate())
    assert not np.array_equal(out, rgb)
    assert (out != rgb).mean() > 0.9


def test_slightly_wrong_key_fails(rgb, ckey):
    c = ce.encrypt_array(rgb, ckey)
    assert not np.array_equal(cd.decrypt_array(c, ckey.perturbed("r", 1e-13)), rgb)


def test_modified_ciphertext_corrupts_output(rgb, ckey):
    c = ce.encrypt_array(rgb, ckey)
    c2 = c.copy()
    c2[0, 0, 0] ^= 1
    out = cd.decrypt_array(c2, ckey)
    assert not np.array_equal(out, rgb)


def test_malformed_containers(rgb, ckey):
    blob = ce.encrypt_to_bytes(rgb, ckey)
    for bad in (b"", b"short", blob[:-5], b"XXXX" + blob[4:], blob + b"\x00"):
        with pytest.raises(ContainerError):
            cd.decrypt_bytes(bad, ckey)


def test_image_file_pipeline(tmp_path, rgb, ckey):
    p = save_image(tmp_path / "a.png", rgb)
    img = load_image(p)
    assert np.array_equal(img, rgb)
    out = cd.decrypt_bytes(ce.encrypt_to_bytes(img, ckey), ckey)
    save_image(tmp_path / "b.png", out)
    assert np.array_equal(load_image(tmp_path / "b.png"), rgb)


def test_grayscale_file_stays_grayscale(tmp_path, gray):
    p = save_image(tmp_path / "g.png", gray)
    assert load_image(p).ndim == 2
    assert load_image(p, mode="rgb").ndim == 3


# ---- key manager ----------------------------------------------------------
def test_protected_key_roundtrip_and_wrong_password(tmp_path, ckey):
    p = save_key(ckey, tmp_path / "k.json", "correct horse battery")
    assert ckey.to_string() not in p.read_text()          # never plaintext on disk
    assert load_key(p, "correct horse battery") == ckey
    with pytest.raises(KeyFormatError):
        load_key(p, "wrong password!!")
    with pytest.raises(KeyFormatError):
        load_key(p)


def test_short_password_rejected(tmp_path, ckey):
    with pytest.raises(KeyFormatError):
        save_key(ckey, tmp_path / "k.json", "short")


def test_plaintext_export_needs_confirmation(tmp_path, ckey):
    with pytest.raises(KeyFormatError):
        save_key_plaintext(ckey, tmp_path / "k.json")
    assert not (tmp_path / "k.json").exists()
    p = save_key_plaintext(ckey, tmp_path / "k.json", confirm_plaintext=True)
    assert load_key(p) == ckey


def test_corrupt_key_files(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("not json")
    with pytest.raises(KeyFormatError):
        load_key(p)
    p.write_text('{"format": "other"}')
    with pytest.raises(KeyFormatError):
        load_key(p)


def test_fingerprint_stable_and_distinct(ckey, akey):
    assert fingerprint(ckey) == ckey.fingerprint()
    assert ckey.fingerprint() != ChaosKey.generate().fingerprint()
    assert "-" in akey.fingerprint()
    assert akey.to_string() not in repr(akey)
