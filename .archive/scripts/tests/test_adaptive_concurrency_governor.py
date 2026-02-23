import importlib.util
from pathlib import Path


def _load_module():
    path = Path('/home/ubuntu/.openclaw/workspace/scripts/adaptive_concurrency_governor.py')
    spec = importlib.util.spec_from_file_location('adaptive_concurrency_governor', path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def test_decide_enters_conservative_on_signal_threshold():
    mod = _load_module()
    out = mod.decide(
        prior={'profile': 'normal', 'cleanWindows': 0},
        total_signals=2,
        signal_threshold=2,
        recover_clean_windows=3,
        normal_max=2,
        normal_sub_max=2,
        conservative_max=1,
        conservative_sub_max=1,
    )
    assert out['profile'] == 'conservative'
    assert out['recommended']['maxConcurrent'] == 1
    assert out['recommended']['subagentsMaxConcurrent'] == 1


def test_decide_recovers_after_clean_windows():
    mod = _load_module()
    prior = {'profile': 'conservative', 'cleanWindows': 2}
    out = mod.decide(
        prior=prior,
        total_signals=0,
        signal_threshold=2,
        recover_clean_windows=3,
        normal_max=2,
        normal_sub_max=2,
        conservative_max=1,
        conservative_sub_max=1,
    )
    assert out['profile'] == 'normal'
    assert out['cleanWindows'] == 0
    assert out['recommended']['maxConcurrent'] == 2
