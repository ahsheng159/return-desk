"""從專案根目錄執行 python verify_docker.py，不用手動設定 Docker CLI 路徑。"""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent


def docker_exe():
    if shutil.which("docker"):
        return shutil.which("docker")
    for base in [Path.home()/"AppData/Local/Programs/DockerDesktop", Path("C:/Program Files/Docker/Docker")]:
        exe = base / "resources/bin/docker.exe"
        if exe.is_file():
            return str(exe)
    raise SystemExit("找不到 Docker CLI。請確認已安裝 Docker Desktop。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--managed-model", action="store_true",
                        help="以獨立容器執行 Ollama，首次需另下載映像和模型")
    parser.add_argument("--config-only", action="store_true", help="只檢查配置，不啟動容器")
    args = parser.parse_args()
    exe = docker_exe()
    os.chdir(ROOT)
    os.environ["PATH"] = str(Path(exe).parent) + os.pathsep + os.environ.get("PATH", "")
    compose = [exe, "compose"]
    managed = ["-f", "compose.yaml", "-f", "compose.model.yaml"]

    def run(*cmd, capture=False):
        res = subprocess.run(cmd, check=True, stdout=subprocess.PIPE if capture else None,
                             encoding="utf-8", errors="replace")
        return res.stdout.strip() if capture else None

    print("1. 驗證兩份 Compose 設定", flush=True)
    version = run(*compose, "version", "--short", capture=True)
    run(*compose, "config", "--quiet")
    run(*compose, *managed, "config", "--quiet")
    if args.managed_model:
        compose += managed
    config = json.loads(run(*compose, "config", "--format", "json", capture=True))
    port = int(config["services"]["app"]["ports"][0]["published"])
    address = f"http://127.0.0.1:{port}"
    print(f"Compose {version} 設定通過。預計網址 {address}", flush=True)
    if args.config_only:
        return
    try:
        engine = run(exe, "version", "--format", "{{.Server.Version}}", capture=True)
    except subprocess.CalledProcessError:
        raise SystemExit("目前無法連線 Docker 引擎。請確認 Docker Desktop 顯示 Engine running，並在自己的 PowerShell 執行。")
    print("2. 建置並啟動容器。首次需下載映像和 Python 套件。", flush=True)
    run(*compose, "up", "--build", "--wait", "--wait-timeout", "1800" if args.managed_model else "150")
    run(*compose, "ps")
    with urlopen(address + "/_stcore/health", timeout=10) as reply:
        if reply.status != 200:
            raise SystemExit("Streamlit 健康檢查失敗")
    print("3. 在容器內跑單元測試與實際工具", flush=True)
    python = [*compose, "exec", "-T", "app", "python"]
    run(*python, "-m", "unittest", "discover", "-v")
    run(*python, "verify_stack.py")
    print("4. 驗證 Qwen2.5、MCP、Chroma 與人工確認，使用獨立測試資料庫", flush=True)
    try:
        live = run(*python, "verify_stack.py", "--live", capture=True)
    except subprocess.CalledProcessError:
        print("前面測試已通過，但真實模型測試失敗。請檢查 Ollama 是否在執行且已下載 qwen2.5:3b。")
        if not args.managed_model:
            print("若容器無法連上主機 Ollama，可執行 python verify_docker.py --managed-model，另下載 Ollama 映像與模型。")
        raise
    print(live)
    report = {"checked_utc":datetime.now(timezone.utc).isoformat(), "compose":version,
              "docker_engine":engine, "web_url":address, "health":200, "unit_tests":"passed",
              "model_in_compose":args.managed_model, "live":json.loads(live.splitlines()[-1])}
    evidence = ROOT / "docs/evidence/docker-check.json"
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Docker 驗收通過，請開啟 {address}。紀錄已儲存至 docs/evidence/docker-check.json。")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except OSError as exc:
        sys.exit(f"連線或檔案操作失敗：{exc}")
