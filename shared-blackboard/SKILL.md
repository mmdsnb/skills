---
name: shared-blackboard
description: 跨 agent 工具共享的记忆与记录路由，替代无法跨工具延续的会话记录与工具内置 memory。回答依赖既有事实（配置、机器、项目背景、已定方案、偏好、「上次/之前」）时先检索；用户要求记下来/沉淀/交接，或出现排障验证通过、被纠正的长期偏好、方案取舍、非显然的坑、工作中断时，判断写入 Obsidian vault、项目 AGENTS.md、docs/ 或进度文件。不适用于整份起草或校准 AGENTS.md（归 agents-md-reflect）、一次性调试输出、代码或 git 可直接得出的内容、凭据。
---

# 共享黑板

会话记录与工具内置 memory（如 `save_memory`）不跨工具，需要延续的信息只写文件。同一事实只写一处，别处留指针。

## 读

- 在工程目录内：读 `AGENTS.md` 指向的进度文件（默认 `docs/progress.md`）。
- 问题可能依赖既有事实：先查 vault 再答。

```sh
rg -l --glob '*.md' --glob '!00 Inbox/**' --glob '!40 Archive/**' '<实体名|主机名|服务名|别名>' ~/obsidian-second-brain
```

- 换 2–3 组关键词，全称简称都试；命中后读全文，只顺着正文 `[[链接]]` 读关联笔记，不批量扫目录。
- 日记（`00 Inbox/日记/`）只在用户提到具体日期时读。
- 回答开头写「据 vault：<笔记名>」；无命中写「vault 无记录」，不拿本地残留冒充。
- 读到过时值、死路径、失效方案：答完提议修正或归档到 `40 Archive`。

## 写：按顺序判断，第一个「是」即落点

```
0. 下个 agent 冷启动缺了这条，会做错或多摸索 5 分钟以上？  否 → 不记
1. 离开当前工程仍有用？                                  是 → vault（有终点的项目 → 10 Projects 卡片；其余 → 20 Areas / 30 Resources）
2. 每次会话都必须遵守？                                  是 → 项目 AGENTS.md
3. 是当前任务的状态或交接？                              是 → 进度文件
4. 其余                                                  → 项目 docs/
```

- 不在任何工程目录：只走 vault。
- 跨两个作用域（如在项目里发现机器层面的坑）：事实写在所属作用域，另一处留一句指针。
- 用户纠正只记会再次出现的（偏好、规范），一次性口误不记。

## 写 vault：先提议，确认后提交

额外要求：半年后仍有效、检索无重复。提议写清目标路径与改动要点；用户确认即授权写入该文件并单文件 commit & push，不碰 vault 内其他未提交改动。

新建或重构笔记前先读 `<skill_dir>/references/vault-writing.md`（落位、结构、格式）。

```sh
cd ~/obsidian-second-brain && git pull --rebase --autostash
# 改文件，更新 frontmatter updated
git add -- "<文件>" && git commit -m "memory: <动作> <实体> [by <模型/客户端>]" && git push
```

- message 末尾标 `[by <模型/客户端>]`，拿不准版本号用已知简称，不编造；禁止用 `git -c user.name` / `user.email` 改作者。
- 过时运行值直接覆盖（git 即历史）；支撑现行方案的前提约束、被排除方案与重评条件必须保留。
- push 被拒：`git pull --rebase --autostash` 后重试一次；冲突则 `git rebase --abort` 并报告，不自行合并。

## 写项目：直接写，回复里留痕

- 每次写入后在回复里加一行：「已记入 <文件>：<要点>」，便于用户否决。
- `AGENTS.md` 只放约束与指针，不放进度与长文。
- 进度文件覆盖写当前状态，不追加流水。
- 仓库不属于用户（客户/共享仓库）时，先问写在哪、是否加入 `.gitignore`。
- 首次建进度文件或追加 `AGENTS.md` 前，先读 `<skill_dir>/references/project-local.md`。

## 异常

- vault 或 git 缺失：停止并确认路径（新机器先克隆到 `~/obsidian-second-brain`），不写到别处。
- 用户坚持有记录但无命中：换关键词再搜一次，仍无则报「vault 无记录」。
