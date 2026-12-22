"""The same XSC002 fragment composes with all fungible reference tokens."""

from pathlib import Path

import pytest
import xian_py.permits
from contracting.local import ContractingClient
from xian_py.account_master import account_backup_from_master, create_account_master
from xian_py.hybrid import HybridWallet
from xian_runtime_types.time import Datetime


HERE = Path(__file__).resolve().parents[1]
CHAIN = "local-account-permits"


@pytest.fixture(
    params=[
        "XSC001_standard_token/XSC001.py",
        "XSC003_streaming_token/XSC0003.py",
        "XSC004_wrapped_token/XSC0004.py",
        "XSC004_wrapped_token/bridge_template.py",
    ]
)
def token(request):
    base = (HERE.parent / request.param).read_text()
    extension = (HERE / "XSC002.py").read_text()
    master = create_account_master(CHAIN, policy_version=2)
    wallet = HybridWallet(account_backup_from_master(master, "active"))
    with ContractingClient(environment={"chain_id": CHAIN}) as client:
        client.flush()
        client.submit(
            base + "\n\n" + extension, name="con_demo", signer=wallet.public_key
        )
        client.raw_driver.set(
            "_accounts.policy", {"version": 2, "transition_chi": 4096}
        )
        client.raw_driver.set(
            "_accounts.records:" + wallet.public_key, wallet.public_record
        )
        client.raw_driver.commit()
        demo = client.get_contract_proxy("con_demo")
        if request.param.endswith("bridge_template.py"):
            demo.mint(amount=10, to=wallet.public_key, signer=wallet.public_key)
        yield demo, wallet


def test_relay_uses_existing_allowance_and_rejects_replay(token):
    demo, wallet = token
    owner = wallet.public_key
    terms = dict(spender="dex", amount="2.500", deadline="2099-01-01 00:00:00", nonce=0)
    proof = wallet.sign_permit(token_contract="con_demo", **terms)
    relay = dict(owner=owner, signature=proof, signer="relay", **terms)
    demo.approve(to="dex", amount=10, signer=owner)
    demo.permit(**relay)
    demo.transfer_from(main_account=owner, amount=2, to="alice", signer="dex")
    assert demo.balance_of(address="alice") == 2
    with pytest.raises(AssertionError):
        demo.transfer_from(main_account=owner, amount=1, to="alice", signer="dex")
    with pytest.raises(AssertionError, match="nonce"):
        demo.permit(**relay)
    clear = dict(terms, nonce=1, amount=0)
    demo.permit(
        owner=owner,
        signature=wallet.sign_permit(token_contract="con_demo", **clear),
        signer="relay",
        **clear,
    )
    assert demo.permit_nonces[owner] == 2
    assert demo.approvals[owner, "dex"] == 0


def test_token_and_context_are_binding(token):
    demo, wallet = token
    terms = dict(
        spender="dex",
        amount=5,
        deadline="2099-01-01 00:00:00",
        nonce=0,
        context="order",
    )
    owner = wallet.public_key
    wrong = wallet.sign_permit(token_contract="currency", **terms)
    with pytest.raises(AssertionError, match="Invalid account permit"):
        demo.permit(owner=owner, signature=wrong, signer="dex", **terms)
    proof = wallet.sign_permit(token_contract="con_demo", **terms)
    with pytest.raises(AssertionError, match="Only the spender"):
        demo.permit(owner=owner, signature=proof, signer="relay", **terms)
    demo.permit(owner=owner, signature=proof, signer="dex", **terms)
    assert demo.permit_nonces[owner] == 1


@pytest.mark.parametrize("spender", ["", "AA" * 32, "dex:pool", "dex.pool"])
def test_invalid_spender_cannot_receive_an_allowance(token, spender):
    demo, wallet = token
    with pytest.raises(
        AssertionError, match="non-empty|canonical|Invalid permit spender"
    ):
        demo.permit(
            owner=wallet.public_key,
            spender=spender,
            amount=1,
            deadline="2099-01-01 00:00:00",
            nonce=0,
            signature="00",
            signer="relay",
        )
    assert demo.quick_read("permit_nonces", wallet.public_key) is None


def _unchanged(demo, owner):
    return demo.quick_read("permit_nonces", owner), demo.quick_read("approvals", owner, ["dex"])


def test_key_rotation_invalidates_a_pending_proof(token):
    demo, wallet = token
    owner = wallet.public_key
    terms = dict(spender="dex", amount=1, deadline="2099-01-01 00:00:00", nonce=0)
    proof = wallet.sign_permit(token_contract="con_demo", **terms)
    driver = demo.executor.driver
    driver.set("_accounts.records:" + owner, dict(wallet.public_record, epoch=1))
    driver.commit()
    before = _unchanged(demo, owner)
    with pytest.raises(AssertionError, match="Invalid account permit"):
        demo.permit(owner=owner, signature=proof, signer="relay", **terms)
    assert _unchanged(demo, owner) == before


def test_without_the_node_account_policy_no_proof_verifies(token):
    demo, wallet = token
    terms = dict(spender="dex", amount=1, deadline="2099-01-01 00:00:00", nonce=0)
    proof = wallet.sign_permit(token_contract="con_demo", **terms)
    demo.executor.driver.delete("_accounts.policy")
    demo.executor.driver.commit()
    with pytest.raises(AssertionError, match="Invalid account permit"):
        demo.permit(owner=wallet.public_key, signature=proof, signer="relay", **terms)


@pytest.mark.parametrize(
    ("deadline", "error"),
    [
        ("2026-01-01 12:00:00", "expired"),
        ("2026-01-01 11:59:59", "expired"),
        ("2099-1-1 00:00:00", "Noncanonical"),
    ],
)
def test_deadline_must_be_canonical_and_later_than_the_block(token, deadline, error, monkeypatch):
    demo, wallet = token
    owner = wallet.public_key
    terms = dict(spender="dex", amount=1, deadline=deadline, nonce=0)
    # The SDK signs only canonical deadlines; another signer need not.
    with monkeypatch.context() as other_signer:
        other_signer.setattr(xian_py.permits, "normalize_contract_time", str)
        proof = wallet.sign_permit(token_contract="con_demo", **terms)
    block_time = Datetime(2026, 1, 1, 12, 0, 0)
    before = _unchanged(demo, owner)
    with pytest.raises(AssertionError, match=error):
        demo.permit(
            owner=owner, signature=proof, signer="relay", environment={"now": block_time, "chain_id": CHAIN}, **terms
        )
    assert _unchanged(demo, owner) == before
    later = dict(terms, deadline="2026-01-01 12:00:01")
    demo.permit(
        owner=owner,
        signature=wallet.sign_permit(token_contract="con_demo", **later),
        signer="relay",
        environment={"now": block_time, "chain_id": CHAIN},
        **later,
    )
    assert demo.permit_nonces[owner] == 1
