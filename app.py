import os,base64,sqlite3,threading
from flask import Flask
from openai import OpenAI
from telegram import Update
from telegram.ext import Application,CommandHandler,MessageHandler,ContextTypes,filters

BOT_TOKEN=os.environ["TELEGRAM_BOT_TOKEN"]; API_KEY=os.environ["OPENAI_API_KEY"]
client=OpenAI(api_key=API_KEY); web=Flask(__name__); DB="signals.db"

def init_db():
    c=sqlite3.connect(DB); c.execute("""CREATE TABLE IF NOT EXISTS signals(
    id INTEGER PRIMARY KEY AUTOINCREMENT,user_id TEXT,signal TEXT,confidence INTEGER,
    analysis TEXT,outcome TEXT DEFAULT 'PENDING')"""); c.commit(); c.close()

PROMPT="""তুমি একজন সতর্ক trading-analysis assistant। শুধু screenshot-এ দৃশ্যমান তথ্য ব্যবহার করবে।
Trend, market structure, support/resistance, candle/wick, momentum ও setup quality বিশ্লেষণ করো।
উত্তর:
Signal: BUY / SELL / WAIT
Confidence: 0-100%
Market: TRENDING / RANGING / UNCLEAR
Setup: STRONG / MEDIUM / WEAK
Evidence:
- ...
- ...
Risk: ...
Reason: ...
Screenshot অস্পষ্ট বা setup দুর্বল হলে WAIT। 90%+ confidence অনুমান করে দেবে না।
এটি নিশ্চিত prediction নয়।"""

@web.get("/")
def home(): return "Trading Assistant Bot is running."

async def start(u:Update,c:ContextTypes.DEFAULT_TYPE):
    await u.message.reply_text("📊 Trading Assistant চালু। 1-minute chart-এর পরিষ্কার screenshot পাঠাও। /stats দিয়ে history দেখো।")

async def photo(u:Update,c:ContextTypes.DEFAULT_TYPE):
    m=await u.message.reply_text("🔎 Analysis করছি...")
    try:
        f=await u.message.photo[-1].get_file(); raw=bytes(await f.download_as_bytearray())
        b64=base64.b64encode(raw).decode()
        r=client.chat.completions.create(model="gpt-5.6",messages=[
            {"role":"system","content":PROMPT},
            {"role":"user","content":[{"type":"text","text":"এই chart screenshot বিশ্লেষণ করো।"},{"type":"image_url","image_url":{"url":f"data:image/jpeg;base64,{b64}"}}]}],
            max_completion_tokens=600)
        text=r.choices[0].message.content or "Analysis পাওয়া যায়নি।"
        sig="WAIT"; conf=0
        for line in text.splitlines():
            if line.upper().startswith("SIGNAL:"):
                x=line.split(":",1)[1].strip().upper()
                if x in ("BUY","SELL","WAIT"): sig=x
            if line.upper().startswith("CONFIDENCE:"):
                try: conf=int(''.join(ch for ch in line.split(":",1)[1] if ch.isdigit()))
                except: pass
        db=sqlite3.connect(DB); cur=db.execute("INSERT INTO signals(user_id,signal,confidence,analysis) VALUES(?,?,?,?)",(str(u.effective_user.id),sig,conf,text)); sid=cur.lastrowid; db.commit(); db.close()
        await m.edit_text(f"#{sid}\n{text}\n\n📌 History-তে save হয়েছে।")
    except Exception as e:
        print(repr(e)); await m.edit_text("❌ Analysis ব্যর্থ হয়েছে। পরিষ্কার screenshot দিয়ে আবার চেষ্টা করো।")

async def stats(u:Update,c:ContextTypes.DEFAULT_TYPE):
    db=sqlite3.connect(DB); rows=db.execute("SELECT signal,COUNT(*) FROM signals WHERE user_id=? GROUP BY signal",(str(u.effective_user.id),)).fetchall(); db.close()
    await u.message.reply_text("📊 History\n"+("\n".join(f"{a}: {b}" for a,b in rows) if rows else "এখনো signal নেই।"))

def main():
    init_db(); bot=Application.builder().token(BOT_TOKEN).build()
    bot.add_handler(CommandHandler("start",start)); bot.add_handler(CommandHandler("stats",stats))
    bot.add_handler(MessageHandler(filters.PHOTO,photo)); bot.run_polling(drop_pending_updates=True)

if __name__=="__main__":
    threading.Thread(target=main,daemon=True).start()
    web.run(host="0.0.0.0",port=int(os.environ.get("PORT","10000")))
