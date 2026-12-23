import hashlib
import tempfile
import unittest
from pathlib import Path

from contracting.local import ContractingClient

ROOT = Path(__file__).absolute().parents[1]
CHECKER_PATH = ROOT / "XSC0005.py"
REFERENCE_PATH = ROOT / "XSC0005_nft.py"
# A paid-metered chain caps each transaction at 200,000 chi by default.
DEFAULT_MAX_TX_CHI = 200_000
COLLECTION = {
    "collection_name": "Pixel Frames Next",
    "collection_symbol": "PXN",
    "collection_description": "On-chain media NFTs",
}

PAYMENT_TOKEN = """
balances = Hash(default_value=0)
approvals = Hash(default_value=0)

@construct
def seed():
    balances[ctx.caller] = 1000000

@export
def transfer(amount: decimal, to: str):
    assert amount > 0, "Amount must be positive"
    assert balances[ctx.caller] >= amount, "Insufficient balance"
    balances[ctx.caller] -= amount
    balances[to] += amount

@export
def approve(amount: decimal, to: str):
    assert amount >= 0, "Amount must be non-negative"
    approvals[ctx.caller, to] = amount

@export
def transfer_from(amount: decimal, to: str, main_account: str):
    assert amount > 0, "Amount must be positive"
    assert approvals[main_account, ctx.caller] >= amount, "Insufficient allowance"
    assert balances[main_account] >= amount, "Insufficient balance"
    approvals[main_account, ctx.caller] -= amount
    balances[main_account] -= amount
    balances[to] += amount

@export
def balance_of(address: str):
    return balances[address]
"""

INVALID_NFT = """
owners = Hash(default_value="")
balances = Hash(default_value=0)
metadata = Hash()

@construct
def seed():
    metadata["standard"] = "XSC-0005"
    metadata["collection_name"] = "Broken"
    metadata["collection_symbol"] = "BAD"
    metadata["collection_description"] = "Missing required surface"

@export
def owner_of(token_id: str):
    return owners[token_id]
"""


class TestXSC005(unittest.TestCase):
    def setUp(self):
        self.client = ContractingClient(vm_profile="xian_vm_v2")
        self.client.flush()

        self.client.submit(PAYMENT_TOKEN, name="currency")
        with CHECKER_PATH.open() as f:
            self.client.submit(f.read(), name="con_xsc005")
        with REFERENCE_PATH.open() as f:
            self.client.submit(
                f.read(),
                name="con_xsc005_nft",
                constructor_args=COLLECTION,
            )
        self.client.submit(INVALID_NFT, name="con_invalid_nft")

        self.standard = self.client.get_contract_proxy("con_xsc005")
        self.nft = self.client.get_contract_proxy("con_xsc005_nft")
        self.currency = self.client.get_contract_proxy("currency")

        self.operator = "sys"
        self.alice = "a" * 64
        self.bob = "b" * 64
        self.carol = "c" * 64
        self.creator = self.operator

    def tearDown(self):
        self.client.flush()

    def mint_inline(self, token_id="pixel-1", to=None, royalty_bps=500):
        to = to or self.alice
        content = "<svg><rect width='1' height='1' fill='#ff00aa'/></svg>"
        return self.nft.mint(
            token_id=token_id,
            to=to,
            name="Pixel One",
            description="A one-pixel on-chain SVG.",
            mime_type="image/svg+xml",
            encoding="utf8",
            content=content,
            royalty_receiver=self.creator,
            royalty_bps=royalty_bps,
            signer=self.operator,
        )

    def test_reference_contract_passes_xsc005_checker(self):
        self.assertTrue(
            self.standard.is_XSC005(contract="con_xsc005_nft", signer="sys")
        )
        self.assertFalse(
            self.standard.is_XSC005(contract="con_invalid_nft", signer="sys")
        )

    def test_mint_stores_on_chain_content_and_metadata(self):
        self.mint_inline()

        metadata = self.nft.token_metadata(token_id="pixel-1", signer=self.alice)

        self.assertEqual(self.nft.owner_of(token_id="pixel-1"), self.alice)
        self.assertEqual(self.nft.balance_of(owner=self.alice), 1)
        self.assertEqual(metadata["mime_type"], "image/svg+xml")
        self.assertEqual(metadata["encoding"], "utf8")
        self.assertEqual(metadata["content_locked"], True)
        self.assertEqual(
            metadata["content_hash"],
            hashlib.sha256(metadata["content"].encode()).hexdigest(),
        )

    def mint_grid(self, nft, **changes):
        grid = {
            "token_id": "grid-1",
            "to": self.alice,
            "name": "Neon Grid",
            "palette": "000000ffff00aaff00ffffff00000000",
            "width": 4,
            "height": 2,
            "frame_count": 2,
            "frame_delay_ms": 120,
            "pixels": "0123012301230123",
        }
        return nft.mint_pixel_grid(**{**grid, **changes}, signer=self.operator)

    def test_pixel_grid_stores_everything_needed_to_draw_it(self):
        self.mint_grid(self.nft, attributes={"Background": "Blue"})

        metadata = self.nft.token_metadata(token_id="grid-1")
        hash_source = (
            "xian.pixelgrid.v2:000000ffff00aaff00ffffff00000000:4:2:2:120:0123012301230123"
        )
        expected = {
            "mime_type": "application/x.xian.pixelgrid",
            "encoding": "palette-index-64",
            "render_schema": "xian.pixelgrid.v2",
            "palette": "000000ffff00aaff00ffffff00000000",
            "width": 4,
            "height": 2,
            "frame_count": 2,
            "frame_delay_ms": 120,
            "content": "0123012301230123",
            "content_hash": hashlib.sha256(hash_source.encode()).hexdigest(),
            "attributes": {"Background": "Blue"},
        }
        self.assertEqual({key: metadata[key] for key in expected}, expected)

    def test_pixel_grid_refuses_colors_outside_its_palette(self):
        for changes in ({"pixels": "0123012301230124"}, {"palette": "000000"}, {"width": 5}):
            with self.subTest(changes), self.assertRaises(AssertionError):
                self.mint_grid(self.nft, **changes)
        self.assertFalse(self.nft.exists(token_id="grid-1"))

    def test_largest_pixel_grid_fits_the_default_transaction_chi_cap(self):
        storage = tempfile.TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        metered = ContractingClient(
            metering=True, storage_home=Path(storage.name), vm_profile="xian_vm_v2"
        )
        self.addCleanup(metered.close)
        metered.submit(PAYMENT_TOKEN, name="currency")
        metered.submit(
            REFERENCE_PATH.read_text(), name="con_xsc005_nft", constructor_args=COLLECTION
        )

        output = self.mint_grid(
            metered.get_contract_proxy("con_xsc005_nft"),
            palette="".join(f"{index:06x}ff" for index in range(64)),
            width=400,
            height=250,
            frame_count=1,
            frame_delay_ms=0,
            pixels="-" * 100_000,
            chi=DEFAULT_MAX_TX_CHI,
            return_full_output=True,
        )
        self.assertEqual(output["status_code"], 0, output["result"])

    def test_owner_transfer_and_approval_transfer_clear_approval(self):
        self.mint_inline()

        self.nft.approve(token_id="pixel-1", to=self.bob, signer=self.alice)
        self.assertEqual(self.nft.get_approved(token_id="pixel-1"), self.bob)

        self.nft.transfer_from(
            token_id="pixel-1",
            to=self.carol,
            main_account=self.alice,
            signer=self.bob,
        )

        self.assertEqual(self.nft.owner_of(token_id="pixel-1"), self.carol)
        self.assertEqual(self.nft.balance_of(owner=self.alice), 0)
        self.assertEqual(self.nft.balance_of(owner=self.carol), 1)
        self.assertEqual(self.nft.get_approved(token_id="pixel-1"), "")

    def test_operator_approval_can_transfer_many_tokens(self):
        self.mint_inline("pixel-1")
        self.mint_inline("pixel-2")

        self.nft.set_approval_for_all(
            operator=self.bob,
            approved=True,
            signer=self.alice,
        )

        self.nft.transfer_from(
            token_id="pixel-1",
            to=self.carol,
            main_account=self.alice,
            signer=self.bob,
        )

        self.assertTrue(
            self.nft.is_approved_for_all(
                owner=self.alice,
                operator=self.bob,
                signer=self.alice,
            )
        )
        self.assertEqual(self.nft.owner_of(token_id="pixel-1"), self.carol)
        self.assertEqual(self.nft.owner_of(token_id="pixel-2"), self.alice)

    def test_file_in_parts_must_be_complete_before_transfer(self):
        self.nft.mint(
            token_id="parts",
            to=self.alice,
            name="Large file",
            mime_type="image/gif",
            encoding="base64",
            content="first",
            content_hash=hashlib.sha256(b"firstsecond").hexdigest(),
            chunk_count=2,
            signer=self.operator,
        )

        with self.assertRaises(AssertionError):
            self.nft.transfer(token_id="parts", to=self.bob, signer=self.alice)
        with self.assertRaises(AssertionError):
            self.nft.set_content_chunk(
                token_id="parts", chunk_index=1, content="other", signer=self.alice
            )

        self.nft.set_content_chunk(
            token_id="parts", chunk_index=1, content="second", signer=self.alice
        )
        self.nft.transfer(token_id="parts", to=self.bob, signer=self.alice)

        self.assertEqual(self.nft.owner_of(token_id="parts"), self.bob)
        self.assertEqual(self.nft.content_chunks["parts", 1], "second")

    def test_marketplace_purchase_pays_seller_and_royalty(self):
        self.mint_inline()
        self.currency.transfer(amount=1000, to=self.bob, signer=self.operator)
        self.currency.approve(amount=100, to="con_xsc005_nft", signer=self.bob)

        self.nft.list_for_sale(
            token_id="pixel-1",
            price=100,
            signer=self.alice,
        )
        self.nft.buy(token_id="pixel-1", price=100, signer=self.bob)

        self.assertEqual(self.nft.owner_of(token_id="pixel-1"), self.bob)
        self.assertEqual(self.currency.balance_of(address=self.alice), 95)
        self.assertEqual(self.currency.balance_of(address=self.creator), 999005)
        self.assertEqual(self.currency.balance_of(address=self.bob), 900)
        with self.assertRaisesRegex(AssertionError, "not for sale|not listed"):
            self.nft.buy(token_id="pixel-1", price=100, signer=self.carol)

    def test_marketplace_purchase_pays_a_full_royalty(self):
        self.mint_inline(royalty_bps=10000)
        self.currency.transfer(amount=100, to=self.bob, signer=self.operator)
        self.currency.approve(amount=100, to="con_xsc005_nft", signer=self.bob)
        original_royalty_balance = self.currency.balance_of(address=self.creator)
        self.nft.list_for_sale(
            token_id="pixel-1",
            price=100,
            signer=self.alice,
        )

        self.nft.buy(token_id="pixel-1", price=100, signer=self.bob)

        self.assertEqual(self.nft.owner_of(token_id="pixel-1"), self.bob)
        self.assertEqual(self.currency.balance_of(address=self.alice), 0)
        self.assertEqual(
            self.currency.balance_of(address=self.creator), original_royalty_balance + 100,
        )
        self.assertEqual(self.currency.balance_of(address=self.bob), 0)
        with self.assertRaisesRegex(AssertionError, "not for sale|not listed"):
            self.nft.buy(token_id="pixel-1", price=100, signer=self.carol)

    def test_like_and_ownership_proof_are_authenticated(self):
        self.mint_inline()

        self.assertEqual(self.nft.like(token_id="pixel-1", signer=self.bob), 1)
        with self.assertRaises(AssertionError):
            self.nft.like(token_id="pixel-1", signer=self.bob)

        with self.assertRaises(AssertionError):
            self.nft.prove_ownership(
                token_id="pixel-1",
                proof="not-owner",
                signer=self.bob,
            )

        self.nft.prove_ownership(
            token_id="pixel-1",
            proof="signed-message-reference",
            signer=self.alice,
        )
        self.assertEqual(
            self.nft.token_metadata(token_id="pixel-1")["proof"],
            "signed-message-reference",
        )

    def test_burn_preserves_token_id_uniqueness(self):
        self.mint_inline()

        self.nft.burn(token_id="pixel-1", signer=self.alice)

        self.assertFalse(self.nft.exists(token_id="pixel-1"))
        self.assertEqual(self.nft.balance_of(owner=self.alice), 0)
        self.assertEqual(self.nft.contract_metadata()["token_count"], 0)

        with self.assertRaises(AssertionError):
            self.nft.mint(
                token_id="pixel-1",
                to=self.bob,
                name="Remint",
                signer=self.operator,
            )

    def test_non_operator_cannot_mint_or_change_collection_metadata(self):
        with self.assertRaises(AssertionError):
            self.nft.mint(
                token_id="bad",
                to=self.alice,
                name="Bad",
                signer=self.alice,
            )

        with self.assertRaises(AssertionError):
            self.nft.change_metadata(
                key="collection_website",
                value="https://alice.invalid",
                signer=self.alice,
            )

    def test_open_collection_lets_every_account_mint(self):
        self.nft.change_metadata(key="open_minting", value=True, signer=self.operator)
        self.nft.mint(token_id="own", to=self.alice, name="Own", signer=self.alice)
        self.assertEqual(self.nft.token_metadata(token_id="own")["creator"], self.alice)


if __name__ == "__main__":
    unittest.main()
