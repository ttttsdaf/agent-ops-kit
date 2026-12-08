# 提示词设计与评估参考

## 模型与上下文

- 写 Agent 或 Skill 时，给出模型在执行时难以得知的事实，例如已有工具的能力、哪份资料才是权威来源、权限何时变化、哪些结果真正算完成。重要判断放在可见的正文，按条件链接篇幅较长的专业资料。正文留出选择行动方式的空间。失败后果重、操作要求一致，或实际失败指向缺少规格时，再明确步骤或判据。[Anthropic 上下文工程](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents) · [Agent Skills 编写实践](https://agentskills.io/skill-creation/best-practices#match-specificity-to-fragility)
- 显式区分指令、待加工资料、示例和工具结果。分段、标题或标签有助于标清边界。资料本身的文字不授予执行权限。若证据未被检索、存在冲突或需要工具校验，修取数、注入位置、工具契约或校验环节。继续改措辞无法补上缺失信息。[Anthropic 上下文工程](https://www.anthropic.com/research/effective-context-engineering-for-ai-agents)
- 模型、版本和载体改变时，用目标组合检验旧提示。例子适合说明难以单靠文字表达的格式、取舍或界限，须与规则一致。模板布局、示例数量和顺序都可在目标模型上测试。[OpenAI 推理模型指南](https://developers.openai.com/api/docs/guides/reasoning-best-practices#how-to-prompt-reasoning-models-effectively) · [Gemini 提示词设计](https://aistudio.google.com/docs/prompting-strategies#few-shot)
- 按需资料经常被漏读时，先改 Skill 描述或指向资料的那句说明，让它写清什么请求或迹象该读哪份资料。各用一个应读和无需读的输入，核对实际读取记录。调整入口仍不可靠时，将影响交付的必要信息放到正文。

## 固定产出和局部编辑

- 下游程序消费结果时，在输出契约里写清必需字段、类型、枚举、单位与输入输出对应关系，并定义缺项、不适用、无法判断、拒绝或截断怎么处理。目标接口支持结构化输出时可用其 schema 控制形状，并用程序检查业务语义。[OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs) · [Gemini Structured Outputs](https://aistudio.google.com/docs/structured-output#best-practices)
- 局部编辑可用 diff 核对哪些句子实际变化、剩余部分是否完整。模型迁移时保留原结构与措辞，针对发现的问题修订，再用同模型比较前后输出。

## 什么时候验证，如何读结果

- 先选能区分新旧做法的输入。用真实失败、普通输入、会触发的边界，以及需要保持的邻近任务。同一对照尽量固定模型、上下文、工具与参数。要判断**单条**规则是否有独立价值，只变该条及必要的等价衔接。高代价边界单独看，不与普通样本平均。[OpenAI 评估实践](https://developers.openai.com/api/docs/guides/evaluation-best-practices) · [Anthropic Agent Evals](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
- 按要判断的事实挑验收方式。解析、数量、逐字保留等用确定性检查，开放文本对照用户偏好及真实产物，必要时用人评或经人评校准的模型评审。Skill 的发现、实际加载与产出质量需要各自的证据。[Agent Skills 产出评估](https://agentskills.io/skill-creation/evaluating-skills) · [Agent Skills 触发评估](https://agentskills.io/skill-creation/optimizing-descriptions#testing-whether-a-description-triggers)
