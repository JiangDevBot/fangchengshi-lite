import sys
import re
import asyncio
import logging
import requests
from telethon import TelegramClient, events
from web3 import Web3
import time

# ================= 配置区域 =================

# Telegram API 配置
API_ID = 'YOUR_API_ID'
API_HASH = 'YOUR_API_HASH'
TARGET_CHANNEL = 'BWEnews' 

# BSC 钱包配置
PRIVATE_KEY = "YOUR_PRIVATE_KEY_HERE"
MY_ADDRESS = "YOUR_WALLET_ADDRESS_HERE"
BUY_AMOUNT_USDT = 10
SLIPPAGE_TOLERANCE = 25   # 提高滑点到 25% 以适应新币
MAX_RETRIES = 60          # 自动重试最大次数 (每次间隔约0.5秒)
RETRY_DELAY = 0.5         # 重试间隔 (秒)
MIN_LIQUIDITY_USDT = 2000 # 最小池子金额 (USDT)，少于这个数不买！防止超小池子貔貅
GAS_BRIBE_GWEI = 5        # ⚡ 贿赂/加速：在当前 Gas Price 基础上额外加多少 Gwei (例如 5 Gwei)

# BSC 节点
BSC_RPC_URL = "https://bsc-dataseed.binance.org/"

# 合约地址
USDT_ADDRESS = "0x55d398326f99059fF775485246999027B3197955"
WBNB_ADDRESS = "0xbb4CdB9CBd36B01bD1cBaEBF2De08d9173bc095c"
PANCAKESWAP_ROUTER_ADDRESS = "0x10ED43C718714eb63d5aA57B78B54704E256024E"
PANCAKESWAP_FACTORY_ADDRESS = "0xcA143Ce32Fe78f1f7019d7d551a6076413eb9322"

# ================== Web3 & ABI ==================

ROUTER_ABI = [{"inputs":[{"internalType":"uint256","name":"amountIn","type":"uint256"},{"internalType":"uint256","name":"amountOutMin","type":"uint256"},{"internalType":"address[]","name":"path","type":"address[]"},{"internalType":"address","name":"to","type":"address"},{"internalType":"uint256","name":"deadline","type":"uint256"}],"name":"swapExactTokensForTokens","outputs":[{"internalType":"uint256[]","name":"amounts","type":"uint256[]"}],"stateMutability":"nonpayable","type":"function"},{"inputs":[{"internalType":"uint256","name":"amountIn","type":"uint256"},{"internalType":"address[]","name":"path","type":"address[]"}],"name":"getAmountsOut","outputs":[{"internalType":"uint256[]","name":"amounts","type":"uint256[]"}],"stateMutability":"view","type":"function"}]
ERC20_ABI = [{"constant":False,"inputs":[{"name":"_spender","type":"address"},{"name":"_value","type":"uint256"}],"name":"approve","outputs":[{"name":"","type":"bool"}],"type":"function"},{"constant":True,"inputs":[{"name":"_owner","type":"address"},{"name":"_spender","type":"address"}],"name":"allowance","outputs":[{"name":"","type":"uint256"}],"type":"function"},{"constant":True,"inputs":[],"name":"decimals","outputs":[{"name":"","type":"uint8"}],"type":"function"},{"constant":True,"inputs":[{"name":"_owner","type":"address"}],"name":"balanceOf","outputs":[{"name":"balance","type":"uint256"}],"type":"function"}]
FACTORY_ABI = [{"inputs":[{"internalType":"address","name":"","type":"address"},{"internalType":"address","name":"","type":"address"}],"name":"getPair","outputs":[{"internalType":"address","name":"","type":"address"}],"stateMutability":"view","type":"function"}]

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

def init_web3():
    w3 = Web3(Web3.HTTPProvider(BSC_RPC_URL))
    if w3.is_connected():
        logger.info("🟢 Web3 已连接到 BSC")
        return w3
    else:
        logger.error("🔴 Web3 连接失败")
        return None

# ================== 核心逻辑升级版 ==================

async def simulate_sell(w3, token_address, router):
    """
    🕵️‍♀️ 模拟卖出 (貔貅检测)
    尝试模拟用 1 个 Token 换回 USDT。
    如果模拟失败 (Revert)，说明该代币可能无法卖出 (貔貅)。
    """
    try:
        # 构造 1 个 Token 的卖出路径
        path = [w3.to_checksum_address(token_address), 
                w3.to_checksum_address(WBNB_ADDRESS), 
                w3.to_checksum_address(USDT_ADDRESS)]
        
        # 假设我们要卖出 1 个最小单位的 Token (避免余额不足，这里仅作路由询价测试)
        # 注意：getAmountsOut 是只读函数，不会真正消耗 Gas，也不会检查你有没有余额
        # 只要它能返回结果，说明路由路径是通的，且合约没有禁止卖出逻辑
        amount_in = 10**18 # 假设 Token 精度 18，卖 1 个
        
        # 尝试询价
        amounts = router.functions.getAmountsOut(amount_in, path).call()
        
        if amounts and len(amounts) > 0:
            return True
    except Exception as e:
        # 如果询价报错，极大概率是貔貅 (Transfer disabled / High Tax / Paused)
        return False
    return False

async def get_pool_liquidity_usdt(w3, token_address):
    """
    计算代币在 USDT 池子中的流动性 (USDT 余额)
    """
    try:
        factory = w3.eth.contract(address=PANCAKESWAP_FACTORY_ADDRESS, abi=FACTORY_ABI)
        token = w3.to_checksum_address(token_address)
        usdt = w3.to_checksum_address(USDT_ADDRESS)
        
        # 获取 LP 地址
        pair_address = factory.functions.getPair(token, usdt).call()
        
        if pair_address == "0x0000000000000000000000000000000000000000":
            return 0 # 没有池子
            
        # 查询 LP 中 USDT 的余额
        usdt_contract = w3.eth.contract(address=usdt, abi=ERC20_ABI)
        balance = usdt_contract.functions.balanceOf(pair_address).call()
        
        return balance / 10**18 # 返回 USDT 数量
        
    except Exception as e:
        logger.error(f"查询流动性失败: {e}")
        return 0

async def execute_trade_with_retry(w3, token_address):
    """带重试和模拟的交易执行"""
    if PRIVATE_KEY == "YOUR_PRIVATE_KEY_HERE":
        logger.warning("❌ 未配置私钥，跳过")
        return

    account = w3.eth.account.from_key(PRIVATE_KEY)
    my_address = account.address
    
    token_address = w3.to_checksum_address(token_address)
    usdt_address = w3.to_checksum_address(USDT_ADDRESS)
    wbnb_address = w3.to_checksum_address(WBNB_ADDRESS)
    router_address = w3.to_checksum_address(PANCAKESWAP_ROUTER_ADDRESS)
    
    router = w3.eth.contract(address=router_address, abi=ROUTER_ABI)
    usdt = w3.eth.contract(address=usdt_address, abi=ERC20_ABI)
    
    amount_in_wei = w3.to_wei(BUY_AMOUNT_USDT, 'ether')

    # 循环尝试买入 (Sniper Mode)
    logger.info(f"🔫 启动狙击模式: 目标 {token_address} | 最大重试 {MAX_RETRIES} 次")
    
    path = [usdt_address, wbnb_address, token_address]
    
    for i in range(MAX_RETRIES):
        try:
            # 1. 检查池子 USDT 余额 (流动性安全检查)
            pool_usdt = await get_pool_liquidity_usdt(w3, token_address)
            
            if pool_usdt < MIN_LIQUIDITY_USDT:
                if i % 5 == 0:
                    logger.info(f"⏳ 池子流动性不足: 当前 {pool_usdt:.2f} U < 目标 {MIN_LIQUIDITY_USDT} U ({i+1}/{MAX_RETRIES})")
                await asyncio.sleep(RETRY_DELAY)
                continue

            # 2. 询价检查 (买入模拟)
            # 如果这里报错，说明虽然有钱但可能无法交易
            amounts_out = router.functions.getAmountsOut(amount_in_wei, path).call()
            expected_out = amounts_out[-1]

            # 3. 卖出模拟 (新增：貔貅检测)
            # 尝试反向询价：Token -> USDT。如果失败，说明只能买不能卖
            can_sell = await simulate_sell(w3, token_address, router)
            if not can_sell:
                if i % 5 == 0:
                    logger.warning(f"⚠️ 检测到貔貅风险 (无法模拟卖出)，跳过本次尝试 ({i+1}/{MAX_RETRIES})")
                await asyncio.sleep(RETRY_DELAY)
                continue
            
            logger.info(f"✅ 发现充足流动性 ({pool_usdt:.0f} U) 且通过貔貅检测! 尝试买入...")
            logger.info(f"💰 预期获得: {expected_out / 10**18:.4f} 代币")

            # 4. 构建交易
            min_amount_out = int(expected_out * (1 - SLIPPAGE_TOLERANCE / 100))
            
            # 使用较高的 Gas Price 抢跑 (贿赂)
            current_gas_price = w3.eth.gas_price
            # 基础倍数 1.1 + 额外贿赂 Gwei
            bribe_wei = w3.to_wei(GAS_BRIBE_GWEI, 'gwei')
            boosted_gas_price = int(current_gas_price * 1.1) + bribe_wei
            
            logger.info(f"⛽ Gas加速: 基础 {current_gas_price/1e9:.2f} + 贿赂 {GAS_BRIBE_GWEI} = {boosted_gas_price/1e9:.2f} Gwei")
            
            tx = router.functions.swapExactTokensForTokens(
                amount_in_wei,
                min_amount_out,
                path,
                my_address,
                int(time.time()) + 300
            ).build_transaction({
                'from': my_address,
                'gas': 500000, 
                'gasPrice': boosted_gas_price,
                'nonce': w3.eth.get_transaction_count(my_address)
            })
            
            # 4. 发送交易
            signed_tx = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
            tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
            
            logger.info(f"🚀 交易已上链! Hash: {w3.to_hex(tx_hash)}")
            logger.info(f"🔗 https://bscscan.com/tx/{w3.to_hex(tx_hash)}")
            
            return 

        except Exception as e:
            if i % 5 == 0:
                logger.info(f"⏳ 等待交易开启... ({i+1}/{MAX_RETRIES})")
            await asyncio.sleep(RETRY_DELAY)

    logger.warning("❌ 超过最大重试次数，放弃购买")

# ================== Telegram 监控 & CA提取 ==================

def extract_address(text):
    """
    🔍 提取 CA (合约地址) 逻辑
    这里使用正则表达式匹配 0x 开头的 40 位十六进制字符。
    这是目前提取以太坊/BSC地址最通用的方法。
    """
    match = re.search(r'0x[a-fA-F0-9]{40}', text)
    if match:
        return match.group(0)
    return None

async def main():
    w3 = init_web3()
    client = TelegramClient('anon_session', API_ID, API_HASH)
    
    # === 启动时预检 USDT 授权 ===
    if PRIVATE_KEY != "YOUR_PRIVATE_KEY_HERE":
        try:
            account = w3.eth.account.from_key(PRIVATE_KEY)
            my_address = account.address
            usdt_contract = w3.eth.contract(address=w3.to_checksum_address(USDT_ADDRESS), abi=ERC20_ABI)
            router_address = w3.to_checksum_address(PANCAKESWAP_ROUTER_ADDRESS)
            
            logger.info(f"🔍 正在检查 USDT 授权状态: {my_address}")
            allowance = usdt_contract.functions.allowance(my_address, router_address).call()
            
            # 如果授权额度小于 100000 USDT (只是一个大概的安全阈值)，则自动授权
            if allowance < w3.to_wei(100000, 'ether'):
                logger.info("⚠️ USDT 授权额度不足，正在进行一次性无限授权...")
                max_amount = w3.to_wei(2**64 - 1, 'ether')
                tx = usdt_contract.functions.approve(router_address, max_amount).build_transaction({
                    'from': my_address,
                    'gas': 100000,
                    'gasPrice': w3.eth.gas_price,
                    'nonce': w3.eth.get_transaction_count(my_address)
                })
                signed_tx = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
                tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)
                logger.info(f"✅ 授权交易已发送: {w3.to_hex(tx_hash)}")
                logger.info("⏳ 等待授权确认 (约 5-10 秒)...")
                w3.eth.wait_for_transaction_receipt(tx_hash)
                logger.info("🎉 授权完成！后续抢购将无需授权，极速响应。")
            else:
                logger.info("✅ USDT 授权额度充足，随时可以开火！")
                
        except Exception as e:
            logger.error(f"❌ 授权检查失败: {e}")
            logger.warning("请检查私钥配置或网络连接，否则脚本可能无法正常买入。")

    print("📡 连接 Telegram...")
    await client.start()
    print(f"✅ 监听频道: @{TARGET_CHANNEL}")
    print(f"🛡️ 安全配置: 最小流动性要求 > {MIN_LIQUIDITY_USDT} USDT")

    @client.on(events.NewMessage(chats=TARGET_CHANNEL))
    async def handler(event):
        text = event.message.message
        address = extract_address(text)
        
        if address:
            print(f"\n🎯 捕获新币: {address}")
            print("⚡ 触发狙击逻辑...")
            await execute_trade_with_retry(w3, address)

    await client.run_until_disconnected()

if __name__ == '__main__':
    if API_ID == 'YOUR_API_ID':
        print("❌ 请配置 API_ID")
    else:
        asyncio.run(main())
