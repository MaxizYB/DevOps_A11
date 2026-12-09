# 平台 API

正式 Gateway 仍使用既有 `e11e12-1` wire 版本。`POST /v1/jobs` 请求只有 `idempotency_key` 与 `input`，input 的 `mode` 固定 `e12`，包含服务端 `/course/data/` 下的仓库及候选路径、不同的完整 base/target SHA、可选 project_profile、预期输出、正有限构建时限（不超过 600 秒）。cjson 还需独立失败候选路径。历史请求模式 `e11-a/e11-b` 只供离线参考，不是正式网关模式。

接口：`GET /health`、`POST /v1/jobs`（202）、`GET /v1/jobs/{id}`、`GET /v1/jobs/{id}/artifacts`、`GET /v1/jobs/{id}/files/{path}`、`GET /metrics`。同键同输入复用，冲突 409。业务失败返回状态而非成功产物；失败日志保留在服务端。成功任务公开五阶段、补丁和 environment 共七项，客户端下载时校验字节数和 SHA256。内部 `POST /v1/run` 由网关调用，不提供公网入口。

`contracts/public/` 和 `contracts/internal/` 描述产品协议。运行时由 `common/contracts.py`、Gateway、角色处理器和客户端实现业务一致性验证；JSON Schema 是结构契约，并非所有互字段与存储校验的替代。历史 E2 与编排契约见 `docs/course/contracts/`。

## v1 任务状态中的 `trace_id`

`POST /v1/jobs` 和 `GET /v1/jobs/{job_id}` 的任务状态响应已将 `trace_id` 标记为弃用（`deprecated: true`）。它在 v1 中仍为必填字段，同一任务首次提交、同键同输入重试和后续查询都会返回同一个值。

新客户端查进度只需保存提交响应中的 `job_id`，再用它调用 `GET /v1/jobs/{job_id}`。需要核对执行证据的 v1 客户端仍可用 `trace_id` 比对状态、产物清单和阶段报告。此次标记仅适用于公开的任务状态响应。若将来移除该响应字段，会另发新版契约，给现有客户端留出迁移期。
