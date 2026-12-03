"""ファイル権限（AU-03）。ディレクトリは 0700、ファイルは 0600。"""
import os


def private_dir(path):
    if not os.path.isdir(path):
        os.makedirs(path, mode=0o700, exist_ok=True)
        os.chmod(path, 0o700)  # 親が先に作られた場合や umask の影響を除く


def private_file(path):
    os.chmod(path, 0o600)
