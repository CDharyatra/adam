"""The WebSocket server paired phones talk to. See docs/app-plan.md for the messages."""

from __future__ import annotations

import ipaddress
import json
import platform
import queue
import secrets
import socket
import ssl
import threading
from pathlib import Path

from websockets.exceptions import ConnectionClosed
from websockets.sync.server import serve

from . import PROTOCOL
from .devices import Devices, signed

SIGN_IN_S = 15  # an unpaired connection does not get to linger
DO_S = 8  # how long the phone has to say what happened
_LOCAL = [ipaddress.ip_network(n) for n in
          ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16")]


def private(address: str) -> bool:
    """A home or office network. Deliberately not the 100.64/10 range VPNs use."""
    ip = ipaddress.ip_address(address.split("%")[0])
    return any(ip in network for network in _LOCAL)


class Refuse(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


class LinkServer:
    def __init__(self, devices: Devices, brain, cert: Path, key: Path, host: str, port: int,
                 voice=None, contacts=None):
        """voice(talk, send, send_audio) makes a spoken session, if speech is set up."""
        self._devices, self._brain, self._voice = devices, brain, voice
        self._contacts = contacts
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_cert_chain(cert, key)
        self._server = serve(self._connection, host, port, ssl=context, max_size=1 << 20)
        self.port = self._server.socket.getsockname()[1]

    def start(self) -> None:
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()

    def _connection(self, ws) -> None:
        if not private(ws.remote_address[0]):
            return
        lock = threading.Lock()

        def send(type: str, **fields) -> None:
            send_raw(json.dumps({"v": 1, "type": type, **fields}))

        def send_raw(data) -> None:
            with lock:
                try:
                    ws.send(data)
                except ConnectionClosed:
                    pass

        try:
            device, hello = self._sign_in(ws, send)
            send("welcome", device=device, protocol=PROTOCOL[1], laptop=platform.node(),
                 regions=self._brain.regions())
            self._talk(ws, send, send_raw, device, set(hello.get("actions", [])))
        except Refuse as e:
            send("error", code=e.code, message=e.message)
        except (ConnectionClosed, TimeoutError):
            pass
        except (ValueError, KeyError, TypeError):
            send("error", code="bad_message", message="The app sent something I don't understand.")

    def _sign_in(self, ws, send) -> tuple[str, dict]:
        nonce = secrets.token_urlsafe(24)
        send("challenge", nonce=nonce)
        hello = json.loads(ws.recv(timeout=SIGN_IN_S))
        if hello["type"] != "hello":
            raise Refuse("unpaired", "This phone is not signed in.")
        low, high = hello["protocol"]
        if low > PROTOCOL[1]:
            raise Refuse("version", "Update Adam on the laptop; the app is newer.")
        if high < PROTOCOL[0]:
            raise Refuse("version", "Update the Adam app; the laptop is newer.")
        proof = json.loads(ws.recv(timeout=SIGN_IN_S))
        if proof["type"] == "pair":
            if not signed(proof["public_key"], nonce, proof["signature"]):
                raise Refuse("unpaired", "The phone could not prove its key.")
            device = self._devices.pair(proof["code"], proof["name"], proof["public_key"])
            if not device:
                raise Refuse("bad_code", "That pairing code is wrong, used or expired.")
            return device, hello
        if proof["type"] == "auth":
            key = self._devices.key_of(proof["device"])
            if key and signed(key, nonce, proof["signature"]):
                return proof["device"], hello
        raise Refuse("unpaired", "This phone is not paired with the laptop.")

    def _talk(self, ws, send, send_raw, device: str, actions: set) -> None:
        waiting: dict[str, queue.Queue] = {}  # things asked of the phone, not yet answered

        def perform(action: dict) -> dict | None:
            ask = secrets.token_hex(4)
            waiting[ask] = answered = queue.Queue(1)
            send("do", id=ask, **action)
            try:
                return answered.get(timeout=DO_S)
            except queue.Empty:
                return None
            finally:
                waiting.pop(ask, None)

        session = None

        def spoken(message):
            nonlocal session
            if message["type"] == "voice_start":
                if session:
                    session.stop()
                if not self._voice:
                    send("voice", state="ended", reason="no_speech")
                    return
                where = message.get("location")
                location = (where["lat"], where["lon"], where.get("accuracy_m")) if where else None
                talk = self._brain.voice(device, location, actions, perform)
                session = self._voice(talk, send, send_raw)
                session.start()
            elif session and message["type"] == "voice_stop":
                session.stop()
            elif session and message["type"] == "played":
                session.played(int(message["id"]), str(message["what"]))

        try:
            self._receive(ws, send, device, actions, perform, waiting, spoken, lambda: session)
        finally:
            if session:
                session.stop("lost")

    def _receive(self, ws, send, device, actions, perform, waiting, spoken, session) -> None:
        for raw in ws:
            if isinstance(raw, bytes):
                if current := session():
                    current.audio(raw)
                continue
            message = json.loads(raw)
            if not self._devices.key_of(device):
                raise Refuse("unpaired", "This phone was removed on the laptop.")
            if message["type"] == "contacts":
                if self._contacts:
                    self._contacts.update(device, message["people"])
            elif message["type"] == "unpair":
                self._devices.revoke(device)
                if self._contacts:
                    self._contacts.drop(device)
                return
            elif message["type"] == "result":
                if answered := waiting.pop(message["id"], None):
                    answered.put(message)
            elif message["type"] == "say":
                threading.Thread(target=self._say, args=(send, device, message, actions, perform),
                                 daemon=True).start()
            elif message["type"] == "stop":
                if current := session():
                    current.stop()
                self._brain.stop(device)
            elif message["type"] in ("voice_start", "voice_stop", "played"):
                spoken(message)

    def _say(self, send, device: str, message: dict, actions: set, perform) -> None:
        where = message.get("location")
        location = (where["lat"], where["lon"], where.get("accuracy_m")) if where else None
        try:
            text, awaiting = self._brain.say(device, str(message["text"])[:1000], location, actions,
                                             perform)
        except Exception as e:  # tell the phone instead of leaving it waiting
            print(f"\n  command failed: {e}")
            send("error", id=message.get("id"), code="failed", message="Sorry, that didn't work.")
            return
        send("reply", id=message.get("id"), text=text, awaiting=awaiting)


def wifi_address() -> str | None:
    """The address on the Wi-Fi or wired network, never on a VPN adapter."""
    import psutil
    for name, addresses in psutil.net_if_addrs().items():
        if name.lower().replace("-", "").startswith(("wifi", "wlan", "ethernet")):
            for a in addresses:
                if a.family == socket.AF_INET and private(a.address) \
                        and not a.address.startswith(("127.", "169.254.")):
                    return a.address
    return None
