MAX_TOKEN_ID_LENGTH = 128
MAX_NAME_LENGTH = 128
MAX_TEXT_LENGTH = 512
MAX_FORMAT_LENGTH = 1000
# One transaction may write just under 128 KiB, so a part always fits.
MAX_CONTENT_LENGTH = 100000
MAX_CHUNK_COUNT = 10
MAX_ATTRIBUTES_LENGTH = 2000
MAX_PIXEL_DIMENSION = 512
MAX_FRAME_COUNT = 64
MAX_FRAME_DELAY_MS = 10000

# Function calls are the main cost of a mint, and so are helpers called per item:
# the checks below look at a whole text at once. strip() leaves nothing exactly
# when every character of the text is in its argument.

# Each pixel is one character: its position here is the color's position.
PIXEL_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_-"
PIXELGRID_SCHEMA = "xian.pixelgrid.v2"
HEX_CHARS = "0123456789abcdef"

# Sales settle in the chain currency only: an interface check cannot prove
# that another token really moves value.
PAYMENT_TOKEN = "currency"

token_count = Variable(default_value=0)
owners = Hash(default_value="")
balances = Hash(default_value=0)
approvals = Hash(default_value="")
operator_approvals = Hash(default_value=False)
metadata = Hash()
# One record per token ID. It stays after a burn, so no ID is used twice.
token_data = Hash(default_value="")
content_chunks = Hash(default_value="")
# The count under [token_id], one mark per account under [token_id, account].
likes = Hash(default_value=0)
# Kept per owner, so a new owner never shows the previous owner's proof.
proofs = Hash(default_value="")
listings = Hash(default_value="")

TransferEvent = LogEvent(
    "Transfer",
    {
        "from": {"type": str, "idx": True},
        "to": {"type": str, "idx": True},
        "token_id": {"type": str, "idx": True},
    },
)
ApprovalEvent = LogEvent(
    "Approval",
    {
        "owner": {"type": str, "idx": True},
        "spender": {"type": str, "idx": True},
        "token_id": {"type": str, "idx": True},
    },
)
ApprovalForAllEvent = LogEvent(
    "ApprovalForAll",
    {
        "owner": {"type": str, "idx": True},
        "operator": {"type": str, "idx": True},
        "approved": {"type": bool},
    },
)
MetadataUpdateEvent = LogEvent(
    "MetadataUpdate",
    {
        "token_id": {"type": str, "idx": True},
        "key": {"type": str},
    },
)
TokenListedEvent = LogEvent(
    "TokenListed",
    {
        "token_id": {"type": str, "idx": True},
        "seller": {"type": str, "idx": True},
        "price": {"type": decimal},
        "reserved_for": {"type": str},
    },
)
TokenSaleEvent = LogEvent(
    "TokenSale",
    {
        "token_id": {"type": str, "idx": True},
        "seller": {"type": str, "idx": True},
        "buyer": {"type": str, "idx": True},
        "price": {"type": decimal},
        "royalty_amount": {"type": decimal},
    },
)
TokenLikedEvent = LogEvent(
    "TokenLiked",
    {
        "token_id": {"type": str, "idx": True},
        "account": {"type": str, "idx": True},
        "likes": {"type": int},
    },
)


@construct
def seed(
    collection_name: str = "XSC005 NFT",
    collection_symbol: str = "NFT",
    collection_description: str = "",
    collection_image: str = "",
    collection_website: str = "",
    operator_address: str = "",
):
    metadata["standard"] = "XSC-0005"
    metadata["operator"] = require_address(operator_address or ctx.caller, "operator_address")
    set_metadata("collection_name", collection_name)
    set_metadata("collection_symbol", collection_symbol)
    set_metadata("collection_description", collection_description)
    set_metadata("collection_image", collection_image)
    set_metadata("collection_website", collection_website)
    set_metadata("open_minting", False)


def require_address(address: str, label: str):
    assert address != "", label + " must not be empty."
    key = address.strip().lower()
    assert address == key or len(key) != 64 or key.strip(HEX_CHARS) != "", (
        "Account key must use canonical lowercase hex."
    )
    return address


def require_operator():
    assert ctx.caller == metadata["operator"], "Only the operator can do this."


def require_owner(token_id: str):
    owner = owners[token_id]
    assert owner != "", "Token does not exist."
    return owner


def require_calling_owner(token_id: str):
    owner = require_owner(token_id)
    assert ctx.caller == owner, "Only the owner can do this."
    return owner


def require_owner_or_operator(token_id: str):
    owner = require_owner(token_id)
    assert ctx.caller == owner or operator_approvals[owner, ctx.caller], (
        "Not authorized for this token."
    )
    return owner


def require_spender(token_id: str):
    if approvals[token_id] == ctx.caller:
        return require_owner(token_id)
    return require_owner_or_operator(token_id)


def require_complete(token_id: str):
    assert token_data[token_id]["content_locked"], "The token's file is not complete."


def set_metadata(key: str, value: Any):
    if key == "open_minting":
        assert isinstance(value, bool), "open_minting must be true or false."
    else:
        assert isinstance(value, str) and len(value) <= MAX_TEXT_LENGTH, (
            key + " must be text of at most 512 characters."
        )
    metadata[key] = value


# The caller has checked and filled in the fields that depend on the kind of artwork.
def create_token(token_id: str, to: str, content: str, details: dict):
    assert ctx.caller == metadata["operator"] or metadata["open_minting"], (
        "Only the operator can mint in this collection."
    )
    assert token_id != "" and len(token_id) <= MAX_TOKEN_ID_LENGTH, (
        "token_id must have 1 to 128 characters."
    )
    assert ":" not in token_id and "." not in token_id, "token_id must not contain ':' or '.'."
    assert token_data[token_id] == "", "Token already exists."
    require_address(to, "to")

    assert len(details["name"]) <= MAX_NAME_LENGTH, "name is too long."
    assert len(details["description"]) <= MAX_TEXT_LENGTH, "description is too long."
    assert 0 <= details["royalty_bps"] <= 10000, "royalty_bps must be from 0 to 10000."
    if details["royalty_receiver"] == "":
        details["royalty_receiver"] = to
    else:
        require_address(details["royalty_receiver"], "royalty_receiver")
    if details["attributes"]:
        # join() accepts text only.
        names = "".join(details["attributes"])
        values = details["attributes"].values()
        assert "" not in details["attributes"] and "" not in values, (
            "An attribute needs a name and a value."
        )
        assert len(names + "".join(values)) <= MAX_ATTRIBUTES_LENGTH, "attributes are too long."
    else:
        details["attributes"] = {}
    details["creator"] = ctx.caller
    details["created"] = now

    token_data[token_id] = details
    if content != "":
        content_chunks[token_id, 0] = content
    owners[token_id] = to
    balances[to] += 1
    token_count.set(token_count.get() + 1)
    TransferEvent({"from": "", "to": to, "token_id": token_id})
    return token_id


def end_ownership(token_id: str, owner: str):
    balances[owner] -= 1
    if approvals[token_id] != "":
        approvals[token_id] = None
    if listings[token_id] != "":
        listings[token_id] = None


def move_token(token_id: str, owner: str, to: str):
    require_address(to, "to")
    assert to != owner, "This account already owns the token."
    require_complete(token_id)
    end_ownership(token_id, owner)
    owners[token_id] = to
    balances[to] += 1
    TransferEvent({"from": owner, "to": to, "token_id": token_id})


@export
def change_metadata(key: str, value: Any):
    require_operator()
    assert key not in ("standard", "operator"), key + " cannot be changed here."
    set_metadata(key, value)


@export
def change_operator(new_operator: str):
    require_operator()
    metadata["operator"] = require_address(new_operator, "new_operator")


@export
def mint(
    token_id: str,
    to: str,
    name: str,
    description: str = "",
    mime_type: str = "application/json",
    encoding: str = "utf8",
    content: str = "",
    content_hash: str = "",
    uri: str = "",
    royalty_receiver: str = "",
    royalty_bps: int = 0,
    attributes: dict = None,
    chunk_count: int = 1,
):
    assert 1 <= chunk_count <= MAX_CHUNK_COUNT, "chunk_count must be from 1 to 10."
    assert len(content) <= MAX_CONTENT_LENGTH, "content is too long."
    assert len(mime_type + encoding + uri + content_hash) <= MAX_FORMAT_LENGTH, (
        "mime_type, encoding, uri and content_hash are too long."
    )
    if chunk_count > 1:
        # The file is checked against this hash when its last part arrives.
        assert content_hash != "", "content_hash is required for a file in parts."
        assert content != "", "content must not be empty."
    elif content != "":
        computed_hash = hashlib.sha256_text(content)
        assert content_hash == "" or content_hash == computed_hash, (
            "content_hash does not match the content."
        )
        content_hash = computed_hash

    return create_token(
        token_id,
        to,
        content,
        {
            "name": name,
            "description": description,
            "mime_type": mime_type,
            "encoding": encoding,
            "uri": uri,
            "content_hash": content_hash,
            "chunk_count": chunk_count,
            "content_locked": chunk_count == 1,
            "royalty_receiver": royalty_receiver,
            "royalty_bps": royalty_bps,
            "attributes": attributes,
        },
    )


@export
def mint_pixel_grid(
    token_id: str,
    to: str,
    name: str,
    palette: str,
    width: int,
    height: int,
    frame_count: int,
    frame_delay_ms: int,
    pixels: str,
    description: str = "",
    royalty_receiver: str = "",
    royalty_bps: int = 0,
    attributes: dict = None,
):
    assert 1 <= width <= MAX_PIXEL_DIMENSION and 1 <= height <= MAX_PIXEL_DIMENSION, (
        "width and height must be from 1 to 512."
    )
    assert 1 <= frame_count <= MAX_FRAME_COUNT, "frame_count must be from 1 to 64."
    assert 0 <= frame_delay_ms <= MAX_FRAME_DELAY_MS, "frame_delay_ms must be from 0 to 10000."
    assert frame_count == 1 or frame_delay_ms > 0, "Animated pixel grids need a frame delay."
    pixel_count = width * height * frame_count
    assert pixel_count <= MAX_CONTENT_LENGTH, "content is too long."
    assert len(pixels) == pixel_count, "pixels must fill every frame."

    # A palette is one text of eight hex digits per color: red, green, blue, opacity.
    color_count = len(palette) // 8
    assert 1 <= color_count <= 64 and len(palette) == color_count * 8, (
        "A palette has 1 to 64 colors of eight hex digits."
    )
    assert palette.strip(HEX_CHARS) == "", "A palette uses lowercase hex digits only."
    assert pixels.strip(PIXEL_ALPHABET[:color_count]) == "", (
        "A pixel uses a color that is not in the palette."
    )
    # Pixels are added with +, since formatting them costs far more chi.
    header = f"{PIXELGRID_SCHEMA}:{palette}:{width}:{height}:{frame_count}:{frame_delay_ms}:"

    return create_token(
        token_id,
        to,
        pixels,
        {
            "name": name,
            "description": description,
            "mime_type": "application/x.xian.pixelgrid",
            "encoding": "palette-index-64",
            "uri": "",
            "content_hash": hashlib.sha256_text(header + pixels),
            "chunk_count": 1,
            "content_locked": True,
            "royalty_receiver": royalty_receiver,
            "royalty_bps": royalty_bps,
            "attributes": attributes,
            "render_schema": PIXELGRID_SCHEMA,
            "palette": palette,
            "width": width,
            "height": height,
            "frame_count": frame_count,
            "frame_delay_ms": frame_delay_ms,
        },
    )


# Adds the next part of a large file, or replaces an earlier one.
@export
def set_content_chunk(token_id: str, chunk_index: int, content: str):
    owner = require_owner(token_id)
    details = token_data[token_id]
    assert ctx.caller == owner or ctx.caller == details["creator"], (
        "Only the owner or creator can do this."
    )
    assert not details["content_locked"], "The token's file is final."
    count = details["chunk_count"]
    assert 0 <= chunk_index < count, "chunk_index is out of range."
    assert chunk_index == 0 or content_chunks[token_id, chunk_index - 1] != "", (
        "The part before it is missing."
    )
    assert content != "", "content must not be empty."
    assert len(content) <= MAX_CONTENT_LENGTH, "content is too long."
    content_chunks[token_id, chunk_index] = content

    if chunk_index == count - 1:
        parts = [content_chunks[token_id, index] for index in range(count)]
        assert hashlib.sha256_text("".join(parts)) == details["content_hash"], (
            "The file does not match its content_hash."
        )
        details["content_locked"] = True
        token_data[token_id] = details
        MetadataUpdateEvent({"token_id": token_id, "key": "content_locked"})


@export
def balance_of(owner: str):
    return balances[owner]


@export
def owner_of(token_id: str):
    return require_owner(token_id)


@export
def exists(token_id: str):
    return owners[token_id] != ""


@export
def transfer(token_id: str, to: str):
    move_token(token_id, require_calling_owner(token_id), to)


@export
def approve(token_id: str, to: str):
    owner = require_owner_or_operator(token_id)
    assert to != owner, "This account already owns the token."
    approvals[token_id] = require_address(to, "to")
    ApprovalEvent({"owner": owner, "spender": to, "token_id": token_id})


@export
def revoke(token_id: str):
    owner = require_owner_or_operator(token_id)
    approvals[token_id] = None
    ApprovalEvent({"owner": owner, "spender": "", "token_id": token_id})


@export
def get_approved(token_id: str):
    require_owner(token_id)
    return approvals[token_id]


@export
def set_approval_for_all(operator: str, approved: bool):
    assert operator != ctx.caller, "Cannot approve your own account."
    operator_approvals[ctx.caller, require_address(operator, "operator")] = approved
    ApprovalForAllEvent({"owner": ctx.caller, "operator": operator, "approved": approved})


@export
def is_approved_for_all(owner: str, operator: str):
    return operator_approvals[owner, operator]


@export
def transfer_from(token_id: str, to: str, main_account: str):
    owner = require_spender(token_id)
    assert owner == main_account, "main_account does not own the token."
    move_token(token_id, owner, to)


@export
def burn(token_id: str):
    owner = require_spender(token_id)
    end_ownership(token_id, owner)
    owners[token_id] = None
    token_count.set(token_count.get() - 1)
    TransferEvent({"from": owner, "to": "", "token_id": token_id})


@export
def token_metadata(token_id: str):
    owner = require_owner(token_id)
    details = token_data[token_id]
    details["token_id"] = token_id
    details["owner"] = owner
    # A file in parts is too large to return; read content_chunks instead.
    details["content"] = content_chunks[token_id, 0] if details["chunk_count"] == 1 else ""
    details["likes"] = likes[token_id]
    details["proof"] = proofs[token_id, owner]
    return details


@export
def contract_metadata():
    result = {"token_count": token_count.get()}
    for key in (
        "standard",
        "collection_name",
        "collection_symbol",
        "collection_description",
        "collection_image",
        "collection_website",
        "operator",
        "open_minting",
    ):
        result[key] = metadata[key]
    return result


@export
def list_for_sale(token_id: str, price: decimal, reserved_for: str = ""):
    owner = require_calling_owner(token_id)
    require_complete(token_id)
    assert price > 0, "price must be greater than zero."
    if reserved_for != "":
        require_address(reserved_for, "reserved_for")
    listings[token_id] = {"seller": owner, "price": price, "reserved_for": reserved_for}
    TokenListedEvent(
        {"token_id": token_id, "seller": owner, "price": price, "reserved_for": reserved_for}
    )


@export
def cancel_listing(token_id: str):
    require_calling_owner(token_id)
    listings[token_id] = None


@export
def buy(token_id: str, price: decimal):
    listing = listings[token_id]
    assert listing != "", "Token is not for sale."
    assert listing["price"] == price, "The price has changed."
    assert listing["reserved_for"] in ("", ctx.caller), "Token is reserved for another buyer."

    seller = listing["seller"]
    details = token_data[token_id]
    royalty_amount = decimal(0)
    if details["royalty_receiver"] != seller:
        # Apply the exact rate before multiplying to avoid intermediate overflow.
        royalty_amount = price * (decimal(details["royalty_bps"]) / 10000)

    move_token(token_id, seller, ctx.caller)
    currency = importlib.import_module(PAYMENT_TOKEN)
    for receiver, amount in (
        (details["royalty_receiver"], royalty_amount),
        (seller, price - royalty_amount),
    ):
        if amount > 0:
            currency.transfer_from(amount=amount, to=receiver, main_account=ctx.caller)

    TokenSaleEvent(
        {
            "token_id": token_id,
            "seller": seller,
            "buyer": ctx.caller,
            "price": price,
            "royalty_amount": royalty_amount,
        }
    )


@export
def like(token_id: str):
    require_owner(token_id)
    assert not likes[token_id, ctx.caller], "You already like this token."
    likes[token_id, ctx.caller] = True
    count = likes[token_id] + 1
    likes[token_id] = count
    TokenLikedEvent({"token_id": token_id, "account": ctx.caller, "likes": count})
    return count


@export
def prove_ownership(token_id: str, proof: str):
    owner = require_calling_owner(token_id)
    assert len(proof) <= MAX_TEXT_LENGTH, "proof is too long."
    proofs[token_id, owner] = proof
    MetadataUpdateEvent({"token_id": token_id, "key": "proof"})
