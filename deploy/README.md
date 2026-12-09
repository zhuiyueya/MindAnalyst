# 运行个人版

前端在项目的 Vite 开发服务中访问，API 默认在 8000 端口。用 `python -m scripts.bootstrap_db` 初始化新库或升级已有 Alembic 库，再运行 `uvicorn src.api.main:app --host 127.0.0.1 --port 8000`。开发环境默认嵌入分析 Worker。

本地邮件使用 `docker compose --profile dev-mail up -d mailpit`。设置 SMTP_HOST=127.0.0.1、SMTP_PORT=1025、SMTP_STARTTLS=false、SESSION_SECURE=false。为 LOGIN_SECRET 生成至少 32 字节的随机值。访问 http://127.0.0.1:8025 查看本机发出的验证码。开发邮箱页面仅绑定本机。管理账户须同时配置 ADMIN_EMAIL 与随机 Base32 编码的 ADMIN_TOTP_SECRET，将密钥导入管理员验证器后，登录时展开「管理员验证」。

旧数据被迁至无登录身份的隔离归档。确认目标邮箱已经登录后，维护者可执行 `python -m scripts.archive_owner <已验证邮箱>`，一次性转移整套旧资料。该操作不自动为该账号授予管理权限。

## 部署

准备私有 pgvector PostgreSQL 和 S3 兼容存储，数据库迁移身份需要建表和启用 vector 扩展的权限。配置 DATABASE_URL、MINIO_ENDPOINT、MINIO_SECURE、MINIO_ACCESS_KEY、MINIO_SECRET_KEY、MINIO_BUCKET_NAME。MINIO_ENDPOINT 应为服务和授权浏览器都能到达的 TLS 对象域名，桶保持私有。网关为对象存储提供支持 Range 的访问端点。

生产配置另需 APP_ORIGINS（网页 HTTPS 源）、LOGIN_SECRET、SMTP_HOST、SMTP_PORT、SMTP_FROM、SMTP_STARTTLS=true、邮件服务需要的登录凭证、模型供应商和 ASR 凭证。设置 DAILY_IMPORT_LIMIT、DAILY_CHAT_LIMIT、PUBLIC_AUTHOR_MAX、VIDEO_MAX_SECONDS 及 COLLECTION_WORKERS。ASR、视频、报告实际依赖的服务商见 src/models/provider_models.yaml 和 src/core/config.py。准备可访问的 embedding 模型或模型缓存。生产密钥独立保管。

在项目根目录设置 APP_ENV_FILE 为生产配置文件绝对路径，再运行 `docker compose -f deploy/compose.yaml up --build -d`。Web 监听回环 8080，由站点 TLS 网关转发。API 与 Worker 使用独立进程，发布迁移成功后启动；检查 /health/ready 和 /health/live。配置网关登录频率限制与真实来源传递；只信任受控代理。默认上传上限变更时同步网关的 client_max_body_size。

上线前在目标环境验证 SMTP 到达率、模型调用及实际账单、媒体播放、备份恢复和配额，并填写数据保留期与投诉联系方式。本地验收不会将服务发布到公网。

上传按 UPLOAD_CHUNK_MB 分片，服务端按已提交的字节偏移恢复，超过 UPLOAD_EXPIRY_S 的暂存文件由 Worker 清理。API 与 Worker 必须共享 UPLOAD_SPOOL（示例 Compose 已配置）。刷新后在同一标签页重选原文件以续传。

运营后台按 UTC 日汇总实际模型调用与服务商返回的输入、输出 token。PLATFORM_DAILY_MODEL_CALLS 限制平台模型请求数，供应商侧设置货币预算；单次请求价格须按服务商价目核对。每日用户额度以导入作品数和问题数计。到「我的账户」提交反馈，管理员可以在后台回复。

首发数据清理支持删除资料与账号。用户需要先完成或取消未完成的上传。对象清理由运行中的 Worker 重试；数据库和对象备份需按部署方公布的保留策略轮换。旧版迁移前的无归属窗口缓存只保留于运维归档。

## GitHub 手动部署

推送到 main 或发起 PR 会运行 CI，检查前端构建和 Python 单元测试。在 GitHub 进入 **Actions → Deploy → Run workflow**，选择 main。版本可填三个整数（如 `1.2.3`）；留空时取最大的三段式 Git 标签，将末位加 1。首次默认 `0.0.1`。已发布版本不能覆盖。

发布先检查 SSH、Docker Compose 和服务器配置，随后运行 CI，在 GitHub 托管的 Linux runner 上构建 API 和 Web 镜像并上传 GHCR。服务器按不可变摘要拉取镜像，复用已有镜像层，然后运行迁移、API、后台任务和 Web。首次安装或运行环境大幅更新时，可勾选额外导出镜像，在 Actions 下载保留一天的 offline-images，核对 SHA256SUMS，再在服务器用 docker load 预载两份 OCI 归档。常规代码发布只下载变动的层。网页和就绪探针都通过后创建 `vX.Y.Z` Git 标签。构建或迁移失败可在 Actions 查看失败阶段，修复后重新运行。数据库迁移的回退需要与备份单独配合。

目标机使用专用 SSH 账号 `mind-deploy`，其公钥限制为 `restrict,command="/opt/mind-analyst/receive.sh"`。维护者将本目录的 `receive.sh`、`compose.yaml` 安装到该目录并设为 root 所有。服务器使用 Docker Engine（首次离线预载需要 containerd 镜像存储）和 Docker Compose v2。账号需要 Docker 权限、对 `/etc/mind-analyst/app.env` 的只读权限和对 `/var/lib/mind-analyst-deploy` 的写权限。该目录的 `current` 指向最近成功部署的版本记录，包含 Git 提交和两个镜像摘要。更新主机端部署脚本或 Compose 拓扑时，需要同步这两个文件。

在仓库的 `production` Environment 中只允许 main 分支，设置三个 Secrets：`DEPLOY_HOST`（主机名或 IP）、`DEPLOY_KEY`（该账号专用的私钥）、`DEPLOY_KNOWN_HOSTS`（已核对的服务器主机公钥记录）。镜像仓库的读写凭据由 Actions 按作业临时签发。生产应用配置直接保存在服务器上。
