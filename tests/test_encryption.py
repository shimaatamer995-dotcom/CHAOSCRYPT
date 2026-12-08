"""Chaos cipher: encryption behaviour (EXPERIMENTAL cipher - see limitations test)."""
import numpy as np
import pytest

from core import chaos_encryption as ce
from core.chaos_generator import logistic_sequence, build_streams
from core.errors import ImageError
from core.image_processor import load_image, make_synthetic
from core.key_manager import ChaosKey, KeyFormatError, key_from_string


def test_logistic_sequence_in_unit_interval_and_deterministic():
    a = logistic_sequence(0.3, 3.99, 500)
    b = logistic_sequence(0.3, 3.99, 500)
    assert np.array_equal(a, b)
    assert ((a > 0) & (a < 1)).all()


def test_logistic_recurrence_matches_formula():
    seq = logistic_sequence(0.37, 3.95, 5, burn_in=0)
    x = 0.37
    for v in seq:
        x = 3.95 * x * (1 - x)
        assert v == pytest.approx(x)


def test_ciphertext_differs_and_preserves_shape(rgb, ckey):
    c = ce.encrypt_array(rgb, ckey)
    assert c.shape == rgb.shape and c.dtype == np.uint8
    assert not np.array_equal(c, rgb)
    assert (c != rgb).mean() > 0.9


def test_same_key_same_salt_is_deterministic(rgb, ckey):
    assert np.array_equal(ce.encrypt_array(rgb, ckey), ce.encrypt_array(rgb, ckey))


def test_random_salt_gives_different_containers(rgb, ckey):
    assert ce.encrypt_to_bytes(rgb, ckey) != ce.encrypt_to_bytes(rgb, ckey)


@pytest.mark.parametrize("size", [(1, 1), (7, 13), (32, 32), (100, 40)])
def test_various_sizes_keep_dimensions(size, ckey):
    img = np.random.default_rng(0).integers(0, 256, (*size, 3), dtype=np.uint8)
    assert ce.encrypt_array(img, ckey).shape == img.shape


def test_grayscale_and_rgb(gray, rgb, ckey):
    assert ce.encrypt_array(gray, ckey).ndim == 2
    assert ce.encrypt_array(rgb, ckey).ndim == 3


def test_invalid_arrays_rejected(ckey):
    for bad in (np.zeros((0, 5), np.uint8), np.zeros((4, 4), np.float32), np.zeros(10, np.uint8),
                np.zeros((4, 4, 7), np.uint8), "not an array"):
        with pytest.raises(ImageError):
            ce.encrypt_array(bad, ckey)


def test_key_validation():
    with pytest.raises(KeyFormatError):
        ChaosKey(0.5, 2.0, 0.5, 3.99).validate()
    with pytest.raises(KeyFormatError):
        ChaosKey(1.5, 3.99, 0.5, 3.99).validate()
    with pytest.raises(KeyFormatError):
        ChaosKey(float("nan"), 3.99, 0.5, 3.99).validate()
    with pytest.raises(KeyFormatError):
        key_from_string("garbage")


def test_key_string_roundtrip(ckey):
    assert key_from_string(ckey.to_string()) == ckey


def test_key_sensitivity_tiny_change_changes_ciphertext(rgb, ckey):
    c1 = ce.encrypt_array(rgb, ckey)
    c2 = ce.encrypt_array(rgb, ckey.perturbed("x0", 1e-14))
    assert (c1 != c2).mean() > 0.9


def test_streams_depend_on_salt(ckey):
    p1, _, _ = build_streams(ckey, bytes(16), 100)
    p2, _, _ = build_streams(ckey, b"\x01" * 16, 100)
    assert not np.array_equal(p1, p2)


def test_documented_weakness_known_plaintext_linearity(ckey):
    """LIMITATION (documented): diffusion is affine mod 256, so the cipher of
    (a XOR-free) additive change is predictable.  Encrypting an all-zero image with
    a fixed key/salt exposes the combined key-dependent structure; two images that
    differ by a constant added to one pixel differ in a key-independent pattern
    *given the permutation*.  We assert the cipher is NOT authenticated: a modified
    ciphertext still decrypts without any error."""
    from core import chaos_decryption as cd
    img = make_synthetic("texture", 16, 1, seed=3)
    blob = bytearray(ce.encrypt_to_bytes(img, ckey))
    blob[-1] ^= 0xFF
    out = cd.decrypt_bytes(bytes(blob), ckey)      # no exception -> no integrity protection
    assert not np.array_equal(out, img)


def test_load_image_errors(tmp_path):
    empty = tmp_path / "e.png"
    empty.write_bytes(b"")
    with pytest.raises(ImageError):
        load_image(empty)
    bad = tmp_path / "x.xyz"
    bad.write_bytes(b"hello")
    with pytest.raises(ImageError):
        load_image(bad)
    fake = tmp_path / "fake.png"
    fake.write_bytes(b"this is not a png")
    with pytest.raises(ImageError):
        load_image(fake)
    with pytest.raises(ImageError):
        load_image(tmp_path / "missing.png")


# ---- regression: periodic windows of the logistic map -------------------------------------------
def test_weak_key_in_periodic_window_is_rejected():
    from core.key_manager import lyapunov_exponent, KeyFormatError
    weak = ChaosKey(0.3, 3.906302078333977, 0.4, 3.99)      # r inside a period-window: lambda < 0
    assert lyapunov_exponent(weak.x0, weak.r) < 0
    assert not weak.is_chaotic()
    with pytest.raises(KeyFormatError):
        ChaosKey.from_bytes(weak.to_bytes())
    with pytest.raises(KeyFormatError):
        key_from_string(weak.to_string())


def test_generated_keys_are_always_chaotic_and_sensitive(rgb):
    from core import chaos_decryption as cd
    for _ in range(60):
        k = ChaosKey.generate()
        assert k.is_chaotic()
        c = ce.encrypt_array(rgb[:16, :16], k)
        assert not np.array_equal(cd.decrypt_array(c, k.perturbed("r", 1e-13)), rgb[:16, :16])
