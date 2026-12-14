"""handoff_receipt.py 자체 시험 (임시 폴더에 합성 저장소를 새로 만들어 돌린다. 작업 폴더는 건드리지 않음).

실행: <파이썬 전체 경로> -I selftest.py   → 마지막 줄 '통과 N/N'이면 정상, 하나라도 틀리면 Exit 1.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(HERE, "handoff_receipt.py")
PY = sys.executable


def run(*args, cwd=None):
    r = subprocess.run([PY, "-I", TOOL, *args], capture_output=True, text=True, encoding="utf-8", cwd=cwd)
    return r.returncode, r.stdout


def git(repo, *args):
    subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   check=True, capture_output=True)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data.encode("utf-8"))


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    base = tempfile.mkdtemp(prefix="handoff-receipt-selftest-")
    repo, plain = os.path.join(base, "repo"), os.path.join(base, "plain")
    os.makedirs(repo)
    os.makedirs(plain)
    git(repo, "init", "-q")
    git(repo, "config", "core.autocrlf", "false")
    for n in "abcd":
        write(os.path.join(repo, f"{n}.py"), f"{n}\n")
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "base")
    head = subprocess.run(["git", "-C", repo, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

    write(os.path.join(repo, "a.py"), "a2\n")
    write(os.path.join(repo, "b.py"), "b2\n")
    write(os.path.join(repo, "n.py"), "new\n")
    os.remove(os.path.join(repo, "c.py"))
    git(repo, "mv", "d.py", "d2.py")
    r1 = os.path.join(base, "r1.json")
    full = "a.py,b.py,n.py,c.py,d2.py"
    results = []

    def case(name, want_rc, got, must=None):
        rc, out = got
        ok = rc == want_rc and (must is None or must in out)
        results.append(ok)
        print(f"{'통과' if ok else '실패'}  {name}  (exit {rc}, 기대 {want_rc})")
        if not ok:
            print(out)

    case("1 인계: 수정2·추가1·삭제1·이름변경1 → 5개", 0, run("make", repo, "--base", head, "--out", r1), "파일 5개")
    case("2 그대로 + 보고 완전", 0, run("check", r1, "--reported", full), "보고 목록 = 실제 수정 (5개)")
    case("3 보고에서 b.py 빠짐", 1, run("check", r1, "--reported", "a.py,n.py,c.py,d2.py"), "보고에 없음 b.py")
    write(os.path.join(repo, "a.py"), "a3\n")
    case("4 리뷰 중 a.py 또 고침", 1, run("check", r1), "내용 바뀜 a.py")
    write(os.path.join(repo, "a.py"), "a2\r\n")
    case("5 줄바꿈만 CRLF", 1, run("check", r1), "내용 바뀜 a.py")
    write(os.path.join(repo, "a.py"), "a2\n")
    write(os.path.join(repo, "__pycache__", "z.pyc"), "x")
    write(os.path.join(repo, "desktop.ini"), "x")
    case("6 캐시·desktop.ini 생김", 0, run("check", r1), "판본 같음")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "wip")
    case("7 내용 그대로 커밋만", 0, run("check", r1, "--reported", full), "HEAD")
    write(os.path.join(repo, "z.py"), "z\n")
    case("8 커밋 뒤 새 파일", 1, run("check", r1), "새로 바뀜 z.py")
    os.remove(os.path.join(repo, "z.py"))
    os.remove(os.path.join(repo, "b.py"))
    case("9 인계한 파일을 지움", 1, run("check", r1), "사라짐 b.py")
    write(os.path.join(repo, "b.py"), "b2\n")

    write(os.path.join(plain, "x.md"), "p\n")
    write(os.path.join(plain, "y.md"), "q\n")
    r2 = os.path.join(base, "r2.json")
    case("10 git 아닌 폴더: 지정 파일 영수증", 0, run("make", plain, "--files", "x.md", "y.md", "--out", r2), "파일 2개")
    case("11 git 아닌 폴더: 그대로", 0, run("check", r2), "판본 같음")
    write(os.path.join(plain, "y.md"), "q2\n")
    case("12 git 아닌 폴더: 내용 변경", 1, run("check", r2), "내용 바뀜 y.md")
    for i in range(5):
        write(os.path.join(plain, f"many{i}.txt"), "m")
    case("13 git 아닌 큰 폴더는 --files 요구", 2,
         run("make", plain, "--out", os.path.join(base, "r3.json"), "--max-files", "3"), "--files")
    case("14 없는 영수증 → 사용 오류", 2, run("check", os.path.join(base, "none.json")), "사용 오류")

    n = sum(results)
    print(f"시험 폴더 {base}")
    print(f"통과 {n}/{len(results)}")
    return 0 if n == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
