import tempfile
import unittest
from pathlib import Path

from contracting.local import ContractingClient
from xian_runtime_types.time import Datetime

ROOT = Path(__file__).absolute().parents[1]
CHECKER_PATH = ROOT / "XSC0006.py"
REFERENCE_PATH = ROOT / "XSC0006_registry.py"
NFT_PATH = ROOT.parent / "XSC005_non_fungible_token/XSC0005_nft.py"
AVATAR = "xsc005:con_pixels/Frame/7"

ACTIVE = {"now": Datetime(2026, 1, 2)}
EXPIRED = {"now": Datetime(2027, 1, 1)}

MISSING_LOOKUPS = """
@export
def resolve(name: str):
    return None

@export
def owner_of(name: str):
    return None
"""


class TestXSC006(unittest.TestCase):
    def setUp(self):
        self.storage = tempfile.TemporaryDirectory()
        self.client = ContractingClient(storage_home=Path(self.storage.name))
        self.client.submit(CHECKER_PATH.read_text(), name="con_xsc006")
        self.client.submit(REFERENCE_PATH.read_text(), name="con_names")
        self.client.submit(MISSING_LOOKUPS, name="con_incomplete")
        self.client.submit(NFT_PATH.read_text(), name="con_pixels")
        self.standard = self.client.get_contract_proxy("con_xsc006")
        self.names = self.client.get_contract_proxy("con_names")
        self.nft = self.client.get_contract_proxy("con_pixels")
        for name in ("alice", "shop"):
            self.names.register(
                name=name, signer="alice", environment={"now": Datetime(2026, 1, 1)}
            )

    def tearDown(self):
        self.client.close()
        self.storage.cleanup()

    def lookups(self, name, environment):
        return [
            lookup(name=name, environment=environment)
            for lookup in (
                self.names.resolve,
                self.names.owner_of,
                self.names.expiry_of,
                self.names.get_records,
            )
        ]

    def avatar_image(self, name):
        """The steps a client follows for an NFT avatar, as the README lists them."""
        records = self.names.get_records(name=name, environment=ACTIVE) or {}
        avatar = records.get("avatar", "")
        if not avatar.startswith("xsc005:"):
            return None
        contract, _, token_id = avatar.removeprefix("xsc005:").partition("/")
        collection = self.client.get_contract_proxy(contract)
        try:
            token = collection.token_metadata(token_id=token_id)
        except AssertionError:
            return None
        if token["owner"] != self.names.resolve(name=name, environment=ACTIVE):
            return None
        return token["content"]

    def test_checker_accepts_the_reference_and_refuses_a_partial_registry(self):
        self.assertTrue(self.standard.is_XSC006(contract="con_names"))
        self.assertFalse(self.standard.is_XSC006(contract="con_incomplete"))

    def test_lookups_find_an_active_name_in_any_letter_case(self):
        for name in ("alice", "Alice", "ALICE", "shop"):
            with self.subTest(name=name):
                self.assertEqual(
                    self.lookups(name, ACTIVE), ["alice", "alice", Datetime(2027, 1, 1), {}]
                )

    def test_lookups_find_nothing_for_unknown_invalid_and_expired_names(self):
        for name in ("nobody", "", "ab", "a" * 33, "al:ice", "al.ice", "аlice"):
            with self.subTest(name=name):
                self.assertEqual(self.lookups(name, ACTIVE), [None] * 4)
        self.assertEqual(self.lookups("alice", EXPIRED), [None] * 4)

    def test_invalid_names_and_contract_names_cannot_be_registered(self):
        self.client.submit(MISSING_LOOKUPS, name="governance")
        for name in ("", "ab", "a" * 33, "al ice", "аlice", "\u212aevin", "Governance"):
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(AssertionError, "3 to 32|name of a contract"),
            ):
                self.names.register(name=name, signer="bob", environment=ACTIVE)

    def test_a_blank_recipient_cannot_take_a_name(self):
        with self.assertRaisesRegex(AssertionError, "must not be empty"):
            self.names.transfer(name="alice", to=" \t ", signer="alice", environment=ACTIVE)
        self.assertEqual(self.names.owner_of(name="alice", environment=ACTIVE), "alice")

    def test_primary_name_always_resolves_back_to_the_address(self):
        def primary(address, environment=ACTIVE):
            return self.names.primary_name(address=address, environment=environment)

        self.assertIsNone(primary("alice"))
        self.names.set_primary_name(name="Shop", signer="alice", environment=ACTIVE)
        self.assertEqual(primary("alice"), "shop")
        self.assertIsNone(primary("alice", EXPIRED))
        self.names.transfer(name="shop", to="bob", signer="alice", environment=ACTIVE)
        self.assertIsNone(primary("alice"))
        self.assertIsNone(primary("bob"))

    def test_self_transfer_cannot_clear_records_or_primary_name(self):
        owner = {"name": "shop", "signer": "alice", "environment": ACTIVE}
        self.names.set_primary_name(**owner)
        self.names.set_records(records={"app.theme-1_a": "light"}, **owner)
        with self.assertRaisesRegex(AssertionError, "already owns"):
            self.names.transfer(to="alice", **owner)
        self.assertEqual(self.names.primary_name(address="alice", environment=ACTIVE), "shop")
        self.assertEqual(
            self.names.get_records(name="shop", environment=ACTIVE), {"app.theme-1_a": "light"}
        )

    def test_invalid_record_does_not_publish_a_partial_edit(self):
        owner = {"name": "shop", "signer": "alice", "environment": ACTIVE}
        for key in ("", "UPPER", "app:theme", "my key", "é", "x/y"):
            with self.subTest(key=key):
                with self.assertRaisesRegex(AssertionError, "record key"):
                    self.names.set_records(records={"url": "https://a.example", key: "x"}, **owner)
                self.assertEqual(self.names.get_records(name="shop", environment=ACTIVE), {})

    def test_records_end_with_the_ownership(self):
        def records(environment=ACTIVE):
            return self.names.get_records(name="alice", environment=environment)

        self.names.set_records(
            name="alice",
            records={"avatar": AVATAR, "url": "https://a.example"},
            signer="alice",
            environment=ACTIVE,
        )
        self.names.set_records(
            name="alice", records={"url": ""}, signer="alice", environment=ACTIVE
        )
        self.assertEqual(records(), {"avatar": AVATAR})
        self.names.transfer(name="alice", to="bob", signer="alice", environment=ACTIVE)
        self.assertEqual(records(), {})
        self.names.set_records(
            name="alice", records={"url": "x"}, signer="bob", environment=ACTIVE
        )
        self.names.register(name="alice", signer="carol", environment=EXPIRED)
        self.assertEqual(records(EXPIRED), {})

    def test_an_nft_avatar_shows_only_while_the_name_and_token_have_one_owner(self):
        self.nft.mint(
            token_id="Frame/7", to="alice", name="Frame 7", content="<svg/>", signer="sys"
        )
        self.names.set_records(
            name="alice", records={"avatar": AVATAR}, signer="alice", environment=ACTIVE
        )
        self.assertEqual(self.avatar_image("alice"), "<svg/>")

        self.nft.transfer(token_id="Frame/7", to="bob", signer="alice")
        self.assertIsNone(self.avatar_image("alice"))
        self.nft.transfer(token_id="Frame/7", to="alice", signer="bob")
        self.assertEqual(self.avatar_image("alice"), "<svg/>")
        self.nft.burn(token_id="Frame/7", signer="alice")
        self.assertIsNone(self.avatar_image("alice"))

    def test_events_report_every_change(self):
        def events(call, **kwargs):
            result = call(return_full_output=True, environment=ACTIVE, **kwargs)
            self.assertEqual(result["status_code"], 0, result["result"])
            return [
                (event["event"], event["data_indexed"], event["data"])
                for event in result["events"]
            ]

        self.assertEqual(
            events(self.names.register, name="Bobby", signer="bob"),
            [("NameRegistered", {"name": "bobby", "owner": "bob"}, {})],
        )
        self.assertEqual(
            events(self.names.renew, name="alice", signer="alice"),
            [("NameRenewed", {"name": "alice", "owner": "alice"}, {})],
        )
        self.assertEqual(
            events(self.names.set_primary_name, name="alice", signer="alice"),
            [("PrimaryNameChanged", {"address": "alice", "name": "alice"}, {})],
        )
        self.assertEqual(
            events(
                self.names.set_records,
                name="alice",
                records={"avatar": AVATAR},
                signer="alice",
            ),
            [("RecordChanged", {"name": "alice", "key": "avatar"}, {"value": AVATAR})],
        )
        self.assertEqual(
            events(self.names.transfer, name="alice", to="bob", signer="alice"),
            [("NameTransferred", {"name": "alice", "from": "alice", "to": "bob"}, {})],
        )


if __name__ == "__main__":
    unittest.main()
