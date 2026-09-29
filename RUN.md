# How to reproduce (laptop or DGX Spark)

Requirements: Python 3.8+ standard library only. No pip installs, no GPU, no model.

    git clone <team repo URL> && cd group1-abi-poc
    git checkout emy/a4-io-contract
    python3 --version
    python3 -m unittest discover -s tests -t . -v     # expect: Ran 18 tests ... OK
    python3 run_demo.py                                # 5 JSON lines

Not covered here: calling the model. Model replies in tests and demo are simulated.
Before adoption, verify NARRATIVE_FIELD and the destination label strings against the
Detailed Data Dictionary (marked VERIFY in contract/io_contract.py).
