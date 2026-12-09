# 产品架构

一个 Monorepo、一个正式业务代码包、一个工具链镜像，五个业务容器。`src/a11_devops/` 是唯一维护源码，测试和部署均引用它，镜像内源码不从宿主机覆盖。不同角色通过同一个共享 HTTP transport 运行各自职责，并由 Gateway 调度。

```mermaid
flowchart LR
  Client --> Gateway
  Gateway --> Draft
  Gateway --> BuildChecker
  Gateway --> EChecker
  Gateway --> MDFixer
  BuildChecker & EChecker & MDFixer -->|申请固定阶段执行| Draft
  Draft -->|已验证的 image_id| Workers[一次性项目执行容器]
  Gateway --> Artifacts
  Gateway -. metrics .-> Prometheus
  EChecker -. metrics .-> Prometheus
  Prometheus --> Grafana
```

- `gateway/`：外部 API、Store、客户端、错误分类与有限重试。
- `orchestration/pipeline.py`：唯一正式编排顺序。`reference.py` 仅用于独立全量/增量和离线修复参考核对，使用同一算法实现，不是另一个正式部署。
- `buildchecker/`：全量动态依赖检测与 CLI。
- `echecker/`：教学规则与 cJSON 特定目标的缓存、依赖刷新。
- `draft/`：固定候选 Dockerfile 的两轮构建与输出验证；非实时 LLM 生成。
- `mdfixer/`：候选补丁及独立验证，保留 RD。
- `common/`：请求、产物、路径、运行身份、HTTP transport、指标。

共享 `/course/data` 和 `/course/work` 保留输入及运行原件；HTTP 只传控制信息和产物引用。API 默认回环绑定，角色没有宿主机端口。当前单 Worker 串行，适合有限资源。DRAFT 具有 Docker socket 管理权限，仅限可信输入的私有环境。三个下游角色在 DRAFT 验证的项目镜像里执行检测、修复与复检，每轮保存引擎实际创建的容器和镜像 ID。执行范围为已适配的可信 C/Make 项目。[环境交接决策](../adr/0007-verified-project-environment.md)

当前协议仍为 `e11e12-1` / `e14-compose-1`，为了历史客户端兼容保留原 wire 名称，而非课程代码组织名称。详见 [API](../api/README.md) 和 [ADR](../adr/0006-product-engineering.md)。
