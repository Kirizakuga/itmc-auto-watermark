"""
Đưa ứng dụng lên Hugging Face Space (Docker).

Dùng:
    HF_TOKEN=... python scripts/deploy_hf_space.py <owner>/<space-name> [--private]

- Tạo Space (Docker SDK) nếu chưa có.
- Chỉ upload các file cần để build image (danh sách DEPLOY_FILES), không upload tests/docs.
- Xoá trên Space những file ứng dụng không còn trong danh sách này.
"""
import argparse
import os
import sys
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent

DEPLOY_FILES = [
    "README.md",            # chứa cấu hình Space (sdk: docker, app_port: 8501)
    "Dockerfile",
    ".dockerignore",
    "requirements.txt",
    ".streamlit/config.toml",
    "watermark.py",
    "test.py",
    "logo-01.png",
]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("space_id", help="vd: kirizakuga/itmc-auto-watermark")
    parser.add_argument("--private", action="store_true", help="tạo Space ở chế độ riêng tư (chỉ khi tạo mới)")
    parser.add_argument("--message", default=None, help="commit message trên Space")
    args = parser.parse_args()

    token = os.environ.get("HF_TOKEN")
    if not token:
        sys.exit("Thiếu biến môi trường HF_TOKEN (token Hugging Face có quyền write).")

    missing = [f for f in DEPLOY_FILES if not (ROOT / f).exists()]
    if missing:
        sys.exit(f"Thiếu file cần deploy: {missing}")

    api = HfApi(token=token)
    url = api.create_repo(args.space_id, repo_type="space", space_sdk="docker",
                          private=args.private, exist_ok=True)
    print(f"Space: {url}")

    commit = api.upload_folder(
        repo_id=args.space_id,
        repo_type="space",
        folder_path=str(ROOT),
        allow_patterns=DEPLOY_FILES,
        # Xoá file cũ không còn dùng, nhưng giữ .gitattributes do Hugging Face tạo
        delete_patterns=["*.py", "*.png", "*.toml", "*.txt", "Dockerfile", ".dockerignore"],
        commit_message=args.message or "Deploy from GitHub",
    )
    print(f"Commit: {commit.commit_url}")
    print(f"App: https://huggingface.co/spaces/{args.space_id}")


if __name__ == "__main__":
    main()
