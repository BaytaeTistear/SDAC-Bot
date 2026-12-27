"""Wallets and blockchains for the Gating and Gas Tracker plugins.

Members prove a wallet is theirs by signing a short text, which costs nothing
and can't move anything. The signature is checked here (Ethereum's own hash
and curve, in plain Python), and holdings are read from public nodes.
"""

import json
import re
import secrets
from datetime import datetime, timedelta, timezone

from sana_net import SourceProblem, cached, coin, fetch_json
from sana_plugins import ensure_plugins_schema, moment

NODES = {
    "ethereum": "https://ethereum-rpc.publicnode.com", "polygon": "https://polygon-bor-rpc.publicnode.com", "base": "https://base-rpc.publicnode.com",
    "arbitrum": "https://arbitrum-one-rpc.publicnode.com", "optimism": "https://optimism-rpc.publicnode.com", "bsc": "https://bsc-rpc.publicnode.com",
}
REQUEST_MINUTES = 15

# -- Keccak-256, the hash Ethereum uses (not the same as SHA3-256) ---------

_ROUNDS = []
_state = 1
for _round in range(24):
    _constant = 0
    for _step in range(7):
        if _state & 1:
            _constant |= 1 << ((1 << _step) - 1)
        _state = (_state << 1) ^ (0x171 if _state & 0x80 else 0)
    _ROUNDS.append(_constant)
_MASK = (1 << 64) - 1


def _turn(value, by):
    by %= 64
    return ((value << by) | (value >> (64 - by))) & _MASK if by else value


def _permute(lanes):
    for constant in _ROUNDS:
        parity = [lanes[x][0] ^ lanes[x][1] ^ lanes[x][2] ^ lanes[x][3] ^ lanes[x][4] for x in range(5)]
        change = [parity[(x - 1) % 5] ^ _turn(parity[(x + 1) % 5], 1) for x in range(5)]
        lanes = [[lanes[x][y] ^ change[x] for y in range(5)] for x in range(5)]
        x, y, current = 1, 0, lanes[1][0]
        for step in range(24):
            x, y = y, (2 * x + 3 * y) % 5
            current, lanes[x][y] = lanes[x][y], _turn(current, (step + 1) * (step + 2) // 2)
        for y in range(5):
            row = [lanes[x][y] for x in range(5)]
            for x in range(5):
                lanes[x][y] = row[x] ^ (~row[(x + 1) % 5] & _MASK & row[(x + 2) % 5])
        lanes[0][0] ^= constant
    return lanes


def keccak(data):
    rate = 136
    padded = bytearray(data) + b"\x01" + b"\x00" * ((-len(data) - 1) % rate)
    padded[-1] |= 0x80
    lanes = [[0] * 5 for _ in range(5)]
    for start in range(0, len(padded), rate):
        for index in range(rate // 8):
            lanes[index % 5][index // 5] ^= int.from_bytes(padded[start + index * 8:start + index * 8 + 8], "little")
        lanes = _permute(lanes)
    return b"".join(lanes[index][0].to_bytes(8, "little") for index in range(4))


# -- who signed it (secp256k1) ---------------------------------------------

_P = 2 ** 256 - 2 ** 32 - 977
_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
_G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798, 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def _add(a, b):
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0]:
        if (a[1] + b[1]) % _P == 0:
            return None
        slope = 3 * a[0] * a[0] * pow(2 * a[1], -1, _P) % _P
    else:
        slope = (b[1] - a[1]) * pow(b[0] - a[0], -1, _P) % _P
    x = (slope * slope - a[0] - b[0]) % _P
    return x, (slope * (a[0] - x) - a[1]) % _P


def _times(point, factor):
    result = None
    while factor:
        if factor & 1:
            result = _add(result, point)
        point, factor = _add(point, point), factor >> 1
    return result


def signer(text, signature):
    """The wallet address that signed this text, in lower case, or ""."""
    if not re.fullmatch(r"0x[0-9a-fA-F]{130}", str(signature or "")):
        return ""
    raw = bytes.fromhex(signature[2:])
    r, s, version = int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:64], "big"), raw[64]
    version -= 27 if version >= 27 else 0
    if version not in (0, 1) or not 0 < r < _N or not 0 < s <= _N // 2:
        return ""
    body = str(text).encode()
    digest = int.from_bytes(keccak(b"\x19Ethereum Signed Message:\n" + str(len(body)).encode() + body), "big")
    square = (pow(r, 3, _P) + 7) % _P
    y = pow(square, (_P + 1) // 4, _P)
    if y * y % _P != square:
        return ""
    if y % 2 != version:
        y = _P - y
    inverse = pow(r, -1, _N)
    point = _add(_times((r, y), s * inverse % _N), _times(_G, -digest * inverse % _N))
    if point is None:
        return ""
    return "0x" + keccak(point[0].to_bytes(32, "big") + point[1].to_bytes(32, "big"))[-20:].hex()


# -- linking a wallet ------------------------------------------------------

def start_request(connection, guild_id, user_id, username):
    """A one-time link code for a member, good for 15 minutes."""
    ensure_plugins_schema(connection)
    now = datetime.now(timezone.utc)
    connection.execute("DELETE FROM wallet_requests WHERE expires_at < ? OR (guild_id = ? AND user_id = ?)", (now.isoformat(), str(guild_id), str(user_id)))
    token = secrets.token_urlsafe(32)
    connection.execute("INSERT INTO wallet_requests (token, guild_id, user_id, username, expires_at) VALUES (?, ?, ?, ?, ?)",
                       (token, str(guild_id), str(user_id), str(username)[:100], (now + timedelta(minutes=REQUEST_MINUTES)).isoformat()))
    return token


def find_request(connection, token):
    ensure_plugins_schema(connection)
    row = connection.execute("SELECT * FROM wallet_requests WHERE token = ?", (str(token),)).fetchone()
    return dict(row) if row and moment(row["expires_at"]) > datetime.now(timezone.utc) else None


def text_to_sign(request, server, site):
    """What the member's wallet shows them. It names the site and is only good once."""
    return (f"{site} wants to link this wallet to {request['username']} in the Discord server {server}.\n\n"
            f"This is free and doesn't give access to anything you own.\n\nCode: {request['token']}")


def link_wallet(connection, request, server, site, signature):
    """Check the signature and save the wallet. Returns the address; raises ValueError."""
    address = signer(text_to_sign(request, server, site), signature)
    if not address:
        raise ValueError("That signature isn't right. Try again.")
    taken = connection.execute("SELECT user_id FROM wallet_links WHERE guild_id = ? AND address = ?", (request["guild_id"], address)).fetchone()
    if taken and taken["user_id"] != request["user_id"]:
        raise ValueError("Someone else in this server already uses that wallet.")
    connection.execute("DELETE FROM wallet_requests WHERE token = ?", (request["token"],))
    connection.execute("INSERT INTO wallet_links (guild_id, user_id, address, checked_at) VALUES (?, ?, ?, '') "
                       "ON CONFLICT(guild_id, user_id) DO UPDATE SET address = excluded.address, checked_at = ''",
                       (request["guild_id"], request["user_id"], address))
    return address


# -- reading the blockchain ------------------------------------------------

def ask_node(chain, method, params):
    answer = fetch_json(NODES[chain], {"Content-Type": "application/json"}, json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode())
    if not isinstance(answer, dict) or answer.get("result") is None:
        raise SourceProblem("The blockchain couldn't be read. Check the contract address and the blockchain.")
    return answer["result"]


def _call(chain, contract, data):
    result = ask_node(chain, "eth_call", [{"to": contract, "data": data}, "latest"])
    if not re.fullmatch(r"0x[0-9a-fA-F]{64,}", str(result)):
        raise SourceProblem("That contract isn't an NFT collection or a token on this blockchain.")
    return int(result[2:66], 16)


def holding(rule, address):
    """How much of a rule's NFT or token this wallet has."""
    amount = _call(rule["chain"], rule["contract"], "0x70a08231" + address[2:].rjust(64, "0"))
    if rule["type"] == "token":
        amount /= 10 ** cached(f"decimals:{rule['chain']}:{rule['contract']}", 86400, lambda: _call(rule["chain"], rule["contract"], "0x313ce567"))
    return amount


def rule_met(rule, address):
    amount = holding(rule, address)
    return amount >= rule["minimum"] and (not rule["on"]["most"] or amount <= rule["maximum"])


GAS_USES = (("ETH transaction", 21000), ("OpenSea sale", 120000), ("Uniswap swap", 185000))


def gas_prices(with_dollars=True):
    """{"slow", "average", "fast"} in gwei, and what common things cost in dollars."""
    def look_up():
        history = ask_node("ethereum", "eth_feeHistory", ["0x5", "latest", [10, 50, 90]])
        base = int(history["baseFeePerGas"][-1], 16)
        rewards = [[int(value, 16) for value in block] for block in history["reward"]]
        prices = {}
        for index, name in enumerate(("slow", "average", "fast")):
            prices[name] = (base + sorted(block[index] for block in rewards)[len(rewards) // 2]) / 1e9
        return prices
    prices = cached("gas", 15, look_up)
    if not with_dollars:
        return prices, []
    ether = float(coin("ethereum")["current_price"])
    return prices, [(name, [price * gas * ether / 1e9 for price in prices.values()]) for name, gas in GAS_USES]
