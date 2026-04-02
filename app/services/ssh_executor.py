from concurrent.futures import ThreadPoolExecutor
from typing import List

from netmiko import ConnectHandler
from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException

from app.config import settings

_executor = ThreadPoolExecutor(max_workers=2)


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
    out_lines: list[str] = []
    try:
        with ConnectHandler(**dev) as conn:
            for cmd in commands:
                cmd = cmd.strip()
                if not cmd:
                    continue
                output = conn.send_command_timing(cmd, read_timeout=30)
                out_lines.append(f"=== {cmd}\n{output}")
        return True, "\n\n".join(out_lines), None
    except NetmikoAuthenticationException as e:
        return False, "", f"SSH 认证失败: {e}"
    except NetmikoTimeoutException as e:
        return False, "", f"SSH 超时: {e}"
    except Exception as e:
        return False, "", f"执行异常: {type(e).__name__}: {e}"


async def execute_on_device(commands: List[str]) -> tuple[bool, str, str | None]:
    import asyncio

    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(_executor, _run_commands_sync, commands)
