# OpenSandbox + MongoDB 本地部署（docker/ 目录）

本目录用于在**本机 Docker** 启动 OpenSandbox 沙箱服务端和 Agent 所需的 MongoDB。
MongoDB 用于保存 LangGraph checkpoint、会话展示消息，以及用户偏好和已分配技能等 Agent Store 数据。

## 快速开始

```bash
# 启动（首次会构建项目专用沙箱镜像）
docker compose up -d --build

# 查看服务状态
docker compose ps

# OpenSandbox 健康检查
curl http://127.0.0.1:8100/health    # -> {"status":"healthy"}

# MongoDB 健康检查
docker compose exec mongodb mongosh --quiet -u root -p 123456 --authenticationDatabase admin --eval "db.adminCommand('ping')"

# 可选：预拉基础镜像，加快首次构建
docker pull sandbox-registry.cn-zhangjiakou.cr.aliyuncs.com/opensandbox/code-interpreter:v1.0.2
```

## 常用命令

| 命令 | 作用 |
|---|---|
| `docker compose up -d --build` | 构建项目沙箱镜像并启动服务端 |
| `docker compose build sandbox-image` | 仅重新构建项目沙箱镜像 |
| `docker compose down` | 停止服务端（命名卷数据保留） |
| `docker compose logs -f opensandbox-server mongodb` | 查看服务日志 |
| `docker compose restart` | 修改配置后重启 |
| `docker compose down -v` | 停止并删除命名卷（会删除本地 MongoDB 数据） |

## 文件说明

- `docker-compose.yml`：服务编排（MongoDB、OpenSandbox、端口、配置注入、数据卷）
- `opensandbox.toml`：服务端配置（改后 `docker compose restart` 生效）
- `sandbox-image/Dockerfile`：基于 OpenSandbox Code Interpreter 构建项目专用镜像
- `sandbox-image/requirements-sandbox.txt`：沙箱内预装且固定版本的 Python 依赖

项目镜像名默认为 `erp-openclaw-sandbox:v1`。Agent 创建新沙箱时只执行依赖
import 检查，不再现场创建 venv 和下载依赖。修改依赖后需要重新执行：

```bash
docker compose build sandbox-image
```

生产服务器可以将该镜像推送到私有仓库，并通过宿主机环境变量
`SANDBOX_IMAGE=<registry>/erp-openclaw-sandbox:v1` 指定镜像。只有开发排障时才建议
临时设置 `SANDBOX_RUNTIME_INSTALL_FALLBACK=true`，允许预构建环境损坏时现场安装。

## MongoDB 连接信息

Agent 进程在宿主机运行时使用：

```text
mongodb://root:123456@127.0.0.1:27017/?authSource=admin
```

数据库名为 `langchain_db`，MongoDB 数据保存在 Docker 命名卷 `mongodb-data` 中。
Agent Store 使用 `store_items` 集合，checkpoint 使用 `checkpoints` 集合，前端展示消息使用 `session_display_messages` 集合，用户与 OpenSandbox 的映射使用 `sandbox_registry` 集合。
首次启动时 MongoDB 会自动创建 root 管理员账号；如果已经存在同名数据卷，修改账号密码不会重置已有数据库。

## 客户端

服务端地址默认 `http://127.0.0.1:8100`（8090 由 Web API 使用）。连远程服务器时设置环境变量：
`OPENSANDBOX_SERVER_URL=http://<服务器IP>:8100`

## 详细文档

完整的部署过程、客户端集成、DeepAgents 后端适配、验证清单与排障，见
`src/agent/sandbox_demo/OpenSandbox部署文档.md`
