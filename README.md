# xian-xips

[![CI](https://github.com/xian-technology/xian-xips/actions/workflows/validate.yml/badge.svg)](https://github.com/xian-technology/xian-xips/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

`xian-xips` holds the Xian Standards and Improvement Proposals: the shared interfaces that
let wallets, contracts, explorers and apps work with each other. Each standard comes with a
specification, a reference implementation and tests.

Read a standard here before you write a token, an NFT collection or a name registry, or
when you add support for one to a wallet or tool.

## Overview

| ID | Title | Specification |
| --- | --- | --- |
| XSC-001 | Standard fungible token | [XSC001_standard_token](XSC001_standard_token/README.md) |
| XSC-002 | Optional account permits | [XSC002_account_permits](XSC002_account_permits/README.md) |
| XSC-003 | Streaming token | [XSC003_streaming_token](XSC003_streaming_token/README.md) |
| XSC-004 | Wrapped token | [XSC004_wrapped_token](XSC004_wrapped_token/README.md) |
| XSC-005 | Non-fungible token | [XSC005_non_fungible_token](XSC005_non_fungible_token/README.md) |
| XSC-006 | Name resolution | [XSC006_name_resolution](XSC006_name_resolution/README.md) |

`XSC` stands for Xian Standard Contract. It is the only family so far. Others can cover
protocol behavior, governance, RPC and API conventions, wallet signing formats or event
schemas.

```mermaid
flowchart LR
  Proposal["Standard proposal"] --> Spec["Self-contained specification"]
  Spec --> Reference["Reference implementation"]
  Spec --> Tests["Interoperability tests"]
  Tests --> Implementers["Wallets, contracts, SDKs and tools"]
  Reference --> Implementers
  Implementers --> Feedback["Compatibility feedback"]
  Feedback --> Spec
```

Contracts ready for use, built on these standards, are in
[`xian-contracts`](https://github.com/xian-technology/xian-contracts).

## Quick Start

To read a standard, open its specification above. To run the reference tests you need
Python 3.14, [`uv`](https://docs.astral.sh/uv/) and two sibling checkouts:

```bash
git clone https://github.com/xian-technology/xian-contracting.git
git clone https://github.com/xian-technology/xian-py.git
git clone https://github.com/xian-technology/xian-xips.git
cd xian-xips
uv run pytest tests/
```

The first `uv run` creates the environment. `xian-contracting` provides the contract VM,
and the XSC-002 tests sign with the wallet of `xian-py`.

## Proposing a Standard

A proposal belongs here when it defines a stable convention that several parties need to
share: a contract interface, a signed message format, an event schema or a governance
procedure. A specification for one app or a private deployment belongs in the repo of that
app.

Each standard has its own directory with:

- `README.md` — the specification, written for people
- the reference implementation, such as `XSC001.py`
- `tests/` — tests that describe the intended behavior

## Principles

- **Shared conventions only.** What only one app needs stays with that app.
- **Each standard stands alone.** Specification, reference and tests are in one directory.
- **Tests describe interoperability.** They pin what others can observe, not the storage
  layout inside a contract.
- **Families can grow.** Adding a family does not change the role of this repo.

## Key Directories

- `XSC001_standard_token/` to `XSC006_name_resolution/` — the standards
- `tests/` — storage isolation checks, which also run every reference suite
- `conftest.py`, `pytest.ini` — give each test run disposable contract storage

## Validation

```bash
# From the repo root: isolation checks and every reference suite
uv run pytest tests/

# From the directory of one standard
uv run pytest tests/test.py
```

Tests never touch the state directory of a node on the same machine. `conftest.py` sets up
disposable storage before the tests are collected, and the root suite runs each reference
suite in its own process to check that.

## Related Docs

- [AGENTS.md](AGENTS.md) — guidance for AI agents and contributors
- [`xian-contracting`](https://github.com/xian-technology/xian-contracting) — compiler and VM behind the tests
- [`xian-contracts`](https://github.com/xian-technology/xian-contracts) — reusable contracts built on the standards
- [Documentation](https://docs.xian.technology) — how to write and deploy contracts

## License

MIT, see [LICENSE](LICENSE).
