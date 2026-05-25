import asyncio
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from typing import List

from netmiko import ConnectHandler
from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException

from app.config import settings

logger = logging.getLogger(__name__)

_executor = ThreadPoolExecutor(max_workers=2)

# 以这些关键词开头的命令为只读查询，其余视为配置命令
_DISPLAY_PREFIX_RE = re.compile(r"^(display|show|ping|tracert|traceroute)\b", re.I)


def _is_display_cmd(cmd: str) -> bool:
    return bool(_DISPLAY_PREFIX_RE.match(cmd.strip()))


def _run_commands_sync(commands: List[str]) -> tuple[bool, str, str | None]:
    if not settings.ssh_host or not settings.ssh_username:
        return False, "", "未配置 SSH_HOST / SSH_USERNAME，无法连接设备。"
    dev = {
        "device_type": settings.ssh_device_type,
        "host": settings.ssh_host,
        "port": settings.ssh_port,
        "username": settings.ssh_username,
        "password": settings.ssh_password or "",
    }
    cleaned = [c.strip() for c in commands if c.strip()]
    if not cleaned:
        return False, "", "命令列表为空。"

    out_lines: list[str] = []
    logger.info("SSH 连接 %s@%s:%d (%d 条命令)", dev["username"], dev["host"], dev["port"], len(cleaned))
    try:
        with ConnectHandler(**dev) as conn:
            # 按「配置块 / 查询」分段执行，减少不必要的系统视图进出
            config_batch: list[str] = []

            def _flush_config() -> None:
                """把积攒的配置命令一次性通过 send_config_set 下发。"""
                if not config_batch:
                    return
                # send_config_set 会自动 system-view / quit，无需手动添加
                cmds_no_sv = [
                    c for c in config_batch
                    if c.lower() not in ("system-view", "quit", "return")
                ]
                output = conn.send_config_set(cmds_no_sv, read_timeout=30)
                out_lines.append(f"=== [配置批次]\n{output}")
                config_batch.clear()

            for cmd in cleaned:
                if _is_display_cmd(cmd):
                    _flush_config()
                    output = conn.send_command(cmd, read_timeout=30, expect_string=r"[>#\[]")
                    out_lines.append(f"=== {cmd}\n{output}")
                else:
                    config_batch.append(cmd)

            _flush_config()

        logger.info("SSH 执行完成，回显 %d 字符", sum(len(l) for l in out_lines))
        return True, "\n\n".join(out_lines), None
    except NetmikoAuthenticationException as e:
        logger.error("SSH 认证失败: %s", e)
        return False, "", f"SSH 认证失败: {e}"
    except NetmikoTimeoutException as e:
        logger.error("SSH 超时: %s", e)
        return False, "", f"SSH 超时: {e}"
    except Exception as e:
        logger.error("SSH 执行异常: %s: %s", type(e).__name__, e)
        return False, "", f"执行异常: {type(e).__name__}: {e}"


async def execute_on_device(commands: List[str]) -> tuple[bool, str, str | None]:
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_executor, _run_commands_sync, commands)
