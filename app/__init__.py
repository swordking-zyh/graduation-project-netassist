"""NetAssist — 大语言模型增强的网络配置智能辅助系统。"""
import logging
import os

_log_level = os.environ.get("LOG_LEVEL", os.environ.get("log_level", "INFO")).upper()
logging.basicConfig(
    level=getattr(logging, _log_level, logging.INFO),
    format="%(asctime)s  %(levelname)-7s  %(name)s  %(message)s",
    datefmt="%H:%M:%S",
)
