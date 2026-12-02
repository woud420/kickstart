# Data Notes

The system root has no data store of its own. Each contained project that keeps
data adds its store when it is created, for example
`kickstart create service api --lang python --database postgres --root services`.

Record here which project owns each store, where its schema and migrations live,
and how data moves between projects.
