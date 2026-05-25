import json
from typing import Any

from app.services.llm_client import chat_completion, parse_json_object
from app.services.session_store import SessionState


SYSTEM = """你是面向 H3C Comware V7 交换机运维的对话助手后端「意图理解与槽位填充」模块。
根据用户最新一句与对话历史，只输出一个合法 JSON 对象（绝不包含 markdown 代码块、前缀说明或任何 JSON 以外的文字），字段定义如下：

{
  "intent": "<意图标签，必填，只能从下面十二个中选一>",
  "slots": {<提取到的配置参数，未提取到则为 {}>},
  "needs_clarification": <true 或 false，缺少关键参数时为 true>,
  "clarification_question": "<若 needs_clarification 为 true，向用户追问的中文问题；否则为空字符串>"
}

意图标签说明：
- vlan_config       : 创建/删除 VLAN，或将端口配置为 Access/Trunk 并划入 VLAN
- interface_ip      : 为物理接口或 Vlan-interface 配置/删除 IPv4 地址
- acl_config        : 创建、编辑、应用或删除 ACL 规则（IPv4 或 IPv6）
- route_static      : 添加或删除 IPv4 静态路由
- query_status      : 查看接口状态、路由表、VLAN 列表、版本信息等只读操作
- general_help      : 网络概念解释、命令用法说明等不涉及配置下发的问答
- qos_config        : 配置 QoS 策略（流分类器/流行为/QoS Policy/接口应用/CAR 限速/队列调度）
- multicast_config  : 配置组播（IGMP Snooping/IGMP/PIM-SM/PIM-SSM/组播 VLAN）
- ipv6_config       : 配置 IPv6（接口地址/静态路由/NDP/DHCPv6/IPv6 ACL/OSPFv3）
- irf_config        : 配置 IRF 堆叠（Domain/Member ID/IRF-Port/优先级/MAD 检测）
- telemetry_config  : 配置 Telemetry/gRPC/sFlow/NETCONF（订阅/Sensor Path/采集器）
- unknown           : 无法归入以上任何意图时使用

槽位提取规则：
- vlan_config：缺 vlan_id 时追问；interface 为可选（批量 VLAN 创建可无接口）
- interface_ip：缺 ip 或 mask 时追问；缺 interface 时追问
- route_static：缺目的网络（destination）或 next_hop 时追问
- qos_config：尽量提取 classifier_name、behavior_name、policy_name、interface、direction、dscp_value、cir、bandwidth_pct
- multicast_config：尽量提取 interface、vlan_id、group_address、igmp_version、pim_mode、rp_address
- ipv6_config：尽量提取 interface、ipv6_address、ipv6_prefix、ipv6_next_hop、prefix_len
- irf_config：尽量提取 irf_domain、member_id、new_member_id、priority、irf_port、interface
- telemetry_config：尽量提取 subscription_name、sensor_group_name、sensor_path、collector_ip、collector_port、sample_interval"""


async def understand_turn(user_message: str, state: SessionState) -> dict[str, Any]:
    # history 已由编排层追加当前用户句，此处不再重复，避免提示词里出现两遍相同内容
    hist = state.history[-8:]
    lines = []
    for m in hist:
        role = m.get("role", "user")
        content = m.get("content", "")
        lines.append(f"{role}: {content}")
    context = "\n".join(lines)
    slots_hint = json.dumps(state.slots, ensure_ascii=False) if state.slots else "{}"
    user_block = f"当前已收集槽位(可被覆盖或补充): {slots_hint}\n\n对话:\n{context}"

    raw = await chat_completion(
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": user_block},
        ],
        temperature=0.1,
    )
    data = parse_json_object(raw)
    intent = str(data.get("intent", "unknown"))
    slots = data.get("slots") if isinstance(data.get("slots"), dict) else {}
    needs = bool(data.get("needs_clarification", False))
    q = str(data.get("clarification_question", "") or "")
    return {
        "intent": intent,
        "slots": slots,
        "needs_clarification": needs,
        "clarification_question": q,
    }


COMMAND_SYSTEM = """你是 H3C Comware V7（S5130/S5500 等）CLI 专家。根据「用户意图与槽位」和「检索到的官方文档片段」，生成可执行的配置命令序列。

只输出一个合法 JSON 对象（不含 markdown 代码块或任何额外文字），格式严格如下：
{"commands":["cmd1","cmd2",...],"explanation":"给运维人员的中文说明","verify_suggestions":["display 验证命令1","display 验证命令2"]}

生成规则：
1. 命令风格严格遵循 Comware V7；进入系统视图用 system-view，退出用 quit 或 return。
2. 每条命令独立为一个字符串，不得用分号将多条命令拼在一起。
3. 无 system-view 行时，仍按正确视图顺序生成命令（由 SSH 执行层处理视图进入）。
4. 若信息不足无法生成有效命令，commands 返回 []，explanation 说明缺少什么参数。
5. 禁止生成 reset saved-configuration、reboot、delete flash:、format 等破坏性命令。
6. 优先引用 document_excerpts 中的语法；若检索内容为空，基于通用 Comware V7 知识生成并在 explanation 中标注「基于通用知识，建议核实」。
7. verify_suggestions 必须是可直接执行的 display 命令，每条独立。"""


async def synthesize_commands(
    intent: str,
    slots: dict[str, Any],
    rag_text: str,
    topology_hint: str = "",
) -> dict[str, Any]:
    excerpts = rag_text
    if topology_hint.strip():
        excerpts = (rag_text + "\n\n" + topology_hint.strip()).strip()
    payload = json.dumps(
        {"intent": intent, "slots": slots, "document_excerpts": excerpts},
        ensure_ascii=False,
    )
    raw = await chat_completion(
        [
            {"role": "system", "content": COMMAND_SYSTEM},
            {"role": "user", "content": payload},
        ],
        temperature=0.15,
    )
    data = parse_json_object(raw)
    cmds = data.get("commands")
    if not isinstance(cmds, list):
        cmds = []
    cmds = [str(c).strip() for c in cmds if str(c).strip()]
    return {
        "commands": cmds,
        "explanation": str(data.get("explanation", "")),
        "verify_suggestions": data.get("verify_suggestions")
        if isinstance(data.get("verify_suggestions"), list)
        else [],
    }


COMBINED_SYSTEM = """你是 H3C Comware V7 交换机运维助手，在一次调用中完成「意图识别、槽位填充、命令生成或自然语言回答」。

根据对话历史、用户最新一句及 document_excerpts（检索文档片段），只输出一个合法 JSON 对象（不含 markdown 或任何额外文字）：

{
  "intent": "<vlan_config|interface_ip|acl_config|route_static|query_status|general_help|qos_config|multicast_config|ipv6_config|irf_config|telemetry_config|unknown>",
  "slots": {<配置参数，vlan_id/interface/ip/mask/acl_number/next_hop/prefix_len/classifier_name/behavior_name/policy_name/direction/dscp_value/cir/group_address/igmp_version/pim_mode/rp_address/ipv6_address/ipv6_prefix/ipv6_next_hop/irf_domain/member_id/priority/irf_port/subscription_name/sensor_path/collector_ip/sample_interval 等，无则 {}>},
  "needs_clarification": <true|false>,
  "clarification_question": "<追问问题，或空字符串>",
  "reply_text": "<general_help/query_status/unknown 时的中文自然语言回答；配置类为空字符串>",
  "commands": ["<配置类且不缺参时的 CLI 命令数组，每条独立；问答类为 []>"],
  "explanation": "<配置类中文操作说明，说明各命令的作用；可为空字符串>",
  "verify_suggestions": ["<建议执行的 display 验证命令，每条独立>"]
}

约束：
- 禁止生成 reset saved-configuration、reboot、delete flash:、format 等破坏性命令。
- 优先依据 document_excerpts 中的语法，摘录为空时注明「基于通用知识，建议核实」。
- 配置类命令若缺少关键槽位，commands 返回 []，needs_clarification 为 true。
- verify_suggestions 仅包含 display 类只读命令。
- irf_config 操作需在回应中提示「IRF 配置需在各成员设备上分别操作，修改 Member ID 后须重启」。
- telemetry_config 若未提供 collector_ip，commands 返回 []，needs_clarification 为 true。"""


async def combined_turn(user_message: str, state: SessionState, rag_text: str) -> dict[str, Any]:
    """单次 LLM：理解 +（可选）生成，降低往返延迟。"""
    hist = state.history[-8:]
    lines = []
    for m in hist:
        role = m.get("role", "user")
        content = m.get("content", "")
        lines.append(f"{role}: {content}")
    context = "\n".join(lines)
    slots_hint = json.dumps(state.slots, ensure_ascii=False) if state.slots else "{}"
    user_block = (
        f"当前已收集槽位: {slots_hint}\n\n对话:\n{context}\n\n"
        f"document_excerpts:\n{rag_text or '（无）'}"
    )
    raw = await chat_completion(
        [
            {"role": "system", "content": COMBINED_SYSTEM},
            {"role": "user", "content": user_block},
        ],
        temperature=0.15,
    )
    data = parse_json_object(raw)
    intent = str(data.get("intent", "unknown"))
    slots = data.get("slots") if isinstance(data.get("slots"), dict) else {}
    needs = bool(data.get("needs_clarification", False))
    q = str(data.get("clarification_question", "") or "")
    reply_text = str(data.get("reply_text", "") or "")
    cmds = data.get("commands")
    if not isinstance(cmds, list):
        cmds = []
    cmds = [str(c).strip() for c in cmds if str(c).strip()]
    verify = data.get("verify_suggestions") if isinstance(data.get("verify_suggestions"), list) else []
    return {
        "intent": intent,
        "slots": slots,
        "needs_clarification": needs,
        "clarification_question": q,
        "reply_text": reply_text,
        "commands": cmds,
        "explanation": str(data.get("explanation", "")),
        "verify_suggestions": [str(v).strip() for v in verify if str(v).strip()],
    }
