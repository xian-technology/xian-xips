# XSC006 Name Resolution

The **XSC006** standard defines how wallets, explorers, bots and contracts look
up names on Xian: which account a name points to, which name an account shows,
and which public records belong to a name.

XSC006 covers lookups and events only. How names are sold, priced, renewed,
approved for transfer or administered is the choice of each registry.

## Terms

| Term | Meaning |
| --- | --- |
| registry | the contract that stores names |
| active name | a name that is registered and has not expired |
| primary name | the one name an account chose to be shown with |
| record | a public text stored under a key of a name |

## Names

- A name has 3 to 32 characters: the letters `a` to `z` and the digits `0` to
  `9`.
- Names are stored in lowercase. Every function accepts `A` to `Z` and treats
  them as `a` to `z`. No other character is converted.
- A registry must refuse a name that is already the name of a contract, such as
  `currency`.

These rules keep names apart from accounts: an account key has 64 characters,
and the name of a user contract contains `_`.

## Required Functions

```python
@export
def resolve(name: str) -> str | None:
    ...

@export
def primary_name(address: str) -> str | None:
    ...

@export
def owner_of(name: str) -> str | None:
    ...

@export
def expiry_of(name: str) -> datetime | None:
    ...

@export
def get_records(name: str) -> dict | None:
    ...
```

The return types are part of the standard, but not of the contract source.

## Expected Semantics

- `resolve` returns the account that receives payments for the name. A registry
  may let the owner choose another account; without that choice it is the owner.
- `resolve` works for every active name, not only for primary names.
- `owner_of` returns the account that controls the name.
- `primary_name` returns a name only if `resolve` of that name returns the same
  address. Only the account itself can choose its primary name.
- `expiry_of` returns when the name expires. It returns `None` for an active
  name without a fixed end, for example one that was bought forever, or while a
  registration waits for its start time.
- `get_records` returns all records of the name, or `{}` if it has none.
- A name that is unknown, invalid or expired finds nothing: `resolve`,
  `owner_of`, `expiry_of` and `get_records` return `None` and do not fail.
- Records, primary names and approvals end when a name gets a new owner, by
  transfer or by a new registration. They do not come back if an earlier owner
  gets the name again. A renewal keeps them.

## Records

A record key uses `a` to `z`, `0` to `9`, `.`, `_` and `-`. A value is text.
These keys have a fixed meaning:

| Key | Value |
| --- | --- |
| `avatar` | the picture of the name, see below |
| `url` | a website, starting with `https://` |
| `description` | a short text about the owner |

An application puts its own name in front of its own keys, such as
`myapp.theme`. A registry limits the number and size of records; it should
accept at least 20 records of 256 characters. Clients ignore keys they do not
know.

Records are public and permanent in the chain's history, even after a change.

## Avatars

`avatar` holds one of these values:

| Form | Example |
| --- | --- |
| a token of an [XSC005](../XSC005_non_fungible_token/README.md) collection | `xsc005:con_pixels/frame7` |
| an image on the web | `https://example.com/me.png` |

`xsc005:` is followed by the collection contract, a `/` and the token ID. The
first `/` ends the contract name. Everything after it is the token ID, exactly
as the collection stores it, so a token ID may contain `/` too.

To show an NFT avatar of `alice`, a client:

1. reads the `avatar` record with `get_records("alice")`
2. calls `token_metadata(token_id)` of the collection
3. shows the token only if its `owner` is the account that `resolve("alice")`
   returns
4. draws it from the token's metadata like any other XSC005 token, including
   PixelGrid artwork and files stored in parts

The check in step 3 belongs to the client, and it belongs there each time the
avatar is shown: the token can be sold after the record was set. If the check
fails or the token does not exist, the client shows no avatar.

Artwork and web images come from strangers. Show SVG as an image, never as part
of the page, so that it cannot run scripts. Loading a web image tells its server
who is looking; a client may leave such images out.

## Safe Use In Clients

- Use one registry per network, chosen by the client. Two registries can both
  follow this standard and give `alice` to different accounts.
- Treat input that is an account key or starts with `con_` as an account. Look
  up everything else as a name.
- Resolve the name again right before a payment, show the full account next to
  the name, and sign the account.
- Show a name in place of an account only if it comes from `primary_name`.
- Names can still look alike, such as `paypal` and `paypa1`. A name or an
  avatar does not prove who somebody is.

## Expected Events

| Event | Indexed fields | Data |
| --- | --- | --- |
| `NameRegistered` | `name`, `owner` | |
| `NameRenewed` | `name`, `owner` | |
| `NameTransferred` | `name`, `from`, `to` | |
| `PrimaryNameChanged` | `address`, `name` | |
| `RecordChanged` | `name`, `key` | `value` |

`RecordChanged` with an empty `value` means the record was removed. Names in
events are lowercase. A registry may add data of its own to these events, such as the
price that was paid; it must not add indexed fields.

An expiry has no event, because no transaction causes it. An indexer reads
`expiry_of` and drops the name at that time. `NameRegistered` and
`NameTransferred` also end the name's earlier records and primary name.

## Files

- `XSC0006.py`: on-chain interface checker
- `XSC0006_registry.py`: small reference registry without fees. A transfer to
  the current owner fails so it cannot clear that owner's records or primary
  name. A batch with an invalid record key leaves all records unchanged.
- `tests/test.py`: interoperability tests, including an XSC005 avatar

The [registry of Xian Names](https://github.com/xian-technology/xian-names/tree/main/contracts)
is a complete registry with paid registrations.

## Compatibility Notes

- keep function names and argument names stable so
  `importlib.enforce_interface` can validate registries
- the checker sees function names and arguments only; it cannot prove that a
  registry follows the semantics above

## Account Identifiers

Public-key account identifiers use exactly 64 lowercase hexadecimal characters.
Transfers reject empty accounts and mixed-case, uppercase or whitespace-padded
64-hex keys. Named contract identifiers remain valid.
