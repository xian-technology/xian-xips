# XSC002 Account Permits

XSC002 is an optional extension to the XSC001 fungible token interface.
An owner signs an allowance off chain. A relayer pays for submitting it.
The token verifies the proof, updates its own allowance and emits `Approve`.
Ordinary approvals and delegated transfers keep their existing semantics.

## Opting in

Set `enable_permits=True` when calling `token_factory.create_token`.
Omitting the flag or passing `False` deploys a token without permit code or
nonce storage. The choice is fixed for that deployment.

For direct deployments append [XSC002.py](XSC002.py) to the token source
before compilation. The same fragment works with the XSC001, XSC003,
XSC004 and wrapped bridge reference sources.

```python
from pathlib import Path

base = Path("XSC001_standard_token/XSC001.py").read_text()
extension = Path("XSC002_account_permits/XSC002.py").read_text()
source = base + "\n\n" + extension
```

The fragment uses `approvals[owner, spender]`, `ApproveEvent` and
`require_canonical_hex_account`. If a custom token restricts approvals,
apply those restrictions in its shared allowance writer and spender
validation too. Check for name conflicts before combining sources.
No separately deployed authorizer or privileged callback is required.

## Public interface

```python
permit(owner: str, spender: str, amount: Any, deadline: str,
       nonce: int, signature: str, context: str = "")
```

Clients can inspect the exported function and its parameters. Mutable
metadata and the absence of a stored nonce do not establish support.

- Read `permit_nonces[owner]` on the target token. The first nonce is zero.
  Each owner has one sequence per token across all spenders, independent
  of transaction nonces. Require an exact non-negative integer match.
- Require a valid spender and a non-negative decimal amount. Zero clears
  the allowance. Reject booleans. Sign plain canonical decimal text without
  trailing fractional zeros.
- Require a canonical UTC `YYYY-MM-DD HH:MM:SS` deadline strictly later
  than the inclusion block time. The deadline only limits redemption.
- Anyone can submit an empty-context permit. For a nonempty context require
  `ctx.caller == spender`. A spending application must reconstruct the
  context from the actual operation and check its terms.
- Verify the signed message below with `crypto.verify_account`. Both active
  signatures at the registered epoch must verify. Key rotation invalidates
  pending signatures. The proof never supplies its own verification keys.
- Atomically increment the owner nonce, replace the allowance and emit the
  normal `Approve` event with owner, spender and amount. Rejection or a
  reverted enclosing transaction leaves both allowance and nonce unchanged.

## Signed message

Use the ordered fields `chain_id`, `ctx.this` (the token contract), owner,
spender, canonical amount, deadline, decimal nonce and context. Hash each
field separately as SHA3-256 of UTF-8 `"s:" + field`. Join the eight lowercase
hex digests with `:` and prepend `xian-permit-v3:`.

Sign the message as a contract proof: the account proof frame with the
signing role `contract_proof`, the current epoch and the active Ed25519 and
ML-DSA-65 keys. The signed payload is one byte with the length of the token
contract's name, that name (`ctx.this`, the contract calling
`crypto.verify_account`), the 32 decoded owner bytes and the UTF-8 message.
A permit for one token therefore never verifies in another contract, and a
transaction signature never verifies as a permit. Supply the frame as
lowercase hex. The SDKs handle this encoding: xian-py's
`HybridWallet.sign_permit` and xian-js's `HybridAccountSigner.signPermit`
build byte-identical messages (shared vectors in xian-py
`tests/fixtures/permit_messages.json`).

```python
nonce = await client.get_state(token, "permit_nonces", wallet.public_key) or 0
terms = dict(spender="con_dex", amount="2.5", deadline=deadline, nonce=nonce)
proof = wallet.sign_permit(token_contract=token, **terms)
kwargs = dict(owner=wallet.public_key, signature=proof, **terms)
```

Send `kwargs` to the same token's `permit` entry point. The relayer can also
be a contract that calls `transfer_from` in the same transaction.

## Interoperability tests

Run `uv run pytest tests/test.py` from this directory. The suite uses
disposable registered accounts and the same extension across all four
fungible reference sources.
