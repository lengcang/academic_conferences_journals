# 软工与测试 · 会议与刊物截稿追踪与北京时间自动提醒工具

专为软件工程（Software Engineering）与软件测试（Software Testing）领域打造的 **0 元免费、长期稳定、PC/安卓双端自适应（PWA）** 投稿截稿追踪与非邮件原生弹窗提醒系统。

- 详细架构规划请参阅：[PLAN.md](./PLAN.md)
- 0 元上线与微信推送配置请按步骤操作：[DEPLOY_GUIDE.md](./DEPLOY_GUIDE.md)

## 核心特性

- **四大类全覆盖**：
  1. 国际软工/测试学术会议（`ccfddl` + `se-deadlines` + `conf.researchr.org` 官网直抓校验）
  2. 国际顶刊专刊（Special Issue / Journal-First，来自 WikiCFP 及 TSE/TOSEM/JSS/IST/EMSE/STVR 官方页）+ 常年征稿期刊目录
  3. 国内权威会议与中文核心期刊专刊（ChinaSoft、Internetware、《软件学报》《计算机学报》等）
  4. 国内外软件测试行业大会（TestingConferences / STAREAST / EuroSTAR / MTSC / QECon）
- **自助添加自定义网址**：网页端随时添加自己关注的会议或刊物并填好网址，支持实时试识别 + 云端三级智能解析（学术模板 → 中英文规则引擎 → 可选 AI 抽取 + 手动覆盖）。
- **严格北京时间（UTC+8）**：精准换算 `AoE (UTC-12)` 等国际时区为北京时间，并附带原时区参考。
- **4 节点精准非邮件提醒**：摘要截稿前 30 天 + 全文截稿前 30 天 + 截稿前 7 天冲刺 + 截稿延期/变动即时提醒（带幂等去重日志，防漏发防刷屏）。
- **多端原生消息推送**：内置支持 **WxPusher（微信直接弹窗）**、PushPlus、飞书/钉钉/企微群机器人、ntfy 以及 `.ics` 系统日历订阅。

## 本地开发与调试命令

### 1. 运行 Python 采集器与单元测试
```powershell
pip install -r collector/requirements.txt
python -m pytest collector/tests -v

# 离线模式生成预览数据（不发网络请求、不发真实通知）
python -m collector.main --offline --dry-run

# 联网真实抓取演练（仅打印提醒内容，不发送外部推送）
python -m collector.main --dry-run

# 测试解析任意一个会议/期刊网址
python -m collector.main --parse-url "https://conf.researchr.org/home/issta-2027"
```

### 2. 启动前端双端网页看板（含本地模拟 EdgeOne API）
```powershell
cd web
npm install
npm run dev
```
打开浏览器访问 `http://localhost:5173`，即可在本地完整体验倒计时看板、年度时间轴、自定义网址增删改和提醒策略开关。
