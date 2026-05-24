import os
import sys
import asyncio
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

# Replace this with the token from @BotFather
BOT_TOKEN = "[REDACTED_TELEGRAM_BOT_TOKEN]"

# State flags to prevent overlapping executions
is_scraping_running = False
is_fixer_running = False

async def scrape(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global is_scraping_running
    
    if is_scraping_running:
        await update.message.reply_text("❌ A scraping job is already actively running! Please wait for it to finish or use /stop to terminate it before starting a new one.")
        return
        
    try:
        import shlex
        text = update.message.text.replace("/scrape", "").strip()
        
        if not text:
            await update.message.reply_text(
                "❌ Incorrect Format\n\n"
                "Usage: /scrape --query \"plumbers\" --locality \"in USA\" --city \"Chicago\" --target 500\n"
                "You can pass any arguments supported by run_forever.py!"
            )
            return
            
        # Parse the text into terminal arguments
        args_list = shlex.split(text)
        
        await update.message.reply_text(
            f"🚀 Launching 24/7 Memory-Safe Scraper with custom flags...\n"
            f"Arguments: {' '.join(args_list)}\n\n"
            f"⚙️ I am monitoring the process. You can safely close Telegram."
        )

        # Execute run_forever.py and pass all user arguments directly to it
        if os.path.exists("target_update.txt"):
            os.remove("target_update.txt")
        if os.path.exists("status.json"):
            os.remove("status.json")
            
        cmd = [sys.executable, "run_forever.py"] + args_list
        
        # Run process asynchronously so the Telegram bot doesn't freeze
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        
        stdout, stderr = await process.communicate()
        
        if process.returncode == 0 or os.path.exists("stop_scraper.flag"):
            # Determine why it stopped
            reason = "Unknown"
            if os.path.exists("stop_scraper.flag"):
                reason = "Job was manually terminated by the /stop command."
            else:
                reason = "Google Maps naturally exhausted all available results for this specific location query, or your requested target was perfectly reached."
                
            # Count how many leads were extracted in this session
            extracted_count = 0
            if os.path.exists("google_maps_leads.xlsx"):
                import pandas as pd
                try:
                    df = pd.read_excel("google_maps_leads.xlsx")
                    extracted_count = len(df)
                except:
                    pass
                    
            msg = f"✅ **Job Complete!**\n\n📊 **Session Leads Extracted:** {extracted_count}\n🛑 **Why it stopped:** {reason}\n\nI have attached your session's Excel file below. Your master Google Sheet has also been safely updated!"
            
            if os.path.exists("google_maps_leads.xlsx"):
                await update.message.reply_document(
                    document=open("google_maps_leads.xlsx", "rb"), 
                    caption=msg,
                    parse_mode="Markdown"
                )
            else:
                await update.message.reply_text(f"{msg}\n\n(No Excel file was generated because 0 leads were found).", parse_mode="Markdown")
            
            # Clean up the flag if it was used
            if os.path.exists("stop_scraper.flag"):
                os.remove("stop_scraper.flag")
        else:
            error_log = stderr.decode('utf-8')[:500] if stderr else "Unknown Fatal Error"
            await update.message.reply_text(f"❌ CRITICAL ERROR! The supervisor script crashed permanently.\n\nLogs:\n{error_log}")
            
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to parse command: {e}")
    finally:
        is_scraping_running = False

async def stop_scraper(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with open("stop_scraper.flag", "w") as f:
        f.write("stop")
    await update.message.reply_text("🛑 Shutdown Signal Sent! The scraper will cleanly save all data, pack up the browser, and exit. Please wait a few seconds for the final Excel file.")

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    import json
    if not os.path.exists("status.json"):
        await update.message.reply_text("⚪ No active scraping job found or status file not yet created.")
        return
        
    try:
        with open("status.json", "r") as f:
            data = json.load(f)
            
        msg = (
            f"🟢 **Live Status:**\n\n"
            f"📊 **Progress:** {data.get('leads_extracted', 0)} / {data.get('target', '?')} leads\n"
            f"🏢 **Currently Extracting:** {data.get('current_lead', 'Unknown')}\n"
        )
        await update.message.reply_text(msg, parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"⚠️ Could not read status: {e}")
        
async def get_logs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Just run a quick terminal command to get the last 20 lines of the task log if available
    # Actually, the python process prints to stdout. Since we are running subprocess via asyncio, 
    # the stdout is captured there. But wait, `run_forever.py` prints to terminal. 
    # To get logs natively without piping everything, we can just read the task log from the IDE or
    # wait, if the user runs it natively, `process` stdout is piped to the terminal.
    # To support /logs, we should have run_forever pipe to a log file. 
    await update.message.reply_text("Logs feature requires stdout piping. Please check your terminal screen for raw logs!")

async def new_target_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        text = update.message.text.replace("/new_target_update", "").strip()
        if not text.isdigit():
            await update.message.reply_text("❌ Please provide a valid number. Example: `/new_target_update 500`")
            return
            
        new_target = int(text)
        with open("target_update.txt", "w") as f:
            f.write(str(new_target))
            
        await update.message.reply_text(f"🎯 Target successfully dynamically updated to {new_target} leads! The scraper will stop at exactly {new_target}.")
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to update target: {e}")

async def missing_websites(update: Update, context: ContextTypes.DEFAULT_TYPE):
    import pandas as pd
    import gspread
    
    await update.message.reply_text("🔄 Synchronizing local session with Google Sheets to catch any API timeout drops...")
    try:
        df = pd.read_excel('google_maps_leads.xlsx')
        
        # --- SYNC LOGIC ---
        gc = gspread.service_account(filename="service_account.json")
        sh = gc.open("Google Maps Leads")
        gs_worksheet = sh.worksheet("Sheet1")
        
        gs_data = gs_worksheet.get_all_values()
        headers = gs_data[0]
        
        client_id_col = headers.index("Client ID")
        
        # Build map of Client ID -> Google Sheet Row Index (1-based)
        gs_client_map = {}
        for r_idx, r in enumerate(gs_data):
            if r_idx == 0: continue
            if len(r) > client_id_col:
                cid = str(r[client_id_col]).strip()
                gs_client_map[cid] = r_idx + 1 # 1-based row for API
                
        updates = []
        appends = []
        
        for _, row in df.iterrows():
            cid = str(row['Client ID']).strip()
            
            if cid not in gs_client_map:
                # Row is missing due to timeout, insert it at its proper location (Client ID + 1)
                row_data = [str(row.get(col, "")) if pd.notna(row.get(col)) else "" for col in headers]
                # Prepend ' to phone numbers
                phone_idx = headers.index("Phone/WhatsApp") if "Phone/WhatsApp" in headers else -1
                if phone_idx != -1 and row_data[phone_idx] and not row_data[phone_idx].startswith("'"):
                    row_data[phone_idx] = f"'{row_data[phone_idx]}"
                
                try:
                    target_row_index = int(cid) + 1
                    gs_worksheet.insert_row(row_data, index=target_row_index, value_input_option='USER_ENTERED')
                    appends.append(cid)
                except ValueError:
                    # If Client ID is not an integer, fallback to append
                    gs_worksheet.append_row(row_data, value_input_option='USER_ENTERED')
                    appends.append(cid)
            else:
                # Row exists, check for empty cells in GS that are filled in Excel
                gs_row_num = gs_client_map[cid]
                gs_row_data = gs_data[gs_row_num - 1]
                
                for col_idx, col_name in enumerate(headers):
                    excel_val = str(row.get(col_name, "")).strip() if pd.notna(row.get(col_name)) else ""
                    if excel_val == "nan": excel_val = ""
                    
                    gs_val = str(gs_row_data[col_idx]).strip() if col_idx < len(gs_row_data) else ""
                    
                    # Special handling for phones to ignore the apostrophe difference
                    if col_name == "Phone/WhatsApp":
                        excel_p = excel_val.replace("'", "")
                        gs_p = gs_val.replace("'", "")
                        if excel_p and not gs_p:
                            updates.append({'range': f'{chr(65+col_idx)}{gs_row_num}', 'values': [[f"'{excel_p}"]]} )
                    else:
                        if excel_val and not gs_val:
                            updates.append({'range': f'{chr(65+col_idx)}{gs_row_num}', 'values': [[excel_val]]} )
                            
        if appends:
            await update.message.reply_text(f"⚠️ Restored {len(appends)} dropped leads to their exact original rows in Google Sheets!")
            
        if updates:
            await update.message.reply_text(f"⚠️ Found {len(updates)} missing data cells in Google Sheets! Patching them now...")
            gs_worksheet.batch_update(updates, value_input_option='USER_ENTERED')
            
        if appends or updates:
            await update.message.reply_text("✅ Sync Complete!")
            
        # --- END SYNC LOGIC ---

        missing = df[df['Website URL'].isna() | (df['Website URL'] == '') | (df['Website URL'].astype(str).str.strip() == '')]
        
        count = len(missing)
        if count == 0:
            await update.message.reply_text("✅ All leads currently have websites!")
            return
            
        with open("missing_websites.txt", "w") as f:
            for _, row in missing.iterrows():
                f.write(str(row['Client ID']) + "\n")
                
        await update.message.reply_document(
            document=open("missing_websites.txt", "rb"),
            caption=f"⚠️ Found {count} leads missing Website URLs. Attached are their Client IDs."
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to parse missing websites: {e}")

async def fix_empty_website_urls(update: Update, context: ContextTypes.DEFAULT_TYPE):
    global is_fixer_running
    
    if is_fixer_running:
        await update.message.reply_text("❌ The AI Rescue Tool is already actively running! Please wait for it to finish before starting a new one.")
        return
        
    is_fixer_running = True
    
    await update.message.reply_text("🛠️ Launching the AI Rescue Tool! The script is currently scanning the internet and patching the live Google Sheet for missing websites. I will text you the final `.xlsx` file when it completes. This may take a few minutes...")
    
    import subprocess
    import sys
    try:
        # Run asynchronously in a separate thread so bot doesn't freeze
        import asyncio
        process = await asyncio.create_subprocess_exec(
            sys.executable, "fix_websites.py",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        
        stdout, stderr = await process.communicate()
        
        if process.returncode == 0:
            await update.message.reply_document(
                document=open('google_maps_leads.xlsx', 'rb'),
                caption="✅ Mass Patching Complete! The Google Sheet was live updated, and the new local Excel file is attached."
            )
        else:
            await update.message.reply_text(f"❌ The fixer script crashed!\n\nLogs: {stderr.decode()[:500]}")
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to run fixer: {e}")
    finally:
        is_fixer_running = False

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        "🤖 **Antigravity Scraper Bot - Command Menu**\n\n"
        "🟢 `/scrape [args]` - Start a new extraction session.\n"
        "  _Example: `/scrape --query \"Gyms\" --locality \"in USA\" --city \"Texas\" --target 500`_\n\n"
        "📊 `/status` - View the live heartbeat of the current scraper.\n\n"
        "🛑 `/stop` - Gracefully terminate the active extraction and get the file.\n\n"
        "🎯 `/new_target_update [num]` - Dynamically lower/raise the target cap mid-run.\n\n"
        "🌐 `/missing_websites` - Scan database and report how many leads are missing websites.\n\n"
        "🛠️ `/fix_empty_website_urls` - Launch the Playwright AI Rescuer to find missing websites.\n\n"
        "📜 `/logs` - Instructions on how to view raw terminal outputs."
    )
    await update.message.reply_text(help_text, parse_mode="Markdown")

def main():
    if BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
        print("⚠️ ERROR: Please open telegram_bot.py and replace YOUR_TELEGRAM_BOT_TOKEN_HERE with your BotFather token!")
        return
        
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", help_command, block=False))
    app.add_handler(CommandHandler("help", help_command, block=False))
    app.add_handler(CommandHandler("scrape", scrape, block=False))
    app.add_handler(CommandHandler("stop", stop_scraper, block=False))
    app.add_handler(CommandHandler("status", status, block=False))
    app.add_handler(CommandHandler("logs", get_logs, block=False))
    app.add_handler(CommandHandler("new_target_update", new_target_update, block=False))
    app.add_handler(CommandHandler("missing_websites", missing_websites, block=False))
    app.add_handler(CommandHandler("fix_empty_website_urls", fix_empty_website_urls, block=False))
    
    print("[READY] Telegram Bot is online and listening!")
    print("Send a message to your bot on your phone to start scraping.")
    app.run_polling()

if __name__ == "__main__":
    main()
