# System diagrams (Mermaid)

Render with any Mermaid viewer (GitHub, VS Code, `mmdc -i diagrams.md`).

## 1. System architecture

```mermaid
flowchart LR
  subgraph GUI[gui/ - CustomTkinter]
    P1[Dashboard] --- P2[Encryption/Decryption] --- P3[Key Mgmt] --- P4[Analysis pages] --- P5[Results]
  end
  GUI --> CTL[gui/controller.py<br/>Session + operation log]
  CTL --> CORE
  subgraph CORE[core/]
    CG[chaos_generator] --> CE[chaos_encryption]
    CG --> CD[chaos_decryption]
    AES[aes_encryption]
    KM[key_manager]
    IP[image_processor]
  end
  CTL --> AN
  subgraph AN[analysis/]
    EN[entropy] --- CO[correlation] --- NU[npcr_uaci] --- PE[performance] --- VI[visualization]
  end
  EXP[experiments/<br/>runner, results_manager, dataset_manager] --> CORE
  EXP --> AN
  EXP --> RES[(results/*.csv<br/>exports/*.pdf)]
  CTL --> RES
```

## 2. Encryption flowchart (chaos)

```mermaid
flowchart TD
  A[Load image: gray or RGB uint8] --> B{Valid?}
  B -- no --> X[ImageError]
  B -- yes --> C[Validate key x0,r,x1,r1]
  C --> D[Random 16-byte salt]
  D --> E[Effective x0', x1' = key + H salt]
  E --> F[Logistic seq A, N values] --> G[perm = argsort A]
  E --> H[Logistic seq B, 2N values] --> I[keystreams k1, k2]
  G --> J[s = p perm]
  J --> K[Forward diffusion t = cumsum s + k1 mod 256]
  I --> K
  K --> L[Backward diffusion u = reverse cumsum t + k2 mod 256]
  I --> L
  L --> M[Container: magic, H, W, C, salt, key-check, ciphertext]
```

## 3. Decryption flowchart (chaos)

```mermaid
flowchart TD
  A[Read container] --> B{Magic, size, dims OK?}
  B -- no --> X[ContainerError]
  B -- yes --> C{Key-check tag matches?}
  C -- no --> Y[WrongKeyError]
  C -- yes --> D[Rebuild perm, k1, k2 from key + salt]
  D --> E[t = u - u next - k2]
  E --> F[s = t - t prev - k1]
  F --> G[p perm = s]
  G --> H[Exact image]
```

## 4. AES-256-GCM workflow

```mermaid
flowchart LR
  K[256-bit CSPRNG key] --> E
  N[96-bit random nonce<br/>unique per key] --> E
  H[Header H,W,C = AAD] --> E
  P[Pixels] --> E[AES-GCM encrypt]
  E --> C[Header + nonce + ciphertext + 128-bit tag]
  C --> D{Tag verifies?}
  D -- yes --> R[Pixels]
  D -- no --> F[AuthenticationError]
```

## 5. Experimental workflow

```mermaid
flowchart TD
  S[Seeded synthetic or user images] --> L[Same array to both algorithms]
  L --> T[Time enc/dec: 1 warm-up + N trials]
  L --> M[tracemalloc peak]
  L --> Q[Entropy, correlation, NPCR/UACI, key sensitivity]
  T --> R[One record per image x algorithm]
  M --> R
  Q --> R
  R --> CSV[results/experiments.csv + environment.json]
  CSV --> CH[8 charts] --> PDF[PDF report + CSV export]
```
