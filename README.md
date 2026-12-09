# Coincidence Bench

Use two pulse trains from a teaching optics bench to prepare, adopt, and revisit coincidence sheets. The archive keeps the raw pulses separately from each adopted sheet.

```sh
make
python3 -B bench.py --archive bench.sqlite < demo.jsonl
make test
```

Run without an archive path for a temporary session. A fresh process can use the same file to read a previous sheet or repeat its original adoption request. See [the terminal protocol](docs/PROTOCOL.md) for request shapes and limits.

Generate a repeatable run and check the saved transcript with these commands.

```sh
python3 -B -m coincidence.wire.workload review.jsonl
python3 -B bench.py < review.jsonl > receipt.jsonl
python3 -B -m coincidence.wire.inspect_replay receipt.jsonl
```
