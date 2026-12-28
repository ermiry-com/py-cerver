# Tests

They run in Docker, against a cerver that is compiled from its sources.

``` bash
CERVER_DIR=/path/to/cerver ./build.sh
./run.sh
./run.sh integration/test_lifetime.py -k views
```

| Command | What it tests |
|---|---|
| `./build.sh`, `./run.sh` | The package of this tree |
| `SANITIZER=address,undefined ./build.sh`, `./run.sh asan` | The same, with cerver and the extension compiled with the sanitizers |
| `WHEEL=1 ./build.sh`, `./run.sh wheel` | The package installed from its wheel |

`PYTHON=3.10` in both commands takes another version of Python. `BACKEND=1 ./run.sh` only accepts io_uring, that docker does not let a container use by itself, and `BACKEND=2` epoll. A change in Python needs no build, one in `native.c` does.

- `unit`: the routes and the settings, without a cerver that runs.
- `integration`: an application in the process of the tests.
- `e2e`: the example in its own process, and the signals that stop it in the middle of the load.
