"""
View_count プロジェクト直下から実行するランチャー。

例:
  python main.py auth
  python main.py fetch --from 2025-01-01 --to 2025-01-31
  python main.py fetch --meeting-id 6840331990 --format xlsx
"""
import importlib.util
import sys
from pathlib import Path

_APP = Path(__file__).resolve().parent / "zoom_view_count"


def _load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, _APP / filename)
    if spec is None or spec.loader is None:
        sys.exit(f"読み込めません: {_APP / filename}")
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(_APP))
    spec.loader.exec_module(mod)
    return mod


def _run_auth() -> None:
    import json

    mod = _load_module("zoom_auth", "auth.py")
    try:
        result = mod.verify_credentials()
        print("Zoom OAuth authentication succeeded.")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except mod.ZoomAuthError as exc:
        print(f"Zoom OAuth authentication failed:\n{exc}", file=sys.stderr)
        sys.exit(1)


def _run_fetch() -> None:
    mod = _load_module("zoom_view_count_main", "main.py")
    sys.argv = [str(_APP / "main.py"), *sys.argv[1:]]
    mod.main()


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(0)

    command = sys.argv[1].lower()
    if command == "auth":
        _run_auth()
        return
    if command == "fetch":
        sys.argv.pop(1)
        _run_fetch()
        return

    print(f"Unknown command: {command}")
    print("Available commands: auth, fetch")
    sys.exit(1)


if __name__ == "__main__":
    main()
