# zoxide-blood

[zoxide](https://github.com/ajeetdsouza/zoxide), the smarter `cd`, in
[Blood](https://github.com/anomalyco/blood). A port of v0.11.0: a library, and a thin `zoxide` command around it.

It reads and writes the same database, takes the same arguments, prints the same text and generates the same shell
scripts, so you can swap the binary and swap it back.

Blood is pre-alpha. This was built and tested with Blood 0.0.19 on macOS arm64 and on Linux.

## Install

```sh
git clone https://github.com/Siemko/zoxide-blood && cd zoxide-blood
blood build --release zoxide_cli.main -o build/zoxide
```

Put `build/zoxide` on your `PATH` ahead of the original. Your shell setup stays as it is, for example
`eval "$(zoxide init zsh)"`; the [original's README](https://github.com/ajeetdsouza/zoxide#installation) covers every
shell. Completions are in `contrib/completions` and manual pages in `man`, both unchanged.

## Use the library

```sh
blood pkg add github:Siemko/zoxide-blood@v0.11.0-2 --name zoxide --path zoxide --caps .Env,.Process,.Random --allow-ffi
```

```blood
namespace app

pub fn main() fails { zoxide.Error, std.sys.IoError } {
    provide { std.sys.Host, std.os.Libc, zoxide.PathSys } {
        let notes: Vec<str> = []
        let db = zoxide.Database.open(zoxide.Config.from_env()?, mut notes)?
        let now = std.sys.Clock.wall().ns.to_u64() / 1_000_000_000

        let query = zoxide.Query.start(mut db, now, ["foo", "bar"])
        query.only_existing(true)
        while query.next(mut db) is .Some(dir) { std.sys.Stdio.write_out("${dir.path}\n")? }
    }
}
```

| Module | |
|---|---|
| `database`, `dir` | the database: open, add, remove, age, save |
| `query` | finding directories by keyword |
| `import`, `atuin` | reading the data of atuin, autojump, fasd, z, z.lua and zsh-z |
| `shell` | the scripts of `zoxide init` |
| `config`, `glob` | the `_ZO_*` variables and the patterns in `_ZO_EXCLUDE_DIRS` |

`cli` holds what only a command needs: arguments, help, error messages and fzf.

## What differs

- **Unusable ranks.** If a score of infinity gets into the database, the original writes the rank `NaN` when it ages
  or imports entries, and then can't read its own database. The port writes the lowest rank, `0.01`.
- **Unreadable import files.** When reading fails, as it does for a directory, the original's `zoxide import` never
  ends. The port reports the error and stops.
- **Saving.** The original rewrites its database after every query and waits until the disk has stored it for good.
  The port skips the write when nothing changed. Otherwise it only makes sure that the data reaches the disk before
  the new file takes the old one's place. A crash or power cut still leaves a whole database, but can undo the last
  few visits. Converting a database from before the text format still waits.
- **Environment variables that aren't UTF-8** reach fzf with the bad bytes replaced by `�`.

Windows isn't supported.

## Tests

```sh
blood check && blood test
compare/run.py
```

- **The original's tests.** Each has a test of the same name here. The ones for init scripts and completions run
  every combination of options through the shell itself and through linters. By default they use the shells you have
  installed; `nix-shell --run 'blood test --timeout 600'` runs all of them, in the versions the original pins.
- **`compare/run.py`** starts the original and the port with the same input and compares output, errors, exit code
  and the files left behind. It needs Python 3 and zoxide 0.11.0. The 5,776 cases cover help and errors with and
  without colour, random arguments, databases, queries and changes, broken files, every importer, every init script,
  and a stand-in for fzf. `--seed` and `--count` make new ones.

CI runs both on macOS arm64, Linux x86_64 and Linux arm64.

## Benchmarks

`bench/run.sh` needs Python 3, zoxide 0.11.0 and [hyperfine](https://github.com/sharkdp/hyperfine) 2.

Medians of 300 runs on an Apple M5 Pro, with 100 and 10,000 directories in the database:

| Command | original | Blood | original CPU | Blood CPU |
|---|---|---|---|---|
| init | 1.28 ms | 1.25 ms | 0.97 ms | 0.94 ms |
| query-100 | 8.79 ms | 1.32 ms | 4.11 ms | 0.99 ms |
| query-10000 | 8.98 ms | 1.50 ms | 4.51 ms | 1.17 ms |
| query-save-100 | 5.15 ms | 1.90 ms | 1.27 ms | 1.21 ms |
| query-save-10000 | 6.37 ms | 2.47 ms | 2.80 ms | 1.72 ms |
| list-100 | 8.01 ms | 1.32 ms | 3.75 ms | 1.00 ms |
| list-10000 | 12.86 ms | 1.72 ms | 8.60 ms | 1.39 ms |
| interactive-100 | 9.00 ms | 5.10 ms | 4.28 ms | 3.85 ms |
| interactive-10000 | 36.96 ms | 5.73 ms | 59.10 ms | 4.65 ms |
| add-100 | 8.12 ms | 4.06 ms | 3.94 ms | 2.66 ms |
| add-10000 | 8.94 ms | 4.11 ms | 4.42 ms | 2.76 ms |

`query-save` starts from a database that is out of order, so the query has something to save, as often happens after
a `cd`. `interactive` includes starting a small shell script that stands in for fzf and reads the whole list.

The port skips the save when nothing changed and otherwise waits less for the disk (see [What differs](#what-differs)),
copies unchanged lines as they are, and hands fzf the list in chunks. What remains is mostly macOS starting a process:
an empty C program takes about 0.9 ms, which is why `init` is no faster than the original.

## License

MIT, as zoxide; see [LICENSE](LICENSE).
