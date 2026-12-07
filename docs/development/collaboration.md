# A11 产品工程协作规范

从 #59 起，现行规则适用于独立维护的 A11 平台。课程阶段原规则和审批记录保持不变，见 `docs/course/` 与 `course-final-2026`。

## 工作链路

Issue 明确目标、负责人、范围、验收 → 从最新 main 建立任务分支 → 实现和验证 → Commit → PR → 作者自查（或同伴评审）及必需 CI → 合并。不得直接推送 main，也不得使用管理员绕过必要检查。一个 Issue 可分阶段提交；部分成果用 `Refs #N`，全部验收的 PR 用 `Closes #N`。

分支：`<type>/<issue>-<short-description>`；type 使用 feat、fix、refactor、test、docs、build、ci、chore。Commit：`type(scope): description`，正文 `Refs #N`。保持改动可追溯、范围单一。PR 默认 squash merge；需要保留演进历史时可使用普通合并。

## 评审与门禁

- 作者必须实际阅读 Files changed、检查验收、兼容性、失败处理、敏感信息和测试证据，并在 PR 记录自查结果。
- 非作者评审推荐但不是普通任务的强制合并条件。作者自查不是 GitHub 的 Approve，禁止虚构他人批准。重大接口、权限或发布变化建议邀请其他维护者审阅。
- 所有必需 CI 必须通过，分支须满足最新 main 规则，讨论全部解决。保留管理员约束，禁止强制推送和删除 main。
- GitHub Settings → Branches → main 管理规则；必需检查由 `ci.yml` 产生。变更名称先让新检查通过，再更新保护，最后移除旧检查，禁止形成无必需检查窗口。
- 本地数据、环境凭据、镜像缓存、运行日志及交付包不得纳入 Git。AI 辅助如实记录，不把参考代码运行冒充个人原创。

## 开发与发布

使用根目录 Makefile 和 `docs/development/README.md`。稳定 API 的破坏性变更需明确版本策略与兼容测试；架构决策写入 `docs/adr/`。候选发布必须基于干净 SHA、经过验证的镜像和质量门禁，按操作手册部署和监控；不混用课程联合候选与 A11 独立版本。
