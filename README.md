# Skills

个人 agent skills 合集，支持 opencode、qoder CLI 等 agent 工具。

## 安装

```bash
# 安装单个 skill
npx skills@latest add mmdsnb/skills --skill=shared-blackboard

# 安装所有 skills
npx skills@latest add mmdsnb/skills --skill='*'

# 安装到指定 agent
npx skills@latest add mmdsnb/skills --skill=shared-blackboard -a qoder
```

## Skills 列表

| Skill | 说明 |
|-------|------|
| [shared-blackboard](shared-blackboard/) | 多作用域共享黑板：统一路由全局 Obsidian vault 与项目局部 AGENTS.md / docs / 进度文件 |
| [agents-md-reflect](agents-md-reflect/) | 从会话与项目产物还原项目真实意图，起草 AGENTS.md 定位段并给规则差异与证据 |
| [voter](voter/) | 局域网人工复核：单题或批量逐条投票，图片 + Markdown、进度/跳过/总览，结果 JSON |

## License

MIT
