# BSC 自动跟单机器人 (方程式新闻 Telegram 版)

这是一个全自动的 BSC (Binance Smart Chain) 抢购脚本，专门用于监听“方程式新闻” (@BWEnews) 等 Telegram 频道。一旦频道发布包含新币合约地址的消息，脚本会自动在毫秒级内完成购买，无需人工干预。

## ✨ 核心功能 (旗舰版)

1.  **极速响应 (Zero-Delay)**：
    *   **启动即授权**：脚本启动时自动检查并完成 USDT 无限授权。真正抢购时**跳过授权步骤**，直接发射交易。
    *   **毫秒级监听**：使用 Telethon 协议直连 Telegram 服务器，消息推送零延迟。

2.  **智能狙击 (Sniper Mode)**：
    *   **全方位防貔貅 (Honeypot Protection)**：
        *   **流动性检测**：自动检测 LP 池流动性，少于设定值（默认2000U）不买，有效过滤假盘。
        *   **双向模拟**：交易前不仅模拟买入，还**模拟卖出**。如果模拟卖出失败（说明无法卖出或税率过高），脚本会自动拦截，拒绝买入。
    *   **自动重试**：如果开盘瞬间没加池子，脚本会以 0.5秒/次 的频率循环重试，直到买入成功。

3.  **抢跑与加速**：
    *   **Gas 贿赂**：支持在当前网络费基础上额外增加 Gwei (小费)，确保交易优先打包。
    *   **节点优化**：支持配置付费/私有节点 (如 GetBlock)，告别公共节点拥堵。

---

## ⚠️ 风险警告 (必读)

1.  **私钥安全**：脚本需要您的钱包私钥来签名交易。**请务必使用全新的、只有少量资金的专用钱包运行脚本。** 不要使用存有大量资产的主钱包！
2.  **本金风险**：新币（土狗/Meme）风险极高，可能面临“貔貅盘”（无法卖出）、撤池子、瞬间归零等风险。请做好归零心理准备。

---

## 📋 准备工作

### 1. 安装依赖
确保安装 Python 3，然后进入目录安装依赖：

```bash
cd fangchengshi
pip install -r requirements.txt
```

### 2. 准备钱包
建议创建新钱包，并转入：
-   **BNB**: 约 0.02 - 0.05 BNB (用于 Gas 费)
-   **USDT**: 您想用于购买代币的 USDT 金额 (例如 10 U)

### 3. 获取 Telegram API
为了让脚本能登录您的账号监听消息，需要申请 API：
1.  登录 [my.telegram.org](https://my.telegram.org)
2.  点击 **API development tools**
3.  随便填 App title/Short name，点击 Create
4.  复制获取到的 **App api_id** 和 **App api_hash**

### 4. (可选) 获取高速节点
推荐使用 **GetBlock** 免费节点 (每天4万次请求)，速度远超公共节点。
1.  注册 [GetBlock.io](https://getblock.io/)
2.  创建 BSC Mainnet 项目，获取 JSON-RPC 地址 (例如 `https://go.getblock.io/xxx`)

---

## ⚙️ 配置脚本

打开 `telegram_sniper.py` 文件，修改开头的配置区域：

```python
# Telegram API 配置
API_ID = '您的App api_id'
API_HASH = '您的App api_hash'
TARGET_CHANNEL = 'BWEnews'     # 监听频道

# 钱包配置
PRIVATE_KEY = "您的私钥"        # ⚠️ 注意安全
BUY_AMOUNT_USDT = 10           # 单次购买金额 (USDT)

# BSC 节点 (强烈建议替换为 GetBlock 地址)
BSC_RPC_URL = "https://bsc-dataseed.binance.org/" 

# ⚡ 策略配置
SLIPPAGE_TOLERANCE = 25        # 滑点容忍度 (25% 适合新币)
MAX_RETRIES = 60               # 抢开盘最大重试次数
MIN_LIQUIDITY_USDT = 2000      # 🛡️ 最小池子金额 (USDT)，池子太小(貔貅)不买
GAS_BRIBE_GWEI = 5             # ⛽ 贿赂/加速：额外加多少 Gwei Gas费
```

---

## 🚀 如何使用

1.  **配置完成并保存**。

2.  **启动脚本 (预热)**：
    ```bash
    python telegram_sniper.py
    ```
    *   **首次启动**：
        1.  脚本会自动检查 USDT 授权。如果未授权，会自动发起一笔授权交易（需等待约 10秒）。
        2.  提示输入手机号登录 Telegram。
    *   **看到以下提示即为就绪**：
        ```
        ✅ USDT 授权额度充足，随时可以开火！
        ✅ Telegram 已连接! 正在监听频道消息...
        🛡️ 安全配置: 最小流动性要求 > 2000 USDT
        ```

3.  **挂机等待**：
    *   一旦监听到消息，脚本会瞬间触发：提取地址 -> 检查池子 -> (通过) -> 双向模拟(买/卖) -> (通过) -> 发送交易 -> 成交。

---

## ❓ 常见问题

**Q: "检测到貔貅风险" 是什么意思？**
A: 说明脚本在模拟阶段发现**无法卖出**该代币（模拟卖出失败）。脚本为了保护您的本金，自动取消了买入操作。

**Q: GetBlock 节点怎么填？**
A: 将代码中的 `BSC_RPC_URL` 变量值替换为您在 GetBlock 后台获取的 URL 即可。

**Q: 交易失败 (INSUFFICIENT_OUTPUT_AMOUNT)？**
A: 滑点不够。新币开盘波动巨大，建议保持 20% - 30% 的高滑点。
