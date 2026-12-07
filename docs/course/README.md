# 历史课程资料与迁移索引

课程最终源码/证据基线：[`course-final-2026`](https://github.com/MaxizYB/DevOps_A11/tree/course-final-2026)（`a15f50d8a79b8658e09d5b9fefd3b2fe8caac047`）。原目录和运行命令从该 tag 取得，不在当前产品树内执行旧实验脚本。课件、个人报告、原始验收摘要、Backlog、旧协作规范等按原字节保存于本目录；其中的相对路径和命令以当时源码快照为准。原始本地忽略的 ZIP、`work/`、`data/` 与其他材料不移动、不提交、不删除；期末报告及提交版本仍对应历史运行。未发布的 B11 联合候选 `v0.9-rc` 状态不更改。

| 课程阶段 | 正式产品对应位置 |
|---|---|
| E2 | contracts/public、internal、common/contracts；旧契约在 course/contracts |
| E3 | tests/fixtures、测试 Oracle |
| E4 | deploy/images、根 Makefile、doctor、依赖锁 |
| E5–E6 | src/a11_devops/buildchecker，合并历史既有 cwd/symlink 拒绝回归 |
| E7 | tests/unit、integration、resilience 与统一 CI |
| E8–E10 | echecker、mdfixer、tests/support/validation、bench |
| E11–E12 | common/artifacts、gateway、orchestration/reference（离线） |
| E13–E14 | orchestration/pipeline、common/role_server、交接及证据工具、examples/config-probe |
| 微服务 | gateway/app、deploy/compose.yaml、deploy/monitoring |

迁移原则：业务算法保持已验收范围；移植原有解析、精确 Oracle、缓存失效及复用、真实构建、补丁拒绝、契约和下游重试测试。历史个人证据打包、临时实验专属入口与重复测试保存在基线 tag，不再重复运行于产品 CI。产品镜像不包含历史源码副本。原历史契约的两份验证脚本仍可对归档做明确回归，但不与当前产品接口混淆。

若需复现旧实验，可在独立目录 `git worktree add --detach <新目录> course-final-2026`，从该目录按历史 README 执行。不要将旧执行入口带回日常开发路径。
