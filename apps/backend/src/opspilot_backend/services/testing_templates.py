"""游戏功能测试模板。

模板只是需求与用例的起点，不包含自动化脚本；应用后生成的任务与用例都是
草稿，仍需人工审核。这样可以避免“套模板即通过”的假象。
"""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from opspilot_backend.domain.errors import BadRequestError
from opspilot_backend.schemas.testing import (
    TemplateApplyRead,
    TestCaseCreate,
    TestTaskCreate,
)
from opspilot_backend.services.testing import (
    TestCaseService,
    TestProjectService,
    TestTaskService,
)

_TEMPLATES: list[dict] = [
    {
        "key": "game_login",
        "name": "登录与账号",
        "description": "覆盖账号登录、重复登录与异常退出后的会话恢复。",
        "project_type": "game",
        "task_type": "game",
        "requirement_text": (
            "玩家可以使用账号或第三方渠道登录；重复登录需要挤下线提示；"
            "异常退出后重新进入应恢复到最近的安全场景。"
        ),
        "cases": [
            {
                "title": "账号密码登录进入主城",
                "case_type": "gameplay",
                "priority": "P0",
                "steps": [
                    {
                        "action": "输入有效账号密码并点击登录",
                        "expected_result": "进入主城，角色信息加载完成",
                    }
                ],
                "tags": ["登录", "主流程"],
            },
            {
                "title": "同账号重复登录触发挤下线",
                "case_type": "exception",
                "priority": "P1",
                "steps": [
                    {
                        "action": "在设备 A 登录后，用同一账号在设备 B 登录",
                        "expected_result": "设备 A 收到下线提示，设备 B 正常进入",
                    }
                ],
                "tags": ["登录", "多端"],
            },
            {
                "title": "战斗中断网重连恢复",
                "case_type": "network",
                "priority": "P1",
                "steps": [
                    {
                        "action": "进入战斗后断开网络 10 秒再恢复",
                        "expected_result": "客户端重连成功，战斗状态与服务端一致",
                    }
                ],
                "tags": ["登录", "断网"],
            },
        ],
    },
    {
        "key": "game_inventory",
        "name": "背包与道具",
        "description": "覆盖道具获得、使用、堆叠上限与容量不足。",
        "project_type": "game",
        "task_type": "game",
        "requirement_text": "背包最多 200 格；同类道具可堆叠至 999；满格时拾取需要提示。",
        "cases": [
            {
                "title": "拾取道具进入背包",
                "case_type": "gameplay",
                "priority": "P0",
                "steps": [
                    {
                        "action": "击杀怪物并拾取掉落物",
                        "expected_result": "背包出现对应道具，数量正确",
                    }
                ],
                "tags": ["背包", "道具"],
            },
            {
                "title": "堆叠达到上限后新占一格",
                "case_type": "boundary",
                "priority": "P1",
                "steps": [
                    {
                        "action": "将同类道具堆叠到 999 后再拾取一个",
                        "expected_result": "新道具占用下一格，原堆叠保持 999",
                    }
                ],
                "tags": ["背包", "边界"],
            },
            {
                "title": "背包满格拾取提示",
                "case_type": "exception",
                "priority": "P1",
                "steps": [
                    {
                        "action": "填满 200 格后拾取道具",
                        "expected_result": "提示背包已满，道具不丢失",
                    }
                ],
                "tags": ["背包", "异常"],
            },
        ],
    },
    {
        "key": "game_shop",
        "name": "商城与购买",
        "description": "覆盖货币扣减、余额不足、重复点击与发货一致性。",
        "project_type": "game",
        "task_type": "game",
        "requirement_text": (
            "购买成功后扣减货币并发放道具；余额不足不得扣款；"
            "重复点击只能成功一次。"
        ),
        "cases": [
            {
                "title": "钻石购买礼包成功",
                "case_type": "gameplay",
                "priority": "P0",
                "steps": [
                    {
                        "action": "选择礼包并确认购买",
                        "expected_result": "钻石按价格扣减，礼包进入背包",
                    }
                ],
                "tags": ["商城", "支付"],
            },
            {
                "title": "余额不足购买失败",
                "case_type": "exception",
                "priority": "P0",
                "steps": [
                    {
                        "action": "钻石不足时点击购买",
                        "expected_result": "提示余额不足，不扣款不发货",
                    }
                ],
                "tags": ["商城", "异常"],
            },
            {
                "title": "快速重复点击只成功一次",
                "case_type": "boundary",
                "priority": "P1",
                "steps": [
                    {
                        "action": "连续点击购买按钮 5 次",
                        "expected_result": "仅生成一笔订单，只扣一次款",
                    }
                ],
                "tags": ["商城", "幂等"],
            },
        ],
    },
    {
        "key": "game_battle_settlement",
        "name": "战斗结算",
        "description": "覆盖胜利、失败、掉线与结算奖励一致性。",
        "project_type": "game",
        "task_type": "game",
        "requirement_text": (
            "战斗结束后按结果发放金币、经验与掉落；"
            "掉线重连后结算结果不得重复发放。"
        ),
        "cases": [
            {
                "title": "胜利结算奖励正确",
                "case_type": "gameplay",
                "priority": "P0",
                "steps": [
                    {
                        "action": "完成一场胜利战斗",
                        "expected_result": "金币、经验与掉落与关卡配置一致",
                    }
                ],
                "tags": ["战斗", "结算"],
            },
            {
                "title": "失败结算不发胜利奖励",
                "case_type": "exception",
                "priority": "P0",
                "steps": [
                    {
                        "action": "战斗失败后查看结算",
                        "expected_result": "仅发放失败奖励，不发放胜利奖励",
                    }
                ],
                "tags": ["战斗", "结算"],
            },
            {
                "title": "结算前掉线重连不重复发奖",
                "case_type": "network",
                "priority": "P1",
                "steps": [
                    {
                        "action": "战斗结束瞬间断网，重连后进入结算",
                        "expected_result": "奖励只发放一次",
                    }
                ],
                "tags": ["战斗", "断网"],
            },
        ],
    },
    {
        "key": "game_matchmaking",
        "name": "匹配与组队",
        "description": "覆盖单人匹配、队伍匹配、取消匹配与超时。",
        "project_type": "game",
        "task_type": "game",
        "requirement_text": "玩家可单人或多人在线匹配；取消匹配需立即停止；超时 3 分钟给出提示。",
        "cases": [
            {
                "title": "单人匹配进入对局",
                "case_type": "gameplay",
                "priority": "P0",
                "steps": [
                    {"action": "点击开始匹配并等待", "expected_result": "匹配成功后进入对局"}
                ],
                "tags": ["匹配", "主流程"],
            },
            {
                "title": "取消匹配后不再进入对局",
                "case_type": "exception",
                "priority": "P1",
                "steps": [
                    {"action": "匹配中点击取消", "expected_result": "匹配停止，不再弹出对局确认"}
                ],
                "tags": ["匹配", "取消"],
            },
            {
                "title": "匹配超时提示",
                "case_type": "boundary",
                "priority": "P2",
                "steps": [
                    {
                        "action": "在无人匹配时段等待 3 分钟",
                        "expected_result": "提示匹配超时，可重新匹配",
                    }
                ],
                "tags": ["匹配", "超时"],
            },
        ],
    },
]


class TestTemplateService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.projects = TestProjectService(session)
        self.tasks = TestTaskService(session)
        self.cases = TestCaseService(session)

    def list_templates(self, project_type: str | None = None) -> list[dict]:
        source = (
            [item for item in _TEMPLATES if item["project_type"] == project_type]
            if project_type
            else list(_TEMPLATES)
        )
        # API 响应的步骤模型要求 step_number；模板源数据只关心顺序，在这里补号。
        normalized: list[dict] = []
        for item in source:
            copy = dict(item)
            copy["cases"] = [
                {
                    **case,
                    "steps": [
                        {**step, "step_number": index + 1}
                        for index, step in enumerate(case["steps"])
                    ],
                }
                for case in item["cases"]
            ]
            normalized.append(copy)
        return normalized

    def get_template(self, key: str) -> dict:
        for item in _TEMPLATES:
            if item["key"] == key:
                return item
        raise BadRequestError(f"测试模板 '{key}' 不存在。")

    async def apply(self, project_id: uuid.UUID, template_key: str) -> TemplateApplyRead:
        project = await self.projects.get_project(project_id)
        if project.status == "archived":
            raise BadRequestError("已归档的测试项目不能应用模板。")
        template = self.get_template(template_key)
        task = await self.tasks.create_task(
            TestTaskCreate(
                project_id=project_id,
                title=template["name"],
                requirement_text=template["requirement_text"],
                task_type=template["task_type"],
                priority="P1",
            )
        )
        created = 0
        for item in template["cases"]:
            await self.cases.create_case(
                TestCaseCreate(
                    project_id=project_id,
                    task_id=task.id,
                    title=item["title"],
                    case_type=item["case_type"],
                    priority=item["priority"],
                    steps=[
                        {**step, "step_number": index + 1}
                        for index, step in enumerate(item["steps"])
                    ],
                    tags=item["tags"],
                )
            )
            created += 1
        return TemplateApplyRead(task=task, case_count=created)
