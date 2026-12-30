# Create PyCerver Release

0. Update the version in `cerver/version.py` (with its date and time) and in `version.txt`, the changes of the
release in `CHANGELOG.md`, and its breaking changes in `incompatibilities.md`

1. Run every tier against the cerver of the release, normal and with the sanitizers

```
CERVER_DIR=/path/to/cerver ./tests/build.sh
SANITIZER=address,undefined CERVER_DIR=/path/to/cerver ./tests/build.sh
./tests/run.sh
./tests/run.sh asan
```

2. Build the source package, from a clean tree

```
rm -rf build dist cerver/bundled wheelhouse
python3 -m build --sdist
```

3. The compiled packages are built by the `PyCerver Wheels` workflow, with the cerver of `wheels/cerver.txt` inside. It
runs in every pull request, and the workflow of the release (or of the pre-release) attaches them to it with their `SHA256SUMS`, in a job after the one that creates it:
if that job fails, run it again, the release and its tag are already there.
To build and check one by hand, in the machine of its architecture:

```
docker run --rm -v "$PWD:/src" -w /src quay.io/pypa/manylinux_2_34_x86_64:2026.12.26-1 bash wheels/build.sh wheelhouse
docker run --rm -v "$PWD:/src:ro" debian:12-slim bash -c 'bash /src/wheels/check.sh /src/wheelhouse/*.whl /src/wheelhouse/probe'
```

A security fix of cerver needs a new release of pycerver with that cerver in `wheels/cerver.txt`.

4. Upload to PyPI, only the files of the GitHub Release

```
mkdir upload && cd upload
gh release download <version> --repo ermiry-com/py-cerver --pattern '*.whl' --pattern '*.tar.gz' --pattern SHA256SUMS
sha256sum -c SHA256SUMS
python3 -m twine check *.whl *.tar.gz
python3 -m twine upload *.whl *.tar.gz
```
