# DSDD bootstrap

The upstream source is Batura Quality 0.6.0, subtree `plugins/batura-quality`
from commit `9a5bee7378ada244827d6c374a469a80b2a2bab9`. The historical
references, adapters and test fixtures in this copy come from that subtree.

Run the upstream fixture suite with `python scripts/tests/test_scripts.py`
after installing the pinned `requirements.txt`. The portable entry point
is `python dsdd.py --root <directory containing product.yaml> <command>`.
The exposed commands are `doctor`, `validate`, and read-only `status`.
The raw Batura scripts for collecting evidence and writing releases are
present for compatibility testing. FitOS release operations are pending
provenance validation and an isolated, verified closing procedure.
Upstream tree: 9555997371827e3e1e3a3a3885cf31c6f90e98c8
Archive SHA-256 (git archive <commit> plugins/batura-quality): 4228e2ddb979a83f16e99e0bdb829d6e46bc5502c038ed1abe0b31b68a4d51a0
