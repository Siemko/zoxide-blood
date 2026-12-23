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
blood pkg add github:Siemko/zoxide-blood@v0.11.0 --name zoxide --path zoxide --caps .Env,.Process,.Random --allow-ffi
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
| init | 1.36 ms | 1.35 ms | 1.02 ms | 0.98 ms |
| query-100 | 8.87 ms | 8.02 ms | 4.20 ms | 3.69 ms |
| query-10000 | 8.97 ms | 8.94 ms | 4.64 ms | 4.64 ms |
| list-100 | 8.87 ms | 8.81 ms | 4.23 ms | 4.02 ms |
| list-10000 | 13.02 ms | 9.04 ms | 9.04 ms | 5.12 ms |
| add-100 | 8.88 ms | 8.83 ms | 4.16 ms | 4.10 ms |
| add-10000 | 8.51 ms | 8.87 ms | 4.25 ms | 4.53 ms |

There is little between them. Most of the time goes into starting the process and waiting for the disk, as zoxide
saves its database after every query. Listing 10,000 directories is faster because the port writes them all at once.

## License

MIT, as zoxide; see [LICENSE](LICENSE).
