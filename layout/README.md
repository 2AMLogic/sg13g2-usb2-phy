# layout

Physical verification (DRC/LVS) and its tooling. Where the artifacts land is decided by the flow this repo adopts.

`toolchain.json` pins the `klt` install the verification flow runs on, and
`toolchain_pin.py` is the one shared check of that pin:

```
python3 layout/toolchain_pin.py            # the klt on PATH against the pin
KLT="uvx --from git+https://github.com/2AMLogic/klayout-tools@<sha> klt" python3 layout/toolchain_pin.py
python3 -m unittest layout/test_toolchain_pin.py
```

It fails when the running commit is not `klt_last_verified_commit`, when a
command in `klt_required_commands` is missing, or when the `klayout` module
is below `klayout_package_min`. Every `flow/par` target runs it first; a
runner that needs `klt` imports `check()` instead of re-deriving it. The
routed digital block's LVS and ERC read are in `flow/par`; nothing here runs
`klt drc` yet.
