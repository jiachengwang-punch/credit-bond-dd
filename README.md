# Credit Bond DD

信用债投资监控与机会发现看板。项目提供行情监控、OFR 与估值比较、批复额度使用、组合风险、压力测试、风险预警及 AI 主体初筛等功能。

## 隐私边界

公开仓库只包含程序代码和脱敏示例，不包含以下本地数据：

- DM、DeepSeek 等 API 密钥
- 持仓、批复名单、黑名单、投资政策及历史批复文件
- 根据上述资料生成的数据快照和运行缓存
- 本机构的具体投资准入阈值

请勿移除 `.gitignore` 中对应规则。启用 AI 外发前，应确认输入内容符合本机构的数据安全要求。

## 环境要求

- Node.js `>=22.13.0`
- Python `>=3.11`
- DM Python API 客户端及有效授权

## 本地配置

1. 安装前端依赖：

```powershell
npm install
```

2. 创建 Python 环境并安装数据服务依赖：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

3. 创建仅保存在本机的配置文件：

```powershell
Copy-Item dmapi.example.txt dmapi.txt
Copy-Item deepseek.example.txt 'deep seek.txt'
Copy-Item backend\policy_rules.example.txt backend\policy_rules.local.txt
```

在复制后的文件中填入真实密钥和已批准的准入规则。不要修改或提交示例文件来保存真实值。

4. 准备本地数据文件：

```text
参考资料/
  holdings.xlsx
  approval_universe.xlsx
```

也可以通过环境变量指定其他位置：

- `CREDIT_BOND_REFERENCE_DIR`
- `CREDIT_BOND_HOLDINGS_FILE`
- `CREDIT_BOND_APPROVAL_FILE`
- `CREDIT_BOND_AS_OF`（格式 `YYYY-MM-DD`）

生成本地数据快照：

```powershell
.\.venv\Scripts\python.exe scripts\build_source_snapshot.py
```

## 启动

先启动 Python 数据服务：

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

再启动看板：

```powershell
npm run dev
```

访问 `http://127.0.0.1:4173/`。

## 验证

```powershell
npm test
```

## 重要提示

AI 输出仅用于初筛和辅助研究，不能替代授信审批、合规审查、交易授权或人工尽调。
