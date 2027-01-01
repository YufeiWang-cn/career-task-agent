"""桌面应用的可选运行参数。只改变模型请求和预算，不改变授权。"""

from dataclasses import dataclass, field, fields, replace

from .i18n import tr
from .config import DEFAULT_MAX_AGENT_STEPS, Settings

LIMITS = (
    ("max_agent_steps", "每轮最多执行步数", 1, 100),
    ("max_model_calls_per_turn", "每轮最多调用模型次数", 1, 100),
    ("max_output_tokens", "单次输出上限（Token）", 256, 8192),
)
MAX_INSTRUCTIONS = 2000


@dataclass(frozen=True)
class DeveloperConfig:
    enabled: bool = False
    tool_mode: str = "all"
    max_agent_steps: int = DEFAULT_MAX_AGENT_STEPS
    max_model_calls_per_turn: int = 20
    max_output_tokens: int = 4096
    instructions: str = field(default="", repr=False)

    def __post_init__(self) -> None:
        if type(self.enabled) is not bool or self.tool_mode not in ("all", "search"):
            raise ValueError(tr("开发者模式或工具加载方式无效。"))
        for key, title, low, high in LIMITS:
            value = getattr(self, key)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(tr("{0}请填写 {1} 至 {2} 之间的整数。", tr(title), low, high))
        if not isinstance(self.instructions, str) or len(self.instructions) > MAX_INSTRUCTIONS:
            raise ValueError(tr("自定义指令不能超过 {0} 个字符。", MAX_INSTRUCTIONS))
        if "\x00" in self.instructions:
            raise ValueError(tr("自定义指令含无效字符。"))
        self.instructions.encode("utf-8")

    @classmethod
    def from_json(cls, data: object) -> "DeveloperConfig":
        if not isinstance(data, dict) or set(data).difference(f.name for f in fields(cls)):
            raise ValueError(tr("开发者配置字段无效。"))
        config = cls(**data)
        return config if config.enabled else cls()

    def apply(self, settings: Settings) -> Settings:
        if not self.enabled:
            return settings
        return replace(
            settings, tool_mode=self.tool_mode, max_agent_steps=self.max_agent_steps,
            max_model_calls_per_turn=self.max_model_calls_per_turn,
            max_output_tokens=self.max_output_tokens,
            developer_instructions=self.instructions.strip(),
        )
