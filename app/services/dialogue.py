import json
from typing import Any

from app.services.llm_client import chat_completion, parse_json_object
from app.services.session_store import SessionState


SYSTEM = """你是面向 H3C Comware V7 交换机运维的对话助手背后的「理解与填槽」模块。
根据用户最新一句与对话历史，输出严格 JSON（不要 markdown），字段：
- intent: 字符串，从以下选一：vlan_config, interface_ip, acl_config, route_static, query_status, general_help, unknown
- slots: 对象，提取到的参数，如 vlan_id, interface, ip, mask, acl_number, description 等，没有则 {}
- needs_clarification: 布尔，是否缺关键信息无法生成配置
- clarification_question: 字符串，若 needs_clarification 为 true 则向用户追问，否则 ""
- notes: 字符串，简短内部备注（可选）

意图说明：vlan_config 创建/删除 VLAN 或把端口加入 VLAN；interface_ip 配置接口 IP；acl_config 访问控制列表；route_static 静态路由；query_status 查看状态；general_help 一般网络概念问题。"""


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


COMMAND_SYSTEM = """你是 H3C Comware V7（S5130/S5500 等）CLI 专家。根据「用户意图与槽位」和「检索到的官方文档片段」，生成可执行的配置命令。
要求：
1. 只输出 JSON（不要 markdown），格式：{"commands":["命令行1","命令行2",...],"explanation":"给运维人员的中文说明","verify_suggestions":["用于验证的一条或多条 display 命令"]}
2. 命令使用 Comware V7 风格，进入系统视图用 system-view；每条命令单独字符串，不要拼接换行在同一条里用分号代替多条（应拆成多条）。
3. 若信息仍不足，commands 可为 []，explanation 说明缺什么。
4. 不要生成 reset、reboot、delete flash、格式化等高危操作，除非用户明确要求恢复出厂且你也应在 explanation 中警示。
5. 尽量引用检索片段中的语法；若无相关内容，基于通用 Comware 知识生成并注明不确定性。"""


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


COMBINED_SYSTEM = """你是 H3C Comware V7 交换机运维助手，在一次回复中完成「意图、填槽、命令或自然语言回答」。
根据对话历史、用户最新一句、以及 document_excerpts（检索到的文档片段），只输出 JSON（不要 markdown），字段：
- intent: vlan_config | interface_ip | acl_config | route_static | query_status | general_help | unknown
- slots: 对象，如 vlan_id, interface, ip, mask, acl_number 等，无则 {}
- needs_clarification: 布尔，缺关键信息无法生成配置时为 true
- clarification_question: 缺参追问，否则 ""
- reply_text: intent 为 general_help、query_status、unknown 时的中文直接回答；配置类可为 ""
- commands: 配置类且不缺参时的 CLI 命令字符串数组；每条一条命令，用 system-view；问答类为 []
- explanation: 配置类中文说明；可空
- verify_suggestions: 建议的 display 验证命令数组

规则：禁止随意 reboot、reset saved-configuration、delete flash；尽量贴合 document_excerpts；摘录为空时说明不确定性。"""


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
