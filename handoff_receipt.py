"""인계 영수증 (읽기 전용 — 작업 파일을 고치지 않는다). 2026-12-15 Claude 작성.

make  : 지금 작업 폴더의 '바뀐 파일 목록 + 파일별 SHA-256 + 전체 지문'을 영수증(JSON)으로 남긴다.
check : 영수증을 만든 때와 지금이 같은 판본인지, 그리고 봇이 보고한 수정 파일 목록과 실제가 맞는지 대조한다.

판본 = 파일 내용이다. 커밋 번호(HEAD)는 참고로만 적고 비교에는 쓰지 않는다(내용 그대로 커밋만 하면 같은 판본).
git 저장소면 기준 커밋(--base, 없으면 HEAD) 대비 바뀐 파일(스테이지·미스테이지·추적 안 된 새 파일·삭제·이름 변경)을,
git이 아니면 --files로 준 파일을 해시한다(폴더 전체는 --max-files 개수 안일 때만).
종료 코드: 0 같음 / 1 다름 / 2 사용 오류.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

IGNORE_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
IGNORE_FILES = {"desktop.ini", ".DS_Store", "Thumbs.db"}
IGNORE_SUFFIX = (".pyc", ".pyo", ".tmp")
KST = timezone(timedelta(hours=9))


class UsageError(Exception):
    pass


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def git(root, *args):
    r = subprocess.run(["git", "-c", "core.quotepath=false", "-C", root, *args],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip())
    return r.stdout


def is_git(root):
    try:
        return git(root, "rev-parse", "--is-inside-work-tree").strip() == "true"
    except Exception:
        return False


def ignored(rel):
    parts = rel.replace("\\", "/").split("/")
    return (any(x in IGNORE_DIRS for x in parts[:-1]) or parts[-1] in IGNORE_FILES
            or parts[-1].endswith(IGNORE_SUFFIX))


def git_changes(root, base):
    entries = {}
    for line in git(root, "diff", "--name-status", "-M", base).splitlines():
        parts = line.split("\t")
        status = parts[0][0]
        if status == "R":
            entries[parts[2]] = f"R<{parts[1]}"
        else:
            entries[parts[1]] = status
    for p in git(root, "ls-files", "--others", "--exclude-standard").splitlines():
        if p:
            entries[p] = "?"
    return {p: st for p, st in entries.items() if not ignored(p)}


def walk_files(root, limit):
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in IGNORE_DIRS]
        for f in files:
            rel = os.path.relpath(os.path.join(d, f), root).replace("\\", "/")
            if ignored(rel):
                continue
            out.append(rel)
            if len(out) > limit:
                raise UsageError(f"git 저장소가 아닌 폴더에 파일이 {limit}개를 넘습니다. --files로 대상 파일을 지정하세요.")
    return out


def snapshot(root, base=None, files=None, mode=None, max_files=2000):
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        raise UsageError(f"폴더가 없습니다: {root}")
    snap = {"tool": "handoff_receipt 1", "root": root, "made_at": datetime.now(KST).isoformat(timespec="seconds")}
    if mode in (None, "git") and not files and is_git(root):
        base = base or git(root, "rev-parse", "HEAD").strip()
        snap.update(mode="git", base=git(root, "rev-parse", base).strip(),
                    head=git(root, "rev-parse", "HEAD").strip())
        changes = git_changes(root, snap["base"])
    elif files:
        snap["mode"] = "files"
        changes = {p.replace("\\", "/"): "=" for p in files}
    else:
        snap["mode"] = "folder"
        changes = {p: "=" for p in walk_files(root, max_files)}
    rows = []
    for rel, status in sorted(changes.items()):
        full = os.path.join(root, rel)
        if os.path.isfile(full):
            rows.append({"path": rel, "status": status, "sha256": sha256_of(full), "bytes": os.path.getsize(full)})
        else:
            rows.append({"path": rel, "status": "D" if status != "=" else "없음", "sha256": None, "bytes": None})
    snap["files"] = rows
    canon = "\n".join(f"{r['path']}\t{r['sha256']}" for r in rows)
    snap["fingerprint"] = hashlib.sha256(canon.encode("utf-8")).hexdigest()
    return snap


def compare(old, new):
    o = {r["path"]: r for r in old["files"]}
    n = {r["path"]: r for r in new["files"]}
    diff = []
    for p in sorted(set(o) | set(n)):
        a, b = o.get(p, {}).get("sha256"), n.get(p, {}).get("sha256")
        if p not in n:
            diff.append(f"변경 목록에서 빠짐 {p}")
        elif p not in o:
            diff.append(f"새로 바뀜 {p}")
        elif a == b:
            continue
        elif a and not b:
            diff.append(f"사라짐 {p}")
        elif b and not a:
            diff.append(f"다시 생김 {p}")
        else:
            diff.append(f"내용 바뀜 {p}")
    return diff


def cmd_make(a):
    snap = snapshot(a.root, a.base, a.files, max_files=a.max_files)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(snap, f, ensure_ascii=False, indent=1)
    print(f"영수증 {a.out}")
    print(f"방식 {snap['mode']} · 파일 {len(snap['files'])}개 · 지문 {snap['fingerprint']}")
    for r in snap["files"]:
        print(f"  {r['status']:>6} {r['path']}  {(r['sha256'] or '-')[:16]}")
    return 0


def cmd_check(a):
    with open(a.receipt, encoding="utf-8") as f:
        old = json.load(f)
    files = [r["path"] for r in old["files"]] if old["mode"] == "files" else None
    new = snapshot(old["root"], old.get("base"), files, mode=old["mode"], max_files=a.max_files)
    diff = compare(old, new)
    rc = 0
    if diff:
        rc = 1
        print("판본 다름 — 영수증 뒤에 바뀐 것:")
        print("\n".join("  " + d for d in diff))
    else:
        print(f"판본 같음 (지문 {new['fingerprint'][:16]}…, 파일 {len(new['files'])}개)")
    if old.get("head") != new.get("head"):
        print(f"참고: HEAD {str(old.get('head'))[:12]} → {str(new.get('head'))[:12]} (내용 비교에는 영향 없음)")
    if a.reported is not None:
        rep = {p.strip().replace("\\", "/") for p in a.reported.split(",") if p.strip()}
        if new["mode"] != "git":
            print("참고: 보고 목록 대조는 git 저장소에서만 합니다(이 영수증은 지정 파일 방식).")
        else:
            actual = {r["path"] for r in new["files"]}
            missing, extra = sorted(actual - rep), sorted(rep - actual)
            if missing or extra:
                rc = 1
                print("보고 목록과 실제 수정이 다름:")
                for p in missing:
                    print(f"  보고에 없음 {p}")
                for p in extra:
                    print(f"  실제로 안 바뀜 {p}")
            else:
                print(f"보고 목록 = 실제 수정 ({len(actual)}개)")
    return rc


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="인계 영수증: 바뀐 파일·SHA-256 판본을 남기고 대조한다(읽기 전용).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make", help="영수증 만들기")
    m.add_argument("root", help="작업 폴더(프로젝트 루트)")
    m.add_argument("--base", help="git 기준 커밋(작업 시작 커밋). 없으면 HEAD")
    m.add_argument("--files", nargs="*", help="git이 아닐 때 대상 파일(폴더 기준 상대 경로)")
    m.add_argument("--out", required=True, help="영수증 JSON 경로(지시서가 정한 산출물 폴더 안)")
    m.add_argument("--max-files", type=int, default=2000)
    c = sub.add_parser("check", help="영수증과 지금 대조")
    c.add_argument("receipt")
    c.add_argument("--reported", help="봇이 보고한 수정 파일(쉼표 구분, 폴더 기준 상대 경로)")
    c.add_argument("--max-files", type=int, default=2000)
    a = ap.parse_args()
    try:
        return cmd_make(a) if a.cmd == "make" else cmd_check(a)
    except (UsageError, FileNotFoundError, RuntimeError, json.JSONDecodeError) as e:
        print(f"사용 오류: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
