# MiniMax-H3 4GB FITQ Models (Self-Hosted GitHub Releases Mirror)

Self-hosted mirror of all weights, VAEs, and test sample assets used by the `minimax-h3-4gb-fitq` Google Colab notebook, hosted as verified `<= 1.76 GiB` GitHub Release assets under Release [`v1.0.0`](../../releases/tag/v1.0.0) so Colab runs independently of upstream creator repositories.

## Mirrored Assets (Release `v1.0.0`)

| File | Target Folder | Size | Upstream Source |
|---|---|---:|---|
| `minimax_h3_fl2va_pruned_pi_h3_1_5_4step_adapter-fitq-compact-gptaq.safetensors` | `diffusion_models/` | 10.98 GiB | `IHaBiS/MiniMax-H3-FITQ` |
| `minimax_h3_fl2va_pruned_pi_h3_1_5_4step_adapter-fitq-ultra-gptaq.safetensors` | `diffusion_models/` | 9.26 GiB | `IHaBiS/MiniMax-H3-FITQ` |
| `minimax_h3_fl2va_pruned_pi_h3_1_5_2step_adapter-fitq-compact-gptaq.safetensors` | `diffusion_models/` | 10.98 GiB | `IHaBiS/MiniMax-H3-FITQ` |
| `qwen3vl_32b_minimax_h3-fitq-compact-gptaq.safetensors` | `text_encoders/` | 14.18 GiB | `IHaBiS/MiniMax-H3-FITQ` |
| `minimax_h3_video_vae_int8_convrot.safetensors` | `vae/` | 2.62 GiB | `Comfy-Org/MiniMax-H3` |
| `minimax_h3_video_vae_fp16.safetensors` | `vae/` | 4.85 GiB | `Comfy-Org/MiniMax-H3` |
| `minimax_h3_audio_vae_fp32.safetensors` | `vae/` | 0.56 GiB | `Comfy-Org/MiniMax-H3` |
| `01_INT8-ConvRot_frame.webp` | `samples/` | 39 KB | `IHaBiS/MiniMax-H3-FITQ` |

Every file larger than 1,800 MiB is split into sequential `.part000`, `.part001`, ... assets (strictly under GitHub's 2 GiB per-asset limit) and verified byte-for-byte against upstream Hugging Face LFS SHA-256 checksums recorded in `manifest.json`.

## Related Code Mirrors

- [`madityaanjasmara17-boop/ComfyUI`](https://github.com/madityaanjasmara17-boop/ComfyUI) (`v0.50.0` — GPL-3.0)
- [`madityaanjasmara17-boop/ComfyUI-FITQ`](https://github.com/madityaanjasmara17-boop/ComfyUI-FITQ) (commit `95edf93c` — Apache-2.0)
- [`madityaanjasmara17-boop/ComfyUI-VideoHelperSuite`](https://github.com/madityaanjasmara17-boop/ComfyUI-VideoHelperSuite) (commit `079c7abc` — GPL-3.0)

## License & Upstream Attribution

Model weights remain governed by the **MiniMax H3 Community License Agreement** (see [`LICENSE`](./LICENSE)). Quantized FITQ checkpoints were originally published by `IHaBiS` (`IHaBiS/MiniMax-H3-FITQ`, pre-merged `Lakonik/pi-H3` v1.5 adapter), and VAEs by `Comfy-Org/MiniMax-H3`.
