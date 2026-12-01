# 微信 AI 分身桥 · 管理面板与配套页面

基于开源桥 [`gfydfhcf/wechat-ilink-muse-bridge`](https://github.com/gfydfhcf/wechat-ilink-muse-bridge)（MIT）封装的一套配套工程：守护进程对接免费大模型，附带一个免依赖的图形化后台和一张对外静态介绍页。

> 仅用于个人学习与自用。接入第三方即时通讯平台时，请遵守对应平台的服务条款与当地法律法规。

## 组成

| 路径 | 作用 |
| --- | --- |
| `admin_panel.py` | 本地图形后台（标准库 `http.server`，无第三方运行依赖）：查看进程/登录/主人/模型、收发审计、对话历史、运行日志，修改模型配置并重启桥、清空历史 |
| `web/index.html` | 对外静态介绍页（纯静态，无后端） |
| 上游桥 | [`gfydfhcf/wechat-ilink-muse-bridge`](https://github.com/gfydfhcf/wechat-ilink-muse-bridge)：CLI 客户端 `ilink.py` 与守护进程 `daemon.py`，源码与协议以上游仓库为准（MIT） |

## 环境要求

- Python 3.10+
- 依赖：`cryptography>=41`（上游 `requirements.txt`）
- 大模型使用 OpenAI 兼容接口；示例为硅基流动免费档 `Qwen/Qwen2.5-7B-Instruct`

## 快速开始

1. 先克隆上游桥仓库并安装其依赖（命令细节见上游 README）。

2. 在桥目录下创建 `.env.llm`（**不要提交到仓库**），示例：

   ```bash
   export LLM_API_KEY="sk-你的密钥"
   export LLM_BASE_URL="https://api.siliconflow.cn/v1"
   export LLM_MODEL="Qwen/Qwen2.5-7B-Instruct"
   export LLM_SYSTEM_PROMPT="你是一个微信聊天助手，回复简短、口语化，用中文。"
   export MERGE_WINDOW=1
   ```

3. 扫码登录并绑定主人白名单：

   ```bash
   python3 ilink.py qrcode
   python3 ilink.py login <qrcode>
   python3 ilink.py bind
   ```

4. 以 `--llm` 模式常驻运行桥：

   ```bash
   set -a; source .env.llm; set +a
   python3 daemon.py --llm
   ```

5. 启动本地后台（默认 `127.0.0.1:8088`，仅本机访问）：

   ```bash
   python3 admin_panel.py
   ```

## 后台功能

- 进程状态、登录时间、主人白名单、当前模型展示
- 收发审计记录（`data/send_audit.jsonl`）
- 对话历史（`data/llm_history.json`）
- 运行日志查看（`data/daemon.log`）
- 修改模型 / BaseURL / 合并窗口 / 系统提示词，保存后重启桥；单独重启；清空历史

## 数据与安全

- 运行数据位于桥的数据目录：登录态 `session.json`、主人 `owner.json`、历史 `llm_history.json`、审计 `send_audit.jsonl` 等。
- 仓库内**不包含**任何密钥、登录态、主人标识或隧道地址；这些只在本地 `.env.llm` 与数据目录中保存。
- 主人白名单为空时，入站消息会被全部丢弃；首次部署务必先完成 `bind`。

## 目录说明

```
repo/
├── README.md
├── LICENSE                 # 本项目附加代码（MIT）
├── .gitignore
├── admin_panel.py
└── web/index.html
```

上游桥的 `ilink.py`、`daemon.py` 及测试位于原开源仓库，不在本仓库内重复分发。

## 许可

上游桥源码沿用其原始 MIT 许可。本仓库中新增的管理面板与页面代码同样以 MIT 发布。
