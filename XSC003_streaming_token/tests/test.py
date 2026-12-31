import datetime
import unittest
from decimal import Decimal
from pathlib import Path

from contracting.local import ContractingClient
from xian_runtime_types.time import Datetime


class TestXSC003StreamingToken(unittest.TestCase):
    def setUp(self):
        self.client = ContractingClient(vm_profile="xian_vm_v2")
        self.client.flush()

        contract_path = Path(__file__).parent.parent / "XSC0003.py"
        self.client.submit(contract_path.read_text(), name="currency")
        self.currency = self.client.get_contract_proxy("currency")

    def tearDown(self):
        self.client.flush()

    def create_date(self, year, month, day, hour=0, minute=0):
        d = datetime.datetime(year, month, day, hour, minute)
        return Datetime(d.year, d.month, d.day, hour=d.hour, minute=d.minute)

    def test_initial_balance(self):
        self.assertEqual(self.currency.balances["sys"], 1_000_000)

    def test_approve_and_transfer_from_use_approvals(self):
        self.currency.approve(amount=200, to="bob", signer="sys")
        self.currency.transfer_from(
            amount=100,
            to="bob",
            main_account="sys",
            signer="bob",
        )

        self.assertEqual(self.currency.balances["bob"], 100)
        self.assertEqual(self.currency.approvals["sys", "bob"], 100)

    def test_create_stream_success(self):
        sender = "alice"
        receiver = "bob"
        begins = self.create_date(2023, 1, 1)
        closes = self.create_date(2023, 12, 31)

        stream_id = self.currency.create_stream(
            receiver=receiver,
            rate=10,
            begins=str(begins),
            closes=str(closes),
            signer=sender,
        )

        self.assertEqual(self.currency.streams[stream_id, "status"], "active")
        self.assertEqual(self.currency.streams[stream_id, "sender"], sender)
        self.assertEqual(self.currency.streams[stream_id, "receiver"], receiver)
        self.assertEqual(self.currency.streams[stream_id, "rate"], 10)
        self.assertEqual(self.currency.streams[stream_id, "claimed"], 0)

    def test_balance_stream_transfers_due_amount(self):
        sender = "alice"
        receiver = "bob"
        begins = self.create_date(2023, 1, 1)
        closes = self.create_date(2023, 1, 1, hour=1)
        self.currency.balances[sender] = 3600

        stream_id = self.currency.create_stream(
            receiver=receiver,
            rate=1,
            begins=str(begins),
            closes=str(closes),
            signer=sender,
        )

        self.currency.balance_stream(
            stream_id=stream_id,
            signer=receiver,
            environment={"now": closes},
        )

        self.assertEqual(self.currency.balances[receiver], 3600)
        self.assertEqual(self.currency.balances[sender], 0)
        self.assertEqual(self.currency.streams[stream_id, "claimed"], 3600)

    def test_balance_stream_accrues_exact_day_duration(self):
        sender = "alice"
        receiver = "bob"
        begins = self.create_date(2023, 1, 1)
        closes = self.create_date(2023, 1, 2)
        expected_due = 24 * 60 * 60
        self.currency.balances[sender] = expected_due

        stream_id = self.currency.create_stream(
            receiver=receiver,
            rate=1,
            begins=str(begins),
            closes=str(closes),
            signer=sender,
        )

        with self.assertRaises(Exception):
            self.currency.finalize_stream(
                stream_id=stream_id,
                signer=sender,
                environment={"now": closes},
            )

        self.currency.balance_stream(
            stream_id=stream_id,
            signer=receiver,
            environment={"now": closes},
        )
        self.currency.finalize_stream(
            stream_id=stream_id,
            signer=sender,
            environment={"now": closes},
        )

        self.assertEqual(self.currency.balances[receiver], expected_due)
        self.assertEqual(self.currency.balances[sender], 0)
        self.assertEqual(self.currency.streams[stream_id, "claimed"], expected_due)
        self.assertEqual(self.currency.streams[stream_id, "status"], "finalized")

    def test_balance_stream_accrues_multi_day_duration(self):
        sender = "alice"
        receiver = "bob"
        begins = self.create_date(2023, 1, 1)
        closes = self.create_date(2023, 1, 3, hour=1)
        expected_due = ((2 * 24) + 1) * 60 * 60
        self.currency.balances[sender] = expected_due

        stream_id = self.currency.create_stream(
            receiver=receiver,
            rate=1,
            begins=str(begins),
            closes=str(closes),
            signer=sender,
        )

        self.currency.balance_stream(
            stream_id=stream_id,
            signer=receiver,
            environment={"now": closes},
        )

        self.assertEqual(self.currency.balances[receiver], expected_due)
        self.assertEqual(self.currency.balances[sender], 0)
        self.assertEqual(self.currency.streams[stream_id, "claimed"], expected_due)

    def test_finalize_stream_requires_zero_outstanding_balance(self):
        sender = "alice"
        receiver = "bob"
        begins = self.create_date(2023, 1, 1)
        closes = self.create_date(2023, 1, 1, hour=1)
        self.currency.balances[sender] = 3600

        stream_id = self.currency.create_stream(
            receiver=receiver,
            rate=1,
            begins=str(begins),
            closes=str(closes),
            signer=sender,
        )

        with self.assertRaises(Exception):
            self.currency.finalize_stream(
                stream_id=stream_id,
                signer=sender,
                environment={"now": closes},
            )

        self.currency.balance_stream(
            stream_id=stream_id,
            signer=receiver,
            environment={"now": closes},
        )
        self.currency.finalize_stream(
            stream_id=stream_id,
            signer=sender,
            environment={"now": closes},
        )

        self.assertEqual(self.currency.streams[stream_id, "status"], "finalized")

    def test_closing_an_expired_stream_does_not_extend_accrual(self):
        begins = self.create_date(2023, 1, 1)
        closes = self.create_date(2023, 1, 1, hour=1)
        settled_at = self.create_date(2023, 1, 1, hour=2)
        self.currency.balances["alice"] = 7200
        stream_id = self.currency.create_stream(
            receiver="bob",
            rate=Decimal("0.0001"),
            begins=str(begins),
            closes=str(closes),
            signer="alice",
        )

        self.currency.close_balance_finalize(
            stream_id=stream_id,
            signer="alice",
            environment={"now": settled_at},
        )

        self.assertEqual(str(self.currency.balances["bob"]), "0.36")
        self.assertEqual(self.currency.streams[stream_id, "closes"], closes)
        self.assertEqual(self.currency.streams[stream_id, "status"], "finalized")

    def test_balance_finalize_accepts_an_already_settled_stream(self):
        begins = self.create_date(2023, 1, 1)
        closes = self.create_date(2023, 1, 1, hour=1)
        self.currency.balances["alice"] = 3600
        stream_id = self.currency.create_stream(
            receiver="bob", rate=1, begins=str(begins), closes=str(closes),
            signer="alice",
        )
        self.currency.balance_stream(
            stream_id=stream_id, signer="bob", environment={"now": closes},
        )

        self.currency.balance_finalize(
            stream_id=stream_id, signer="bob", environment={"now": closes},
        )

        self.assertEqual(self.currency.balances["bob"], 3600)
        self.assertEqual(self.currency.streams[stream_id, "status"], "finalized")

    def test_closing_a_live_stream_records_the_close_and_pays_accrual(self):
        for day, close_hour in ((1, 1), (2, 2)):
            with self.subTest(close_hour=close_hour):
                begins = self.create_date(2023, 1, day)
                closes = self.create_date(2023, 1, day, hour=close_hour)
                settled_at = self.create_date(2023, 1, day, hour=1)
                self.currency.balances["alice"] = 7200
                self.currency.balances["bob"] = 0
                stream_id = self.currency.create_stream(
                    receiver="bob", rate=1, begins=str(begins), closes=str(closes),
                    signer="alice",
                )

                result = self.currency.close_balance_finalize(
                    stream_id=stream_id,
                    signer="alice",
                    environment={"now": settled_at},
                    return_full_output=True,
                )

                self.assertEqual(result["status_code"], 0)
                self.assertEqual(result["events"][0]["event"], "StreamCloseChange")
                self.assertEqual(self.currency.balances["bob"], 3600)
                self.assertEqual(self.currency.streams[stream_id, "closes"], settled_at)

    def test_sender_can_explicitly_extend_close_time(self):
        begins = self.create_date(2023, 1, 1)
        closes = self.create_date(2023, 1, 1, hour=1)
        new_close = self.create_date(2023, 1, 1, hour=3)
        stream_id = self.currency.create_stream(
            receiver="bob", rate=1, begins=str(begins), closes=str(closes),
            signer="alice",
        )

        self.currency.change_close_time(
            stream_id=stream_id,
            new_close_time=str(new_close),
            signer="alice",
            environment={"now": self.create_date(2023, 1, 1, hour=2)},
        )

        self.assertEqual(self.currency.streams[stream_id, "closes"], new_close)

    def test_change_close_time_clamps_to_begin(self):
        sender = "alice"
        begins = self.create_date(2023, 1, 10)
        closes = self.create_date(2023, 1, 20)
        earlier = self.create_date(2023, 1, 5)

        stream_id = self.currency.create_stream(
            receiver="bob",
            rate=1,
            begins=str(begins),
            closes=str(closes),
            signer=sender,
        )

        for day in (1, 6):
            with self.subTest(day=day):
                self.currency.change_close_time(
                    stream_id=stream_id,
                    new_close_time=str(earlier),
                    signer=sender,
                    environment={"now": self.create_date(2023, 1, day)},
                )

                self.assertEqual(self.currency.streams[stream_id, "closes"], begins)

    def test_finalize_legacy_close_before_start_without_accruing(self):
        begins = self.create_date(2023, 1, 10)
        closes = self.create_date(2023, 1, 20)
        previous_close = self.create_date(2023, 1, 6)
        stream_id = self.currency.create_stream(
            receiver="bob", rate=1, begins=str(begins), closes=str(closes),
            signer="alice",
        )
        self.currency.streams[stream_id, "closes"] = previous_close

        self.currency.balance_finalize(
            stream_id=stream_id, signer="alice", environment={"now": previous_close},
        )

        self.assertEqual(self.currency.streams[stream_id, "claimed"], 0)
        self.assertEqual(self.currency.streams[stream_id, "status"], "finalized")

    def test_forfeiting_before_start_preserves_the_start_bound(self):
        self.check_forfeit(self.create_date(2022, 12, 31), self.create_date(2023, 1, 1))

    def test_forfeiting_after_close_does_not_extend_the_stream(self):
        self.check_forfeit(self.create_date(2023, 1, 3), self.create_date(2023, 1, 2))

    def test_receiver_can_forfeit_stream(self):
        now = self.create_date(2023, 1, 1, hour=12)
        self.check_forfeit(now, now)

    def check_forfeit(self, now, expected_close):
        sender = "alice"
        receiver = "bob"
        begins = self.create_date(2023, 1, 1)
        closes = self.create_date(2023, 1, 2)

        stream_id = self.currency.create_stream(
            receiver=receiver,
            rate=1,
            begins=str(begins),
            closes=str(closes),
            signer=sender,
        )

        self.currency.forfeit_stream(
            stream_id=stream_id,
            signer=receiver,
            environment={"now": now},
        )

        self.assertEqual(self.currency.streams[stream_id, "status"], "forfeit")
        self.assertEqual(self.currency.streams[stream_id, "closes"], expected_close)
