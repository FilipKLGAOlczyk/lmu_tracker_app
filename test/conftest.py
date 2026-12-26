"""Wspólne ustawienia testów: zamiast prawdziwej gry i bazy używamy atrap."""
import importlib
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class MockSupabase:
    """Atrapa klienta Supabase: zapamiętuje wywołania rpc()."""

    def __init__(self):
        self.calls = []        # argumenty kolejnych wywołań submit_time
        self.fail = False      # symulacja błędu sieci
        self.result = True     # co zwraca baza: True = nowy rekord

    def rpc(self, name, args):
        assert name == "submit_time"
        outer = self

        class Call:
            def execute(self):
                outer.calls.append(args)
                if outer.fail:
                    raise RuntimeError("network down")
                return types.SimpleNamespace(data=outer.result)

        return Call()


@pytest.fixture
def app(monkeypatch):
    """Świeży moduł app.py z atrapami zamiast zewnętrznych zależności."""
    monkeypatch.setenv("supabase_url", "http://localhost")
    monkeypatch.setenv("supabase_key", "test-key")

    mock_db = MockSupabase()

    supabase = types.ModuleType("supabase")
    supabase.create_client = lambda url, key: mock_db
    dotenv = types.ModuleType("dotenv")
    dotenv.load_dotenv = lambda *a, **k: None
    psutil = types.ModuleType("psutil")
    psutil.process_iter = lambda attrs=None: []
    package = types.ModuleType("pyLMUSharedMemory")
    lmu_data = types.ModuleType("pyLMUSharedMemory.lmu_data")
    package.lmu_data = lmu_data

    stubs = {
        "supabase": supabase,
        "dotenv": dotenv,
        "psutil": psutil,
        "pyLMUSharedMemory": package,
        "pyLMUSharedMemory.lmu_data": lmu_data,
    }
    for name, module in stubs.items():
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.delitem(sys.modules, "src.app", raising=False)

    module = importlib.import_module("src.app")
    module.mock_db = mock_db
    return module