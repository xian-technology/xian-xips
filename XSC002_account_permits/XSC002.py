# Append to the XSC001 reference source before compilation.
permit_nonces = Hash(default_value=0)


def validate_account(account: str):
    assert isinstance(account, str) and account != "", "Account must be non-empty."
    assert ":" not in account and "." not in account, "Invalid permit spender."
    require_canonical_hex_account(account)


def set_allowance(owner: str, spender: str, amount: decimal):
    assert amount >= 0, "Cannot approve negative balances."
    approvals[owner, spender] = amount
    ApproveEvent({"from": owner, "to": spender, "amount": amount})


@export
def permit(
    owner: str,
    spender: str,
    amount: Any,
    deadline: str,
    nonce: int,
    signature: str,
    context: str = "",
):
    assert not isinstance(amount, bool), "Invalid permit amount."
    value = decimal(str(amount))
    validate_account(spender)
    if context != "":
        assert ctx.caller == spender, "Only the spender can redeem a contextual permit."
    assert isinstance(nonce, int) and not isinstance(nonce, bool) and nonce >= 0, (
        "Invalid permit nonce."
    )
    assert nonce == permit_nonces[owner], "Invalid permit nonce."
    expiry = datetime.datetime.strptime(deadline, "%Y-%m-%d %H:%M:%S")
    assert now < expiry, "Permit has expired."
    assert deadline == str(expiry), "Noncanonical permit deadline."
    fields = [
        chain_id,
        ctx.this,
        owner,
        spender,
        str(value),
        deadline,
        str(nonce),
        context,
    ]
    message = "xian-permit-v3:" + ":".join(
        [hashlib.sha3_text("s:" + field) for field in fields]
    )
    assert crypto.verify_account(owner, message, signature), "Invalid account permit."
    permit_nonces[owner] = nonce + 1
    set_allowance(owner, spender, value)
