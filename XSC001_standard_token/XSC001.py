balances = Hash(default_value=0)
approvals = Hash(default_value=0)
metadata = Hash()

operator = Variable()

TransferEvent = LogEvent(
    "Transfer",
    {
        "from": indexed(str),
        "to": indexed(str),
        "amount": (int, decimal),
    },
)
ApproveEvent = LogEvent(
    "Approve",
    {
        "from": indexed(str),
        "to": indexed(str),
        "amount": (int, decimal),
    },
)


def require_canonical_hex_account(account: str):
    key = account.strip() if isinstance(account, str) else ""
    assert key != "", "Account must be non-empty."
    if len(key) != 64 or account == key.lower():
        return
    for character in key:
        if character not in "0123456789abcdefABCDEF":
            return
    assert False, "Hex account must be a canonical lowercase 64-hex key."


@construct
def seed():
    balances[ctx.caller] = 1_000_000

    metadata["token_name"] = "TEST TOKEN"
    metadata["token_symbol"] = "TST"
    metadata["token_logo_url"] = "https://some.token.url/test-token.png"
    metadata["token_logo_svg"] = ""
    metadata["token_website"] = "https://some.token.url"
    metadata["total_supply"] = balances[ctx.caller]
    
    operator.set(ctx.caller)


@export
def change_metadata(key: str, value: Any):
    assert ctx.caller == operator.get(), "Only operator can set metadata!"
    assert key != "total_supply", "total_supply is managed by the contract."
    metadata[key] = value


@export
def balance_of(address: str):
    return balances[address]


@export
def transfer(amount: decimal, to: str):
    require_canonical_hex_account(to)
    assert amount > 0, "Cannot send negative balances!"
    assert balances[ctx.caller] >= amount, "Not enough coins to send!"

    balances[ctx.caller] -= amount
    balances[to] += amount

    TransferEvent({"from": ctx.caller, "to": to, "amount": amount})


@export
def approve(amount: decimal, to: str):
    require_canonical_hex_account(to)
    assert amount >= 0, "Cannot approve negative balances!"

    approvals[ctx.caller, to] = amount
    ApproveEvent({"from": ctx.caller, "to": to, "amount": amount})


@export
def transfer_from(amount: decimal, to: str, main_account: str):
    require_canonical_hex_account(to)
    assert amount > 0, "Cannot send negative balances!"
    assert (
        approvals[main_account, ctx.caller] >= amount
    ), f"Not enough coins approved to send! You have {approvals[main_account, ctx.caller]} and are trying to spend {amount}"
    assert balances[main_account] >= amount, "Not enough coins to send!"

    approvals[main_account, ctx.caller] -= amount
    balances[main_account] -= amount
    balances[to] += amount

    TransferEvent({"from": main_account, "to": to, "amount": amount})
