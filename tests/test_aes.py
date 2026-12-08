"""AES-256-GCM baseline: correctness, authentication, nonce uniqueness."""
import numpy as np
import pytest

from core import aes_encryption as ae
from core.errors import AuthenticationError, ContainerError, ImageError
from core.key_manager import AESKey, KeyFormatError, key_from_string


def test_roundtrip_rgb_gray(rgb, gray, akey):
    for img in (rgb, gray):
        out = ae.decrypt_bytes(ae.encrypt_array(img, akey), akey)
        assert out.shape == img.shape and np.array_equal(out, img)


@pytest.mark.parametrize("shape", [(1, 1, 3), (3, 5), (40, 40, 3), (33, 17)])
def test_roundtrip_sizes(shape, akey):
    img = np.random.default_rng(1).integers(0, 256, shape, dtype=np.uint8)
    assert np.array_equal(ae.decrypt_bytes(ae.encrypt_array(img, akey), akey), img)


def test_key_is_256_bit_and_random():
    a, b = AESKey.generate(), AESKey.generate()
    assert len(a.key) == 32 and a.key != b.key


def test_wrong_key_rejected(rgb, akey):
    with pytest.raises(AuthenticationError):
        ae.decrypt_bytes(ae.encrypt_array(rgb, akey), AESKey.generate())


@pytest.mark.parametrize("where", ["ciphertext", "tag", "nonce", "header"])
def test_modified_data_fails_authentication(rgb, akey, where):
    blob = bytearray(ae.encrypt_array(rgb, akey))
    idx = {"ciphertext": 40, "tag": len(blob) - 1, "nonce": 15, "header": 6}[where]
    blob[idx] ^= 0x01
    with pytest.raises((AuthenticationError, ContainerError)):
        ae.decrypt_bytes(bytes(blob), akey)


def test_truncated_and_empty(rgb, akey):
    blob = ae.encrypt_array(rgb, akey)
    for bad in (b"", b"abc", blob[:20], blob[:-1]):
        with pytest.raises((AuthenticationError, ContainerError)):
            ae.decrypt_bytes(bad, akey)


def test_nonces_are_unique(rgb, akey):
    nonces = {ae.encrypt_array(rgb, akey)[13:25] for _ in range(300)}
    assert len(nonces) == 300


def test_same_plaintext_different_ciphertext(rgb, akey):
    assert ae.encrypt_array(rgb, akey) != ae.encrypt_array(rgb, akey)


def test_ciphertext_size_overhead(rgb, akey):
    assert len(ae.encrypt_array(rgb, akey)) == rgb.nbytes + ae.overhead_bytes()


def test_invalid_inputs(akey):
    with pytest.raises(ImageError):
        ae.encrypt_array(np.zeros((0, 3, 3), np.uint8), akey)
    with pytest.raises(KeyFormatError):
        AESKey(b"short").validate()
    with pytest.raises(KeyFormatError):
        key_from_string("CAK1-AAAA")


def test_key_string_roundtrip(akey):
    assert key_from_string(akey.to_string()) == akey


def test_analysis_ciphertext_has_image_shape(rgb, akey):
    assert ae.analysis_ciphertext(rgb, akey).shape == rgb.shape
