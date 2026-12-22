#!/usr/bin/env python3
"""Runs the original zoxide and this one on the same input and compares everything they do:
output, errors, exit code and the files they leave behind.

    compare/run.py [--ref PATH] [--new PATH] [--seed N] [--count N] [GROUP...]
"""
import argparse, multiprocessing, os, random, re, shutil, stat, struct, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIRS = ["a", "a/b", "a/b/c", "foo", "foo/bar", "foo/bar/baz", "Foo Bar", "foo/x|y", "żółw", "İstanbul", "ΟΔΟΣ",
        "code/zoxide", "code/zoxide/src", "tmp", "tmp/a", "-x", "nl\nx", "tab\tdir"]

class Case:
    def __init__(self, argv, db=None, env=None, files=None, dirs=(), links=(), fzf=None, atuin=None, cwd="", modes=(), stdout=None, unset=()):
        self.argv = [a if isinstance(a, bytes) else a.encode() for a in argv]
        self.db, self.env, self.files, self.dirs, self.links = db, env or {}, files or {}, dirs, links
        self.fzf, self.atuin, self.cwd, self.modes, self.stdout, self.unset = fzf, atuin, cwd, modes, stdout, unset

    def __str__(self):
        shown = {k: v for k, v in vars(self).items() if v and k != "argv"}
        return f"zoxide {' '.join(repr(a)[1:] for a in self.argv)}  {shown}"

def put(path, data, mode=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())
    if mode: os.chmod(path, mode)

def b(x, home):
    return (x if isinstance(x, bytes) else x.encode()).replace(b"@", home.encode())

def run(binary, case, home):
    if os.path.exists(home):
        subprocess.run(["chmod", "-R", "u+rwx", home], stderr=subprocess.DEVNULL)
        shutil.rmtree(home)
    for d in ["bin", "data"] + DIRS + list(case.dirs): os.makedirs(os.path.join(home, d), exist_ok=True)
    for name, target in case.links: os.symlink(target.replace("@", home), os.path.join(home, name))
    if case.db is not None: put(home + "/data/db.txt", b(case.db, home))
    for name, data in case.files.items(): put(os.path.join(home, name), b(data, home))
    if case.fzf is not None:
        put(home + "/bin/fzf", "#!/bin/sh\n" + case.fzf, 0o755)
    if case.atuin is not None:
        put(home + "/atuin.txt", b(case.atuin, home))
        put(home + "/bin/atuin", f'#!/bin/sh\nprintf "%s\\n" "$@" > {home}/atuin.args\ncat {home}/atuin.txt\n', 0o755)
    for name, mode in case.modes: os.chmod(os.path.join(home, name), mode)
    env = {"HOME": home, "_ZO_DATA_DIR": home + "/data", "PATH": home + "/bin:/usr/bin:/bin", "TERM": "xterm"}
    env = {k.encode(): v.encode() for k, v in env.items()}
    for k, v in case.env.items(): env[k.encode()] = b(v, home)
    for k in case.unset: env.pop(k.encode(), None)
    cwd = os.path.join(home, case.cwd)
    try:
        p = subprocess.run([b(a, home) if i else a for i, a in enumerate([b"zoxide"] + case.argv)], executable=binary, env=env, cwd=cwd,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
        out, err, code = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired:
        out, err, code = b"", b"", "timeout"
    modes = {os.path.join(home, n): oct(stat.S_IMODE(os.lstat(os.path.join(home, n)).st_mode)) for n in names_under(home)}
    subprocess.run(["chmod", "-R", "u+rwx", home], stderr=subprocess.DEVNULL)
    left = {}
    for base, _, names in os.walk(home.encode()):
        for n in names:
            path = os.path.join(base, n)
            if not path.startswith(home.encode() + b"/bin/") and not os.path.islink(path):
                left[tidy(path)] = (tidy(open(path, "rb").read()), modes.get(path.decode(errors="surrogateescape")))
    return code, tidy(out), tidy(err), left

def names_under(home):
    return [os.path.relpath(os.path.join(base, n), home) for base, _, names in os.walk(home) for n in names]

def tidy(data):
    now = int(time.time())
    data = re.sub(rb"tmp_[A-Za-z0-9]{12}", b"tmp_XXXX", data)
    return re.sub(rb"\d{10}", lambda m: b"<now>" if abs(int(m[0]) - now) < 9 else m[0], data)

def line(rank, path, at=None):
    return f"{int(time.time()) if at is None else at:010}\t{rank:010.2f}\t{path}\n"

def random_db(rng, size=None):
    now, out = int(time.time()), ""
    names = DIRS[:16] + ["gone", "gone/foo", "a/gone", "foo/old"]
    for _ in range(rng.randrange(0, 40) if size is None else size):
        age = rng.choice([0, 100, 3000, 7000, 80000, 90000, 600000, 700000, 10**7, 10**8])
        rank = rng.choice([0.01, 0.5, 1, 1, 1, 2, 3.33, 8, 100, 9999999.99, rng.random() * 50])
        name = rng.choice(names) if rng.random() < 0.8 else f"n{rng.randrange(30)}/{rng.choice(names)}"
        out += line(rank, "@/" + name, now - age)
    return out

# ---- groups ----

def args_group(rng, count):
    fixed = [x.split(" ") if x else [] for x in """
|foo|qury|ad|help|--foo|-x|-V|--version|-Vh|-hV|query -V|-- add|--help add|--hel|add|add --score|add --score x @|add -s1 @|add -s=2 @
add --score=nan @|add --scor 1 @|add -z @|add --score 1 --score 2 @|add --score= @|add -|add --score -1 @|add -s -1 @|query --interactive --list
query -il|query -li|query -ll|query --lst|query --exclude|query --exclude a --exclude b|query --exclud a|query -lsa|query -lx|query --list=3
query --base-dir|query --exclude= x|init|init foo|init bas|init bash --hook|init bash --hook foo|init bash --hook pw|init bash --cmd|init zsh extra
init --no-cmd=1 zsh|init zsh --no-cmd --no-cmd|init zsh --no-aliase|init ZSH|init ksh|import|import foo|import autojmp|import z --merge|import --merge z
import --merge|import z extra|import z --help|import z.lua -h|import --from z x|import z --merg|import --merge --merge z|import --merge z --merge
import --merge --merge=2|import z --merge --merge=1|import z --merge --merge|edit foo|edit delete|edit delete a b|edit reload x|edit delete --help
edit relod|edit increment -h|edit decrement -V|edit --foo|edit reload|edit help|remove|remove a|remove -x|remove --foo a|remove -- -x|add --help
edit -h|import -h|init -h|query -h|remove -h|query -a --list=3|query a -s --list=3|add @ --score 1 --help=3|add @ --help=3|init --cmd z zsh --no-cmd=2
query -a --interactive --list b|query --exclude x --interactive --list -s|init --cmd x|init --hook pwd|--mergee import z|--mergee z import|--score add x
--=x|---x|query --=x|query -Lh|query -lh|query --help=|add -s|add -s 1 2 -s 3|add -s1 -s2 @|add @ -s=|add --score -- x|add --score --help|query --l
""".replace("\n", "|").strip("|").split("|")] + [
        [""], ["import", ""], ["", "add"], ["add", ""], ["init", ""], ["init", "zsh", "--cmd", ""], ["init", "zsh", "--hook", ""], ["init", "zs h"],
        ["add", "--score", "", "@"], [b"\xff"], ["query", b"\xff"], ["query", "--exclude", b"\xff", "--bogus"], ["query", b"-l\xff"],
        ["add", b"-s\xff", "x"], ["add", b"--score\xff", "x"], ["add", b"\xff"], ["init", b"\xff"], ["edit", b"\xff"], ["import", b"z\xff"],
        ["query", "\x1b[31mfoo\x07", "--lst"], ["\x1b[31mfoo\x07b\tc"], ["\x1b]0;x\x07y"], ["\x1bPq\x1b\\z"], ["\x1b[\nab\x07cd"], ["\x1b😀hello😀bye"],
        ["\x9b31mfoo"], ["\x1bX МММ x"], ["--\x1b[1;?31mfoo\x7f"], ["\x18\x1a\x0b\x0cq"], ["\x1b(Bx\x1b#8y"],
    ]
    for argv in fixed:
        for env in [{}, {"CLICOLOR_FORCE": "1"}]: yield Case(argv, env=env)
    for env in [{"NO_COLOR": "1", "CLICOLOR_FORCE": "1"}, {"NO_COLOR": "", "CLICOLOR_FORCE": "1"}, {"CLICOLOR_FORCE": "0"}, {"CLICOLOR_FORCE": ""}, {"CLICOLOR": "1"}]:
        yield Case(["--help"], env=env)
        yield Case(["ad"], env=env)
    names = ["add", "edit", "import", "init", "query", "remove", "z", "z.lua", "zsh-z", "atuin", "autojump", "fasd", "delete", "decrement", "increment", "reload", "help"]
    flags = ["-s", "-a", "-i", "-l", "-h", "-V", "--score", "--all", "--interactive", "--list", "--help", "--version", "--exclude", "--base-dir", "--cmd",
             "--hook", "--no-cmd", "--no-aliases", "--merge", "--"]
    values = ["1", "2.5", "nan", "x", "", "a", "foo", "bash", "zsh", "pwd", "none", "prompt", "@", "@/a", "-", "é", b"\xff", "\x1b[1mz"]
    first = names[:6]
    for _ in range(count):
        argv = []
        if rng.random() < 0.93: argv.append(rng.choice(first))
        if rng.random() < 0.15: argv.insert(0, rng.choice(flags))
        for _ in range(rng.choice([0, 1, 1, 2, 2, 3, 3, 4, 5])):
            kind = rng.random()
            word = rng.choice(names if kind < 0.15 else flags if kind < 0.6 else values)
            if isinstance(word, str) and word and rng.random() < 0.2:
                i = rng.randrange(len(word))
                word = rng.choice([word[:i] + word[i + 1:], word[:i] + "e" + word[i:], word + "=1", word + "x", word[:i] + word[i:][::-1], word + "=", "-" + word])
            argv.append(word)
        yield Case(argv, db=random_db(rng, 5) if rng.random() < 0.5 else None, fzf="cat >/dev/null; printf '   1.0\\t/x\\n'", atuin="",
                   env={"CLICOLOR_FORCE": "1"} if rng.random() < 0.2 else {})

def init_group(rng, count):
    for shell in "bash elvish fish nushell posix ksh powershell tcsh xonsh zsh".split():
        for hook in ["none", "prompt", "pwd"]:
            for cmd in [["--no-cmd"], ["--cmd", "z"], ["--cmd", "cd"], ["--cmd", "a$b '\"\\`{{}}"], ["--cmd", ""]]:
                for env in [{}, {"_ZO_ECHO": "1"}, {"_ZO_RESOLVE_SYMLINKS": "1"}, {"_ZO_ECHO": "1", "_ZO_RESOLVE_SYMLINKS": "1"}, {"_ZO_ECHO": "0"}]:
                    yield Case(["init", shell, "--hook", hook] + cmd, env=env)

def query_group(rng, count):
    words = ["a", "b", "foo", "FOO", "bar", "foo/", "/", "/b", "ba", "zox", "src", "żół", "ŻÓŁ", "i̇stan", "İ", "ος", "οσ", "ΟΔΟΣ", "x|y", " ", "", "gone", "code zo", "-x"]
    for _ in range(count):
        argv = ["query"]
        for f in ["-a", "-l", "-s"]:
            if rng.random() < 0.5: argv.append(f)
        if rng.random() < 0.2: argv += ["--exclude", rng.choice(["@/foo", "@/a", "@/foo/", "x"])]
        if rng.random() < 0.2: argv += ["--base-dir", rng.choice(["@/foo", "@/a", "@/foo/", "@/fo", "@//foo/./bar", "foo", "", "/"])]
        argv += ["--"] + [rng.choice(words) for _ in range(rng.choice([0, 1, 1, 2, 3]))]
        env = {}
        if rng.random() < 0.3: env["_ZO_EXCLUDE_DIRS"] = rng.choice(["@/foo", "@/foo/*", "*a*", "@/[af]*:@/tmp", "", "*/b", "@/**/b", "[", "@/?", "***", "a**b", "[!a]*", "@/[a-g]", "@/[]f]oo", "@/[z-a]", "x:[:y"])
        if rng.random() < 0.2: env["_ZO_RESOLVE_SYMLINKS"] = "1"
        yield Case(argv, db=random_db(rng), env=env)

def change_group(rng, count):
    paths = ["@/" + d for d in DIRS] + ["a", ".", "..", "foo/../a", "./foo//bar/", "/", "link", "link/b", "gone", "@/gone", "loop", "file", "-x", "", "@/n1/a", "/tmp", "../../..", "a/..", b"\xff"]
    links = [("link", "@/a"), ("loop", "loop"), ("dangling", "@/none")]
    for _ in range(count):
        kind = rng.random()
        some = [rng.choice(paths) for _ in range(rng.choice([1, 1, 2, 3]))]
        env = {}
        if rng.random() < 0.3: env["_ZO_RESOLVE_SYMLINKS"] = "1"
        if rng.random() < 0.3: env["_ZO_MAXAGE"] = rng.choice(["0", "1", "5", "100", "4294967295", "4294967296", "-1", "x", "", "+7", "1.5"])
        if rng.random() < 0.3: env["_ZO_EXCLUDE_DIRS"] = rng.choice(["@/foo", "@/foo/*", "*a*", "@", "/nothing"])
        if kind < 0.5:
            score = rng.choice([[], [], ["-s", "2"], ["--score=-3"], ["-s", "0"], ["-s", "nan"], ["-s", "1e300"], ["-s", ".5"], ["-s=-0"], ["-s", "+3."], ["-s", "infinity"], ["-s", "-inf"]])
            if score[-1:] == ["infinity"] or score[-1:] == ["1e300"]: env.pop("_ZO_MAXAGE", None); env["_ZO_MAXAGE"] = "4294967295" if score[-1] == "1e300" else "x"
            argv = ["add"] + score + ["--"] + some
        elif kind < 0.7:
            argv = ["remove", "--"] + some
        else:
            action = rng.choice(["increment", "decrement", "delete", "reload"])
            argv = ["edit", action] + ([] if action == "reload" else ["--", rng.choice(some)])
        yield Case(argv, db=random_db(rng), env=env, links=links, files={"file": "x"}, cwd=rng.choice(["", "", "a/b", "foo"]))

def file_group(rng, count):
    good = line(1, "@/a")
    texts = ["", "\n", "\n\n", good, good * 3, "\ufeff" + good, good.replace("\n", "\r\n"), good.rstrip(), "x", "1", "1 2", "1 2 ", "1 2 /a", "1\t2\t/a b ", "  1   2   @/a", "-1 2 /a",
             "+1 2 /a", "1 x /a", "1 nan /a", "1 inf /a", "1 -inf /a", "1 -5 /a", "18446744073709551615 1 @/a", "18446744073709551616 1 /a", "1 1e3 @/a", "1 .5 @/a", "1 5. @/a", "1 . /a", "1 1e /a",
             "1 0x1 /a", "1 1_0 /a", "1 2 relative", "\u3000" + good, "1\u20282\u2028@/a", b"1 2 /\xff", b"\xff\n1 2 /a\n1 2 \xe2\x82", "bad\n" * 7, "bad\n" * 8, "bad\n" * 9, "bad\n" * 30, "1 2 /a\rb", "\r\n", " \n \t\n", "\x0b\n",
             "1 1 /a\x001 1 /b", good + "\ufeff" + good, "1 infinity /a", "1 +1 @/a", "1 -0 @/a", "1 1E2 @/a", "\x1c1 2 /a", "\x85" + good, "1 2 @/a\u3000", "a b /c", " 1 2 3 4 "]
    for t in texts:
        for argv in [["query", "-ls", "-a"], ["add", "@/a"], ["edit", "reload"]]: yield Case(argv, db=t)
    def legacy(dirs, version=3):
        out = struct.pack("<I", version) + struct.pack("<Q", len(dirs))
        for path, rank, at in dirs:
            raw = path.encode() if isinstance(path, str) else path
            out += struct.pack("<Q", len(raw)) + raw + struct.pack("<dQ", rank, at)
        return out
    olds = [b"", b"\x03", b"\x02\0\0\0", b"\x03\0\0\0", legacy([]), legacy([("/a", 1.0, 5), ("/b", 2.5, 10**9)]), legacy([("/a", 1.0, 5)])[:-1], legacy([("/a", 1.0, 5)]) + b"x",
            legacy([(b"/\xff", 1.0, 5)]), legacy([("/a", 1e300, 5), ("/a\nb", 1, 1)]), legacy([("/a", 1.0, 5)], 4), struct.pack("<IQ", 3, 2**63), struct.pack("<IQQ", 3, 1, 2**62),
            struct.pack("<IQ", 3, 10**6), legacy([("/dup", 1, 1), ("/dup", 2, 2)])]
    legacy_dir = "Library/Application Support/zoxide" if sys.platform == "darwin" else ".local/share/zoxide"
    for old in olds:
        for argv in [["query", "-lsa"], ["add", "@/a"]]:
            yield Case(argv, files={"data/db.zo": old})
            yield Case(argv, files={legacy_dir + "/db.zo": old}, unset=["_ZO_DATA_DIR"])
    yield Case(["query", "-lsa"], db=good, files={"data/db.zo": olds[5]})
    for argv in [["query", "-l"], ["add", "@/a"], ["remove", "@/a"], ["import", "z"]]:
        for env in [{"_ZO_DATA_DIR": x} for x in ["", "rel", "@/new/deep/dir", "@/file", "@/file/x", "@/link", "@/ro/x", b"@/\xff", "@/data/", "@//data/./"]] + [{"XDG_DATA_HOME": x} for x in ["", "rel", "@/xdg"]]:
            unset = ["_ZO_DATA_DIR"] if "XDG_DATA_HOME" in env else []
            yield Case(argv, env=env, unset=unset, dirs=["ro", "elsewhere"], files={"file": "x"}, links=[("link", "@/elsewhere")], modes=[("ro", 0o555)])
        yield Case(argv, unset=["_ZO_DATA_DIR"])
        yield Case(argv, files={"real/db.txt": good}, links=[("data/db.txt", "@/real/db.txt")])
        yield Case(argv, links=[("data/db.txt", "@/real.txt")])
        yield Case(argv, links=[("data/db.txt", "db.txt")])
        yield Case(argv, dirs=["data/db.txt"])
        yield Case(argv, db=good, modes=[("data/db.txt", 0)])
        yield Case(argv, db=good, modes=[("data/db.txt", 0o600)])
        yield Case(argv, db=good, modes=[("data/db.txt", 0o444)])
        yield Case(argv, db=good, modes=[("data", 0o555)])
        yield Case(argv, db=good, modes=[("data", 0)])

def import_group(rng, count):
    times = ["2024-01-02 03:04:05", "1969-12-31 23:59:59", "0000-01-01 00:00:00", "9999-12-31 23:59:59", "-0001-01-01 00:00:00", "+2024-01-02 03:04:05", "2024-02-29 00:00:00", "2023-02-29 00:00:00", "1900-02-29 00:00:00",
             "2024-04-31 00:00:00", "2024-13-01 00:00:00", "2024-00-01 00:00:00", "2024-01-00 00:00:00", "2024-01-32 00:00:00", "2024-01-01 24:00:00", "2024-01-01 00:60:00", "2024-01-01 00:00:60", "2024-06-30 23:59:60", "2024-02-30 00:00:60", "2024-01-01 00:00:61", "2024-01-01 00:00:60x", "2024-01-01T00:00:00",
             "2024-01-01 00:00:00Z", "2024-01-01 00:00:0", "24-01-01 00:00:00", "", "x", "+10000-01-01 00:00:00", "2024-1-01 00:00:00", "2024/01/01 00:00:00", " 2024-01-01 00:00:00", "2024-01-01 00:00:00 ", "٢024-01-01 00:00:00", "-9999-01-01 00:00:00", "2024-01-01 1:00:00", "\"\\\x1b"]
    for t in times: yield Case(["import", "atuin"], atuin=f"{t}\t@/a\0")
    for text in ["", "\0", "x\0", b"\xff\t/a\0", "2024-01-02 03:04:05\trel\0", "2024-01-02 03:04:05\t@/a\0" * 3 + "2024-01-02 03:04:06\t@/b", "2024-01-02 03:04:05\t@/a\0x\x002024-01-02 03:04:05\t@/a\0", "2024-01-02 03:04:05\t\0", "2024-01-02 03:04:05\t/a\tb\n\0"]:
        yield Case(["import", "atuin"], atuin=text)
    yield Case(["import", "atuin"])
    zs = ["", "\n", "@/a|1|1600000000\n", "@/a|1|1600000000\n@/a|2|1700000000\n/b|x|1\n", "/a|b|c|3|5\n", "x\n", "|\n", "||\n", "|1|1\n", "rel|1|1\n", "/a|1|-1\n", "/a|nan|1\n", "/a|-5|1\r\n", "/a|1e9|1\n/b|3|2", b"/\xff|1|1\n/a|1|1\n", b"/a|1|1\n/\xe2\x82\n",
          "/a| 1|1\n", "/a|1| 1\n", "/a|inf|1\n", "/é|1|1\n", "\"q\"|1|1\n", "/x|1|18446744073709551616\n"]
    files = {"fasd": [".fasd"], "z": [".z"], "z.lua": [".zlua", ".local/share/zlua/zlua.txt"], "zsh-z": [".z"]}
    for source, names in files.items():
        for text in zs:
            for name in names: yield Case(["import", source], files={name: text})
        for name in names:
            yield Case(["import", source], dirs=[name])
            yield Case(["import", source], files={name: zs[2]}, modes=[(name, 0)])
        yield Case(["import", source])
        yield Case(["import", source], files={names[0]: zs[3]}, db=line(1, "@/a") + line(4, "/b"))
        yield Case(["import", "--merge", source], files={names[0]: zs[3]}, db=line(1, "@/a", 5) + line(4, "/b", 9))
        yield Case(["import", source, "--merge"], files={names[0]: zs[3]}, db="bad")
        for var in ["_FASD_DATA", "_Z_DATA", "ZSHZ_DATA", "_ZL_DATA", "XDG_DATA_HOME"]:
            for value in ["@/other", "", "rel", "C:\\x", "c:/x", b"@/\xff\n\"", "@/none"]:
                yield Case(["import", source], env={var: value}, files={"other": "/o|2|3\n", "rel": "/r|1|1\n", names[0]: "/n|1|1\n", "other/zlua/zlua.txt" if var == "XDG_DATA_HOME" else "zz": "/f|1|1\n"} if var != "XDG_DATA_HOME" else {names[0] if names[0] != ".zlua" else "q": "/n|1|1\n", "other/zlua/zlua.txt": "/f|1|1\n"})
    jump = "Library/autojump/autojump.txt" if sys.platform == "darwin" else ".local/share/autojump/autojump.txt"
    for text in ["", "10.5\t@/a\n", "10.5\t@/a\n3\t/b\n1\t@/a\n", "x\t/a\n", "1 /a\n", "\t/a\n", "1\t\n", "1\trel\n", "-3\t/a\n", "nan\t/a\n", "inf\t/a\n-inf\t/b\n", b"1\t/\xff\n", "1\t/a\tb\r\n", "700\t/a\n-700\t/b\n0\t/c\n0.123\t/d\n1.5\t/e\n2.75\t/f\n"]:
        yield Case(["import", "autojump"], files={jump: text})
    yield Case(["import", "autojump"])
    yield Case(["import", "autojump"], files={"x/autojump/autojump.txt": "1\t/a\n"}, env={"XDG_DATA_HOME": "@/x"})
    for _ in range(count):
        text = "".join(f"@/{rng.choice(DIRS[:16])}|{rng.choice([1, 2, 3.5, 100, 5000, rng.random() * 9])}|{rng.randrange(1, 2 * 10**9)}\n" for _ in range(rng.randrange(60)))
        yield Case(["import", "z", "--merge"], files={".z": text}, db=random_db(rng), env={"_ZO_MAXAGE": rng.choice(["10", "100", "10000"])})

def fzf_group(rng, count):
    db = line(3, "@/a") + line(2, "@/foo") + line(1, "@/gone") + line(5, "@/żółw")
    record = 'printf "%s\\n" "$@" > ~/args; env | grep -E "^(FZF|CLICOLOR|SHELL|_ZO)" | sort > ~/envs; '
    for code in [0, 1, 2, 3, 126, 127, 128, 129, 130, 131, 200, 254, 255]:
        for argv in [["query", "-i"], ["edit"]]:
            yield Case(argv, db=db, fzf=f"cat > ~/input; printf '   4.0\\t/pick\\n'; exit {code}")
    yield Case(["query", "-i"], db=db, fzf="cat >/dev/null; kill -9 $$")
    for out in ["", "short", "1234567", "123456é", "12345678", "\\377\\377", "żżżżżżż"]:
        for s in [[], ["-s"]]: yield Case(["query", "-i"] + s, db=db, fzf=f"cat >/dev/null; printf '{out}'")
    for argv in [["query", "-i"], ["query", "-i", "foo"], ["query", "-ias"], ["query", "-i", "--exclude", "@/a"], ["edit"]]:
        for env in [{}, {"_ZO_FZF_OPTS": "--height 50%"}, {"_ZO_FZF_OPTS": ""}, {"FZF_DEFAULT_OPTS": "x", "SHELL": "/bin/zsh", "CLICOLOR": "0"}]:
            yield Case(argv, db=db, env=env, fzf=record + "cat > ~/input; echo err >&2; printf '   4.0\\t/pick\\n'")
    big = "".join(line(1, f"/x/{i:060}") for i in range(4000))
    yield Case(["query", "-ia"], db=big, fzf="head -c 100 >/dev/null; printf '   4.0\\t/early\\n'")
    yield Case(["query", "-ia"], db=big, fzf="exit 1")
    yield Case(["query", "-i"], db="", fzf="cat; exit 1")
    yield Case(["query", "-i"], db=db)
    yield Case(["edit"], db=db)
    yield Case(["query", "-i"], db=db, files={"bin/fzf": "x"})
    yield Case(["query", "-i"], db=db, files={"bin/fzf": "x"}, modes=[("bin/fzf", 0o755)])

GROUPS = {"args": args_group, "init": init_group, "query": query_group, "change": change_group, "file": file_group, "import": import_group, "fzf": fzf_group}

def known(want, got):
    """The two differences the README lists, and the C library's own words: the Linux release is built with musl."""
    if want[0] == "timeout": return b"Is a directory" in got[2]
    want = [want[0], want[1], want[2].replace(b"Symbolic link loop", b"Too many levels of symbolic links"),
            {k: (data.replace(b"0000000NaN", b"0000000.01"), mode) for k, (data, mode) in want[3].items()}]
    return want == list(got)

def compare(job):
    case, ref, new, base = job
    home = os.path.join(base, str(os.getpid()))
    for attempt in range(2):
        want, got = run(ref, case, home), run(new, case, home)
        if want == got: return None
        if known(want, got): return ""
    names = ["exit code", "stdout", "stderr"]
    lines = [str(case)]
    for name, w, g in zip(names, want, got):
        if w != g: lines += [f"  {name}:", f"    want {w!r}"[:1500], f"    got  {g!r}"[:1500]]
    for path in sorted(set(want[3]) | set(got[3])):
        w, g = want[3].get(path), got[3].get(path)
        if w != g: lines += [f"  {path!r}:", f"    want {w!r}"[:1500], f"    got  {g!r}"[:1500]]
    return "\n".join(lines)

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--ref", default=shutil.which("zoxide"))
    p.add_argument("--new", default=os.path.join(ROOT, "build/zoxide"))
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--count", type=int, default=1000)
    p.add_argument("--show", type=int, default=15)
    p.add_argument("groups", nargs="*")
    a = p.parse_args()
    failed = 0
    base = os.path.realpath(tempfile.mkdtemp(prefix="zc"))
    try:
        with multiprocessing.Pool() as pool:
            for name in a.groups or GROUPS:
                cases = list(GROUPS[name](random.Random(a.seed), a.count))
                results = list(pool.imap(compare, [(c, os.path.realpath(a.ref), a.new, base) for c in cases], chunksize=4))
                bad, listed = [r for r in results if r], results.count("")
                failed += len(bad)
                print(f"{name}: {results.count(None)} of {len(cases)} the same" + (f", {listed} known differences" if listed else ""))
                for r in bad[:a.show]: print(r)
    finally:
        subprocess.run(["chmod", "-R", "u+rwx", base])
        shutil.rmtree(base)
    sys.exit(failed > 0)

if __name__ == "__main__": main()
