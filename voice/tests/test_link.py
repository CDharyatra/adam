"""The laptop's side of the phone link, against a simulated phone over real TLS."""

import base64
import socket
import json
import ssl
import threading

import psutil
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from websockets.sync.client import connect

from adam_voice.link.certs import certificate
from adam_voice.link.devices import Devices
from adam_voice.link.server import LinkServer, private, wifi_address


class FakeBrain:
    def __init__(self):
        self.asked, self.stopped, self.release = [], [], threading.Event()
        self.release.set()

    def say(self, device, text, location, actions, perform=None):
        self.asked.append((device, text, location, actions))
        self.release.wait(5)
        return f"You said {text}", False

    def stop(self, device):
        self.stopped.append(device)
        self.release.set()

    def regions(self):
        return ["asia/india"]


class Phone:
    def __init__(self, server, key=None):
        self.key = key or ec.generate_private_key(ec.SECP256R1())
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.check_hostname, context.verify_mode = False, ssl.CERT_NONE  # the app pins instead
        self.ws = connect(f"wss://127.0.0.1:{server.port}", ssl=context).__enter__()
        self.nonce = self.read()["nonce"]

    def send(self, type, **fields):
        self.ws.send(json.dumps({"v": 1, "type": type, **fields}))

    def read(self):
        return json.loads(self.ws.recv(timeout=5))

    def hello(self, protocol=(1, 1)):
        self.send("hello", app="0.1", protocol=list(protocol), android=37, actions=[])

    def pair(self, code, name="test phone"):
        public = self.key.public_key().public_bytes(serialization.Encoding.DER,
                                                    serialization.PublicFormat.SubjectPublicKeyInfo)
        self.hello()
        self.send("pair", code=code, name=name, public_key=base64.b64encode(public).decode(),
                  signature=self.signature())
        return self.read()

    def auth(self, device):
        self.hello()
        self.send("auth", device=device, signature=self.signature())
        return self.read()

    def signature(self):
        return base64.b64encode(self.key.sign(self.nonce.encode(), ec.ECDSA(hashes.SHA256()))).decode()


@pytest.fixture
def link(tmp_path):
    devices, brain = Devices(tmp_path / "devices.json"), FakeBrain()
    cert, key, fingerprint = certificate(tmp_path)
    server = LinkServer(devices, brain, cert, key, "127.0.0.1", 0)
    server.start()
    yield server, devices, brain
    server.close()


def test_pairing_then_a_typed_command_gets_a_reply(link):
    server, devices, brain = link
    phone = Phone(server)
    welcome = phone.pair(devices.new_code())
    assert welcome["type"] == "welcome" and welcome["regions"] == ["asia/india"]
    phone.send("say", id="7", text="hello", location={"lat": 1.5, "lon": 2.5, "accuracy_m": 9})
    assert phone.read() == {"v": 1, "type": "reply", "id": "7", "text": "You said hello",
                            "awaiting": False}
    assert brain.asked == [(welcome["device"], "hello", (1.5, 2.5, 9), set())]


def test_a_paired_phone_comes_back_without_a_code(link):
    server, devices, _ = link
    first = Phone(server)
    device = first.pair(devices.new_code())["device"]
    assert Phone(server, first.key).auth(device)["type"] == "welcome"
    assert Phone(server).auth(device)["code"] == "unpaired"  # someone else's key


def test_unpaired_phones_get_nothing(link):
    server, devices, brain = link
    phone = Phone(server)
    phone.hello()
    phone.send("say", id="1", text="open notepad")
    assert phone.read()["code"] == "unpaired" and brain.asked == []
    assert Phone(server).pair("wrong-code")["code"] == "bad_code"


def test_a_code_works_once_and_expires(link):
    server, devices, _ = link
    code = devices.new_code()
    assert Phone(server).pair(code)["type"] == "welcome"
    assert Phone(server).pair(code)["code"] == "bad_code"
    assert Phone(server).pair(devices.new_code(lasts=-1))["code"] == "bad_code"


def test_a_revoked_phone_is_cut_off_at_its_next_message(link):
    server, devices, brain = link
    phone = Phone(server)
    phone.pair(devices.new_code(), name="old phone")
    assert devices.revoke("old phone")
    phone.send("say", id="1", text="open notepad")
    assert phone.read()["code"] == "unpaired" and brain.asked == []


def test_versions_that_do_not_overlap_are_told_what_to_update(link):
    server, devices, _ = link
    phone = Phone(server)
    phone.hello(protocol=(2, 3))
    error = phone.read()
    assert error["code"] == "version" and "laptop" in error["message"]


def test_stop_reaches_a_command_that_is_still_running(link):
    server, devices, brain = link
    phone = Phone(server)
    device = phone.pair(devices.new_code())["device"]
    brain.release.clear()
    phone.send("say", id="1", text="long one")
    phone.send("stop")
    assert phone.read()["type"] == "reply" and brain.stopped == [device]


def test_only_local_network_addresses_are_served():
    assert private("192.168.1.9") and private("127.0.0.1") and private("10.0.0.3")
    assert not private("8.8.8.8") and not private("100.101.2.3")  # VPN range


@pytest.mark.parametrize("adapter", ["WiFi", "Wi-Fi", "Ethernet 2", "wlan0"])
def test_the_home_network_address_is_found_whatever_the_adapter_is_called(monkeypatch, adapter):
    class Address:
        def __init__(self, address):
            self.family, self.address = socket.AF_INET, address

    adapters = {"Tailscale": [Address("100.64.0.1")], "vEthernet (WSL)": [Address("172.20.0.1")],
                adapter: [Address("192.168.1.5")]}
    monkeypatch.setattr(psutil, "net_if_addrs", lambda: adapters)
    assert wifi_address() == "192.168.1.5"


def test_the_laptop_can_ask_the_phone_to_do_something_and_hears_back(link):
    server, devices, brain = link
    asked = []

    def say(device, text, location, actions, perform):
        asked.append(perform({"action": "open_app", "name": "youtube", "url": None}))
        return "done", False

    brain.say = say
    phone = Phone(server)
    phone.pair(devices.new_code())
    phone.send("say", id="1", text="open youtube")
    order = phone.read()
    assert (order["type"], order["action"], order["name"]) == ("do", "open_app", "youtube")
    phone.send("result", id=order["id"], status="opened", label="YouTube")
    assert phone.read()["text"] == "done"
    assert asked[0]["status"] == "opened"
