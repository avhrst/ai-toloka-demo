"""Install the signed Microsoft VS Code app in the user's Applications folder if missing."""
from pathlib import Path
import subprocess
import tempfile

URL = "https://update.code.visualstudio.com/latest/darwin-arm64/stable"
APP = "Visual Studio Code.app"
REQUIREMENT = 'anchor apple generic and identifier "com.microsoft.VSCode" and certificate leaf[subject.OU] = "UBF8T346G9"'


def install(apps):
    dest = apps / APP
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"Вже є {dest}. Перевірте наявну копію VS Code.")
    apps.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=apps, prefix=".toloka-editor-") as temp:
        folder = Path(temp)
        archive = folder / "vscode-download"
        print("Завантажую Visual Studio Code для Apple Silicon від Microsoft.", flush=True)
        subprocess.run(["/usr/bin/curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                        "--retry", "3", "--connect-timeout", "25", "-o", str(archive), URL], check=True)
        # Skip Finder resource data while keeping quarantine and signature checks.
        subprocess.run(["/usr/bin/ditto", "-x", "-k", "--norsrc", "--qtn", str(archive), str(folder)], check=True)
        bundle = folder / APP
        if not bundle.is_dir() or bundle.is_symlink():
            raise RuntimeError("У завантаженні немає очікуваного застосунку.")
        subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", "-R=" + REQUIREMENT,
                        str(bundle)], check=True)
        subprocess.run(["/usr/sbin/spctl", "--assess", "--type", "execute", str(bundle)], check=True)
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        bundle.rename(dest)
    print(f"Встановлено {dest}")


if __name__ == "__main__":
    install(Path.home() / "Applications")
