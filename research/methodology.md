# CHAOSCRYPT - Methodology

> Status: describes exactly what the code in this repository does. The cipher is an **experimental
> research prototype**; nothing here is a security proof.

## 1. Chaotic map

Logistic map (May, 1976): `x(n+1) = r * x(n) * (1 - x(n))`, `x(n) in (0,1)`.
Admissible parameters: `r in [3.9, 4.0)`, `x0 in [0.001, 0.999]`. The first 1000 iterates are discarded
(transient). If an orbit collapses to 0 or 1 in floating point, a deterministic rescue step is applied
(`core/chaos_generator.py::_rescue`).

## 2. Key

`K = (x0, r, x1, r1)` - four IEEE-754 doubles (two logistic maps), generated from the OS CSPRNG
(`secrets`) **with rejection of weak parameters**: for roughly 1-2 % of `r` in [3.9, 4.0) the map lies in a periodic
window (Lyapunov exponent < 0), the orbit collapses to a short cycle and the key is insensitive to small changes. This
was found by a randomly failing key-sensitivity test (4 of 400 random keys). Keys are now rejected unless both maps have
a Lyapunov exponent >= 0.25, and imported keys are checked the same way (`core/key_manager.py::is_chaotic`). Serialised as `CCK1-<base64>`. Fingerprint = first 128 bits of SHA-256(kind || key bytes).
Stored only on explicit user action: scrypt(N=2^15, r=8, p=1) + AES-256-GCM.

## 3. Per-message salt

A random 16-byte public salt `s` is stored in the container header. Effective initial values are
`x0' = 0.001 + 0.998 * ((x0 + d0(s)) mod 1)` (same for `x1`), where `d0,d1` come from SHA-256 of the salt.
Purpose: the same key and image give different ciphertexts, so keystreams are not reused across
containers. **It does not repair the structural weaknesses in section 7.**

## 4. Encryption (all arithmetic mod 256)

Flatten the image to `p[0..N-1]` (N = H*W*C).

1. Permutation: `perm = argsort(logistic sequence A of length N)`, `s[i] = p[perm[i]]`.
2. Forward diffusion: `t[i] = t[i-1] + s[i] + k1[i]`, `t[-1] = 0`.
3. Backward diffusion: `u[i] = u[i+1] + t[i] + k2[i]`, `u[N] = 0`.

`k1, k2` are byte keystreams from logistic map B (`byte = bits 16..23 of floor(x * 2^48)`).

## 5. Decryption (exact inverse)

`t[i] + k2[i] = u[i] - u[i+1]`; `s[i] = t[i] - t[i-1] - k1[i]`; `p[perm[i]] = s[i]`.
Recovery is bit-exact (tested). A 8-byte HMAC-SHA256 key-check tag in the header reports a wrong key.
It is **not** a MAC over the ciphertext: modified ciphertext is not detected (tested and documented).

## 6. AES-256-GCM baseline

`cryptography` library `AESGCM`; 256-bit key from `secrets.token_bytes`; fresh 96-bit random nonce per
message with a process-wide (key, nonce) uniqueness registry; header (magic, H, W, C) bound as AAD.
For the *statistical* tests only (`aes_encryption.analysis_ciphertext`) a fixed zero nonce is used so
two ciphertexts can be compared; those outputs are never written as user files.

## 7. Known limitations / attacks on the chaos prototype

* **Known/chosen plaintext:** steps 2-3 are affine over Z_256 and the permutation is fixed for a given key and
  salt. With one plaintext/ciphertext pair under the same key and salt, large parts of the structure are
  recoverable; encrypting an all-zero image leaks the keystream combination. Cryptanalyses of related chaotic
  image ciphers exist in the literature (e.g. Solak et al., 2010).
* **Differential attacks:** modular-addition diffusion propagates differences predictably.
* **Key space:** nominal 4 doubles, but finite-precision logistic maps have periodic orbits and only
  `r in [3.9,4)` is usable; the effective key space is far smaller than nominal (Alvarez & Li, 2006).
* **No integrity:** tampering is undetected.
* **Statistics are not proof:** high entropy/NPCR/UACI and low correlation are necessary indicators only.
* This project did **not** perform a formal cryptanalysis; the weaknesses above are structural arguments,
  not demonstrated attacks.

## 8. Metrics

* Entropy `H = -sum p_i log2 p_i` (ideal 8).
* Correlation `r = cov(x,y)/(sigma_x sigma_y)` over 5000 random adjacent pairs (seed 0), per direction.
* NPCR / UACI between ciphertexts of two plaintexts differing in the LSB of one sample (mean over 2-3 random
  positions). Ideal for 8-bit: NPCR 99.6094 %, UACI 33.4635 % (Wu et al., 2011).
* Key sensitivity: same plaintext, key perturbed by `1e-14` in each chaos parameter (AES: one key bit);
  NPCR/UACI of the two ciphertexts.
* Chi-square uniformity of the histogram, critical value 293.2478 (255 d.o.f., alpha 0.05).
* Pixel difference: mean/max absolute difference, differing pixel count, MSE.

## 9. Performance protocol

`time.perf_counter`; 1 discarded warm-up run then N trials (default 5); reports mean/min/max/sample std.
Throughput = plaintext MiB / mean seconds. Memory = `tracemalloc` peak of one encryption (Python/NumPy
allocations only). Key generation time = mean of 200 calls. Inputs: deterministic seeded synthetic images
(`texture`, `shapes`) at 256, 512, 1024 px, identical arrays for both algorithms. Environment is saved to
`results/environment.json`.

Reproduce: `python -m experiments.experiment_runner --sizes 256 512 1024 --kinds texture shapes --trials 5 --fresh`
