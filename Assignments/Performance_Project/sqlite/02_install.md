# 02 - Install & verify: SQLite

macOS already comes with the `sqlite3` command-line shell, and Python has SQLite
built in, so there was nothing to install. Output of the three verify commands
(from [runs/sqlite_02_install.txt](../runs/sqlite_02_install.txt)):

```
$ sqlite3 --version
3.51.0 2025-06-12 13:14:41 f0ca7bba1c5e232e5d279fad6338121ab55af0c8c68c84cdfb18ba5114dcaapl (64-bit)

$ python3 -c "import sqlite3; print(sqlite3.sqlite_version)"
3.50.4

$ sqlite3 :memory: "SELECT 'it works', sqlite_version();"
it works|3.51.0
```

The CLI and Python versions are different: the CLI is **3.51.0** and Python's
module is **3.50.4**. They're separate builds of the library, like the unit
said. Both are way above the 3.37 the unit needs, so it didn't matter here.
