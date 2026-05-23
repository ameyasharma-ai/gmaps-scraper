import os
import sys
import asyncio
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# Replace this with the token from @BotFather
BOT_TOKEN = "YOUR_TELEGRAM_BOT_TOKEN_HERE"

async def scrape(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        # Command format: /scrape plumbers, in USA, Los Angeles, 1500
        text = update.message.text.replace("/scrape", "").strip()
        parts = [p.strip() for p in text.split(',')]
        
        if len(parts) != 4:
            await update.message.reply_text(
                "❌ Incorrect Format\n\n"
                "Usage: /scrape <query>, <locality>, <city>, <target_leads>\n"
                "Example: /scrape plumbers, in USA, Chicago, 1500"
            )
            return
            
        query, locality, city, target = parts
        
        await update.message.reply_text(
            f"🚀 Launching 24/7 Memory-Safe Scraper...\n"
            f"Query: {query}\n"
            f"Location: {city}\n"
            f"Target: {target} leads.\n\n"
            f"⚙️ I am monitoring the process. You can safely close Telegram."
        )

        # Execute run_forever.py so it handles the 24/7 memory flushing automatically
        cmd = [
            sys.executable, "run_forever.py", 
            "--query", query, 
            "--locality", locality, 
            "--city", city, 
            "--target", str(target)
        ]
        
        # Run process asynchronously so the Telegram bot doesn't freeze
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        
        stdout, stderr = await process.communicate()
        
        if process.returncode == 0 or os.path.exists("stop_scraper.flag"):
            if os.path.exists("google_maps_leads.xlsx"):
                await update.message.reply_document(
                    document=open("google_maps_leads.xlsx", "rb"), 
                    caption=f"✅ Job Complete! Successfully extracted leads from {city}."
                )
            else:
                await update.message.reply_text("✅ Job Complete, but no Excel file was found.")
            
            # Clean up the flag if it was used
            if os.path.exists("stop_scraper.flag"):
                os.remove("stop_scraper.flag")
        else:
            error_log = stderr.decode('utf-8')[:500] if stderr else "Unknown Fatal Error"
            await update.message.reply_text(f"❌ CRITICAL ERROR! The supervisor script crashed permanently.\n\nLogs:\n{error_log}")
            
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to parse command: {e}")

async def stop_scraper(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with open("stop_scraper.flag", "w") as f:
        f.write("stop")
    await update.message.reply_text("🛑 Shutdown Signal Sent! The scraper will cleanly save all data, pack up the browser, and exit. Please wait a few seconds for the final Excel file.")

def main():
    if BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        print("⚠️ ERROR: Please open telegram_bot.py and replace YOUR_TELEGRAM_BOT_TOKEN_HERE with your BotFather token!")
        return
        
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("scrape", scrape))
    app.add_handler(CommandHandler("stop", stop_scraper))
    
    print("🤖 Telegram Bot is online and listening!")
    print("Send a message to your bot on your phone to start scraping.")
    app.run_polling()

if __name__ == "__main__":
    main()
