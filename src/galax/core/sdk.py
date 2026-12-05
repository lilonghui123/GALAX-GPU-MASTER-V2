"""OpenRGB SDK 极简客户端（自研实现，直接走公开的 socket 协议，不依赖第三方库）

用途：在 OpenRGB 服务（OpenRGB.exe --server）运行期间持续读写灯光。
协议要点：16 字节包头 = "ORGB" + u32 设备号 + u32 命令 + u32 载荷长度；
字符串 = u16 长度 + 字节（含结尾 0）；列表 = u16 个数 + 元素。
不同服务端版本下控制器数据有 v0 / v4 两种排布，这里做自适应解析。
"""
import socket
import struct

MAGIC = b"ORGB"
HEADER = 16
PROTOCOL_VERSION = 4

CMD_REQUEST_CONTROLLER_COUNT = 0
CMD_REQUEST_CONTROLLER_DATA = 1
CMD_REQUEST_PROTOCOL_VERSION = 40
CMD_SET_CLIENT_NAME = 50
CMD_UPDATE_MODE = 1101
CMD_UPDATE_LEDS = 1050
CMD_UPDATE_ZONE_LEDS = 1051
CMD_RESIZE_ZONE = 1000

FLAG_SPEED = 1 << 0
FLAG_DIRECTION_LR = 1 << 1
FLAG_DIRECTION_UD = 1 << 2
FLAG_DIRECTION_HV = 1 << 3
FLAG_BRIGHTNESS = 1 << 4
FLAG_PER_LED_COLOR = 1 << 5
FLAG_MODE_COLOR = 1 << 6
FLAG_RANDOM_COLOR = 1 << 7


class SdkError(Exception):
    pass


class _Buf:
    def __init__(self, data):
        self.d = data
        self.i = 0

    def need(self, n):
        if n < 0 or self.i + n > len(self.d):
            raise SdkError("数据长度不足")

    def u16(self):
        self.need(2)
        v = struct.unpack_from("<H", self.d, self.i)[0]
        self.i += 2
        return v

    def u32(self):
        self.need(4)
        v = struct.unpack_from("<I", self.d, self.i)[0]
        self.i += 4
        return v

    def i32(self):
        self.need(4)
        v = struct.unpack_from("<i", self.d, self.i)[0]
        self.i += 4
        return v

    def s(self):
        n = self.u16()
        self.need(n)
        raw = self.d[self.i:self.i + n]
        self.i += n
        return raw.split(b"\x00")[0].decode("utf-8", "replace")

    def skip(self, n):
        self.need(n)
        self.i += n


def _parse(raw, version):
    """按指定协议版本解析控制器数据，返回 dict"""
    b = _Buf(raw)
    b.u32()                                     # 整段长度
    info = {"type": b.i32(), "name": b.s(), "meta": {}}
    keys = ("description", "version", "serial", "location")
    if version >= 1:
        info["meta"]["vendor"] = b.s()
    for k in keys:
        info["meta"][k] = b.s()
    n_modes = b.u16()
    active = b.i32()
    v3 = version >= 3
    modes = []
    for _ in range(n_modes):
        m = {"name": b.s()}
        m["value"] = b.i32()
        m["flags"] = b.u32()
        m["speed_min"] = b.u32()
        m["speed_max"] = b.u32()
        if v3:
            m["brightness_min"] = b.u32()
            m["brightness_max"] = b.u32()
        else:
            m["brightness_min"] = m["brightness_max"] = 0
        m["colors_min"] = b.u32()
        m["colors_max"] = b.u32()
        m["speed"] = b.u32()
        m["brightness"] = b.u32() if v3 else 0
        m["direction"] = b.u32()
        m["color_mode"] = b.u32()
        m["colors"] = [0xFFFFFF & b.u32() for _ in range(b.u16())]
        modes.append(m)
    zones = []
    for _ in range(b.u16()):
        z = {"name": b.s(), "type": b.i32(),
             "leds_min": b.u32(), "leds_max": b.u32(), "leds": b.u32()}
        matrix = b.u16()
        if matrix:
            h, w = b.u32(), b.u32()
            z["matrix"] = (h, w)
            b.skip(4 * h * w)
        zones.append(z)
    info["modes"] = modes
    info["active"] = active
    info["zones"] = zones
    return info


def _valid(info, raw_len):
    modes = info["modes"]
    if not 1 <= len(modes) <= 64:
        return False
    for m in modes:
        if not m["name"] or len(m["name"]) > 40:
            return False
        if any(ord(ch) < 32 for ch in m["name"]):
            return False
    if not -1 <= info["active"] < len(modes):
        return False
    if len(info["zones"]) > 32:
        return False
    return True


class Client:
    def __init__(self, host="127.0.0.1", port=6742, name="GALAX GPU MASTER", timeout=6.0):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(timeout)
        self.server_version = 0
        try:
            body = self._request(0, CMD_REQUEST_PROTOCOL_VERSION,
                                 struct.pack("<I", PROTOCOL_VERSION))
            if len(body) >= 4:
                self.server_version = struct.unpack_from("<I", body, 0)[0]
        except Exception:
            self.server_version = 0
        self._send(0, CMD_SET_CLIENT_NAME, name.encode("utf-8") + b"\x00")

    # -------------------------------------------------------------- 传输
    def _send(self, dev, cmd, data=b""):
        self.sock.sendall(MAGIC + struct.pack("<III", dev & 0xFFFFFFFF, cmd, len(data)) + data)

    def _recv(self):
        head = b""
        while len(head) < HEADER:
            chunk = self.sock.recv(HEADER - len(head))
            if not chunk:
                raise SdkError("服务端断开了连接")
            head += chunk
        if head[:4] != MAGIC:
            raise SdkError("协议头不正确")
        dev, cmd, size = struct.unpack_from("<III", head, 4)
        body = b""
        while len(body) < size:
            chunk = self.sock.recv(size - len(body))
            if not chunk:
                raise SdkError("数据不完整")
            body += chunk
        return dev, cmd, body

    def _request(self, dev, cmd, data=b""):
        self._send(dev, cmd, data)
        # 服务端会异步推送 DEVICE_LIST_UPDATED 等事件包，必须跳过它们只取本次响应
        for _ in range(8):
            rdev, rcmd, body = self._recv()
            if rcmd == cmd:
                return body
        raise SdkError("没有收到匹配的响应包")

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass

    # -------------------------------------------------------------- 读取
    def controller_count(self):
        body = self._request(0, CMD_REQUEST_CONTROLLER_COUNT)
        if len(body) < 4:                     # 服务刚启动时可能先回空包
            return 0
        return struct.unpack_from("<I", body, 0)[0]

    def controller_info(self, index):
        raw = self._request(index, CMD_REQUEST_CONTROLLER_DATA)
        tried = []
        for version in ((self.server_version and min(self.server_version, 4)) or 4, 0):
            try:
                info = _parse(raw, version)
            except Exception:
                continue
            tried.append(info)
            if _valid(info, len(raw)):
                info["index"] = index
                info["wire_version"] = version
                return info
        if tried:
            info = tried[0]
            info["index"] = index
            info["wire_version"] = -1
            return info
        raise SdkError("无法解析设备数据")

    # -------------------------------------------------------------- 写入
    @staticmethod
    def _pack_string(text):
        raw = text.encode("utf-8") + b"\x00"
        return struct.pack("<H", len(raw)) + raw

    def _pack_mode(self, mode, mode_id, colors, with_brightness=True):
        """按服务端实际接受的排布打包一个完整模式（含内层长度前缀）"""
        body = struct.pack("<i", mode_id) + self._pack_string(mode["name"])
        body += struct.pack("<i", int(mode["value"]))
        body += struct.pack("<I", int(mode["flags"]))
        body += struct.pack("<I", int(mode["speed_min"])) + struct.pack("<I", int(mode["speed_max"]))
        if with_brightness:
            body += struct.pack("<I", int(mode["brightness_min"]))
            body += struct.pack("<I", int(mode["brightness_max"]))
        body += struct.pack("<I", int(mode["colors_min"])) + struct.pack("<I", int(mode["colors_max"]))
        body += struct.pack("<I", int(mode["speed"]))
        if with_brightness:
            body += struct.pack("<I", int(mode["brightness"]))
        body += struct.pack("<I", int(mode["direction"])) + struct.pack("<I", int(mode["color_mode"]))
        body += struct.pack("<H", len(colors))
        for c in colors:
            body += struct.pack("<I", int(c) & 0xFFFFFF)
        return struct.pack("<I", len(body) + 4) + body

    def apply_mode(self, index, info, mode_id, colors=None):
        """切换灯效模式并附带颜色；带亮度字段的排布失败时自动退回另一版"""
        mode = info["modes"][mode_id]
        if colors is None:
            colors = mode.get("colors") or [0xFFFFFF]
        last = None
        for with_brightness in (True, False):
            try:
                self._send(index, CMD_UPDATE_MODE,
                           self._pack_mode(mode, mode_id, colors, with_brightness))
                last = None
                break
            except Exception as e:               # 只可能写失败，重试另一种排布
                last = e
        if last is not None:
            raise last
        return True

    def set_colors(self, index, colors):
        body = struct.pack("<H", len(colors))
        for c in colors:
            body += struct.pack("<I", int(c) & 0xFFFFFF)
        self._send(index, CMD_UPDATE_LEDS, struct.pack("<I", len(body) + 4) + body)

    def set_zone_colors(self, index, zone, colors):
        body = struct.pack("<i", int(zone)) + struct.pack("<H", len(colors))
        for c in colors:
            body += struct.pack("<I", int(c) & 0xFFFFFF)
        self._send(index, CMD_UPDATE_ZONE_LEDS, struct.pack("<I", len(body) + 4) + body)

    def resize_zone(self, index, zone, size):
        self._send(index, CMD_RESIZE_ZONE, struct.pack("<ii", int(zone), int(size)))