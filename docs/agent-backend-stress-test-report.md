# PythonAgent 后端功能与高压联调测试报告

测试日期：2026-08-21  
测试环境：Windows 本地宿主机 + Docker MongoDB/OpenSandbox + 本地 MCP/Web/Frontend + 已启动的 Java ERP（8080）

## 1. 结论摘要

本轮已完成后端 Agent 源码审查、真实模型调用、MCP 调用、同步/异步子 Agent、MongoDB 记忆、JWT 多用户隔离、沙箱过期恢复、订单人工中断、并发请求、技能执行和前端构建测试。

核心链路当前可运行：

- 用户注册、登录、JWT 校验和前后端身份传递正常。
- 每个用户拥有独立沙箱；MongoDB 保存绑定；沙箱过期或运行中被删除后会自动重建并回写新 ID。
- ERP MCP 的供应商、零件、库存和订单查询工具能够加载并调用。
- 订单子 Agent 能进入“信息补充 → 最终审批 → 批准/拒绝”流程。中断是预期安全机制，不计为缺陷。
- 异步采购分析 Agent 能启动后台任务、查询状态、调用 ERP/图表 MCP 并返回最终分析。
- MongoDB checkpoint、用户长期记忆和展示消息均能跨会话持久化，并按用户隔离。
- 项目测试结果为 `7 passed, 3 skipped`；前端生产构建成功。

本轮共修复 17 类功能或可靠性问题。仍有 4 项非阻断风险，见第 6 节。

## 2. 从源码确认的功能清单

| 维度 | 应实现的功能 | 主要实现位置 | 实测状态 |
|---|---|---|---|
| 身份认证 | MongoDB 用户、注册/登录、JWT、当前用户解析 | `src/api_view/auth_service.py`、`api/auth.py` | 通过 |
| 会话隔离 | thread 所有权校验，禁止跨用户读取/恢复/删除 | `src/api_view/agent_loader.py`、`api/chat.py`、`api/history.py` | 通过 |
| 流式对话 | SSE token、工具参数、工具结果、中断、done/error | `src/api_view/api/chat.py` | 通过 |
| 主 Agent | 读取偏好、协调订单与分析子 Agent、工具限流和摘要 | `src/agent/graphs/main_agent.py`、`memory/prompts.py` | 通过 |
| 订单子 Agent | 创建、修改、查询；缺字段时中断；写入前人工审批 | `subagents/configs/procurement_order.yaml`、`tools/hitl_tools.py` | 通过（拒绝分支实测） |
| 异步分析 Agent | 后台启动、状态查询、更新、取消、结果收集 | `src/agent/graphs/async_analyst.py`、Agent Protocol 2024 | 启动/运行/结果通过 |
| ERP MCP | 供应商、零件、库存预警、订单工具 | `src/mcp_server/tools/` | 8 个工具加载，读操作通过 |
| 图表 MCP | ModelScope 图表/地图/表格工具 | `tools/mcp_client.py`、`chart_generator.py` | 27 个工具加载，异步任务生成图表通过 |
| 外部搜索 | 智谱搜狗 Web Search | `src/agent/tools/web_search.py` | 通过 |
| Skills | 本地技能播种、按 Agent 分配、执行、持久化恢复 | `src/skills/`、`assign_skill.py`、相关 middleware | 通过 |
| 用户记忆 | 偏好文件、近期供应商/查询自动更新 | `AGENTS.md`、`memory_update.py`、MongoDB Store | 跨会话与用户隔离通过 |
| 对话持久化 | LangGraph checkpoint、HITL 状态、完整展示消息 | MongoDBSaver、`session_display_messages` | 通过 |
| 用户沙箱 | 预热、新用户认领、老用户重连、过期重建、热替换 | `sandbox_manager.py`、`sandbox_proxy.py` | 通过 |
| 沙箱保护 | 请求前健康检查、自动恢复、连续错误熔断 | `sandbox_health.py`、`sandbox_breaker.py` | 故障注入通过 |
| 文件能力 | 沙箱读写、分析脚本执行、文件下载 | DeepAgents filesystem、`download_sandbox_file.py` | 用户及异步报告下载均通过 |
| 前端 | 登录态、JWT 请求、SSE、工具面板、中断 UI、历史会话 | `frontend/src/` | 构建和 API 联调通过 |

## 3. 实际测试记录

### 3.1 服务与依赖

- Docker MongoDB：`27017`，健康。
- Docker OpenSandbox：宿主机 `8100` → 容器 `8090`，健康。
- MCP：`127.0.0.1:8000/mcp`，正常加载 8 个 ERP 工具。
- Agent Protocol：`127.0.0.1:2024`，已升级到 `langgraph-api 0.12.7`。
- Web API：`127.0.0.1:8090`，健康检查通过。
- Frontend：`127.0.0.1:3000`，Vite 启动成功。
- Java ERP：`127.0.0.1:8080`，仅作为 MCP 实际数据源使用，未修改其代码。

### 3.2 自动测试与构建

```text
pytest: 7 passed, 3 skipped, 2 warnings
frontend: 305 modules transformed, production build success
python compileall: success
```

3 个跳过项均为会修改 ERP 数据的写操作测试，需要显式设置 `RUN_ERP_WRITE_TESTS=1` 才运行；本轮订单写路径使用真实 HITL 的拒绝分支验证，避免制造测试订单。

### 3.3 认证和多用户隔离

| 用例 | 结果 |
|---|---|
| 无 JWT 访问 `/auth/me` | 401 |
| 伪造 JWT | 401 |
| 注册两个用户 | 201 |
| 重复用户名 | 409 |
| JWT 用户信息与 MongoDB ID 一致 | 通过 |
| 用户 B 读取用户 A thread | 404 |
| 同一用户两个会话 + 不同用户一个会话并发 | 三条均完成 |
| 两用户沙箱 ID | 不同 |

### 3.4 订单安全中断

输入：“创建采购订单，零件 ID=1，数量=10”。

1. 主 Agent 立即委派 `procurement-order`，不再自行普通文本追问。
2. 子 Agent 识别缺少 `unitPrice`，触发 `order_info_supplement`。
3. 补充“单价 12.5 元”后触发 `hitl_approval`，请求参数为一项 `partId=1, quantity=10, unitPrice=12.5`。
4. 审批选择 reject，Agent 明确返回未创建。
5. ERP `/orders/search-details` 前后均为 527 条，确认没有写入。

结论：中断机制本身完全正常，并且达到了防止误操作的目的。

### 3.5 异步采购分析

真实任务：“查询当前库存预警，统计数量并给出采购建议”。

- `start_async_task` 返回 task ID。
- 两次运行中查询返回 `running`，没有阻塞主对话。
- 后台实际加载 ERP MCP、ModelScope 图表 MCP 和采购分析 skills。
- 约 117 秒后状态为 `success`。
- 结果识别 18 项库存预警，给出约 20.7 万元补货估算和分级建议，并生成条形图/Markdown 报告。

### 3.6 记忆与持久化

- 用户 A 在会话 1 设置“表格/CNY/中文”。
- 用户 A 在全新会话 2 能准确读回上述偏好。
- MongoDB 路径为 `/{user_id}/preferences.md`，namespace 为 `(user_id,)`。
- 用户 A、B 拥有不同 namespace 和独立内容。
- 近期 ERP 查询由 MemoryUpdateMiddleware 自动写入，没有再向 SSE 泄漏内部 JSON。

### 3.7 沙箱过期和故障注入

执行了两类真实故障：

1. MongoDB 中写入不存在的 sandbox UUID，再发送该用户第一条消息：旧 ID 自动替换为新 ID，请求成功。
2. 用户沙箱已进入进程缓存后，调用 OpenSandbox `kill()` 模拟运行中到期，再发送消息：后端主动识别非零健康检查结果，创建替代沙箱、回写 MongoDB，SSE 正常 done 且无 error。

最终实测替换示例：

```text
e7a1c947-4eb4-48c1-9bb4-987cafd962e3
→ 9b473eb2-4676-4f31-8339-6cc0f45497a0
```

连续两条沙箱错误的熔断单元测试返回 `jump_to=end` 和明确提示，避免无限恢复循环。

冷重建耗时约 4 分钟，主要消耗在沙箱创建及 Python 包安装。日志中 pandas 第一次安装失败、第二次成功，证明新增重试生效。

### 3.8 Skills 与异常处理

- 用户 skill 的 MongoDB 内容为 list 时能够正确拼接为文本并恢复到新沙箱。
- Web scraper skill 能访问 `host.docker.internal:8080`，成功生成约 10.5 KB 文件。
- 无效 URL 不再“退出码 0 + 错误字符串”，现在抛出异常并返回非零退出码。
- 用户沙箱中 numpy、pandas、matplotlib、requests、BeautifulSoup、lxml、markdownify 可导入。
- ModelScope MCP 不可用时仅降级图表能力，ERP 5 个分析工具和 3 个订单工具仍可加载。
- `web_search` 实际返回 2026 年铜价搜索结果。

## 4. 本轮修复内容

1. 新增并接入异步采购分析 Agent Protocol graph。
2. `start_web.py` 自动启动/等待/停止 Agent Protocol、Web API 和前端，并关闭 Web reload，避免源码变化中断 SSE。
3. 增加 Agent Protocol、MongoDB checkpoint、异步测试依赖并刷新 `uv.lock`/`requirements.txt`。
4. 升级 EOL 的 `langgraph-api 0.10.3` 到 `0.12.7`，同步升级 PyJWT 兼容版本。
5. MCP Server 脚本可直接从项目根目录启动，不再依赖手工设置 PYTHONPATH。
6. 修复供应商查询使用未定义 `request_params`。
7. 修复内部记忆提取模型 JSON 泄漏到用户 SSE。
8. 修复订单意图未稳定委派、主 Agent 自行追问的问题。
9. 修正订单提示词错误要求不存在的供应商字段。
10. 修复持久化 skill 内容为 list 时恢复失败。
11. 修复 Web scraper HTTP 失败仍返回成功退出码。
12. 修复老用户在重启后可能误认领预热沙箱并覆盖原绑定。
13. 修复过期 sandbox ID 回退创建后未可靠保存替代 ID，以及缓存健康检查忽略 `exit_code`。
14. 修复使用不存在的 `SandboxSync.delete` 导致旧沙箱无法回收，改为实例 `kill()`；依赖安装增加三次重试。
15. Web 应用关闭时释放 AgentLoader、MongoDB 和沙箱管理器本地资源。
16. 修复重复 PermissionError 分支及模型 `extra_body` 弃用参数警告。
17. 将异步分析从全局沙箱迁移到签名绑定的用户私有沙箱，并按 task_id 隔离报告目录、续期 TTL、打通下载。

## 5. 性能与压力观察

- 同一用户并发请求由 per-user lock 串行化沙箱生命周期，未创建重复用户沙箱；Agent 推理阶段仍可并发。
- 不同用户并发请求获得不同沙箱。
- 已有健康沙箱的简单请求通常为数秒到数十秒，主要受模型响应影响。
- 新沙箱冷创建约 1～4 分钟；镜像源波动会显著放大首条消息延迟。
- 异步 Agent Protocol 当前开发运行时只有 1 个后台 worker，多任务会排队，不是真正的高并行执行。
- 前端产物主 JS 为 1,127.70 kB（gzip 394.82 kB），Vite 给出超过 500 kB 的拆包建议，不影响功能。

## 6. 尚未消除的风险与建议

### 6.1 高优先级：异步任务运行时是开发版内存服务

`langgraph dev` 明确是开发/测试运行时。服务重启后，异步任务 thread/run 状态不能作为生产级持久化保证；当前仅主 Agent 自己的 task 元数据通过 MongoDB checkpoint 保存。

建议生产部署改用持久化 Agent Protocol 服务，并配置至少 2 个 worker、运行队列和鉴权。当前本地联调可继续使用现有方式。

### 6.2 已解决：异步分析文件的用户隔离与下载

主 Agent 现在会为每个异步任务生成包含 `user_id + sandbox_id + task_id` 的短时签名声明。Agent Protocol 验签后连接该用户的私有沙箱，并将文件限制到 `/analysis/tasks/{task_id}/`。无签名或 task_id 不匹配的直接调用会失败。

双用户实测确认：A、B 的报告分别只存在于自己的沙箱，双方都无法看到对方任务路径；主 Agent 可使用原有 `download_sandbox_file` 下载异步报告。异步任务开始时还会把用户沙箱 TTL 延长两小时，避免合法分析过程中到期。

### 6.3 已解决：沙箱现场安装导致的冷启动耗时

新增 `erp-openclaw-sandbox:v1` 项目镜像，基于官方 Code Interpreter 镜像预制
Python 3.11 venv、7 个固定版本依赖以及分析目录。新沙箱只执行一次 30 秒上限的
marker/import 完整性检查，不再联网安装；环境损坏时默认快速失败，只有显式设置
`SANDBOX_RUNTIME_INSTALL_FALLBACK=true` 才允许开发模式现场安装。

真实 OpenSandbox 测试中，创建容器、同步 16 个 skill 文件、检查依赖的总耗时约
22.4 秒，随后成功使用 pandas/matplotlib 生成 CSV 和 PNG。Compose 已加入一次性
镜像构建任务，`docker compose up -d --build` 会确保镜像存在；后台仍保留一个
预热沙箱，因此首个新用户正常情况下无需承担这段创建时间。

### 6.4 低优先级：MongoDB Store 无语义搜索

`MongoDBStore.search(query=...)` 目前只做 namespace/filter 精确筛选并忽略 query。当前偏好与 skill 都按确定路径访问，所以核心功能不受影响；以后若启用 LangGraph 语义记忆，需要接入 MongoDB Atlas Vector Search 或独立向量库。

### 6.5 低优先级：测试/构建告警

- MCP adapter 提示旧 client API 弃用，后续可迁移到 `streamable_http_client`。
- 前端需要按路由或组件动态拆包。
- `.venv` 曾残留旧版本 watchfiles/websockets 的无 RECORD 元数据目录；当前实际导入版本分别为 1.2.0/16.1.1，不影响运行，但重建 `.venv` 可彻底清除 uv 警告。

## 7. 推荐的下一步

1. 将 Agent Protocol 从 `langgraph dev` 替换为生产持久化部署。
2. 补充专用自动化测试：沙箱 ID 过期、运行中 kill、订单 approve 后真实写入及回滚清理。
3. 生产部署时把项目沙箱镜像推送到私有仓库，并固定 OpenSandbox Server 版本。

## 8. 当前运行状态

报告生成时，Docker MongoDB/OpenSandbox、MCP、Agent Protocol、Web API 和前端均已启动，可直接继续手工测试：

- 前端：`http://127.0.0.1:3000`
- Web API 文档：`http://127.0.0.1:8090/docs`
- Agent Protocol 文档：`http://127.0.0.1:2024/docs`
