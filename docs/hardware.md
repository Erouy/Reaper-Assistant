# Hardware & Local LLM

## Dev machine

| | |
|---|---|
| GPU | NVIDIA GeForce RTX 3080, **10 GB VRAM** (reported by `nvidia-smi`) |
| OS | Windows 10 Home |
| Runtimes | Python 3.15, Node 24 |
| Optional | NVIDIA Tesla card (not installed, see below) |

## How heavy is Reaper?

Ideally Reaper is a **very small load**, and the design is built for that (D6):

| Reaper is... | Model loaded? | Typical load |
|---|---|---|
| Idle / running tethers | No | Tens of MB of RAM, ~0% GPU |
| Answering `reaper ask` | Small model, briefly | A few GB of VRAM for a few seconds |
| Harvesting / generating a tether | Coding model, minutes | Most of the GPU for minutes, rarely |

The model is loaded on demand and unloaded after an idle timeout (#36).

## What fits on 10 GB (rough, 4-bit quantized)

| Model size | VRAM needed | On a 3080 10 GB | Good for |
|---|---|---|---|
| 1–3B | 1.5–3 GB | Easy | Routing `reaper ask` to actions |
| 7–8B | 5–6 GB | Comfortable | Generating manifests and simple adapters. **The starting target.** |
| 14B | 9–10 GB | Tight, short context only | Better code, if it fits |
| 30–32B | ~20 GB | No (very slow with CPU offload) | Noticeably better code generation |

These numbers vary with context length and quantization. #32 replaces them with **measured** numbers from your machine.

Model choice is made by data, not hype: the eval harness (#34) scores models on the actual harvesting tasks.

## Should you install the Tesla card?

**Not yet.** Revisit after #34.

- **It won't speed up Claude's work.** Claude runs in the cloud. The Tesla only helps Reaper's *local* model.
- **The product has to work on normal hardware.** Friends and future customers won't have a datacenter GPU. Developing against 10 GB keeps you honest about that.
- **When it becomes worth it:** if the eval harness shows 7–8B models fail at harvesting but 30B-class models succeed, a 16–24 GB card lets you (a) test whether bigger models fix it and (b) offer a "power user" mode.

### Before installing any Tesla, check:

- **Which model?** P40 (24 GB, Pascal, slow FP16 but fine for llama.cpp), P100 (16 GB), T4 (16 GB, 70 W, low-profile), V100 (16/32 GB). Older Kepler/Maxwell cards (K80, M40) have poor support in modern tools, so skip them.
- **Cooling:** Teslas are *passive*. They expect server airflow and will overheat in a normal case without a fan shroud.
- **Power:** P40/P100/V100 draw ~250 W and often use an **8-pin EPS (CPU-style) connector**, not normal PCIe power. You may need an adapter, and you need PSU headroom on top of the 3080.
- **No display outputs:** it's compute-only. Keep the 3080 for your monitors.
- **Slot and space:** a second full-length x16 slot, and room for a long card plus fan shroud.
- **Drivers:** on Windows, mixing GeForce and Tesla drivers can be awkward. Linux is smoother.

Record the decision in `decisions.md` when you make it.
