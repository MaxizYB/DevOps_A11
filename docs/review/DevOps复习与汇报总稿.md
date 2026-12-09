> 版本说明：文中旧运行示例的环境交接结论属于 #62 之前的基线。当前产品的内部字段、执行位置与验收证据见 [环境交接决策](../adr/0007-verified-project-environment.md)。

# 总体框架

| 工程部分              | 核心问题                                   | 主要对应实验                         |
| --------------------- | ------------------------------------------ | ------------------------------------ |
| 1. 项目管理与协作     | 多个人怎样共同维护一个项目？               | E1、E2，贯穿后续实验                 |
| 2. 需求与接口设计     | 不同组件怎样按照共同约定协作？             | E2、E11、E12、E13                    |
| 3. 测试体系           | 怎样证明软件的行为是正确的？               | E3、E4、E7、E10、E11—E14、微服务实验 |
| 4. 构建与运行时环境   | 怎样保证软件在不同环境中能够稳定运行？     | E1、E4，贯穿后续实验                 |
| 5. 核心业务实现       | 怎样真正完成依赖检测、环境构建和缺陷修复？ | E5、E6、E8、E9                       |
| 6. 持续集成与质量门禁 | 怎样保证每次代码变更不会破坏系统？         | E7、E10、E13                         |
| 7. 系统集成与部署发布 | 怎样把四个独立组件变成一个可交付的产品？   | E11、E12、E14、微服务实验            |
| 8. 监控与运维         | 怎样知道运行中的系统是否正常，并处理故障？ | E13、E14、微服务实验                 |

## 项目管理与协作

主问题：多人怎样有序地共同开发和维护一个软件项目？

**1.1 需求与任务管理**

- 一个软件需求怎样分解成多个可独立完成的任务？
- Backlog 和 Issue 分别承担什么职责？
- Issue 怎样描述目标、范围、负责人和验收条件？

**1.2 版本与分支管理**

- 本地仓库、远程仓库、Commit、Branch、Worktree、Tag 分别有什么作用？
- 怎样让多人同时开发而不影响稳定的主分支？
- 出现代码冲突时怎样处理？

**1.3 代码评审与合并管理**

- Issue、Commit、PR 之间怎样建立关联？
- Review 到底应该检查什么？
- 哪些条件满足之后才能合并代码？

**1.4 决策与贡献追溯**

- 为什么需要 ADR？哪些技术决策值得记录？
- 怎样证明某项功能由谁、在哪个版本完成？
- 怎样记录 AI 辅助和参考代码的使用？

**1.5 缺陷与变更管理**

- 发现 Bug 后，怎样经历报告、定位、修复、验证和关闭？
- 已经完成的功能需要修改时，怎样重新进入开发流程？

```
.github/ISSUE_TEMPLATE/
.github/PULL_REQUEST_TEMPLATE.md
docs/development/collaboration.md
docs/adr/
AI_USAGE.md
CHANGELOG.md
```

## 需求与接口设计

主问题：多个独立开发的服务，怎样在不依赖彼此内部实现的情况下正确协作？

**2.1 服务边界与职责**

- 为什么系统要拆成 BuildChecker、EChecker、DRAFT、MDFixer 四项业务能力？
- 每个服务应该负责什么，不应该负责什么？
- API Gateway 和业务编排分别应该承担哪些责任？

**2.2 数据结构与接口契约**

- 每个服务需要什么输入，产生什么输出？
- JSON、JSON Schema、HTTP API 分别是什么，它们之间是什么关系？
- 必填字段、可选字段、数据类型和字段之间的约束怎样表达？

**2.3 长时间任务的状态管理**

- 为什么采用异步 Job，而不是一次 HTTP 请求等待所有工作完成？
- `QUEUED`、`RUNNING`、`SUCCEEDED`、`FAILED`、`TIMED_OUT` 分别意味着什么？
- 怎样区分“检测到了依赖错误”和“检测工具本身执行失败”？

**2.4 产物传递与数据一致性**

- 依赖图、检测报告、构建日志、Patch 应该怎样在服务之间传递？
- 为什么需要 `artifact URI`、`SHA256`、`commit`、`configuration_id`？
- 怎样保证 MDFixer 消费的是当前目标提交的报告，而不是历史报告？

**2.5 接口可靠性与兼容性**

- 什么是幂等性？同一请求重复提交应该发生什么？
- 接口字段发生变化时，怎样避免破坏已有消费者？
- 如何设计契约测试，证明不同服务确实遵守了约定？

```
contracts/public/
contracts/internal/
src/a11_devops/common/contracts.py
src/a11_devops/common/artifacts.py
src/a11_devops/gateway/
docs/api/
```

## 测试体系

主问题：怎样证明我们写出来的软件确实是正确的，而且以后修改它仍然不会出错？

**3.2.1 测试依据：怎样定义正确？**

- Fixture、测试输入、Oracle、Assertion 分别是什么？
- 为什么不能直接把程序自己计算的结果当作标准答案？
- 怎样为 MD/RD、依赖图和补丁编写独立的预期结果？
- 为什么仅比较错误数量，而不比较具体依赖关系，是不充分的？

**3.2.2 测试层次：应该测试哪些东西？**

| 测试类型   | 要解决的问题                                 |
| ---------- | -------------------------------------------- |
| 单元测试   | 一个函数或一个局部模块是否正确？             |
| 契约测试   | 服务是否遵守输入输出约定？                   |
| 集成测试   | 多个真实组件组合后是否正确？                 |
| 端到端测试 | 从用户提交任务到最终结果，整个系统是否可用？ |
| 韧性测试   | 出现故障后系统能否正确结束任务并恢复？       |
| 性能测试   | 算法是否真正节省时间与资源？                 |

我们要进一步理解：

- 各类测试的边界在哪里？
- 哪些测试应该使用 Mock，哪些必须进行真实编译或容器调用？
- 是否有不同层次的测试反复检查完全相同的行为？

**3.2.3 测试场景：怎样覆盖业务变化？**

E10 原本提出了六类很重要的增量检测场景：

| 场景          | 要考察的问题                                 |
| ------------- | -------------------------------------------- |
| `unchanged`   | 项目没有变化时是否能够复用？                 |
| `body`        | 普通函数体变化是否影响依赖图？               |
| `include`     | 新增头文件包含后是否需要刷新？               |
| `declaration` | Makefile 声明变化是否使错误新增或消除？      |
| `flags`       | 编译参数变化是否导致实际依赖变化？           |
| `header`      | 头文件及间接包含关系变化是否会影响历史结果？ |

这些场景实际上是从业务逻辑出发建立的测试分类。未来应该继续追问：**它们是否覆盖了真实项目中所有重要的依赖变化？**

**3.2.4 异常测试：怎样证明系统不会在错误条件下产生错误结果？**

E13 提出的 C1—C8 测试矩阵尤其重要。

| 场景             | 核心问题                                 |
| ---------------- | ---------------------------------------- |
| C1：正常交叉测试 | 面对其他人提供的项目，功能是否仍然正确？ |
| C2：旧报告       | 是否会错误使用过期数据？                 |
| C3：产物完整性   | 数据发生意外修改后能否识别并拒绝？       |
| C4：超时         | 任务无法正常完成时会发生什么？           |
| C5：错误补丁     | 修复失败是否会破坏原始项目？             |
| C6：假密钥检查   | 能否检测并阻止敏感信息进入交付物？       |
| C7：失败隔离     | 一个任务失败是否影响其他任务？           |
| C8：重复请求     | 是否会产生重复执行或任务冲突？           |

**3.2.5 性能测试：怎样证明优化是有效的？**

- 应该比较完整构建耗时，还是依赖分析耗时？
- 全量检测与增量检测是否使用了公平的实验条件？
- 为什么需要多次重复测量、中位数和离散程度？
- 怎样衡量 strace 的额外开销、缓存收益及刷新代价？

**3.2.6 测试体系本身的质量**

这是未来重构测试时需要重点考虑的问题：

- 现有测试是否过度集中在教师提供的小型项目？
- 测试覆盖了哪些业务能力，还有哪些实际场景没有覆盖？
- 测试对象是否确实是正式部署的源码，而不是旧版本或另一个参考实现？
- 失败的测试是否能够帮助我们准确定位问题？
- 测试是否存在不必要的重复、耦合或对运行环境的过度依赖？

```
tests/
├── unit/
├── contract/
├── integration/
├── resilience/
├── e2e/
├── benchmarks/
├── fixtures/
└── support/
```

## 构建与运行时环境

**4.1 环境与依赖管理**

- 一个程序的运行依赖包括哪些层次？
- 操作系统、Python、GCC、GNU Make、strace 分别处于什么位置？
- Docker Image、Container、Dockerfile 之间是什么关系？

**4.2 可重复构建**

- 为什么 Docker 镜像标签不等于固定版本？
- 镜像 Digest、依赖锁文件、依赖哈希、工具版本清单分别解决什么问题？
- 哪些环境信息真正被固定了，哪些只是记录了实际使用的版本？
- 怎样定义两次构建结果具有足够的可重复性？

**4.3 运行时隔离与权限**

- 容器之间怎样实现文件、进程、网络和资源隔离？
- BuildChecker 为什么需要 Linux 和 `SYS_PTRACE`？
- DRAFT 为什么需要 Docker CLI 和 Docker Socket？
- 宿主机与容器的文件所有权、挂载路径和权限怎样协调？

**4.4 环境管理与自动化**

- 为什么本地开发、CI 测试、云端部署应该尽量使用同一套工具链？
- `make doctor`、`make build`、`make test` 各自承担什么职责？
- 多个服务使用统一镜像与分别构建独立镜像，各有什么取舍？

**4.5 安全与资源管理**

- CPU、内存、进程数、网络和超时应该如何限制？
- 密钥应该保存在哪里，怎样避免进入 Git、镜像和日志？
- 怎样处理构建产生的镜像、缓存、临时文件和运行证据？

```
deploy/images/toolchain.Dockerfile
deploy/host/bootstrap_ubuntu.sh
deploy/compose.yaml
requirements-dev.in
requirements-dev.lock
scripts/doctor.py
scripts/secret_scan.py
Makefile
```

## 业务核心实现

主问题：我们的产品到底在解决什么实际问题？

**5.1 BuildChecker：怎样正确检测构建依赖错误？**

**主要对应 E3、E5、E6、E7。**

实验要求从人工构建证据出发，逐步实现自动化的实际依赖图、声明依赖图和 MD/RD 检测。

需要掌握的问题：

- GNU Make 的目标、依赖、配方及增量构建机制是什么？
- Missing Dependency 和 Redundant Dependency 是什么？会造成什么实际后果？
- 怎样通过 `make -p` 取得声明依赖？怎样通过真实构建取得实际依赖？
- ptrace 和 strace 是怎样工作的？为什么能够观察文件访问？
- 怎样将文件访问准确归属到某个编译任务或构建目标？
- 当前实现支持哪些构建规则？显式编译、隐式规则、多输出、递归 Make 等场景应该怎样处理？

对应代码：`src/a11_devops/buildchecker/`。

**5.2 EChecker：怎样避免每次代码变化后重新进行全量分析？**

**主要对应 E8、E9、E10。**

实验要求复用历史依赖图，根据不同提交之间的变化更新依赖关系，并证明增量结果与全量结果一致。

需要掌握的问题：

- 历史依赖图应该缓存哪些信息？
- 怎样判断代码变化是否影响实际依赖关系？
- 缓存键和缓存失效策略应该如何设计？
- 哪些目标需要刷新，哪些目标能够复用？
- 怎样识别新增、消除和保持不变的依赖错误？
- 怎样扩大支持范围，同时保证增量算法不会漏掉依赖？

对应代码：`src/a11_devops/echecker/`。

**5.3 DRAFT：怎样让一个缺少构建环境的项目成功运行？**

**主要对应 B 组的 E5、E6、E7。**

需要掌握的问题：

- 怎样从项目源码、README 和构建日志推断所需环境？
- 怎样生成或选择候选 Dockerfile？
- 怎样利用构建失败信息进行迭代修正？
- 仅仅编译成功是否足够？怎样验证程序真的能够正确运行？
- 怎样将最终构建成功的环境交给后续检测服务？

对应代码：`src/a11_devops/draft/`。

**5.4 MDFixer：怎样根据检测结果自动修复缺失依赖？**

**主要对应 B 组的 E8、E9、E10。**

需要掌握的问题：

- 怎样从 MD 报告定位需要修改的 Makefile 和目标规则？
- 怎样处理直接声明、变量和混合声明等不同风格？
- 怎样生成最小且合理的 Git Patch？
- 怎样通过重新构建、功能测试和检测验证补丁？
- 怎样拒绝不正确的补丁，保证原项目不受影响？

对应代码：`src/a11_devops/mdfixer/`。

## 持续集成与质量门禁

主问题：怎样保证开发人员每一次提交的变更，都不会把项目原来正常的功能破坏掉？

**测试决定怎样检查软件，CI 决定什么时候自动执行检查，质量门禁决定检查结果是否允许代码合并。**

**6.1 流水线触发机制**

- GitHub Actions 的 Workflow、Job、Step、Runner 分别是什么？
- Push、Pull Request、手动触发之间有什么区别？
- 怎样保证 CI 检查的是当前待合并的代码，而不是旧提交？

**6.2 流水线设计**

- 构建、单元测试、集成测试、端到端测试、安全检查应该按什么顺序执行？
- 怎样避免重复构建、重复测试和无意义的 CI 开销？
- 是否应该将快速测试与完整测试分别组织？

**6.3 质量判定与合并控制**

- 什么是质量门禁？它与测试脚本的退出码有什么关系？
- 哪些检查应该成为 main 分支的 Required Checks？
- 怎样保证失败的 PR 无法合并，修复后可以正常重新验证？

**6.4 流水线证据管理**

- CI 日志、Artifact、Git SHA、镜像 ID 之间怎样关联？
- 怎样分析失败原因，区分环境问题、测试问题与业务代码缺陷？
- 怎样让后续开发人员能够重现一次 CI 失败？

```
.github/workflows/ci.yml
.github/workflows/benchmark.yml
scripts/ci.py
Makefile
```

## 系统集成与部署发布

**7.1 系统架构与业务编排**

- 为什么选择微服务架构？是否所有组件都需要独立部署？
- Gateway、编排器、业务服务之间应该如何分工？
- 四个服务按照什么顺序执行？每个阶段的输出怎样成为下一阶段的输入？

**7.2 跨服务通信与数据管理**

- 服务之间怎样通过 HTTP 调用？
- Compose 网络、服务名、容器端口、宿主机端口分别是什么？
- 共享目录传递文件有什么优缺点？是否应该引入独立的产物存储？

**7.3 真实项目接入与适配**

- 怎样从固定教学样例切换到真实 C/Make 项目？
- 项目源码、基线提交、目标提交、构建命令和验证条件应该怎样提供？
- 当前系统的适配范围是什么？怎样逐步扩展到更多项目？

**7.4 部署管理**

- Docker Compose 怎样统一管理多个服务？
- 怎样安排启动顺序、健康检查、资源分配与服务配置？
- 怎样区分本地开发环境、CI 环境、云端测试环境和正式运行环境？

**7.5 版本发布与回退**

- 什么是 Release Candidate？
- 怎样将通过验收的源码、镜像、Git Tag、Release Notes 绑定在一起？
- 怎样发布新版本，并在必要时恢复到上一可靠版本？

```
src/a11_devops/gateway/
src/a11_devops/orchestration/
src/a11_devops/common/role_server.py
deploy/compose.yaml
.github/workflows/release.yml
scripts/release_manifest.py
docs/operations/
```

## 监控与运维

主问题：系统已经部署以后，我们怎样知道它运行得好不好，出现问题时又怎样处理？

**8.1 系统可观测性**

- 日志（Logs）、指标（Metrics）、链路追踪（Traces）分别解决什么问题？
- 为什么需要同时保留三类信息？
- 怎样通过 `job_id`、`trace_id` 找到一次完整业务任务的运行过程？（什么是 job 什么是 trace 为什么需要）

**8.2 指标采集与展示**

- Prometheus 是怎样获取应用指标的？
- Grafana 是怎样查询和展示指标的？
- Counter、Gauge、Histogram 分别适合记录什么？
- 怎样衡量成功率、失败率、任务吞吐量、耗时和资源占用？

**8.3 服务健康与故障定位**

- 容器处于 `Up`、健康检查通过、Prometheus 抓取成功和业务任务成功有什么区别？
- 怎样判断某次故障发生在 Gateway、BuildChecker、EChecker 还是其他角色？
- 怎样区分网络连接失败、调用超时和业务执行失败？

**8.4 容错与恢复**

- 下游不可用时，系统应该怎样结束任务或进行有限重试？
- 哪些错误值得重试，哪些错误不应该重试？
- 怎样避免失败任务影响其他正常任务？
- 人工恢复、自动重启、自动故障转移有什么区别？

**8.5 长期运行与运维能力**

- 怎样保存和管理运行日志、任务产物和监控数据？
- 怎样设计告警机制，主动发现服务异常？
- 系统面对并发任务和更大的真实项目时，资源是否足够？
- 单 Worker 的系统怎样向多任务调度、分布式执行演进？

```
src/a11_devops/common/telemetry.py
src/a11_devops/gateway/app.py
deploy/monitoring/prometheus.yml
deploy/monitoring/grafana/
tests/resilience/
tests/e2e/
docs/operations/
```

# 项目版本管理与协作

> 这部分正文采用第一性原理的复习方式：先问没有某项机制时会发生什么，再找出必须满足的约束，从这些约束推导方案，最后回到本项目的具体实现与证据。它不是从已有目录、术语或工具名称倒推理由。当前产品源码以重构合并提交 `3786476` 为阅读基线；历史课程版本为 `course-final-2026`。建议改进与既有实现分别说明，不把设想当成已实现。

## 1. 从最基本的问题推导开发协作流程

假设三个人同时修改一个目录，并希望将修改交给其他人。最原始的问题不是“应该用 GitHub Flow 还是 Git Flow”，而是：

1. **工作必须有明确目标**：否则大家可能做重复或相互矛盾的工作。
2. **代码修改必须可区分、可恢复**：否则不知道哪次变更引入了问题。
3. **进行中的修改与稳定版本必须隔离**：否则一个未完成任务会影响所有人。
4. **汇合必须具有明确判定标准**：否则把几份未经验证的代码拼在一起不代表系统正确。
5. **过程必须可追溯**：否则无法解释为什么修改、谁负责和哪个版本通过了验证。

由此推导出我们的机制：

| 必要条件 | 对应的工程机制 |
|---|---|
| 确定工作及验收目标 | Backlog、Issue、Assignee |
| 保存版本 | Git Commit、SHA |
| 隔离进行中的修改 | Task Branch、独立工作区 |
| 有序集成 | PR、Review、CI、分支保护 |
| 固定交付状态 | Tag、Release、验证证据 |
| 保留选择原因 | ADR、PR 记录、AI 使用说明 |

因此，采用一种 Issue 驱动、基于主分支和短期任务分支的 GitHub Flow 风格，而不是为了使用某个工具而设计流程。

```text
需求/缺陷 → Issue（目标、验收、负责人）
                    ↓
            最新 main → 任务分支
                    ↓
          实现、测试、Commit、Push
                    ↓
             PR + Review + CI
                    ↓
             满足保护规则 → Merge
                    ↓
            main → 新的稳定状态
                    ↓
          关闭任务、清理分支、版本追溯
```

课程来源：E1 提供开发环境与最小 CI；E2 要求 Backlog、责任边界及 ADR；E4 强调多人独立工作目录；E7 要求失败 PR 被拒绝与修复闭环；E8—E13 强调个人贡献、真实 SHA、缺陷和回归；E14 要固定版本和发布证据。

## 2. 先理解 Git 的数据模型，再理解分支

Git 是分布式版本控制系统。一个 Commit 记录项目的文件树快照、父提交、作者、时间和说明等，并由对象哈希标识。Git 通过内容对象复用相同内容，不是每次简单复制一整份项目文件。

```text
C0 ← C1 ← C2
           ↑
          main

从 C2 开始新任务：

C0 ← C1 ← C2 ← C3 ← C4
           ↑          ↑
          main      feat/xxx
```

C3/C4 是任务分支上的新提交，main 仍指向 C2。分支是可移动引用，HEAD 表示当前检出位置。工作区用于编辑，暂存区决定下一次提交内容，Commit 是已经记录的版本。

| 概念 | 本质 |
|---|---|
| Branch | 指向某个提交的引用，可随新提交移动 |
| Tag | 为某个版本赋予名称，发布后按约定保持不变 |
| Worktree | 同一 Git 仓库的另一个检出工作目录，可独立工作，不是另一个远程仓库 |
| Local Repository | 本地对象、引用与提交历史，可以离线提交 |
| Remote | 远端连接配置，例如 origin |
| origin/main | 本地记录的远端 main 引用；fetch 后更新 |

- `git fetch` 读取远程更新，不将其直接合入当前工作区。
- `git pull` 获取更新并整合到当前分支；`--ff-only` 要求可快进，避免同步 main 时意外产生合并提交。
- `git push` 把本地提交传递给远端并请求更新对应引用。

GitHub 的 Issue、Assignee、PR、Review、Actions 是托管平台提供的协作功能，而非 Git 的 Commit 对象。GitLab 的 MR（Merge Request）与 GitHub 的 PR 对应。分支名中的 Issue 编号也是我们的约定，不会单凭名字自动建立关联。

## 3. 一项任务究竟怎样产生和结束？

### 3.1 Issue 和验收

Backlog 是尚未完成的工作集合；Issue 是其中一项具体工作。现有三类模板：

| 类型 | 文件 | 目的 |
|---|---|---|
| Feature | `.github/ISSUE_TEMPLATE/feature.md` | 新功能 |
| Bug | `.github/ISSUE_TEMPLATE/bug.md` | 缺陷修复 |
| Maintenance | `.github/ISSUE_TEMPLATE/maintenance.md` | 重构、环境、工程维护 |

Issue 写目标、负责人、工作分支、交付物、可重复验收、非范围、验证证据。例如“扩大 BuildChecker 支持范围”不够明确；“支持一种指定 Make 隐式编译规则，保留显式规则回归，给定固定样例应得到精确依赖集合”才是可检验的目标（只是未来任务示例）。

任务负责人 Assignee 负责完成与验收，组长分配或有权限的成员认领。发现缺陷时，最小复现 → 记录预期/实际/当前版本 → 修复 → 原用例复测 + 回归 → PR → 关闭。

### 3.2 分支与实际操作

```text
<type>/<issue-number>-<short-description>
```

以下 #61 仅作为流程示例，不是当前已创建的 Issue：

```bash
git switch main
git pull --ff-only origin main
git switch -c feat/61-buildchecker-implicit-rules
# 编辑、测试后先检查 diff，只暂存本次改动
git add <本次修改的具体文件>
git diff --cached
git commit -m "feat(buildchecker): support implicit compilation rules" -m "Refs #61"
git push -u origin feat/61-buildchecker-implicit-rules
```

`-u` 建立 upstream。若同时进行了多个任务，可用不同 worktree，若一次只做一个任务则切换分支即可。若 main 发生变化，在干净工作区将最新 main 整合到任务分支，解决冲突并再次测试；不能以丢弃他人工作取代冲突解决。

实际完成的例子是 [Issue #59](https://github.com/MaxizYB/DevOps_A11/issues/59) → `refactor/59-product-engineering` → [PR #60](https://github.com/MaxizYB/DevOps_A11/pull/60) → CI 发现容器所有权兼容问题并修复 → 最新 CI 通过 → main 的 `3786476` → Issue 关闭、任务分支删除。

### 3.3 Conventional Commits 究竟是什么？

Conventional Commits 是一项为 Git 提交消息提供统一语义格式的约定，便于人和工具识别变更类型、生成 Changelog，并与版本策略衔接。它不是 Git 内置的强制语法。

标准格式（scope 可选）：

```text
<type>[optional scope][optional !]: <description>

[optional body]

[optional footer(s)]
```

`feat` 表示新增功能，`fix` 表示缺陷修复，其他类型可由团队约定；破坏性变更可以通过 `!` 或 `BREAKING CHANGE:` footer 标记。SemVer 下常对应 MINOR、PATCH、MAJOR 变化，但当前 A11 没有由 Commit 自动递增版本的程序，不能声称已实现自动发布。

| 类型 | 意义 |
|---|---|
| feat | 新功能 |
| fix | 修复 |
| refactor | 不以增加功能为目标的重构 |
| test | 测试 |
| docs | 文档 |
| build | 构建/依赖 |
| ci | 流水线 |
| chore | 维护 |

本组采用更明确的 `type(scope): description` 与 `Refs #N` 关联习惯。比如只修复缓存失效逻辑：

```text
fix(echecker): invalidate cache after compiler flag changes

Refs #61
```

PR 的 `Refs #N` 表示相关工作；`Closes #N` 表示满足完整验收，合并到默认分支后由 GitHub 自动关闭 Issue。责任边界与技术变更历史于是都有可追溯记录。

### 3.4 为什么默认 Squash Merge？

| 方法 | 如何构造主分支历史 |
|---|---|
| Merge Commit | 保留分支上的各个提交，并建立合并节点 |
| Squash Merge | 将 PR 整体修改合成一个新提交 |
| Rebase Merge | 将提交移到主分支最新历史之后，产生新的提交标识 |

小团队按任务查看 main 更方便，因此默认选 squash。原任务分支详细变更仍可查 PR，主分支一个合并提交对应一次完整工作。GitHub 当前允许三种合并方式，squash 是本组约定，并不是唯一强制配置。

## 4. 协作规则如何真正执行？

规则不能仅依赖文字。我们分为三层：

| 层次 | 文件/设置 | 作用 |
|---|---|---|
| 人工约定 | [collaboration.md](../development/collaboration.md) | 命名、关联、自查、范围、证据 |
| 引导 | Issue 模板、[PR 模板](../../.github/PULL_REQUEST_TEMPLATE.md) | 提醒完成必要信息 |
| 自动强制 | GitHub Settings → Branches 与 [.github/workflows/ci.yml](../../.github/workflows/ci.yml) | 限制不合格合并 |

GitHub main 配置：必须通过 PR、必须通过 `product-quality-gate`，检查须满足最新 main，讨论解决，管理员也受保护，禁止强推和删除 main；非作者必需批准数为 0。

Review 是检查差异、验收、兼容性、异常处理、测试、敏感信息的过程，不仅是按 Approve。课程时期必须有他人批准，现在普通独立维护工作允许作者真实自查，重大接口、权限和发布变更推荐同行评审。作者不能在 GitHub 为自己的 PR 进行正式 Approve。命名和模板内容目前并非全部自动阻断。

CI 与门禁不相同：CI 执行检查，保护规则使用检查结论决定是否允许合并。见后面的测试体系和未来 CI 章节。

## 5. 版本、设计决策和证据的统一

| 信息 | 解决的问题 |
|---|---|
| Issue | 要解决什么 |
| Commit | 代码实际改了什么、哪个版本 |
| PR | 怎样集成、怎样审核、怎样证明验收 |
| ADR | 面对哪些选择，为什么这样设计，以及代价 |
| Changelog | 新版本对使用者有什么变化 |
| AI_USAGE | AI/参考代码的使用、人工决策和验证 |

[ADR-0006](../adr/0006-product-engineering.md) 说明为什么要将课程多份实现归一为单一正式产品。历史标签 `course-final-2026` 指向 `a15f50d`，课程材料放在 docs/course；main 用于继续维护 A11 产品。这两个版本体系不能混用。

还有两套 Git 历史：A11 平台自身的源代码 SHA，和被检测项目的 base/target SHA。前者确定检测器版本，后者确定输入代码；后面业务请求会实际用到两者。

## 6. 工程评价、改进和汇报

相对于最初课程的分工和提交要求，现有系统将 Issue、分支、Commit、PR、测试证据和历史版本形成了长期追溯体系。主要贡献在于实际组织与执行，不是原创版本控制算法。

时间有限，推荐三个低成本改进：自动删除已合并分支（目前未开启）、针对 Bug 增加最小复现/预期/实际/回归字段、按改动风险加强评审。不建议引入复杂的长期多分支模型。

汇报顺序：多人同时开发的问题 → Git 对象/任务隔离 → 一项真实 Issue 的完整过程 → CI 与分支保护 → 版本与证据追溯。最佳证据仍是 Issue #59、PR #60、真实 CI 失败修复与最终合并。

# 需求与接口设计

## 1. 先从第一性原理理解职责、模块和接口

我们真正想实现的是一个平台：给定项目及两个源码版本，识别构建依赖错误，形成可验证的修复。为了得到结果，至少要解决几个性质不同的问题：

1. 项目能否构建运行？需要环境和成功判据。
2. 真实依赖和声明依赖是否一致？需要全量观察与对比。
3. 代码变更后，哪些历史依赖可复用？需要增量更新。
4. 怎样改变依赖声明而保持程序功能？需要生成并验证补丁。
5. 怎样将这些能力提供给使用者，并组织失败、进度、产物？需要统一任务入口和编排。

**职责（Responsibility）不是目录名称、函数数量或容器数量，而是模块对某种结果、规则和行为承担的责任。** 单一职责原则（SRP）强调模块应尽量只有一个主要的变化原因；高内聚是将共同解决一个问题的数据和逻辑放在一起，低耦合是减少其他组件必须了解的实现细节。

例如 MDFixer 只需知道目标、缺失文件、项目版本和声明规则，不应依赖 BuildChecker 如何解析 strace 文本；当检测实现改进时，只要遵守原契约，修复器就不必同步改动。

| 模块 | 责任边界 | 为什么应分离 |
|---|---|---|
| DRAFT | 构建环境候选的验证 | 环境构建、运行验证规则的变化不同于检测算法 |
| BuildChecker | 全量实际/声明依赖及 MD/RD | 独立改变系统调用观察、图构建和错误计算 |
| EChecker | 历史图复用、刷新和错误变化 | 缓存策略、增量算法的变化独立 |
| MDFixer | 修复计划、候选 Patch 和验证 | Makefile 编辑策略和验证准则独立 |
| API Gateway | 外部接入、任务状态和结果 | 客户端协议独立于业务计算细节 |
| Orchestrator | 决定执行顺序、数据衔接、失败传播 | 业务流程可能变化，不应由客户端或单个角色负责 |

模块化不自动等于微服务。可以先用一个进程内的模块化实现降低耦合；独立服务进一步带来独立进程、网络边界、部署和故障隔离，同时带来序列化、延迟、超时、数据一致性等成本。E12 先解决技术集成（进程内串行函数），E14 再解决四角色 HTTP 部署，微服务实验进一步引入正式 Gateway、监控和容错。

当前 A11 用一个 Monorepo、一个正式 Python 包、统一平台镜像，启动五个业务容器。Gateway 和编排器处于同一个 api 容器，是两个不同职责的代码部分，并非另外增加一个编排容器。

```text
客户端 ── HTTP Public API ──> Gateway
                               │
                       Store / Orchestrator
                               │
               Internal API: POST /v1/run
             ┌────────┬────────┼────────┬──────────┐
           DRAFT  BuildChecker         EChecker  MDFixer
             └────────┴────────┴────────┴──────────┘
                       /course/data, /course/work
```

为什么需要接口？一个独立模块的实现细节不为外部所知，涉及外部协作的输入、输出、语义和异常必须被明确约定。接口就是可观察行为的边界，契约是对边界行为的共同承诺。

对应 [架构](../architecture/README.md)、[API](../api/README.md)、[E2 原始契约](../course/contracts/e2-interface-contract.md)。

## 2. JSON Schema 到底是什么？与数据库 Schema 有什么关系？

从最基础的通信问题出发：HTTP 只能传输字节，双方必须约定如何把字节还原为数据，再约定数据有哪些字段和含义。

| 概念 | 解决的问题 |
|---|---|
| JSON | 如何序列化对象、数组、字符串、数字、布尔、null 等值 |
| JSON Schema | 哪些 JSON 数据结构被认为合法 |
| HTTP API | 向哪个 endpoint、使用哪个 method、如何表达响应与状态 |
| Contract | 整个交互承诺，包括结构、业务语义、版本、状态及错误 |

数据库 Schema 与 JSON Schema 都是“描述数据结构的规范”，但约束对象不同。

| 概念 | 关系数据库 Schema | JSON Schema |
|---|---|---|
| 数据的基本单位 | 表、行、列（关系模型） | 对象、键值、数组及标量 |
| 类型 | INT、VARCHAR 等 | object、array、string、number、integer、boolean、null |
| 必填/空值 | NOT NULL 等 | required、允许的 type 是否含 null |
| 唯一性 | 主键、UNIQUE | 没有跨不同 JSON 文档的全局唯一键；uniqueItems 只约束本数组内元素 |
| 引用其他结构 | 外键引用实际数据 | $ref 引用另一份 Schema，不是外键 |
| 约束执行 | 数据库通常实际执行约束 | 需要验证器或程序执行 Schema 规则 |

JSON 对象字段可称为 key，例如 `"job_id": "job-xxx"`，但不是数据库主键。`required` 只表示必须存在，并不保证全局唯一。A11 的 job_id 在业务上充当任务标识（类似逻辑主键），幂等键唯一关系由 Store 的索引和锁维护，不由 JSON Schema 保证。

具体 Schema 示例：

```json
{
  "type": "object",
  "required": ["idempotency_key", "input"],
  "additionalProperties": false,
  "properties": {
    "idempotency_key": {
      "type": "string",
      "minLength": 1,
      "maxLength": 128
    },
    "input": {"$ref": "job-input.schema.json"}
  }
}
```

这是 [job-request.schema.json](../../contracts/public/job-request.schema.json) 的核心。必须是对象，外层只能有两个字段，幂等键类型及长度有限，input 继续遵守另一份 Schema。其他常见关键字 enum 是可选值集合，const 是固定值，pattern 是字符串格式，items 描述数组元素，if/then/else 描述条件约束。

### 2.1 为什么现在有五份 Schema？

每类消息的合法结构不同，因此不能用同一份规则校验所有请求、状态和产物。

| 文件 | 对应实际交互 | 具体约束 |
|---|---|---|
| [job-request.schema.json](../../contracts/public/job-request.schema.json) | POST /v1/jobs 外层 | input、idempotency_key；禁止额外字段 |
| [job-input.schema.json](../../contracts/public/job-input.schema.json) | 同一请求内的业务 input | mode=e12；repo/base/target/candidate 必填；SHA 40 位；profile、expected_output、时限约束；cjson 要求 broken_dockerfile；禁止固定旧报告 |
| [job-state.schema.json](../../contracts/public/job-state.schema.json) | POST 接收响应、GET 状态 | schema_version、job_id、trace_id、状态枚举、时间、请求哈希、可选 error |
| [artifact.schema.json](../../contracts/public/artifact.schema.json) | 结果清单中的一个产物描述 | URI、产物类型、生产任务、SHA256、字节数 |
| [stage-request.schema.json](../../contracts/internal/stage-request.schema.json) | Gateway 到四角色的请求公共部分 | project、out、job_id、trace_id、project_profile |

JSON Schema 规定结构，不能独立判断仓库是否存在、SHA 是否可解析、报告是否确实属于该任务、文件字节是否与记录一致。需要结构验证 + 业务语义验证 + 实际执行证据。

**当前缺口（后续可修正，不是已经完成）：** 这些产品 Schema 是明确的规范，当前服务主要使用 Python 手工校验，没有统一使用 JSON Schema 引擎加载并执行它们。例如 job-input.schema.json 的 additionalProperties=false 与运行时未普遍检查内层未知字段存在差异；内部 stage-request 只定义公共字段，缺少四角色完整专用请求、响应及 manifest Schema。可补充标准 Draft 2020-12 校验器和一致性测试，仍保留真实路径、Git 提交、哈希等语义校验。新增约束可能影响已有客户端，先确认兼容策略。

## 3. 沿一次真正执行过的任务理解全部 API

本讲的主线使用 A11 实际维护的配置探针项目，而不是假设的 aaaa/bbbb 两个 SHA。项目来自课程模板，经本组新增组号检查、功能测试和真正的 Git 提交；不是外部生产级应用。

证据源：本地 `A11_微服务实验_最终提交_20261126.zip` 的 `evidence/final/work/final-window/normal/` 与同任务服务器目录。它是重构前实际云端执行结果；以下代码位置对应重构后的正式实现，wire 协议兼容，不能将历史运行称为重构后重新执行。后者另有 [PR #60 的实际 CI](https://github.com/MaxizYB/DevOps_A11/actions/runs/47835117871)（使用生成教学样例）。

项目变更：target 新增 policy.h 并由 helper.c 包含，但 Makefile 的 helper.o 未声明 policy.h；main.o 还存在 unused.h 的 RD。预期修复 helper.o 的 MD，保留 RD。

### 3.1 第 0 步：先准备被检测项目

客户端发送的是服务端路径，而不是自动由 Gateway clone GitHub URL。我们当时把完整的项目 Git 历史 bundle、候选 Dockerfile 放入服务器 data/ 下，并从 bundle 克隆 repo。也可提前由维护者 clone 自己的可信项目；当前 API 未实现自动从 URL 下载任意项目。

```text
宿主机仓库 data/e13-a11-project-20261117-v2/
├── a11-project.bundle
├── repo/                     # 包含 base/target Git 历史
├── candidate.Dockerfile
└── e12.json                  # 原业务 input
```

在容器中挂载为 `/course/data/...`。任务执行时在 work 下创建 base 和 target 独立快照，不直接修改原始 data 仓库。

此处存在两个不同的 Docker 环境：

| 环境 | Dockerfile | 用途 |
|---|---|---|
| A11 平台自身工具链 | deploy/images/toolchain.Dockerfile | 运行 Gateway、四角色、GCC/Make/strace、Python 等 |
| 被测项目候选环境 | data/.../candidate.Dockerfile | DRAFT 要构建并运行的被测 C 程序 |

微服务架构描述的是平台服务如何组织；candidate 描述的是业务对象（被测项目）在哪个环境内构建。不能将两个 Dockerfile 混为一谈。

历史配置探针的失败 Dockerfile 基于 Python slim，却直接执行 make app；候选固定基础镜像摘要并加入 build-essential 安装，保留构建与运行命令。当前 DRAFT 主要验证给定候选，并不是完整的在线 LLM 自动生成器；且下游实际使用平台工具链而非 DRAFT 产出的候选镜像，这一环境交接仍未实现。

### 3.2 第 1 步：客户端提交一次实际请求

下面为实际归档中的完整 HTTP JSON 请求（不是新的执行指令）：

```json
{
  "input": {
    "mode": "e12",
    "repo": "/course/data/e13-a11-project-20261117-v2/repo",
    "base": "5b431fcc656804434db59f4452f046ef284e6eb4",
    "target": "c2301112968b4cf185a94449e5dbc85764f4a2df",
    "build_timeout": 600,
    "candidate": "/course/data/e13-a11-project-20261117-v2/candidate.Dockerfile",
    "expected_output": "1"
  },
  "idempotency_key": "a11-final-normal"
}
```

`POST /v1/jobs`，Content-Type: application/json。

| 字段 | 具体意义与限制 |
|---|---|
| mode | 正式入口必须 e12；只是兼容历史的 wire 字段 |
| repo | 容器内已准备项目路径，必须在服务端 data/ 内 |
| base | 分析初始版本的完整 Git SHA |
| target | 欲分析/修复的完整 SHA，必须与 base 不同 |
| candidate | DRAFT 验证的项目环境候选文件，必须在 data/ 内实际存在 |
| project_profile | 可省略，默认为 teaching；另有 cjson |
| expected_output | **被测程序实际运行输出**，本例是 "1"；DRAFT 用来判断其构建环境不仅能编译，还能运行正确 |
| build_timeout | 构建时限（秒），有限正数、Gateway 上限 600；不等于整个任务总时限 |
| idempotency_key | 客户端指定的重复提交标识 |

两个 profile 不是两种不同 API：

- teaching：受限的 main.c/helper.c、main.o/helper.o、显式 Make 规则，构建 make app，验证教材风格程序与头文件变化。
- cjson：针对 cJSON_Utils.o 的特定适配，使用 cJSON.c、cJSON.h、cJSON_Utils.c/.h 等，构建 make cJSON_Utils.o；要求独立的 broken_dockerfile，修复后执行 make test 和头文件变化检查。不是任意 C/Make 项目适配器。

为什么 expected_output 给 DRAFT 而不是 MDFixer？DRAFT 必须先证明选定环境中的目标程序可运行，原错误是依赖声明缺失，不一定会导致 clean build 失败。MDFixer 负责确认补丁正确，另有应用、构建、功能、头文件增量重建、无 MD 等业务判定；当前各 profile 验证条件主要写在 profile 的 validate 中，并未由 expected_output 字段统一控制。未来可抽象统一验证规格，但现在不要误称它已经是所有阶段共享的判据。

代码：[gateway/client.py](../../src/a11_devops/gateway/client.py) 的 collect() 组装外层 body，exchange() 发请求；先调用 GET /health，再 POST /v1/jobs。

### 3.3 第 2 步：Gateway 接收、校验和分配身份

HTTP 服务在 [gateway/server.py](../../src/a11_devops/gateway/server.py) 的 make_server() 中定义 Handler。实际 app.py 创建正式 Store，注入 validator=validate_input 和 executor=run。

```text
do_POST()
  → 解析 Content-Length、JSON，检查仅两个外层字段
  → Store.submit(input, idempotency_key)
      → app.validate_input()
          → common.contracts.validate_request()
      → 生成请求哈希
      → 检查幂等键（线程锁）
      → 创建 job_id/trace_id、状态、持久化、安排后台任务
  → reply(202, state)
```

运行时的结构/语义检查包括 JSON 体大小 1..65536、字段、模式、实际目录/文件、完整且不同的 SHA、有限时限。实际 commit 可否 checkout 则在之后的 snapshot 验证。非法请求在受理阶段返回 400，不产生正常任务；同键不同输入返回 409。未知资源 404；结果尚未生成时产物接口返回 409 RESULT_NOT_READY。

本次历史任务真实的 202 响应（保留关键字段，时间、哈希为归档原值）：

```json
{
  "schema_version": "e11e12-1",
  "job_id": "job-41d46cfe4ae24fcfa13ed68b0026a195",
  "trace_id": "trace-5689310e85a34f1381935cab0fd2d6c0",
  "status": "QUEUED",
  "queued_at": "2026-11-25T17:41:15.345968+00:00",
  "started_at": null,
  "finished_at": null,
  "idempotency_key": "a11-final-normal",
  "request_hash": "9d5ea0f00cfdfdacab7f6cf6de291d10da6d6c056fc1655da1ac0e4c6bf09aa1"
}
```

**job_id 和 trace_id 不在初始客户端请求中。** 它们由 Gateway 的 Store.submit() 生成，然后进入状态响应、内部角色请求、阶段信封、日志、公开结果；当前一个 Job 生成一个 trace_id，但两种标识意义不同：

| 标识 | 负责什么 |
|---|---|
| job_id | 业务任务资源身份；查询状态、定位目录、下载产物 |
| trace_id | 将一次业务调用链上的各阶段日志/报告关联 |
| idempotency_key | 用户逻辑请求的去重依据 |
| request_hash | 判断同一幂等键下输入有无变化 |
| base/target SHA | 被测项目源码版本，而非请求或任务身份 |

未来一条 trace 可能关联多次操作或子任务，因此仍可保留两个标识。当前并非具备 span、采样、集中分布式追踪的完整 tracing 平台。BuildChecker 的原始内部报告还生成自己的局部 trace 标识（如 e6-...）；编排阶段信封使用统一 job/trace，而原始进程跟踪文件 `trace/t.<PID>` 是 strace 系统调用日志。不能将这些都说成同一个 ID。

### 3.4 第 3 步：为何 SHA 和幂等性要一起使用？

假设用户请求成功到达服务器，但在收到响应前网络中断。若再提交同一个逻辑任务，不能因为客户端重试就重复建造镜像和应用补丁。

当前代码：

```python
digest = hashlib.sha256(
    json.dumps(request, sort_keys=True).encode()
).hexdigest()
```

其中 request 是 input，不含外层幂等键。把排序后的 JSON 序列化为字节，再计算摘要。使用 key -> (digest, job_id) 映射，在锁内处理：

- 同键同 hash：返回原任务（不会再次 pool.submit）。
- 同键不同 hash：409 IDEMPOTENCY_CONFLICT。
- 不同键：即使 input 相同，也创建新任务。

**不是 SHA256 自动阻止重复计算。** 幂等键令系统知道是“同一个逻辑请求”，hash 区分该键下的请求是否一致。用户故意重新执行，应使用新键。哈希对比的是 JSON 内容，不会自动检查路径指向的文件后来有没有变化，故输入版本与候选文件需要独立固定。

区别四种常见“哈希/版本标识”：

| 标识 | 用法 |
|---|---|
| Git commit SHA | 固定某次提交的版本与历史 |
| request_hash | 对请求的序列化字节计算 SHA256，辅助幂等判定 |
| artifact sha256 | 对文件实际字节计算 SHA256，验证内容一致 |
| Image digest / ID | 标识镜像内容/配置（部署身份和复现） |

SHA256 是哈希算法，不是加密或独立身份认证。预期哈希必须来自可信的合约或清单；不能把哈希一致等同于文件来源已认证。

### 3.5 第 4 步：异步任务到底怎样运行？

构建可能耗时数分钟，HTTP 请求生命周期与业务生命周期不能绑在一起；任务还需要被查询、按编号跟踪及失败后处理，因此接收与执行分离。

Store 的两个关键结构：

```python
self.jobs = {}
self.keys = {}
self.lock = threading.Lock()
self.pool = ThreadPoolExecutor(max_workers=1)
```

jobs 保存任务索引，keys 保存去重映射。ThreadingHTTPServer 可以并发处理 HTTP 请求，线程池 worker 数量为 1，因此业务任务实际串行执行，后到任务排队。不是每个 HTTP 请求占一个编译进程，也不是分布式消息队列。

```text
接收 HTTP 线程：
校验 → 锁内检查去重 → 保存 QUEUED → pool.submit(work,...)
                           │                 │
                     立即返回 202        worker 线程：
                                        RUNNING + started_at
                                             ↓
                                       executor(run)
                                             ↓
                              SUCCEEDED / FAILED / TIMED_OUT
                                   + finished_at + error
```

线程池可在返回 202 后或很快开始执行；QUEUED 是受理时状态。代码用锁保护状态索引，以临时 JSON 文件替换保存状态，不等同于完整事务数据库。当前目录结构：

```text
/course/work/microservice-jobs/<job_id>/
├── state.json
└── evidence/
    ├── runtime/                     # 详细执行证据
    ├── draft.json ...               # 公开结果稍后生成
    └── result.json                  # 公开 manifest
```

重启时 __init__() 加载已有 state.json 重建两个索引，原 QUEUED/RUNNING 标为 FAILED / SERVER_RESTARTED。任务没有自动续跑、取消接口或分布式 exactly-once。客户端在另一 HTTP 请求中持续 GET /v1/jobs/{id}（collect 中约一秒轮询一次），不依赖原来的 POST 连接。

区别 HTTP 状态与 Job 状态：HTTP 202 表示受理，HTTP 200 查询成功但任务可以 FAILED；成功的检测仍可能有 MD/RD。整个修复任务才要求各阶段成功及最终无 MD。当前无 MD 的输入会在 repair 阶段因没有补丁而拒绝；支持“无须修复”的正常任务是一个后续接口语义改进。

### 3.6 第 5 步：编排器准备两份源码快照

后台 `Store.work` 调用实际注入的 `gateway/app.py: run`，它把公共请求、同一个 job_id/trace_id 交给 `orchestration/pipeline.py: execute`，并将其中 role_call 参数设为正式的 `gateway/app.py: role_call`。

execute 先建立新 runtime 输出目录，保存 request.json；snapshot 解析完整 SHA，克隆独立目录、checkout 指定提交、检查 profile。得到：

```text
runtime/
├── request.json
├── base-project/       # 固定旧提交
├── target-project/     # 固定目标提交，后续只在工作副本修改
└── logs/               # resolve、clone、checkout 的实际日志
```

这两个快照的用途不同：base 描述旧依赖图，target 是当前要检测和修复的输入。不能直接修改仓库中的 original repo。

## 4. 从第一个角色到最终复检：真正的数据交换

为了读清楚下面的图和 JSON，定义缩写：

```text
R = /course/work/microservice-jobs/job-41d46cfe4ae24fcfa13ed68b0026a195/evidence/runtime
J = job-41d46cfe4ae24fcfa13ed68b0026a195
T = trace-5689310e85a34f1381935cab0fd2d6c0
BASE = 5b431fcc656804434db59f4452f046ef284e6eb4
TARGET = c2301112968b4cf185a94449e5dbc85764f4a2df
```

下面内部请求用 R/J/T/TARGET 缩写展示，按真实 `pipeline.execute: payload()` 还原字段，**不是归档中逐字节保存的 HTTP 请求包**。响应的关键路径和 findings 来自真实历史运行原始文件。各角色调用使用 http://角色服务名:8080/v1/run；Compose DNS 根据 service name 解析；这里的 HTTP 在平台内部网络发生。

```text
Gateway
   ├─ HTTP DRAFT                 target + candidate → 构建/运行验证
   ├─ HTTP BuildChecker          base → 旧图
   ├─ HTTP BuildChecker          target → 当前全量对照
   ├─ HTTP EChecker              两个快照、旧图、对照 → 当次增量报告
   ├─ HTTP MDFixer               目标副本、报告路径+哈希 → Patch + 验证
   └─ HTTP BuildChecker          修复后目标副本 → 复检
```

五个逻辑阶段，六次成功角色调用（full-check 包含 base 与 target 两次，最终 recheck 又调用一次 BuildChecker）。

公共请求字段的生成：

```python
def payload(project, folder, **extra):
    return {
        'project': container_path(project),
        'out': container_path(folder),
        'job_id': job,
        'trace_id': trace,
        'project_profile': profile,
        **extra,
    }
```

角色 server 的 do_POST 校验请求大小、JSON 对象，run(data) 使用 project、out、profile，限定 work/data 范围并拒绝覆盖既有 out，根据角色执行具体函数。公共 Schema 不能完整覆盖各个 extra；各阶段还需要自己的结构与语义约束。

### 4.1 DRAFT：验证目标程序的构建环境

POST http://draft:8080/v1/run，内部请求：

```json
{
  "project": "R/target-project",
  "out": "R/draft-build",
  "job_id": "J",
  "trace_id": "T",
  "project_profile": "teaching",
  "candidate": "/course/data/e13-a11-project-20261117-v2/candidate.Dockerfile",
  "expected_output": "1",
  "build_timeout": 600
}
```

调用链：role_server.run → draft/autobuild.py:auto_build。执行失败环境与给定候选的两轮构建、候选镜像运行验证。实际日志放 draft-build/iter-01、iter-02，result.json 保存 attempts、构建/输出验证、镜像身份等。

HTTP 返回形式（摘取主要字段）：

```text
status=SUCCEEDED
result={构建尝试与运行验证等}
artifact=R/draft-build/result.json
```

编排保存 draft-response.json，并包装 draft.json 阶段结果。当前接下来检测仍运行在平台固定镜像，DRAFT 的镜像身份作为环境证据记录，不是下游执行环境交接。

### 4.2 BuildChecker：提供真实全量数据与独立对照

POST http://buildchecker:8080/v1/run 两次：

| 字段 | 基线请求 | 目标请求 |
|---|---|---|
| project | R/base-project | R/target-project |
| out | R/baseline-full | R/target-full |
| job_id/trace_id/profile | J/T/teaching | J/T/teaching |

role_server.run → buildchecker/fullcheck.py:full_check，profile 决定构建命令（teaching 是 make app）。执行 clean、真实构建跟踪和 Make 数据库解析；形成 actual-graph.json、declared-graph.json、findings.json、processes.json、make-db.txt、trace/t.PID 等。HTTP 返回 status、result、artifact（findings.json 路径）。

实际图是边集合，一条边示意（归档真实字段摘录）：

```json
{
  "target": "helper.o",
  "dependency": "helper.c",
  "kind": "ACTUAL_READ_OPEN",
  "evidence": {
    "source": "system_call",
    "trace_file": "t.54",
    "line": 67,
    "pid": 54,
    "operation": "openat"
  }
}
```

目标版本全量发现：MISSING(helper.o, policy.h)、REDUNDANT(main.o, unused.h)。检测成功与存在错误不矛盾，因为工具正确完成了它的职责。

为什么既有 EChecker 又先进行 target 全量检测？当前教学集成追求正确性验证，target 全量是独立对照；它有额外时间成本，不应宣传为每次生产任务已经减少全量检测成本。将正确性验证与优化后的正式执行区分，是后续业务改造问题。

### 4.3 EChecker：读取真实基线和变化

POST http://echecker:8080/v1/run：

```json
{
  "project": "R/target-project",
  "out": "R/incremental",
  "job_id": "J",
  "trace_id": "T",
  "project_profile": "teaching",
  "base": "R/base-project",
  "baseline_graph": "R/baseline-full/actual-graph.json",
  "target_findings": "R/target-full/findings.json",
  "target_commit": "TARGET"
}
```

注意内部 base 在这里是旧项目快照路径，并不像公开请求中的 base 是 SHA。

role_server.run → profile_scan(base)（teaching.py 或 cjson.py）得到缓存结构；将 BuildChecker baseline 实际图投影到 profile 支持的对象目标后与基线观察核对，再置入 old['actual']；profile_scan(target, old) 执行复用/刷新；把目标 findings 与全量发现比较。生成 incremental/baseline-cache.json 与 incremental/incremental-check.json（完整带身份信封）。

历史实际响应：

```json
{
  "status": "SUCCEEDED",
  "report": "R/incremental/incremental-check.json",
  "sha256": "747dc5a7da335d277b439f7eb2c4b4c8a027e5e7e7d54f78b9654d5a3cc45638",
  "findings": [
    {"type": "REDUNDANT", "target": "main.o", "dependency": "unused.h"},
    {"type": "MISSING", "target": "helper.o", "dependency": "policy.h"}
  ]
}
```

这里 HTTP 传回了精简 findings 和报告的文件引用，完整数据从共享文件读取。该报告内部 schema_version=e11e12-1、kind=incremental-check、status=SUCCEEDED、commit=TARGET、job_id=J、trace_id=T、project_profile=teaching，data 包含实际/声明图、缓存 key、增量错误变化和统计。实际此轮刷新 main.o 和 helper.o、新增 helper.o→policy.h MD。

### 4.4 MDFixer：只消费此次目标的报告

POST http://mdfixer:8080/v1/run：

```json
{
  "project": "R/target-project",
  "out": "R/repair-work",
  "job_id": "J",
  "trace_id": "T",
  "project_profile": "teaching",
  "report": "R/incremental/incremental-check.json",
  "report_sha256": "747dc5a7da335d277b439f7eb2c4b4c8a027e5e7e7d54f78b9654d5a3cc45638",
  "target_commit": "TARGET"
}
```

为什么不只给它 findings 数组？修复具有副作用，需要证明输入报告属于当前任务、当前目标、成功阶段、正确 profile 且字节一致。role_server 先比较报告 SHA256，再解析 JSON 核对 schema_version/kind/status/commit/job_id/trace_id/profile，最后由 mdfixer/teaching.py:patch、validate（或 cjson 对应版本）独立验证。

候选 patch 存 repair-work/candidate.patch，验证在独立 sandbox 中进行。只有验证通过，才更新本次 target-project 的 Makefile；原始项目不修改。实际结果：

```text
status = SUCCEEDED
patch  = R/repair-work/candidate.patch
sha256 = 58659f11f3a3b089098efeb468aad241c42117c09a2a9eab92bbeda8ec27b284
validation.accepted = true
checks = patch_applies, build, test, header_change, no_missing 均 true
```

其中补丁修复 helper.o 对 policy.h 的缺失依赖。这一步不是简单地删除所有报告里的错误；当前 MDFixer 只修复 MD 而保留 RD。若验证失败则拒绝候选，保留证据，不将失败修复当成成功。

### 4.5 最终复检：不只相信补丁生成器

最后一次 POST http://buildchecker:8080/v1/run；字段与前两次相同，但 project 是已经修复的 R/target-project，out 为 R/final-full。

实际最终 findings：

```json
[
  {
    "type": "REDUNDANT",
    "target": "main.o",
    "dependency": "unused.h"
  }
]
```

这是归档中最终发现的精简表示。原报告还包含证据和 scope。编排检查无 MISSING，五阶段均成功，返回整体 SUCCEEDED。当前阶段信封的 full-check commit 对应 base，包含 base/target 两次数据；其余阶段对应 target。修复工作副本的源码是基于 target 应用未提交补丁的状态，不能说它已经生成了新的上游 Git commit。

## 5. 服务调用的数据与传输介质

### 5.1 HTTP 和共享目录的分别作用

HTTP 请求在这里传控制信息与必要元数据。如 report 路径、hash、jobId 等；返回摘要甚至部分结果 JSON。大数据原件保存在共享挂载的 work 中，不要求所有文件作为 HTTP JSON 传输。角色仍需在自己的容器内读取同一个宿主目录。

这里容易混淆四类路径：

| 路径/地址 | 意义 |
|---|---|
| 宿主机仓库 data/... | 主机上的真实文件位置 |
| /course/data/...、/course/work/... | 各业务容器共同挂载后的绝对路径 |
| http://echecker:8080/v1/run | 内部网络 API 地址，不是文件地址 |
| artifact://job-.../file | 对外结果的逻辑产物引用，需要通过 Gateway 下载 |

### 5.2 客户端最后下载什么？

Gateway 的 `app.publish()` 在成功后从内部阶段记录生成外部七个公开产物，保存于 evidence/，并产生 result.json（manifest）。env 记录 DRAFT 镜像和各角色工具链，诚实标记 `draft_image_used_by_downstream=false`。

GET /v1/jobs/{job_id}/artifacts 返回 manifest，包含 job_id、trace_id、状态、base/target、stages、artifacts。每个产物的标准描述：

```json
{
  "artifact_id": "candidate.patch",
  "type": "PATCH",
  "uri": "artifact://job-41d46cfe4ae24fcfa13ed68b0026a195/candidate.patch",
  "media_type": "text/x-diff",
  "producer_job_id": "job-41d46cfe4ae24fcfa13ed68b0026a195",
  "sha256": "58659f11f3a3b089098efeb468aad241c42117c09a2a9eab92bbeda8ec27b284",
  "bytes": 257
}
```

这是实际归档中补丁数据的描述。每个 URI 由客户端解析为文件名，并通过 GET /v1/jobs/{id}/files/{path} 获取。server 局限于该任务 manifest 列出的文件和任务目录；返回文件字节及 X-Content-SHA256。客户端收取字节、重新计数与计算 hash，比对清单、HTTP 哈希头和阶段身份，再写入 downloads/。客户端不能凭一个任意容器绝对路径直接读取服务器文件。

本次真实任务的公开产物大小：

| 文件 | 字节数 |
|---|---:|
| draft.json | 3758 |
| full-check.json | 6615 |
| incremental-check.json | 786 |
| repair.json | 808 |
| recheck.json | 3914 |
| candidate.patch | 257 |
| environment.json | 341 |
| 合计 | 16479 |

但同一任务 runtime/result.json 记录 **174 项完整原始产物，合计 718433 字节**，较大的文件主要是 strace 记录、Make 数据库等（例如一个 trace 约 54 KB）。这只是当前配置探针任务，不代表真实大型项目的日志是同一规模。镜像由 Docker 引擎保存，镜像 ID 不是镜像文件本身。

E12 当时把很多原始证据作为公开产物（cJSON 89 个，其中 27 个是不同进程的 strace 文件）；210 项客户端检查是身份、下载、SHA 等断言，不是 210 次任务。现在将用户需要的七个结果与服务器调试证据分开，降低耦合和传输负担。

### 5.3 如何定位整个流程的代码？

| 步骤 | 代码 |
|---|---|
| 客户端读请求、发 HTTP、轮询、校验下载 | [gateway/client.py](../../src/a11_devops/gateway/client.py) collect |
| HTTP Handler、Store、状态和幂等 | [gateway/server.py](../../src/a11_devops/gateway/server.py) |
| 结构的手工验证及业务语义 | [common/contracts.py](../../src/a11_devops/common/contracts.py)、app.validate_input |
| 正式任务调用、角色 HTTP、结果发布 | [gateway/app.py](../../src/a11_devops/gateway/app.py) run/role_call/publish |
| 源码快照、各阶段输入、执行顺序 | [orchestration/pipeline.py](../../src/a11_devops/orchestration/pipeline.py) snapshot/execute |
| 内部 HTTP 请求解码、角色分发、报告身份验证 | [common/role_server.py](../../src/a11_devops/common/role_server.py) run |
| 各业务实现 | draft/autobuild.py、buildchecker/fullcheck.py、echecker/、mdfixer/ |
| 文件状态保存、产物元数据 | [common/artifacts.py](../../src/a11_devops/common/artifacts.py) |
| 网络和挂载 | [deploy/compose.yaml](../../deploy/compose.yaml) |

注意 app.py 引用的 server.Store 是共享实现，正式 executor 是 app.run；旧课程 reference.py 仍供离线比较，不是正式产品业务调度入口。

## 6. 如果服务部署在不同服务器怎么办？

从必要条件推导：传输方和接收方必须共同访问数据、能够确定版本、可靠传输；网络远程访问有延迟、失败和权限成本。不能再假设不同机器上的同名目录包含相同数据。

| 方案 | 适用场景 | 主要代价 |
|---|---|---|
| HTTP/JSON 直接传输 | 控制信息、少量结构化结果 | 不适合非常大的二进制/日志反复内嵌 |
| HTTP 文件流式下载 | 一对一或简单服务间文件交接 | 生产者必须提供可用的下载服务 |
| 共享网络文件系统（如 NFS） | 一定范围内统一共享 POSIX 文件语义 | 文件锁、跨机延迟、挂载/可用性依赖 |
| 对象存储（如 S3/OSS/MinIO） | 大日志、图、补丁、归档等不可变文件 | 需要对象权限、上传、生命周期、完整性管理 |
| 消息队列 | 异步调度和事件传递 | 不适合充当大量文件的主体存储 |

没有一个“永远最高效”的通用方法。大型分布式系统常用控制面与数据面分离：小型任务/元数据经 HTTP 或消息队列，文件放对象存储，传稳定对象引用、hash、commit 和版本。接收者按需下载到本地工作目录。

```text
EChecker → Object Store（上传一次报告）
    └────→ Gateway / Queue（report URI + SHA + target）
                      └────→ MDFixer（下载、验证、消费）
```

对象存储不会自动解决源码工作副本共享，修复后还需要显式交付新的项目快照或补丁；不同服务独立使用基于完整 SHA 的输入。如果再加入镜像 registry，可用固定 digest 让下游拉取 DRAFT 构建候选。要补设计任务状态存储、权限、生命周期、传输重试及清理。当前 A11 单机共享目录对资源有限的教学项目有合理性；不需要为了汇报立即改造成分布式平台。

## 7. 异常处理和接口演进

假设下游可能失联、读取超时或拒绝输入，Gateway 必须区别“根本没有开始调用”和“可能已经执行但没收到结果”。app.role_call 当前对连接拒绝/名字解析失败最多尝试三次；对读取超时不盲目重复调用（可能已产生文件），下游明确拒绝也不重复。用 job/error 表达失败的阶段、角色、尝试次数等。编排停止后续步骤，保留本轮运行证据。

原课程 E2 的 configuration_id 旨在绑定分析配置；E11/E12 历史离线参考任务仍保存相应标识，正式公开 Gateway 的 environment.json 记录镜像环境。不能声称当前每份内部/公开报告都含相同 configuration_id；若要将配置一致性提升为正式契约需补齐可追溯字段。

A/B 的历史边界：E12 最初用参考服务接受 B11 经 SSH 隧道发起的客户端请求，接入 B11 实现后正式 cJSON 联调（89 产物/210 客户端检查）；E13 双向交换 Git 项目、候选、当次报告并独立执行，B11 返回执行证据；E14 A11 将四角色独立容器部署，微服务实验增设 Gateway 与监控并实际跑正常/停机/恢复。联合 RC 因 B11 最终系统身份等缺项未发布。这些历史事实与当前独立产品版本区分。

## 8. 汇报和小规模改进

建议不要先逐条背 JSON Schema 关键字，然后突然切换到 trace。使用一次完整项目任务的流程，讲清每一个箭头的传输方式、实际 JSON、产物与语义：准备项目 → Submit → 校验和幂等 → 异步状态 → 五阶段交接 → 文件下载验证。

相比课程最初 E2 的纸面契约，实际系统实现了统一任务、角色接口、身份及版本绑定、产物完整性、失败处理和自动测试。短期最有价值的改进是 Schema 真正参与 runtime 结构验证，以及完整内部请求/响应与 manifest 契约；错误码整理和无 MD 正常终态作为下一步。所有建议尚未实施。

# 测试体系

## 1. 从第一性原理理解测试：为什么不是运行一下程序就结束？

软件实现可能出现错误，而人不可能人工穷举所有输入。每次改动又可能破坏以前已经正确的功能。我们要建立一种可重复的判定机制：

```text
给定确定输入与前置条件 I
          ↓
执行被测系统 F
          ↓
得到实际结果 A = F(I)
          ↓
与独立预期 O(I) 对照
          ↓
Assertion 判定是否符合要求
```

测试的作用是发现不符合预期的行为；有限测试全部通过不能数学意义上证明任意输入都正确。对于我们目前受限的 C/Make 能力，测试必须声明范围。

| 概念 | 作用 |
|---|---|
| Fixture | 可重复构造的输入/环境/项目 |
| Oracle | 独立的预期答案或判定依据 |
| Assertion | 把预期转换为可执行检查 |
| Test case | 输入、步骤、预期及判定组成的一项检查 |
| Regression | 保证已经修复的缺陷、已有行为不再次出错 |
| Test runner | 发现、安排执行测试并汇总结果的程序（pytest） |

例如 E3 的 Makefile 声明 main.o: main.c unused.h，而 main.c 包含 config.h。人工 Oracle 是 MISSING(main.o, config.h) 和 REDUNDANT(main.o, unused.h)。只检查错误数量等于 2 是不充分的，必须比较错误类型、目标、依赖文件；也不能让检测程序自己决定预期答案。

## 2. 从成本与定位推导测试金字塔

你的理解方向是对的。测试金字塔的核心不是规定一个固定比例，而是测试越接近完整运行环境，通常成本越高、速度越慢、失败原因越难隔离，但越接近用户真实体验；低层测试成本低、数量多、容易定位，却不能验证所有真实集成条件。

```text
                 ┌───────────┐
                 │  E2E      │  少量真实完整任务
              ┌──┴───────────┴──┐
              │ Integration    │  组件、真实工具协作
           ┌──┴─────────────────┴──┐
           │ Unit / focused tests  │  快速、覆盖局部逻辑
           └───────────────────────┘

   Contract：针对接口边界，可能是局部或跨组件
   Resilience：针对失败行为，既可 Mock 也可真实 E2E
   Benchmark：针对性能，不等同于一个金字塔层级
```

A11 的现有目录并不是严格数量意义上的金字塔。本项目真实 C/Make 工具链的 integration 用例比较多。不能为了形状好看而移动目录或补无价值测试。

| 当前分类 | 为什么需要 | 具体位置 |
|---|---|---|
| Unit | 快速定位局部解析/判定代码错误 | tests/unit/ |
| Contract | 组件独立开发时保持数据与语义约定 | tests/contract/ |
| Integration | 真实 GCC/Make/strace、角色处理器之间交互 | tests/integration/ |
| Resilience | 测试服务调用错误、重试和超时 | tests/resilience/ |
| E2E | 比较完整部署下真实业务结果 | tests/e2e/ |
| Benchmark | 正确性与速度测量，区分收益和开销 | tests/benchmarks/ |
| Fixture/support | 公共输入、独立预期、辅助和判定器，不是测试层次 | tests/fixtures/、tests/support/ |

本地实际 pytest 收集：Unit 26、Contract 44、Integration 65、Resilience 4，共 139 项；另有端到端脚本和六类 benchmark。之前真实执行 139 项及 68 个子测试通过，不要把子测试、产物和断言数量当成相同指标。

## 3. 从 make test 到测试代码的完整调用链

我们用 Make 组织工程命令，但 Make 不负责识别 Python 测试。

```text
终端 make test
    ↓
GNU Make 读取根 Makefile
    ↓
test: python3 -m pytest
    ↓
pytest 读取 pyproject.toml
    ↓
按照 testpaths 搜索 test_*.py
    ↓
收集 test_* 函数和 unittest.TestCase 方法
    ↓
准备 fixture / 参数化 / setUp
    ↓
调用测试函数 → 正式 src/a11_devops 代码
    ↓
assert / assertEqual / assertRaises 判定
    ↓
清理临时资源 → 汇总通过/失败 → 进程退出码
    ↓
Make 根据进程退出码判定命令是否成功
```

阅读 [Makefile](../../Makefile)：

```makefile
export PYTHONPATH := $(CURDIR)/src:$(CURDIR)
export A11_ROOT := $(CURDIR)

test:
	$(PYTHON) -m pytest

test-unit:
	$(PYTHON) -m pytest tests/unit
```

`-m pytest` 让 Python 执行 pytest 模块。pytest 是测试框架，不是业务服务；[pyproject.toml](../../pyproject.toml) 给出配置：

```toml
[tool.pytest.ini_options]
pythonpath = ["src", "."]
testpaths = ["tests/unit", "tests/contract", "tests/integration", "tests/resilience"]
addopts = "-q -p no:cacheprovider"
```

pythonpath 让测试导入正式的 a11_devops；testpaths 限定默认收集目录；-q 简化输出。测试可以是 pytest 风格函数、参数化用例，也可以是 unittest.TestCase 类。pytest 的 tmp_path 等 fixture 用于给每次测试独立目录；unittest setUp/tearDown/addCleanup 则准备与清理资源。

实际执行命令：`make test-unit`、`make test-contract`、`make test-integration` 分别测试对应范围；`make test` 全默认范围。也可以定位某个文件或函数：

```bash
python3 -m pytest tests/unit/buildchecker/test_fullcheck.py -v
python3 -m pytest tests/integration/test_detector.py -k original
```

这只是测试开发命令，不在本轮重新执行所有测试或修改源码。pytest 通常测试全部通过退出 0，测试失败返回非零；Make/CI 根据退出码决定本次步骤是否成功。

## 4. 各层实际实现与代码带读

### 4.1 单元测试：为什么先测试解析函数？

我们要判断 BuildChecker 的依赖归属是否正确，没必要在每次检查某个解析分支时真正启动 GCC。让被测函数的小输入可控、预计结果可独立推导。

代码 [tests/unit/buildchecker/test_fullcheck.py](../../tests/unit/buildchecker/test_fullcheck.py) 的 TestFullCheck。setUp 创建临时目录，traces() 手工生成极小的 make、cc、cc1、as 进程 trace 文件；实际调用的是正式 `execution_graph`：

```python
def test_read_and_write_in_sibling_processes_join_one_job(self):
    self.traces()
    targets, processes = execution_graph(self.folder, self.root)
    self.assertEqual(
        set(targets["unit.o"]["dependencies"]),
        {"unit.c", "needed.h"}
    )
    self.assertEqual(targets["unit.o"]["processes"], [11, 12, 13])
    self.assertEqual(
        next(p for p in processes if p["pid"] == 12)["job_pid"],
        11
    )
```

调用链是 test → traces 准备文本 → fullcheck.py:execution_graph → load_processes/trace_events 等解析 → targets/processes → 三条独立断言。它直接验证 sibling 进程读取/生成结果怎样归属同一个 compile job。没有真实编译，所以不能单凭此证明实际 GCC 系统调用与人工构造的格式完全一致。

另有 `tests/unit/test_component_oracle.py` 验证测试判定器本身：缺项、重复项、错误退出码能否被拒绝。测试质量本身也需要验证。

### 4.2 契约测试：如何从真实输入约束推出正反例？

接口要求不同提交，测试合法 SHA、非法长度 SHA、相等 SHA；报告必须属于本轮，测试当前报告、错误目标、错误版本及 upstream failed；同键同输入复用，不同输入 409；产物内容与清单一致，改动后应拒绝。

例如 [tests/contract/test_contract.py](../../tests/contract/test_contract.py)：

```python
def test_reject_old_commit(self):
    with self.assertRaisesRegex(pipeline.Failure, 'another commit'):
        pipeline.check_envelope(self.report(), 'b'*40)
```

这里 pipeline 是 import 的离线 reference 模块，它复用了 common/contracts 中的 check_envelope；测试的是共用报告校验函数。self.report 的 commit 为 a*40，与目标 b*40 不同，所以预期抛出 Failure。不是每个契约用例都经过正式 HTTP。

而 test_241880411_boundaries.py、test_client_verification.py 等进一步验证本地 HTTP 接口、幂等冲突以及下载身份。使用 Mock 的测试只验证被选择的行为，实际部署由 E2E 另行证明。第二讲指出当前 Schema 运行时一致性缺口，应补专门的结构与真实 HTTP 正反例验证。

### 4.3 集成测试：真实构建与检测怎么执行？

[test_detector.py](../../tests/integration/test_detector.py) 保存了 E7 的典型回归。使用 pytest.mark.parametrize 让同一测试在七个场景中运行。其重要逻辑：

```python
source = tmp_path / 'fixture'
shutil.copytree(FIXTURE, source)
# 按场景修改本轮副本
out = tmp_path / 'evidence'
code = main([
    'full-check', '--fixture', str(source), '--out', str(out),
    '--fail-on-findings', '--timeout', '1' if case == 'timeout' else '30'
])
report = json.loads((out / 'findings.json').read_text())
evaluate(case, code, report)
```

调用链：

```text
pytest → test_component_gate(case,tmp_path)
       → copy 固定输入，按 case 修改
       → buildchecker/cli.py:main
       → build_parser().parse_args
       → fullcheck.py:full_check
           → 准备输入副本
           → execute(make clean)
           → execute(strace 跟踪 make -p app，stdout 写 make-db.txt)
           → 同一构建生成 trace 和 Make 数据库
           → analyze → execution_graph / declaration_graph
           → 写 findings、图、原始 trace/日志
       → 返回 CLI code
       → tests/support/component_gate.py:evaluate
       → 检查预期状态、具体 findings、证据和退出码
       → pytest PASS/FAIL
```

七组场景：原始三次必须得到精确 MD/RD；修复后清空两条错误；构建失败、超时、多输出超出范围均得到预期状态。其中发现 MD/RD 时 BuildChecker status=SUCCEEDED、CLI fail-on-findings 退出 1，测试仍然 PASS（符合预期）。因此需要区分业务成功、命令退出码与测试结果。

真实调用与 Unit 互补，提供操作系统、工具链及算法组合的实际证据；代价是需要 Linux、GCC、GNU Make 和 strace。

### 4.4 EChecker 的正确性/复用，以及 MDFixer 修复

增量测试必须同时回答：结果对不对、是否真的减少了工作。test_incremental_profile.py、test_cache_reuse.py、test_cjson_profile.py 比较独立图/错误集合、added/resolved、旧缓存是否被修改、复用或刷新。调用正式 scan 函数（teaching/cjson），部分测试实际执行 gcc -MM。

MDFixer 应证明正确补丁可以应用、重新构建、功能测试和重检通过；错误补丁被拒绝时原文件保持不变。test_member100.py、test_role_services.py 等覆盖这些行为。cJSON profile 许多用例使用微型仿真源码，不能声称每次都执行完整上游项目。

Mock 与 Spy 的区别（应能解释实际效果）：

- Mock 用受控替代品返回给定行为，比如连接失败或超时。
- Spy 在保留真实调用的同时记录次数和参数，例如 patch.object(..., wraps=真实函数)。
- Patch 必须作用于被测函数实际查找的名称，而不是任意一个同源别名。

我们上一讲独立复核发现一个真实的测试回归：test_cache_reuse.py 监视 tests.support.profile.run，但正式 scan 在 teaching.py 直接查找自己的 run。辅助别名记录 0 次，不能据此证明 gcc -MM 未执行。实际复核监视 teaching.run，复用时两次工具检查但 gcc -MM 为 0，fresh scan 有 2 次 gcc -MM；因此本例实现确实复用，旧监视断言可能虚假通过。短期调整监视实际调用点并加入 fresh scan 正向对照，不要只追求 PASS 数。

### 4.5 韧性测试：模拟失败与真实失败有什么区别？

[test_gateway.py](../../tests/resilience/test_gateway.py) 使用 patch.object(gateway.opener,'open',side_effect=...) 控制下游调用结果，调用正式 role_call。连接拒绝断言三次尝试及 DOWNSTREAM_UNAVAILABLE；读超时断言一次尝试及 DOWNSTREAM_TIMEOUT；恢复场景检查最终成功。Mock 不验证真实网络，只针对重试/错误分类逻辑。

这与下一层的真实停止容器不是重复测试：一个用于快速控制特定异常，一个验证实际部署和任务组合。

### 4.6 E2E：调用真实系统，不再只拼装测试对象

`make test-e2e` 不使用默认 pytest 的 testpaths，而执行 `python3 -m tests.e2e.acceptance`。

[acceptance.py](../../tests/e2e/acceptance.py) 实际流程：

```text
prepare → 创建独立 data/work、合成 Git 历史及 Dockerfile
   ↓
独立 Compose project + 随机回环宿主端口
   ↓
启动实际 API、四角色及 Prometheus/Grafana
   ↓
client.collect → POST /v1/jobs → Store/编排 → 真正的 HTTP 角色
   ↓
normal → stop 本次 EChecker → down → start → recovered
   ↓
校验三个任务的终态、身份、报告、产物 SHA、精确最终 RD
   ↓
verify_evidence 重算详细服务器制品 → 检查指标 → 清理临时栈
   ↓
保存 summary.json、请求、状态、日志、下载记录和指标证据
```

本次是隔离项目，不影响原有正式服务。正常、恢复必须成功；停机任务按定义 FAILED，三次连接失败，整项故障韧性测试则合格。Prometheus up=1→0→1、成功 2/失败 1、Grafana 健康，与业务任务状态共同验证恢复。代码调用正式 Gateway 和实际角色，这一层能发现例如 Git 宿主/容器所有权不一致的问题（重构 PR 确实发现并修复过）。

但默认真实 E2E 是生成教学项目，不代表所有 B11 实际项目及 C1—C8 每次完整重新运行。课程真实交叉测试保留为历史证据。将更复杂的真实项目加入定期回归是后续计划。

## 5. Benchmark：从正确性到性能为什么要单独设计？

要证明增量检测有用，需要比较同样的输入、同一配置下的两种方法，并验证结果正确。性能不能用测试数量、报告大小或观察到的 trace 数量代替。

E10 A 轨道要求六种累计变化场景，每种重复五次：

| 变化 | 预期 |
|---|---|
| unchanged | 复用 |
| body | 普通函数体变化不影响依赖，复用 |
| include | 新 include 改变依赖，刷新 |
| declaration | 更新声明图，复用实际读取图 |
| flags | 编译参数变化需刷新 |
| header | 当前保守策略刷新 |

```text
make bench
  → python3 -m tests.benchmarks.run
  → fixture + Git 基线
  → 6 类连续提交变化
      → measure_case(..., scan)
      → 每次 incremental 用相同历史 baseline、full 不使用缓存
      → 保存两份结果 + compare_reports + expected_case
  → full_check 真正 strace 动态检测最后目标
  → project_buildchecker + compare_reports
  → performance_summary
  → matrix_gate 重新检查全部原始证据
  → results.csv / performance-summary.csv / gate.json
```

代码 [benchmarks/run.py](../../tests/benchmarks/run.py)、[support/validation.py](../../tests/support/validation.py)。compare_reports 比较实际图、声明图、错误集合的完整规范化内容，不比较单纯数量；即使 incremental 和 full 一致也要和独立 expected_case 比较，避免两个同源实现一起错。matrix_gate 检查 30 对报告、60 个原始文件、固定基线链和末尾动态复检。

计时口径是 EChecker scan 的 wall time，含 Git、编译器检查、解析、gcc -MM，不是完整 clean build，不是 strace 成本，也不是整个微服务 E2E。每类 5 次记录中位数、min、max，speedup=全量扫描中位数/增量扫描中位数。最近本地测试中可复用场景约 7—8 倍、刷新场景接近 1 或略慢，说明不能笼统宣传所有场景加速。应分别设计 BuildChecker strace 前后真实构建对照，业务章节再讲具体计时设计。

## 6. 测试、CI、质量门禁：什么时候触发，谁决定？

测试负责输出可判定结果；CI 是自动执行及汇总；门禁以这些结果作为准入依据。比如 E7 的 evaluate 决定检测回归是否合格，E10 的 matrix_gate 判定全量/增量报告与 Oracle 是否一致，产品质量门禁决定当前提交是否通过完整检查。

| 操作 | 实际触发 |
|---|---|
| 本地编辑或 Commit | 不自动测试，按需手动 make test 等 |
| push 尚无 PR 的任务分支 | 当前 Product CI 不触发 |
| 创建、更新面向 main 的 PR | 自动 GitHub Actions |
| 合并 main | 自动再次 CI |
| 手动 make ci | 本地执行相同质量检查，但不能替代 GitHub required check |
| 手动 benchmark workflow / make bench | 完整六类矩阵，当前非每次 PR 必需 |
| 点击 Merge | GitHub 自动检查最新必需 CI 及其他保护条件 |
| 手动候选打包 Workflow | 先 make ci，成功后打包 |

根 Makefile 的 ci → scripts/ci.py 执行语法、源码/历史密钥检查、构建镜像、镜像检查、镜像内 pytest（网络隔离及 strace 所需 capability）、正式端到端验收、运行日志检查，任何必要步骤非零停止并保存质量门禁记录。

GitHub Workflow 以 product-quality-gate 命名相应 CI Job；main 保护读取这一必需检查结果。Benchmark 的完整计时独立，不是强制门禁。详细 CI/发布机制留到第六、第七部分。

## 7. 回看课程要求和当前测试体系的连续性

| 课程要求 | 当前对应 |
|---|---|
| E2 合法/非法契约 | tests/contract/ |
| E3 baseline、Oracle、真实提交 | tests/fixtures/、dev/fixtures.py、独立 tests/support/ |
| E4 冒烟、工具链可用性 | CLI/unit/real detector、统一镜像 |
| E5—E7 真实依赖证据、多种异常 | unit/buildchecker/、integration/test_detector.py |
| E8—E10 复用、刷新、MD 修复、一致性与性能 | integration/test_incremental_profile.py、test_cache_reuse.py、benchmarks/ |
| E11—E12 角色集成、真实项目、API | contract/、integration/、e2e/ |
| E13 C1—C8 交叉测试与缺陷回归 | 契约、角色/修复异常、运行日志扫描、历史证据 |
| E14 和微服务：四服务、停机恢复与指标 | tests/e2e/acceptance.py |

E13 C1—C8：对方项目、旧报告、哈希错误、超时、错误补丁、假值扫描、失败隔离、幂等冲突。这是按失败风险分类的测试目标，不是单独的目录层次。当前有多项对应自动回归，但仍不能宣称生产 CI 每次完整覆盖双方真实项目、全部历史测试。

## 8. 当前问题、改进与汇报

现有体系已比课程阶段的分散脚本更便于维护：统一正式源码、独立 Oracle、测试判定器回归、局部模拟与真实构建互补、真实端到端自动运行、保留原始证据。

优先小改进：

1. 修复教学 profile 的缓存 Spy 观察对象问题、补正向用例，先使已有测试真正有效。
2. 补 DRAFT 候选验证的失败分类、错误输出和超时收尾等关键负例，添加真实 cJSON 周期性回归；不追求盲目扩大数量。
3. 加入简明业务能力→测试映射及按需的覆盖率度量；没有现成覆盖率数据就不虚构覆盖率。Benchmark 用于分析，避免把不稳定的速度比变成每次 PR 硬性门槛。

汇报用一根主线：先以 E3 的独立 Oracle 说明怎样定义正确 → 从 `make test` 带读一次 Unit、Contract、Integration 真实调用 → 用 E10 解释增量/全量为何需要独立对照 → 最后用真实 E2E 展示停机恢复，并指出测试与质量门禁的分工。这样体现整个工程如何从待验证的需求逐步走向可交付系统。

后续复习或展开汇报时，仍然遵循“问题与必要条件 → 方案选择 → 实际代码数据流程 → 独立证据 → 限制与改进”的结构。源代码、运行历史和未来设想必须明确区分。
