from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DeviceInfo:
    torch_device: str
    label: str
    cuda_available: bool


def select_device(preference: str = "auto") -> DeviceInfo:
    requires_cuda = preference in {"gpu", "cuda"}
    try:
        import torch
    except ImportError as exc:
        if requires_cuda:
            raise RuntimeError("CUDA was selected, but PyTorch is not installed.") from exc
        return DeviceInfo("cpu", "CPU (PyTorch is not installed)", False)
    cuda = bool(torch.cuda.is_available())
    if requires_cuda and not cuda:
        raise RuntimeError("CUDA was selected, but no compatible NVIDIA GPU was found.")
    use_cuda = cuda and preference != "cpu"
    if use_cuda:
        try:
            name = torch.cuda.get_device_name(0)
            torch.zeros(1, device="cuda").item()
        except (RuntimeError, AssertionError) as exc:
            if requires_cuda:
                raise RuntimeError(f"CUDA was selected, but initialization failed: {exc}") from exc
            return DeviceInfo("cpu", "CPU (CUDA initialization failed)", False)
        return DeviceInfo("cuda", f"CUDA: {name}", True)
    return DeviceInfo("cpu", "CPU", cuda)


def configure_determinism() -> None:
    import torch

    torch.manual_seed(0)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(0)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True
    try:
        torch.use_deterministic_algorithms(True, warn_only=True)
    except TypeError:
        torch.use_deterministic_algorithms(True)
