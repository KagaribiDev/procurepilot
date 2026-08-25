# 为 procurepilot 贡献代码

感谢你参与 procurepilot。提交改动前，请先阅读 [README.md](../README.md) 了解系统架构、服务依赖和本地启动顺序，并阅读 [SECURITY.md](SECURITY.md) 了解安全报告方式。

## 开发环境

1. 安装 Python 3.11+、Node.js 18+、Docker Compose v2 和项目所需的外部 Java ERP/MySQL 服务。
2. 复制环境变量模板，并填写本地凭据：

   ```bash
   cp .env.example .env
   ```

   Windows PowerShell 可使用：

   ```powershell
   Copy-Item .env.example .env
   ```

3. 安装 Python 与前端依赖：

   ```bash
   uv sync
   cd frontend
   npm install
   ```

4. 按 README 的“快速启动”章节启动 MongoDB、OpenSandbox、Java ERP、FastMCP、Agent Protocol、FastAPI 和前端。

## 分支与提交

- 从最新默认分支创建短生命周期分支，例如 `feature/task-panel`、`fix/sandbox-reconnect` 或 `docs/security-guide`。
- 每个提交只处理一个清晰主题，提交信息使用祈使句并说明影响范围。
- 不要提交 `.env`、真实凭据、用户数据、运行日志、数据库文件、沙箱产物、虚拟环境或前端构建目录。
- 不要混入与当前改动无关的格式化或依赖升级。

## 验证改动

根据改动范围至少执行以下检查：

```bash
python -m compileall -q src scripts start_web.py
pytest -q
ruff check src tests scripts start_web.py

cd frontend
npm run build
npm audit
```

涉及 MCP、SSE、认证、多用户隔离、异步任务或沙箱生命周期的改动，应补充相应集成测试。测试必须使用独立的 `qa_*` 数据，并在成功或失败后都完成清理。

ERP 写测试默认必须关闭。只有在确认连接的是可重置的隔离测试数据库时，才可以显式设置：

```bash
RUN_ERP_WRITE_TESTS=1 pytest -q src/test/test_all_tools.py -m integration
```

## Pull Request 清单

提交 Pull Request 前请确认：

- 改动目标、设计取舍和验证方式已经写入描述；
- 新增配置同步更新了 `.env.example` 和 README；
- 新增 API、事件或数据结构包含兼容性说明；
- 不包含密钥、个人数据、测试残留或生成文件；
- 自动化测试和前端生产构建通过；
- 安全敏感改动已经考虑认证、授权、用户隔离、输入验证、输出清洗和日志脱敏；
- 用户可见行为变化附有截图或简短操作说明。

安全漏洞不要通过公开 Pull Request 首次披露，请遵循 [SECURITY.md](SECURITY.md)。
