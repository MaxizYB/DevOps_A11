# 平台 API

正式 Gateway 仍使用既有 `e11e12-1` wire 版本。`POST /v1/jobs` 请求只有 `idempotency_key` 与 `input`，input 的 `mode` 固定 `e12`，包含服务端 `/course/data/` 下的仓库及候选路径、不同的完整 base/target SHA、可选 project_profile、预期输出、正有限构建时限（不超过 600 秒）。cjson 还需独立失败候选路径。历史请求模式 `e11-a/e11-b` 只供离线参考，不是正式网关模式。

接口：`GET /health`、`POST /v1/jobs`（202）、`GET /v1/jobs/{id}`、`GET /v1/jobs/{id}/artifacts`、`GET /v1/jobs/{id}/files/{path}`、`GET /metrics`。同键同输入复用，冲突 409。业务失败返回状态而非成功产物；失败日志保留在服务端。成功任务公开五阶段、补丁和 environment 共七项，客户端下载时校验字节数和 SHA256。内部 `POST /v1/run` 由网关调用，不提供公网入口。

`contracts/public/` 和 `contracts/internal/` 描述产品协议。运行时由 `common/contracts.py`、Gateway、角色处理器和客户端实现业务一致性验证；JSON Schema 是结构契约，并非所有互字段与存储校验的替代。历史 E2 与编排契约见 `docs/course/contracts/`。

## v1 任务状态中的 `trace_id`

`POST /v1/jobs` 和 `GET /v1/jobs/{job_id}` 的任务状态响应已将 `trace_id` 标记为弃用（`deprecated: true`）。它在 v1 中仍为必填字段，同一任务首次提交、同键同输入重试和后续查询都会返回同一个值。

新客户端查进度只需保存提交响应中的 `job_id`，再用它调用 `GET /v1/jobs/{job_id}`。需要核对执行证据的 v1 客户端仍可用 `trace_id` 比对状态、产物清单和阶段报告。此次标记仅适用于公开的任务状态响应。若将来移除该响应字段，会另发新版契约，给现有客户端留出迁移期。

## 已验证的项目环境（#62）

客户端仍向 `POST /v1/jobs` 提交仓库、提交范围、候选 Dockerfile 和预期输出。环境由服务端构建并验证。内部协议随本次平台镜像整体升级。

| 内部调用 | 交接内容 |
|---|---|
| DRAFT → Gateway | 成功响应新增顶层 `image_id`，值与 `result.verification.image_id` 相同。格式为 `sha256:` 加 64 位小写十六进制。 |
| Gateway → BuildChecker | 两次全量和最终复检的 `POST /v1/run` 均携带 `project`、`out`、`job_id`、`trace_id`、`project_profile` 和必填的 `image_id`。基线和目标使用各自的源码目录。 |
| Gateway → EChecker / MDFixer | 原增量图、报告、补丁校验等字段继续生效，增加同一个必填 `image_id`。 |
| 阶段服务 → DRAFT 执行入口 | 内网 `POST /v1/execute/{role}` 接受本轮已登记的任务、镜像和固定阶段目录。DRAFT 代为创建容器，返回角色结果和 `execution`，其中实际 `image_id` 来自 Docker 容器检查。 |

成功任务的 `environment.json` 保留服务镜像标签 `roles`、DRAFT 项目镜像列表和交接布尔值，增加 `executions`。其中五条记录分别是基线全量、目标全量、增量、修复验证、最终复检，可以逐条核对镜像 ID、容器 ID 和任务身份。旧报告中 `false` 仍是当时的实测结论。缺失镜像、错误身份、执行失败会使本轮任务失败。直接调用旧版内部接口的调用方需随平台更新。[内部请求 Schema](../../contracts/internal/stage-request.schema.json)
