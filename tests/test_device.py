import pytest

from core.device import select_device


def test_cpu_path():
    assert select_device("cpu").torch_device == "cpu"


def test_explicit_gpu_with_no_cuda(monkeypatch):
    torch = pytest.importorskip("torch")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    with pytest.raises(RuntimeError, match="CUDA was selected"):
        select_device("gpu")
    assert select_device("auto").torch_device == "cpu"


def test_gpu_path_when_available():
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("CUDA is unavailable in the test environment.")
    assert select_device().torch_device == "cuda"
    assert select_device("cuda").torch_device == "cuda"
    with torch.inference_mode():
        assert (torch.ones(1, device="cuda") + 1).item() == 2


def test_cuda_available_but_unusable(monkeypatch):
    torch = pytest.importorskip("torch")
    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    monkeypatch.setattr(torch.cuda, "get_device_name", lambda index: "NVIDIA GPU")

    def fail_on_cuda(size, *, device):
        assert device == "cuda"
        raise RuntimeError("CUDA kernel failed to initialize")

    monkeypatch.setattr(torch, "zeros", fail_on_cuda)
    assert select_device().torch_device == "cpu"
    assert select_device("cpu").torch_device == "cpu"
    with pytest.raises(RuntimeError, match="CUDA kernel failed to initialize"):
        select_device("gpu")
