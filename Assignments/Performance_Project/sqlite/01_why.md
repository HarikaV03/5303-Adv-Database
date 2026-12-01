# 01 - Why SQLite exists

SQLite is a database that's just a library and one file. There's no server to
install or log into: my Python program opens `store.db` the same way it would
open any other file, and the whole database travels with it. That makes it
great for one program on one machine: phone apps, desktop apps, tests, small
tools, and read-mostly sites. The trade-off I'd worry about first for a web
application is **writes**. SQLite lets only one writer at a time for the whole
file, so if lots of users are saving things at once they have to take turns, and
anyone who waits too long gets `database is locked`. I saw exactly that in §8:
with no wait time and 4 worker processes, 429 of 500 writes failed.
