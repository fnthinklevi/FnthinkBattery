import io
import json
import unittest
from unittest import mock

from fnthink.settings import protocol
from fnthink.settings.protocol import MAX_MESSAGE, ProtocolError, SettingsClient, decode, encode


def wire(*messages):
    return "".join(json.dumps(message) + "\n" for message in messages)


class EncodeTests(unittest.TestCase):
    def test_round_trip_keeps_unicode(self):
        message = {"type": "state", "labels": {"settings.title": "设置"}}
        self.assertEqual(decode(encode(message)), message)

    def test_unpaired_surrogate_is_replaced_on_encode(self):
        wire = encode({"type": "state", "name": "Mouse\udcaf"})
        wire.encode("utf-8")
        self.assertEqual(json.loads(wire)["name"], "Mouse\ufffd")

    def test_unpaired_surrogate_is_replaced_on_decode(self):
        line = json.dumps({"type": "state", "name": "Mouse\udcaf"}, ensure_ascii=False)
        self.assertEqual(decode(line)["name"], "Mouse\ufffd")

    def test_oversized_message_with_surrogate_is_rejected_without_crashing(self):
        line = '{"type":"state","pad":"' + "\udcaf" * MAX_MESSAGE + '"}'
        with self.assertRaises(ProtocolError):
            decode(line)

    def test_one_message_per_line(self):
        self.assertEqual(encode({"type": "hello"}).count("\n"), 1)
        self.assertTrue(encode({"type": "hello"}).endswith("\n"))

    def test_decode_rejects_non_object(self):
        with self.assertRaises(ProtocolError):
            decode("[1, 2]")
        with self.assertRaises(ProtocolError):
            decode('"hello"')

    def test_decode_rejects_missing_type(self):
        with self.assertRaises(ProtocolError):
            decode('{"protocol": 1}')

    def test_decode_rejects_invalid_json(self):
        with self.assertRaises(ProtocolError):
            decode("{")

    def test_decode_rejects_oversized_message(self):
        with self.assertRaises(ProtocolError):
            decode('{"type": "state", "pad": "' + "x" * MAX_MESSAGE + '"}')


class HandshakeTests(unittest.TestCase):
    def make_client(self, incoming):
        reader = io.StringIO(incoming)
        writer = io.StringIO()
        return SettingsClient(reader=reader, writer=writer), writer

    def test_start_returns_state_and_sends_hello(self):
        client, writer = self.make_client(wire(
            {"type": "welcome", "protocol": 1, "sessionId": "s1"},
            {"type": "state", "protocol": 1, "sessionId": "s1", "revision": 2},
        ))
        state = client.start()
        self.assertEqual(state["revision"], 2)
        hello = json.loads(writer.getvalue().splitlines()[0])
        self.assertEqual(hello["type"], "hello")
        self.assertEqual(hello["protocol"], 1)

    def test_start_rejects_other_protocol(self):
        client, _ = self.make_client(wire({"type": "welcome", "protocol": 2, "sessionId": "s"}))
        with self.assertRaises(ProtocolError):
            client.start()

    def test_start_rejects_state_for_another_session(self):
        client, _ = self.make_client(wire(
            {"type": "welcome", "protocol": 1, "sessionId": "s1"},
            {"type": "state", "protocol": 1, "sessionId": "s2"},
        ))
        with self.assertRaises(ProtocolError):
            client.start()

    def test_start_rejects_state_before_welcome(self):
        client, _ = self.make_client(wire({"type": "state", "protocol": 1, "sessionId": "s1"}))
        with self.assertRaises(ProtocolError):
            client.start()

    def test_start_rejects_eof(self):
        client, _ = self.make_client("")
        with self.assertRaises(ProtocolError):
            client.start()


class RequestTests(unittest.TestCase):
    def setUp(self):
        self.writer = io.StringIO()
        self.client = SettingsClient(reader=io.StringIO(""), writer=self.writer)

    def sent(self):
        return [json.loads(line) for line in self.writer.getvalue().splitlines()]

    def test_command_ids_increase(self):
        first = self.client.command("quit")
        second = self.client.command("setGlobal", {"key": "language", "value": "ja"})
        self.assertEqual(second, first + 1)
        message = self.sent()[-1]
        self.assertEqual(message["type"], "command")
        self.assertEqual(message["name"], "setGlobal")
        self.assertEqual(message["args"], {"key": "language", "value": "ja"})
        self.assertEqual(message["protocol"], 1)

    def test_catalog_shape(self):
        self.client.catalog("search", device_key="kbd", query="logi", start=10, size=25)
        message = self.sent()[-1]
        self.assertEqual(message["type"], "catalog")
        self.assertEqual(message["action"], "search")
        self.assertEqual(message["deviceKey"], "kbd")
        self.assertEqual(message["query"], "logi")
        self.assertEqual((message["start"], message["size"]), (10, 25))

    def test_preview_omits_transition_unless_requested(self):
        self.client.preview("kbd")
        self.assertNotIn("transition", self.sent()[-1])
        self.client.preview("kbd", transition=True)
        self.assertIs(self.sent()[-1]["transition"], True)

    def test_visibility_echoes_request_id(self):
        self.client.visibility(True, 7)
        self.assertEqual(self.sent()[-1], {"type": "visibility", "visible": True, "requestId": 7})

    def test_closing_message(self):
        self.client.closing()
        self.assertEqual(self.sent()[-1], {"type": "closing"})


class StreamTests(unittest.TestCase):
    def test_explicit_streams_skip_the_standard_handles(self):
        with mock.patch.object(protocol, "standard_streams", side_effect=AssertionError("unused")):
            client = SettingsClient(reader=io.StringIO(""), writer=io.StringIO(""))
        self.assertIsNotNone(client)

    def test_missing_standard_stream_raises(self):
        with mock.patch.object(protocol, "standard_streams", return_value=(None, io.StringIO())):
            with self.assertRaises(ProtocolError):
                SettingsClient()

    def test_open_standard_is_none_on_other_platforms(self):
        with mock.patch.object(protocol.sys, "platform", "linux"):
            self.assertIsNone(protocol._open_standard(-10, "r"))

    def test_standard_streams_reconfigure_windows_text_to_utf8(self):
        source = io.BytesIO("设置\n".encode("utf-8"))
        sink = io.BytesIO()
        stdin = io.TextIOWrapper(source, encoding="cp936")
        stdout = io.TextIOWrapper(sink, encoding="cp936")
        with mock.patch.object(protocol.sys, "stdin", stdin), \
                mock.patch.object(protocol.sys, "stdout", stdout):
            reader, writer = protocol.standard_streams()
        self.assertEqual(reader.encoding.lower(), "utf-8")
        self.assertEqual(writer.encoding.lower(), "utf-8")
        self.assertEqual(reader.readline(), "设置\n")


class PollTests(unittest.TestCase):
    def test_poll_is_non_blocking_and_empty_returns_none(self):
        client = SettingsClient(reader=io.StringIO(""), writer=io.StringIO())
        self.assertIsNone(client.poll())

    def test_poll_drains_queue(self):
        client = SettingsClient(reader=io.StringIO(""), writer=io.StringIO())
        client._incoming.put({"type": "state"})
        self.assertEqual(client.poll(), {"type": "state"})
        self.assertIsNone(client.poll())


if __name__ == "__main__":
    unittest.main()
