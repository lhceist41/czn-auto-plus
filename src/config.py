import json
import os
import sys

import numpy as np
from ok import ConfigOption

from src.en.analysis import analysis_option
from src.en.game_language import language_option
from src.en.humanize import human_input_option

version = "dev"
#不需要修改version, Github Action打包会自动修改

OCR_BACKEND_AUTO = "自动"
OCR_BACKEND_ONNX = "ONNX Runtime"
OCR_BACKEND_OPENVINO = "OpenVINO"


def _get_config_folder():
    """返回本次启动实际使用的配置目录。"""
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), "configs")
    return os.path.join(os.getcwd(), "configs")


def _read_ocr_backend():
    """OCR 在 GUI 初始化前创建，因此需要提前读取全局配置文件。"""
    config_path = os.path.join(_get_config_folder(), "OCR设置.json")
    try:
        with open(config_path, "r", encoding="utf-8") as config_file:
            value = json.load(config_file).get("OCR后端", OCR_BACKEND_AUTO)
    except (FileNotFoundError, OSError, ValueError, TypeError):
        value = OCR_BACKEND_AUTO
    if value not in {OCR_BACKEND_AUTO, OCR_BACKEND_ONNX, OCR_BACKEND_OPENVINO}:
        return OCR_BACKEND_AUTO
    return value


def _openvino_is_available():
    try:
        import openvino  # noqa: F401
        return True
    except (ImportError, OSError):
        return False


def resolve_use_openvino():
    backend = _read_ocr_backend()
    if backend == OCR_BACKEND_OPENVINO:
        if _openvino_is_available():
            print("OCR backend: OpenVINO (chosen by you)")
            return True
        print("OpenVINO is not available, so the OCR backend falls back to ONNX Runtime")
        return False
    # OpenVINO crashes natively (0xc0000005) on some Intel machines, so Auto never picks it.
    print(f"OCR backend: ONNX Runtime (chosen {'automatically' if backend == OCR_BACKEND_AUTO else 'by you'})")
    return False

ocr_backend_option = ConfigOption('OCR设置', {
    'OCR后端': OCR_BACKEND_AUTO,
}, config_type={
    'OCR后端': {
        'type': 'drop_down',
        'options': [OCR_BACKEND_AUTO, OCR_BACKEND_ONNX, OCR_BACKEND_OPENVINO],
    },
}, description='自动模式使用ONNX Runtime。Intel设备可手动选择OpenVINO。修改后重启程序生效。')


def make_bottom_right_black(frame): #可选. 某些游戏截图时遮挡UID使用
    """
    Changes a portion of the frame's pixels at the bottom right to black.

    Args:
        frame: The input frame (NumPy array) from OpenCV.

    Returns:
        The modified frame with the bottom-right corner blackened.  Returns the original frame
        if there's an error (e.g., invalid frame).
    """
    try:
        height, width = frame.shape[:2]  # Get height and width

        # Calculate the size of the black rectangle
        black_width = int(0.13 * width)
        black_height = int(0.025 * height)

        # Calculate the starting coordinates of the rectangle
        start_x = width - black_width
        start_y = height - black_height

        # Create a black rectangle (NumPy array of zeros)
        black_rect = np.zeros((black_height, black_width, frame.shape[2]), dtype=frame.dtype)  # Ensure same dtype

        # Replace the bottom-right portion of the frame with the black rectangle
        frame[start_y:height, start_x:width] = black_rect

        return frame
    except Exception as e:
        print(f"Error processing frame: {e}")
        return frame

config = {
    'custom_tasks':True, # enable creating and editing custom tasks
    'debug': False,  # Optional, default: False
    'use_gui': True, # 目前只支持True
    'config_folder': 'configs', #最好不要修改
    'global_configs': [language_option, ocr_backend_option, analysis_option, human_input_option],
    'screenshot_processor': make_bottom_right_black, # 在截图的时候对frame进行修改, 可选
    'gui_icon': 'icons/icon.png', #窗口图标, 最好不需要修改文件名
    'wait_until_before_delay': 0,
    'wait_until_check_delay': 0,
    'wait_until_settle_time': 0, #调用 wait_until时候, 在第一次满足条件的时候, 会等待再次检测, 以避免某些滑动动画没到预定位置就在动画路径中被检测到
    'ocr': { #可选, 使用的OCR库
        'lib': 'onnxocr',
        'auto_simplify': True, #自动繁体转简体, 需要ppocrv5等可以识别繁体的库
        'params': {
            'use_openvino': resolve_use_openvino(),
        }
    },
    'windows': {  # Windows游戏请填写此设置
        # ssr-stove-shield.exe is the anti-cheat shield and is shared by both clients. The other two are the
        # launchers: ssr-xcent.exe for the CN client, the ucldr loader for the Global one.
        'exe': ['ssr-xcent.exe', 'ssr-stove-shield.exe', 'ucldr_ChaosZeroNightmare_GL_loader_x64.exe'],
        # optional, if set, will search the exe only
        # 'hwnd_class': 'UnrealWindow', #增加重名检查准确度
        # The game runs elevated, so Windows UIPI blocks messages posted from a normal-privilege process and
        # every click fails with 'Access is denied'. Run the app as Administrator and both methods work.
        # PostMessage leads, since the first is the default: Genshin posts every key with the A key's scan code,
        # which the client reads instead of the key, so no card or Ego hotkey lands.
        'interaction': ['PostMessage', 'Genshin'], # Genshin:某些操作可以后台, 部分游戏支持 PostMessage:可后台点击, 极少游戏支持 ForegroundPostMessage:前台使用PostMessage Pynput/PyDirect:仅支持前台使用
        'capture_method': ['WGC', 'BitBlt_RenderFull', 'BitBlt'],  # Windows版本支持的话, 优先使用WGC, 否则使用BitBlt_Full. 支持的capture有 BitBlt, WGC, BitBlt_RenderFull, DXGI
        'check_hdr': False, #当用户开启AutoHDR时候提示用户, 但不禁止使用
        'force_no_hdr': False, #True=当用户开启AutoHDR时候禁止使用
        'require_bg': True # 要求使用后台截图
    },
    'adb': {  # Windows游戏请填写此设置, mumu模拟器使用原生截图和input,速度极快. 其他模拟器和真机使用adb,截图速度较慢
        # optional, if set, will start the pacakge and ensure installed
        #'packages': ['com.abc.efg1', 'com.abc.efg1']
    },
    # ok-script's own MCP server stays off and its Settings switch hidden (`src/en/forms.py`): its tools run any Python in the
    # bot, outside the czn bridge's hold rules. The port is upstream's, kept so a later merge stays small.
    'mcp': {
        'enabled': False,
        'port': 8774,
    },
    'start_timeout': 120,  # default 60
    'window_size': { #ok-script窗口大小
        'width': 1200,
        'height': 800,
        'min_width': 1000,
        'min_height': 600,
    },
    'supported_resolution': {
        'ratio': '16:9', #支持的游戏分辨率
        'resize_to': [(2560, 1440), (1920, 1080), (1600, 900), (1280, 720)], #比例或最低分辨率不满足时，按顺序尝试调整Windows窗口
        'min_size': (1280, 720), #只要求16:9且不低于720p，满足条件时不强制调整窗口
        'force_ratio': True, #不弹分辨率报错弹窗，由resize_to处理
    },
    'links': { # 关于里显示的链接, 可选
            'default': {
                'github': 'https://github.com/lhceist41/czn-auto-plus',
                'share': 'https://github.com/lhceist41/czn-auto-plus/releases',
                'faq': 'https://github.com/lhceist41/czn-auto-plus',
            }
        },
    'screenshots_folder': "screenshots", #截图存放目录, 每次重新启动会清空目录
    'gui_title': 'CZN Auto+',  #窗口名
    'game_name': 'Chaos Zero Nightmare',  # Shown on the run bar
    'template_matching': { # 可选, 如使用OpenCV的模板匹配
        'coco_feature_json': os.path.join('ok_tasks/assets', 'coco_annotations.json'), #coco格式标记, 需要png图片, 在debug模式运行后, 会对进行切图仅保留被标记部分以减少图片大小
        'default_horizontal_variance': 0.002, #默认x偏移, 查找不传box的时候, 会根据coco坐标, match偏移box内的
        'default_vertical_variance': 0.002, #默认y偏移
        'default_threshold': 0.8, #默认threshold
    },
    'version': version, #版本
    'my_app': ['src.globals', 'Globals'], #可选. 全局单例对象, 可以存放加载的模型, 使用og.my_app调用
    # Every mode is a trigger task moved into `onetime_tasks` by `src/en/shell.py`, which is what gives it a Start button.
    # Chaos, Sortie and Story are declared by `ok_tasks/`; Daily is the fork's own.
    'trigger_tasks': [['src.en.daily', 'DailyMode']],
    'onetime_tasks': [],
}
