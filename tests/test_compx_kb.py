# Copyright (c) 2026 fnthinklevi
# SPDX-License-Identifier: MIT

"""The Compx 2.4 GHz keyboard provider (MCHOSE G98 on 3554:FA09)."""
import unittest
from unittest.mock import patch

from providers import compx_kb as C


def psd_reply(level, link=0x01):
    # 13 0A 01 00 04 <fw> <level> <link> ... (20 bytes)
    return bytes((0x13, 0x0A, 0x01, 0x00, 0x04, 0x11, level, link)) + bytes(12)


def mchose_reply(level, flags):
    body = bytes((0x13, 0x4A, 0x01, 0x00, 0x02, level, flags)) + bytes(12)
    return body + bytes((sum(body) & 0xFF,))


def receiver(**overrides):
    return {"vendor_id": 0x3554, "product_id": 0xFA09, "interface_number": 1,
            "usage_page": 0xFF02, "usage": 0x0002,
            "product_string": "CX 2.4G Wireless Receiver", "path": b"fa09", **overrides}


class ParseReplyTest(unittest.TestCase):
    def test_requests_are_the_two_20_byte_candidates(self):
        self.assertEqual(C.psd_request(), [0x13, 0x05] + [0] * 18)
        self.assertEqual(C.mchose_request(), [0x13, 0x4A, 0x01] + [0] * 16 + [0x5E])

    def test_psd_answer_carries_the_level_and_the_link_flag(self):
        for level in (1, 33, 100):
            with self.subTest(level=level):
                # byte 7 is the 2.4 GHz link flag, not a charge state
                self.assertEqual(C.parse_reply(psd_reply(level)), (level, None))

    def test_psd_answer_on_the_cable_is_not_a_2_4g_reading(self):
        self.assertIsNone(C.parse_reply(psd_reply(80, link=0x00)))

    def test_mchose_answer_matches_the_mchose_kb_layout(self):
        self.assertEqual(C.parse_reply(mchose_reply(94, 0x01)), (94, False))
        self.assertEqual(C.parse_reply(mchose_reply(50, 0x10)), (50, True))
        self.assertEqual(C.parse_reply(mchose_reply(50, 0x30)), (50, None))

    def test_invalid_reports(self):
        valid_psd = psd_reply(33)
        valid_mchose = mchose_reply(33, 0x01)
        for frame in (None, [], "x", valid_psd[:-1], bytes(20), valid_psd[:6],
                      psd_reply(0), psd_reply(101),
                      valid_mchose[:-1] + b"\x00",
                      mchose_reply(101, 0x01),
                      valid_mchose[:2], b"\x13\x01" + bytes(18)):
            with self.subTest(frame=frame):
                self.assertIsNone(C.parse_reply(frame))


class PollTest(unittest.TestCase):
    def setUp(self):
        hid_patch = patch.object(C, "hid")
        self.hid = hid_patch.start()
        self.addCleanup(hid_patch.stop)
        self.dev = self.hid.device.return_value
        self.dev.write.return_value = 20
        self.dev.read.return_value = []
        window = patch.object(C, "WINDOW", 0.05)
        window.start()
        self.addCleanup(window.stop)
        self.provider = C.CompxKeyboardProvider()

    def poll(self, entries, read=None):
        if read is not None:
            self.dev.read.side_effect = read
        else:
            self.dev.read.side_effect = None
            self.dev.read.return_value = []
        with patch.object(C.hidlist, "enumerate", return_value=entries) as enumerate_hid:
            statuses = self.provider.poll()
        enumerate_hid.assert_called_once_with(0x3554)
        return statuses

    def test_generic_receiver_name_is_replaced_by_the_known_board(self):
        statuses = self.poll([receiver()], read=[[], mchose_reply(56, 0x01)])
        self.assertEqual(len(statuses), 1)
        self.assertEqual(statuses[0].key, "compx_kb:fa09")
        self.assertEqual(statuses[0].name, "MCHOSE G98")
        self.assertEqual(statuses[0].level, 56)
        self.assertEqual(statuses[0].kind, "keyboard")
        self.assertTrue(statuses[0].wake_on_input)
        self.dev.open_path.assert_called_once_with(b"fa09")

    def test_psd_fallback_reports_level_without_a_charge_state(self):
        statuses = self.poll([receiver()], read=[[], psd_reply(56)])
        self.assertEqual(len(statuses), 1)
        self.assertEqual(statuses[0].level, 56)
        self.assertFalse(statuses[0].charging_known)

    def test_other_collections_and_ids_are_ignored(self):
        statuses = self.poll([
            receiver(usage_page=0xFF04, usage=0x0002, path=b"feature"),
            receiver(interface_number=2, path=b"iface2"),
            receiver(product_id=0xFA08, path=b"other-pid"),
            receiver(vendor_id=0x046D, path=b"other-vendor"),
        ], read=[[], mchose_reply(56, 0x01)])
        self.assertEqual(statuses, [])

    def test_a_silent_receiver_keeps_its_last_level_for_a_while(self):
        self.poll([receiver()], read=[[], mchose_reply(56, 0x01)])
        statuses = self.poll([receiver()])
        self.assertEqual(len(statuses), 1)
        self.assertEqual(statuses[0].level, 56)
        self.assertFalse(statuses[0].online)

    def test_a_receiver_never_read_is_shown_as_asleep(self):
        statuses = self.poll([receiver()])
        self.assertEqual(len(statuses), 1)
        self.assertIsNone(statuses[0].level)
        self.assertFalse(statuses[0].online)
        self.assertTrue(statuses[0].wake_on_input)


if __name__ == "__main__":
    unittest.main()
