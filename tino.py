import asyncio
import json
import random
import websockets
import requests
import time

# ================= CONFIG =================
API_TOKEN = "8uM0DTi4BhlihiU"
TELEGRAM_BOT_TOKEN = "7986372370:AAFfMBJgFfvBxWeYQkLGghvsj82SlFIHh7w"
TELEGRAM_CHAT_ID = "-1003793093662"

BASE_STAKE = 2.5
MARTINGALE = 2.5
CURRENCY = "USD"

ASSETS = ["R_10","R_25","R_50","R_75","R_100",
          "1HZ10V","1HZ25V","1HZ50V","1HZ75V","1HZ100V",
          "JD10","JD25","JD50","JD75","JD100"]

WS_URL = "wss://ws.derivws.com/websockets/v3?app_id=1089"

TOTAL_PROFIT = 0

# ================= TELEGRAM =================
def send_telegram(text):
    try:
        requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            data={"chat_id": TELEGRAM_CHAT_ID, "text": text}
        )
    except:
        pass

# ================= RECEIVE =================
async def recv(ws):
    return json.loads(await ws.recv())

# ================= AUTHORIZE =================
async def authorize(ws):
    await ws.send(json.dumps({"authorize": API_TOKEN}))
    return await recv(ws)

# ================= BALANCE =================
async def get_balance(ws):
    await ws.send(json.dumps({"balance": 1}))
    while True:
        r = await recv(ws)
        if r.get("msg_type") == "balance":
            return float(r["balance"]["balance"])

# ================= WAIT FOR RECOVERY ENTRY =================
async def wait_for_recovery(ws, symbol):
    await ws.send(json.dumps({"ticks": symbol, "subscribe": 1}))
    digits = []
    while True:
        tick = await recv(ws)
        if "tick" not in tick:
            continue
        last_digit = int(str(tick["tick"]["quote"])[-1])
        if last_digit < 4:
            digits.append(last_digit)
            if len(digits) > 3:
                digits.pop(0)
        else:
            digits = []
        if len(digits) == 3:
            return

# ================= TRADE FUNCTION =================
async def trade(ws, symbol, stake, contract_type="DIGITDIFF", barrier=None):
    global TOTAL_PROFIT
    if barrier is None:
        barrier = random.randint(0,9)
    proposal = {
        "proposal": 1,
        "amount": stake,
        "basis": "stake",
        "contract_type": contract_type,
        "currency": CURRENCY,
        "duration": 1,
        "duration_unit": "t",
        "symbol": symbol,
        "barrier": str(barrier)
    }

    await ws.send(json.dumps(proposal))
    while True:
        r = await recv(ws)
        if r.get("msg_type") == "proposal":
            proposal_id = r["proposal"]["id"]
            price = r["proposal"]["ask_price"]
            break

    await ws.send(json.dumps({"buy": proposal_id, "price": price}))
    while True:
        r = await recv(ws)
        if r.get("msg_type") == "buy":
            contract_id = r["buy"]["contract_id"]
            break

    await ws.send(json.dumps({"proposal_open_contract": 1, "contract_id": contract_id, "subscribe": 1}))
    while True:
        r = await recv(ws)
        if r.get("msg_type") == "proposal_open_contract":
            poc = r["proposal_open_contract"]
            if poc.get("is_sold"):
                profit = float(poc["profit"])
                TOTAL_PROFIT += profit
                balance = await get_balance(ws)
                return profit, balance

# ================= MAIN BOT =================
async def bot():
    global TOTAL_PROFIT
    while True:
        try:
            async with websockets.connect(WS_URL, ping_interval=None) as ws:
                auth = await authorize(ws)
                if "error" in auth:
                    send_telegram("❌ Authorization Failed")
                    return

                balance = await get_balance(ws)
                send_telegram(f"🤖 Bot Started | Balance: ${balance:.2f}")

                while True:
                    # Track start of minute
                    minute_start = time.time()
                    trades_done = 0

                    while trades_done < 4 and (time.time()-minute_start) < 60:
                        # Random pair & barrier
                        symbol = random.choice(ASSETS)
                        barrier = random.randint(0,9)

                        profit, balance = await trade(ws, symbol, BASE_STAKE, "DIGITDIFF", barrier)

                        if profit > 0:
                            send_telegram(f"✅ WIN | {symbol} | Barrier: {barrier} | Profit: ${profit:.2f} | Total P/L: ${TOTAL_PROFIT:.2f}")
                        else:
                            send_telegram(f"❌ LOSS | {symbol} | Barrier: {barrier} | Waiting for recovery...")

                            # Recovery: over 2 with martingale 2.5 after 3 consecutive digits < 4
                            await wait_for_recovery(ws, symbol)
                            rec_stake = BASE_STAKE * MARTINGALE
                            rec_profit, balance = await trade(ws, symbol, rec_stake, "DIGITOVER", 2)

                            if rec_profit > 0:
                                send_telegram(f"🔄 RECOVERY WIN | {symbol} | Profit: ${rec_profit:.2f} | Total P/L: ${TOTAL_PROFIT:.2f}")
                            else:
                                send_telegram(f"💀 RECOVERY LOSS | {symbol} | Loss: ${rec_profit:.2f} | Total P/L: ${TOTAL_PROFIT:.2f}")

                        trades_done += 1

                    # Wait for the next minute
                    wait_time = 60 - (time.time() - minute_start)
                    if wait_time > 0:
                        await asyncio.sleep(wait_time)

        except Exception as e:
            send_telegram(f"🔴 Reconnecting | Error: {str(e)}")
            await asyncio.sleep(5)

# ================= START =================
asyncio.run(bot())