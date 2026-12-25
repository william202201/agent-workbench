**中文** | [English](README_EN.md)

# Agent Workbench

一个面向虚构客服工单的 AI Agent 工作台。模型可以读取工单、提出状态变更；实际写入必须经过独立的人工审批。

[![CI](https://github.com/william202201/agent-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/william202201/agent-workbench/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

![实际运行截图](docs/demo.jpg)

这是使用 AI 辅助开发的学习与作品集项目。示例资料和工单（预置 `T-101`～`T-104`）均为虚构；没有企业使用量、真实客户或生产效果的声明。

## 快速开始

需要 Python 3.11+，运行时零第三方依赖。克隆后进入项目根目录，无需安装包：

```bash
git clone https://github.com/william202201/agent-workbench.git
cd agent-workbench
python -m agent_workbench serve
```

浏览器打开 http://127.0.0.1:8012 。默认离线模式，无需密钥，也不会产生模型调用费用。点击页面上的“启动任务”，然后批准或拒绝提案即可演示。

## 实现了什么

- 三个工具：搜索工单、读取工单、提出状态变更。
- Responses API 多轮工具调用，保留推理上下文。
- 最多 6 轮模型响应 / 8 次工具调用，重复调用结果复用。
- SQLite 持久化运行记录、工具参数、结果、延迟与 token 用量。
- 待审批提案，批准/拒绝、1 小时有效期、版本冲突检测与重复审批保护。

离线模式使用固定的工具调用脚本，演示读取工单并在输入包含 `处理`、`更新`、`in_progress` 或 `triage` 等关键词时提出 `in_progress` 变更，不具有自然语言规划能力。在线模式由模型选择工具。模型没有审批工具，也不能直接改写工单；页面和 CLI 的审批操作独立于模型循环。

## CLI 演示

首次运行会自动初始化 `T-101`～`T-104` 四条示例工单：

```bash
python -m agent_workbench run "读取 T-101 并开始处理"
# 从输出复制 proposal_id，再执行；不加 --approve 表示拒绝
python -m agent_workbench decide PROPOSAL_ID --approve
# 从输出复制 run_id，查看持久化记录
python -m agent_workbench inspect RUN_ID
```

可在子命令之前添加 `--db /path/to/demo.sqlite3`，切换 SQLite 文件。服务默认只监听本机地址。

## 接入真实模型

在**服务器终端**设置环境变量；`.env.example` 只提供字段示例，程序不会自动读取 `.env`。

```bash
export OPENAI_API_KEY="your-api-key"
export OPENAI_MODEL="a-model-you-have-access-to"
python -m agent_workbench serve --live
```

模型需要支持 Responses API 的 function calling。选择你的账号实际有权限的模型；密钥不要提交到 Git。在线模式会将任务及被读取的工单内容发送到 OpenAI，并可能产生费用。请求关闭服务端响应存储 `store=false`，这不等于供应商整体零保留。HTTP 失败不自动重试，避免重复费用与误执行。

接口格式参考官方文档：[Responses API](https://developers.openai.com/api/docs/guides/migrate-to-responses)、[Function calling](https://developers.openai.com/api/docs/guides/function-calling)。当前交付验证包含离线运行与模拟接口契约，**没有使用真实 API Key 完成在线调用验证**。

## 验证与设计

```bash
python -m unittest discover -s tests -v
```

本地 Python 3.13 上 20 项测试通过，包含真实回环 HTTP 集成测试。GitHub Actions 配置为 Python 3.11 / 3.13；远端运行结果以 CI 为准。

- [架构与取舍](docs/architecture.md)
- [验证记录](docs/verification.md)
- [演示步骤与设计取舍](docs/walkthrough.md)

## 边界与后续工作

执行为同步、短任务流程；未实现后台队列、流式输出、重启后自动续跑或生产级权限管理。进程异常退出的运行可能停留在 running 状态，其提案无法审批。审批后不会自动继续模型对话。模型最终文字仍可能描述错误，真实写入状态以数据库和审批记录为准。

内置 HTTP 服务用于本地开发，缺少登录、限流与正式的部署网关，不能直接作为公网服务。提示中区分数据和指令只能降低风险，不能彻底解决提示注入。页面以纯文本渲染模型/文档内容；服务检查 Host、Origin 与 JSON 请求大小。

下一步建议：增加可重启任务队列、角色权限与模型行为评测，衡量任务成功率、审批绕过率和调用成本。

## License

MIT。欢迎提交可复现的问题或改进。
