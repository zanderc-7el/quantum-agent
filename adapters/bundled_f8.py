"""Project-owned F8 worker inputs; the signed legacy adapter remains readable."""
import json
import os
import subprocess
from pathlib import Path

from .f8 import AdapterError, F8Adapter, _load
from .history import sha256


PROFILE_ID = "f8-native-cy8-bundled-v1"
SOURCE_MANIFEST = "adapters/f8_runtime/bundled_source_manifest.json"
NATIVE_ROOT = "vendor/f8-native"
SHARED_LOCK = Path("D:/总体-8号机测试/ADC_Agent.lock")
REQUIRED_PACKAGES = ("numpy", "pyvisa", "matplotlib", "scipy", "redis", "yaml",
                     "IPython", "serial", "sklearn", "pandas", "blinker", "cacheout",
                     "qurpc", "nest_asyncio", "progressbar", "zmq")


class BundledF8Adapter(F8Adapter):
    def __init__(self, project_root, profile):
        super().__init__(project_root, profile)
        if self.profile.get("id") not in ("f8-native-cy8", PROFILE_ID):
            raise AdapterError("INVALID_ADAPTER_PROFILE", "F8 执行器与配置版本不匹配")
        self.profile.update(id=PROFILE_ID, sourceManifest=SOURCE_MANIFEST,
                            basePath=str(self._local(NATIVE_ROOT)))

    def preflight(self):
        # Keep the signed worker, routing and bounds checks. The old fixed D:
        # source and package-folder heuristics do not describe the bundled worker.
        result = super().preflight()
        checks = [check for check in result["checks"] if check["name"] != "dependency_copy"
                  and not check["name"].startswith("python_package:")]

        def record(name, ok, detail):
            checks.append({"name": name, "ok": bool(ok), "detail": str(detail)})

        base = self._local(NATIVE_ROOT)
        record("dependency_copy", base.is_dir() and Path(self.profile["basePath"]) == base, base)
        record("shared_chassis_lock", Path(self.profile["hardwareLock"]).resolve() == SHARED_LOCK.resolve(),
               self.profile["hardwareLock"])
        try:
            for item in _load(base / "manifest.json")["files"]:
                path = self._local(base / item["path"])
                if not path.is_relative_to(base) or not path.is_file() or sha256(path) != item["sha256"]:
                    raise ValueError("源文件校验失败：" + item["path"])
            record("native_source_hashes", True, "vendor/f8-native/manifest.json")
        except (OSError, ValueError, KeyError, AdapterError) as exc:
            record("native_source_hashes", False, exc)

        # Check the chosen worker interpreter without loading any instrument driver.
        probe = ("import importlib.util as u,json,sys;"
                 "print(json.dumps([n for n in sys.argv[1:] if u.find_spec(n) is None]))")
        try:
            worker_env = os.environ.copy()
            worker_env.pop("PYTHONPATH", None)
            completed = subprocess.run([self.profile["python"], "-P", "-B", "-c", probe,
                                        *REQUIRED_PACKAGES], capture_output=True, text=True,
                                       env=worker_env, check=True, timeout=10)
            missing = json.loads(completed.stdout)
            record("worker_python_packages", not missing,
                   "缺少 " + ", ".join(missing) if missing else ", ".join(REQUIRED_PACKAGES))
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            record("worker_python_packages", False, exc)
        ready = all(check["ok"] for check in checks)
        result.update(checks=checks, ready=ready, staticReady=ready,
                      executionReady=ready and self.profile.get("enabled") is True)
        return result
