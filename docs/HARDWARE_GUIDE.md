# Hardware Guide (CPU vs. Dedicated GPU)

Open Video Studio works smoothly without an expensive GPU.

| Tier | Example PC | Recommended Flags | Whisper Model | FFmpeg Encoder | Blender Samples |
| --- | --- | --- | --- | --- | --- |
| **Entry Laptop** | CPU only, 8 GB RAM | `-Minimal` | `base` | `libx264 -preset fast` | Skip 3D or `8` |
| **Standard Creator** | Intel HD 630, 16 GB RAM | Default or `-WithNle` | `small` | `libx264 -preset slow` | `14` (EEVEE) |
| **Dedicated GPU** | NVIDIA RTX / CUDA | `-WithNle -WithStems` | `medium` / `large-v3` | `h264_nvenc` | `48–64` |

> **Tip for Intel HD / integrated graphics:** Prefer Kdenlive + FFmpeg CPU filters (`cas`, `lut3d`, `framerate`) instead of Vulkan-dependent AI upscalers unless your GPU driver supports modern Vulkan.
