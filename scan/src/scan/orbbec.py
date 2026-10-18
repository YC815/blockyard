"""真相機：Orbbec Gemini 336L（pyorbbecsdk2）。color 存 MJPG 原檔、depth 轉毫米、IMU 另開 pipeline。macOS 要 root。"""

from __future__ import annotations

import os
import sys
import threading
import time

import numpy as np

from scan.calib import Calib, CameraCalib, Distortion, Extrinsic, Intrinsics
from scan.frames import CameraError, DeviceInfo, FrameBundle, ImuSample, Stamp

try:
    import pyorbbecsdk as ob
except ImportError:  # 沒裝 SDK 時其他子指令照常可用
    ob = None

SUDO_HINT = "macOS 的 UVCAssistant 會佔住相機，要用 root 執行：sudo scan/.venv/bin/scan …（不要用 sudo uv run）"
BUSY_HINT = "確認沒有別的程式開著相機：RTAB-Map、風阻遊戲、閃身步、OrbbecViewer"
IMU_BUFFER_MAX = 20000


def needs_sudo() -> bool:
    return sys.platform == "darwin" and os.geteuid() != 0


def hint() -> str:
    return f"（{SUDO_HINT}）" if needs_sudo() else f"（確認：USB3 線直插 Mac、{BUSY_HINT}）"


def translation_m(t) -> tuple[float, float, float]:
    """SDK 外參平移的單位永遠是毫米（官方範例 04_camera_calibration.py），一律除以 1000。
    不用長度猜單位：猜錯（例如 0.5 mm 被當成 0.5 m）不會有人發現。"""
    v = np.asarray(t, dtype=np.float64).reshape(3) / 1000.0
    return (float(v[0]), float(v[1]), float(v[2]))


def to_extrinsic(e) -> Extrinsic:
    rot = np.asarray(e.rot, dtype=np.float64).reshape(9)
    return Extrinsic(tuple(float(x) for x in rot), translation_m(e.transform))


def to_intrinsics(i) -> Intrinsics:
    return Intrinsics(int(i.width), int(i.height), float(i.fx), float(i.fy), float(i.cx), float(i.cy))


def to_distortion(d) -> Distortion:
    name = getattr(d.model, "name", str(d.model))
    # SDK 會用 KANNALA_BRANDT4／BROWN_CONRADY_K6 加全 0 係數表示「沒有畸變」；但 calib 裡全 0 的
    # kannala_brandt4 是等距魚眼，漏過去深度對齊整張會錯。所以係數全 0 一律在這一層就當沒有畸變。
    if name == "NONE" or all(float(getattr(d, k)) == 0.0 for k in ("k1", "k2", "k3", "k4", "k5", "k6", "p1", "p2")):
        return Distortion()
    if name == "KANNALA_BRANDT4":
        return Distortion("kannala_brandt4", tuple(float(x) for x in (d.k1, d.k2, d.k3, d.k4)))
    return Distortion("brown_conrady", tuple(float(x) for x in (d.k1, d.k2, d.p1, d.p2, d.k3, d.k4, d.k5, d.k6)))


def describe(profile) -> str:
    v = profile.as_video_stream_profile()
    fmt = v.get_format()
    return f"{v.get_width()}x{v.get_height()} {getattr(fmt, 'name', fmt)} @{v.get_fps()}"


def video_profiles(profile_list) -> list[str]:
    out = []
    for i in range(len(profile_list)):
        try:
            out.append(describe(profile_list[i]))
        except Exception:
            continue
    return out


def rgb_profiles(profile_list) -> list[str]:
    """RGB 格式的 profile，例如 ['640x480@30', '1280x720@30']。RTAB-Map 的 Orbbec 驅動要的是 RGB，MJPG 不行。"""
    out = []
    for i in range(len(profile_list)):
        try:
            v = profile_list[i].as_video_stream_profile()
            if getattr(v.get_format(), "name", None) == "RGB":
                out.append(f"{v.get_width()}x{v.get_height()}@{v.get_fps()}")
        except Exception:
            continue
    return out


def pick_profile(profile_list, width: int, height: int, formats, fps: int):
    for fmt in formats:
        try:
            return profile_list.get_video_stream_profile(width, height, fmt, fps)
        except Exception:
            continue
    raise CameraError(f"找不到 {width}x{height}@{fps} 的 profile；裝置提供：{', '.join(video_profiles(profile_list))}")


def stamp(frame) -> Stamp:
    try:
        g = int(frame.get_global_timestamp_us())
    except Exception:
        g = 0
    return Stamp(int(frame.get_timestamp_us()), g, int(frame.get_system_timestamp_us()))


def _ae_pid():
    return ob.OBPropertyID.OB_PROP_COLOR_AE_MAX_EXPOSURE_INT


def color_ae_max(device) -> dict:
    """目前的曝光上限。只是記進 meta.json 的資訊，讀不到就回 error，不能讓錄影開不起來。"""
    try:
        pid = _ae_pid()
        if not device.is_property_supported(pid, ob.OBPermissionType.PERMISSION_READ):
            return {"supported": False}
        r = device.get_int_property_range(pid)
        return {"supported": True, "default": r.default_value, "min": r.min, "max": r.max, "now": device.get_int_property(pid)}
    except Exception as e:
        return {"error": str(e)}


def set_color_ae_max(device, ratio: float) -> dict:
    """彩色自動曝光上限設成「預設值 × ratio」。單位因裝置而異，所以只用比例。
    設定失敗不往外丟：錄影照常，失敗原因放在回傳的 error，目前的值照實回報。"""
    try:
        pid = _ae_pid()
        if not device.is_property_supported(pid, ob.OBPermissionType.PERMISSION_READ_WRITE):
            return {"supported": False}
        r = device.get_int_property_range(pid)
        value = int(min(r.max, max(r.min, round(r.default_value * ratio))))
        device.set_int_property(pid, value)
    except Exception as e:
        return {**color_ae_max(device), "error": str(e)}
    return {**color_ae_max(device), "set": value}


def presets(device) -> dict:
    try:
        lst = device.get_available_preset_list()
        return {"available": [lst[i] for i in range(len(lst))], "current": device.get_current_preset_name()}
    except Exception as e:
        return {"error": str(e)}


def load_preset(device, name: str) -> None:
    """載入 depth preset。失敗時帶上可用的名稱，不讓 SDK 的例外直接變成 traceback。"""
    try:
        device.load_preset(name)
    except Exception as e:
        raise CameraError(f"載入 depth preset「{name}」失敗：{e}；可用：{presets(device).get('available')}") from e


class OrbbecCamera:
    def __init__(self, color=(1280, 720, 30), depth=(848, 480, 30), imu=True, ae_max_ratio=None, preset=None):
        if ob is None:
            raise CameraError("pyorbbecsdk2 沒裝：cd scan && uv sync")
        self.color_req, self.depth_req, self.imu = color, depth, imu
        self.ae_max_ratio, self.preset = ae_max_ratio, preset
        self._pipeline = None
        self._imu_pipeline = None
        self._imu_lock = threading.Lock()
        self._reset_state()

    def _reset_state(self) -> None:
        """__init__ 與 open() 開頭都呼叫：錄影中斷會 close() 再 open() 同一個物件，
        上一輪留下的 IMU profile（舊 pipeline 的）與樣本不能帶到這一輪，否則外參會算在舊 profile 上。"""
        with self._imu_lock:
            self._imu_profiles: dict = {}
            self._accel: list[ImuSample] = []
            self._gyro: list[ImuSample] = []
            self._imu_error: str | None = None  # IMU callback 遇到的第一個錯誤（文字）
        self.finished = False  # 真相機永遠不會播完
        self.skip_reason: str | None = None  # 最近一次因為格式不對或資料不完整而跳過的幀，原因是什麼

    def open(self) -> tuple[Calib, DeviceInfo, dict]:
        self._reset_state()
        try:
            self._pipeline = ob.Pipeline()
            dev = self._pipeline.get_device()
        except Exception as e:
            raise CameraError(f"找不到相機或開不起來：{e}{hint()}") from e
        try:
            return self._open_device(dev)
        except CameraError:
            self.close()
            raise
        except Exception as e:
            # SDK 的 OBError 繼承 Exception、不是 RuntimeError。漏出去的話 scan record 會印 traceback、沒有
            # 「要 root／USB3／被佔用」的提示，而且已經開了的 pipeline 會一直開著。所以 get_device() 之後
            # 的任何失敗都收成 CameraError，並把開了的都關掉。
            self.close()
            raise CameraError(f"串流開不起來：{e}{hint()}") from e

    def _open_device(self, dev) -> tuple[Calib, DeviceInfo, dict]:
        settings: dict = {}
        try:
            dev.timer_sync_with_host()
        except Exception:
            pass
        try:
            if dev.is_global_timestamp_supported():
                dev.enable_global_timestamp(True)
                settings["global_timestamp"] = True
        except Exception as e:
            settings["global_timestamp"] = f"失敗：{e}"
        if self.preset:
            load_preset(dev, self.preset)
        settings["preset"] = presets(dev)
        settings["color_ae_max"] = set_color_ae_max(dev, self.ae_max_ratio) if self.ae_max_ratio else color_ae_max(dev)

        cw, ch, cfps = self.color_req
        dw, dh, dfps = self.depth_req
        color_p = pick_profile(self._pipeline.get_stream_profile_list(ob.OBSensorType.COLOR_SENSOR), cw, ch, (ob.OBFormat.MJPG,), cfps)
        depth_p = pick_profile(self._pipeline.get_stream_profile_list(ob.OBSensorType.DEPTH_SENSOR), dw, dh, (ob.OBFormat.Y16,), dfps)
        config = ob.Config()
        config.enable_stream(color_p)
        config.enable_stream(depth_p)
        config.set_frame_aggregate_output_mode(ob.OBFrameAggregateOutputMode.FULL_FRAME_REQUIRE)
        self._pipeline.start(config)

        accel_ext = gyro_ext = None
        if self.imu:
            accel_ext, gyro_ext = self._start_imu(dev, color_p, settings)
        cv, dv = color_p.as_video_stream_profile(), depth_p.as_video_stream_profile()
        calib = Calib(
            color=CameraCalib(to_intrinsics(cv.get_intrinsic()), to_distortion(cv.get_distortion())),
            depth=CameraCalib(to_intrinsics(dv.get_intrinsic()), to_distortion(dv.get_distortion())),
            depth_to_color=to_extrinsic(depth_p.get_extrinsic_to(color_p)),
            accel_to_color=accel_ext,
            gyro_to_color=gyro_ext,
        )
        settings.update(
            color=describe(color_p),
            depth=describe(depth_p),
            color_distortion_model=getattr(cv.get_distortion().model, "name", "?"),
            depth_distortion_model=getattr(dv.get_distortion().model, "name", "?"),
        )
        i = dev.get_device_info()
        info = DeviceInfo(i.get_name(), i.get_serial_number(), i.get_firmware_version(), i.get_connection_type(), ob.get_version())
        return calib, info, settings

    def _start_imu(self, dev, color_p, settings: dict):
        try:
            p = ob.Pipeline(dev)
            cfg = ob.Config()
            cfg.enable_accel_stream()
            cfg.enable_gyro_stream()
            p.start(cfg, self._on_imu)
            self._imu_pipeline = p
        except Exception as e:
            settings["imu"] = f"開不起來：{e}"
            return None, None
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline and len(self._imu_profiles) < 2:
            time.sleep(0.02)
        try:
            accel = to_extrinsic(self._imu_profiles["accel"].get_extrinsic_to(color_p))
            gyro = to_extrinsic(self._imu_profiles["gyro"].get_extrinsic_to(color_p))
        except Exception as e:
            reason = f"有開但拿不到外參：{e}"
            if self._imu_error:  # 樣本一筆都進不來，多半是 callback 裡出錯：把第一個錯誤帶出去
                reason += f"（IMU callback 的第一個錯誤：{self._imu_error}）"
            settings["imu"] = reason
            return None, None
        settings["imu"] = "ok"
        return accel, gyro

    def _on_imu(self, frames) -> None:
        """SDK 的執行緒會呼叫這裡。例外不能丟回去（可能讓整個行程 abort）：壞掉的樣本直接丟掉，
        第一個錯誤的文字留在 _imu_error，開串流時拿不到 IMU 外參就接在 settings["imu"] 後面。"""
        if frames is None:
            return
        try:
            fs = frames if hasattr(frames, "get_accel_frame") else frames.as_frame_set()
        except Exception as e:
            self._note_imu_error(e)
            return
        for kind, getter in (("accel", "get_accel_frame"), ("gyro", "get_gyro_frame")):
            try:  # accel 與 gyro 各自取：一個壞了，另一個的樣本照收
                f = getattr(fs, getter)()
            except Exception as e:
                self._note_imu_error(e)
                continue
            if f is not None:
                self._store_imu(kind, f)

    def _note_imu_error(self, e: Exception) -> None:
        with self._imu_lock:
            if self._imu_error is None:
                self._imu_error = str(e) or type(e).__name__

    def _store_imu(self, kind: str, f) -> None:
        try:
            profile = None if kind in self._imu_profiles else f.get_stream_profile()
            try:
                g = int(f.get_global_timestamp_us())
            except Exception:
                g = 0
            sample = ImuSample(int(f.get_timestamp_us()), g, float(f.get_x()), float(f.get_y()), float(f.get_z()))
        except Exception as e:
            self._note_imu_error(e)
            return
        with self._imu_lock:  # 緩衝要進鎖之後才取：drain_imu() 會把整個 list 換掉，鎖外取到的是已經交出去的舊 list
            if profile is not None:
                self._imu_profiles.setdefault(kind, profile)
            buf = self._accel if kind == "accel" else self._gyro
            buf.append(sample)
            if len(buf) > IMU_BUFFER_MAX:
                del buf[: IMU_BUFFER_MAX // 2]

    def read(self, timeout_ms: int) -> FrameBundle | None:
        try:
            frames = self._pipeline.wait_for_frames(timeout_ms)
        except Exception as e:
            raise CameraError(f"讀取失敗：{e}") from e
        if frames is None:
            return None  # 逾時：正常的，不算跳過
        # 格式不對或資料不完整的幀：記下原因、當作沒有這一幀。丟例外的話錄影程式會把它當相機中斷而 close()／open()
        color, depth = frames.get_color_frame(), frames.get_depth_frame()
        if color is None or depth is None:
            self.skip_reason = f"frameset 缺 {'color' if color is None else 'depth'} 幀"
            return None
        fmt = color.get_format()
        if fmt != ob.OBFormat.MJPG:
            self.skip_reason = f"color 格式是 {getattr(fmt, 'name', fmt)}，不是 MJPG"
            return None
        w, h = depth.get_width(), depth.get_height()
        data = depth.get_data()
        need = w * h * 2
        if data.nbytes < need:
            self.skip_reason = f"depth 資料長度 {data.nbytes}，應為 {need}"
            return None
        jpeg = bytes(color.get_data()[: color.get_data_size()])
        raw = np.frombuffer(data[:need], dtype=np.uint16).reshape(h, w)
        scale = float(depth.get_depth_scale())
        depth_mm = raw.copy() if scale == 1.0 else np.clip(np.round(raw * scale), 0, 65535).astype(np.uint16)
        return FrameBundle(int(color.get_index()), jpeg, depth_mm, stamp(color), stamp(depth))

    def drain_imu(self) -> tuple[list[ImuSample], list[ImuSample]]:
        with self._imu_lock:
            accel, gyro = self._accel, self._gyro
            self._accel, self._gyro = [], []
        return accel, gyro

    def close(self) -> None:
        for p in (self._imu_pipeline, self._pipeline):
            if p is not None:
                try:
                    p.stop()
                except Exception:
                    pass
        self._imu_pipeline = self._pipeline = None
