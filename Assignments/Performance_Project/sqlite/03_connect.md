# 03 - Connect three ways: SQLite

The hello query, against `store_classroom.db`:

```sql
SELECT department, COUNT(*) AS purchases
FROM purchases
GROUP BY department
ORDER BY purchases DESC
LIMIT 5;
```

## 1. The CLI

```
$ sqlite3 store_classroom.db '.mode box' '.headers on' 'SELECT department, COUNT(*) AS purchases FROM purchases GROUP BY department ORDER BY purchases DESC LIMIT 5;'
┌────────────┬───────────┐
│ department │ purchases │
├────────────┼───────────┤
│ Baby       │ 59        │
│ Home       │ 59        │
│ Garden     │ 56        │
│ Industrial │ 56        │
│ Toys       │ 51        │
└────────────┴───────────┘
```

## 2. QueryMux

```
$ querymux --db ~/fg/engines/01_sqlite/05_load/store_classroom.db
QueryMUX - backend: sqlite · /Users/harikav/fg/engines/01_sqlite/05_load/store_classroom.db

department   purchases
Baby         59
Home         59
Garden       56
Industrial   56
Toys         51
5 rows · 4.4 ms
```

![QueryMux running the hello query](querymux_hello.png)

(F5 didn't work inside the VS Code terminal, because VS Code uses F5 for its
debugger, so I ran QueryMux in the Mac's Terminal app and pressed fn+F5.)

## 3. Python

```
$ python3 hello.py
Baby 59
Home 59
Garden 56
Industrial 56
Toys 51
```

All three return the same 5 rows, in the same order. (Raw output: [runs/sqlite_03_connect.txt](../runs/sqlite_03_connect.txt).)

One small thing I noticed: Baby and Home tie at 59, and so do Garden and
Industrial at 56. The query only sorts by `purchases`, so SQL doesn't promise
which tied row comes first. They came out in the same order every time here,
but if the order mattered I'd add `department` as a tiebreaker.
