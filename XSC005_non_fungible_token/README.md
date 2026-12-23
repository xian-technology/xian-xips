# XSC005 Non-Fungible Token Contract

The **XSC005** standard defines the core non-fungible token interface for
Xian. It gives wallets, explorers, marketplaces, and indexers a shared
ownership, approval, metadata, and event surface for NFT collections.

XSC005 is intentionally a single-contract standard by default. Collections can
store arbitrary media on-chain through MIME type, encoding, inline content,
content hashes, and optional chunks. Collection-specific rendering formats,
marketplace helpers, royalties, likes, and ownership proofs are additive
extensions rather than minimum compliance requirements.

## Required State

An XSC005 collection exposes these storage hashes:

```python
owners = Hash(default_value="")
balances = Hash(default_value=0)
approvals = Hash(default_value="")
operator_approvals = Hash(default_value=False)
metadata = Hash()
token_data = Hash(default_value="")
```

The collection-level `metadata` hash must include:

- `standard`: exactly `XSC-0005`
- `collection_name`
- `collection_symbol`
- `collection_description`

## Required Functions

```python
@export
def change_metadata(key: str, value: Any):
    ...

@export
def balance_of(owner: str) -> int:
    ...

@export
def owner_of(token_id: str) -> str:
    ...

@export
def exists(token_id: str) -> bool:
    ...

@export
def transfer(token_id: str, to: str):
    ...

@export
def approve(token_id: str, to: str):
    ...

@export
def revoke(token_id: str):
    ...

@export
def get_approved(token_id: str) -> str:
    ...

@export
def set_approval_for_all(operator: str, approved: bool):
    ...

@export
def is_approved_for_all(owner: str, operator: str) -> bool:
    ...

@export
def transfer_from(token_id: str, to: str, main_account: str):
    ...

@export
def token_metadata(token_id: str) -> dict:
    ...

@export
def contract_metadata() -> dict:
    ...
```

## Expected Semantics

- each `token_id` has at most one owner
- `balance_of(owner)` returns the number of live tokens owned by `owner`
- `transfer` moves a token owned by `ctx.caller`
- `approve` grants one spender authority over one token
- `set_approval_for_all` grants an operator authority over all caller-owned
  tokens
- `transfer_from` may be called by the owner, token-approved spender, or an
  approved operator
- successful transfers clear the single-token approval
- `token_metadata` returns owner and render or verification metadata for the
  asset

## Recommended Token Metadata

`token_metadata` should use these names, so that wallets and marketplaces can
show tokens of every collection:

```python
{
    "name": "Example",
    "description": "On-chain asset",
    "creator": ctx.caller,
    "created": now,
    "mime_type": "image/svg+xml",
    "encoding": "utf8",
    "content": "<svg>...</svg>",
    "content_hash": hashlib.sha256_text(content),
    "uri": "",
    "attributes": {"Background": "Blue"},
}
```

`attributes` is optional. It holds the traits collectors compare and search for,
as a dictionary of text.

How a collection stores this is its own choice. The reference contract keeps
one record per token in `token_data[token_id]`, which takes one storage write
instead of one per field, and the artwork apart from it in
`content_chunks[token_id, index]`. Files that do not fit one transaction are
stored in several parts there, with the number of parts in `chunk_count`.

## Optional PixelGrid Extension

Pixel-art collections can store custom colors and compact frame data without
making pixel rendering part of the required XSC005 surface. `token_metadata` of
such a token also has:

```python
{
    "render_schema": "xian.pixelgrid.v2",
    "encoding": "palette-index-64",
    "palette": "000000ffff00aaff",  # red, green, blue, opacity per color
    "width": 25,
    "height": 25,
    "frame_count": 8,
    "frame_delay_ms": 120,
    "content": "0110...",
}
```

The palette has eight lowercase hexadecimal digits per color, for up to 64
colors. `palette-index-64` uses this alphabet:

```text
0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-
```

Each character is one pixel. Its position in the alphabet is the position of
the pixel's color in the palette. Frames follow each other without a separator.

For PixelGrid assets, the content hash covers everything needed to draw the
piece:

```python
"xian.pixelgrid.v2:<palette>:<width>:<height>:<frame_count>:<frame_delay_ms>:<pixels>"
```

Version 1 kept palettes apart from the tokens, so an artist needed further
transactions before the first mint.

## Expected Events

Core XSC005 collections should emit:

- `Transfer`
- `Approval`
- `ApprovalForAll`
- `MetadataUpdate`

Marketplace, royalty, PixelGrid, likes, and proof events are extensions.

## Files

- `XSC0005.py`: on-chain interface checker
- `XSC0005_nft.py`: reference NFT collection implementation
- `tests/test.py`: interoperability tests for the checker and reference
  implementation

## Compatibility Notes

- keep function names and argument names stable so
  `importlib.enforce_interface` can validate collections
- prefer one contract for ordinary NFT collections
- split metadata or rendering into a companion contract only when there is a
  strong reason, and guard every mutating companion function with a controller
  check
- keep collection-specific rendering formats additive to the core NFT standard
- keep return payloads under the chain return-size limit


## Account Identifiers

Public-key account identifiers use exactly 64 lowercase hexadecimal characters.
Transfers, approvals, minting, and authority changes reject mixed-case, uppercase
or whitespace-padded 64-hex keys where those operations are supported. Named contract identifiers
remain valid; contract calls do not silently change signed arguments.
