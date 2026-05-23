# 🗺️ Ultimate Google Maps B2B Lead Scraper

An enterprise-grade, highly autonomous Google Maps data extraction engine. It features deep-web spidering, LLM-powered address parsing, real-time Google Sheets CRM syncing, and bulletproof 24/7 crash recovery.

---

## 🌟 Key Features

1. **Deep Spidering**: Extracts basic data from Google Maps (Name, Rating, Phone, Timings) and then dynamically crawls up to 15 sub-pages of the business's website to discover hidden Emails, Instagram, Facebook, Twitter, and TikTok links.
2. **AI-Powered Address Parsing**: Uses an OpenRouter cascade (falling back sequentially across 7 free OSS models) to format messy map addresses into a strict `Locality / City / State / Country` format.
3. **Live Cloud Sync (Google Sheets)**: Pushes leads in real-time to a connected Google Sheet via OAuth2, ensuring zero data loss if the local machine crashes.
4. **Autonomous Deduplication**: Automatically reads the Google Sheet on boot, skipping leads that have already been parsed. This prevents duplicates and allows for seamless resume functionality.
5. **Stealth & Evasion**: Utilizes `playwright-stealth` to spoof browser fingerprints, bypass automation flags, and evade CAPTCHA detection.

---

## 🚀 How to Run

### 1. Standard Run
If you want to run the script once for a specific query:
```bash
python scraper.py --query "plumbers" --locality "near downtown" --city "Chicago" --leads 500
```
*If no arguments are passed, it defaults to the variables defined in the script.*

### 2. The 24/7 "Memory-Safe" Runner (Recommended)
Running Chromium continuously for thousands of leads will eventually cause an 8GB laptop to run out of RAM due to memory caching. To fix this, use the `run_forever.py` supervisor script.

```bash
python run_forever.py --query "restaurants" --city "Los Angeles" --target 1500 --chunk_size 200
```
**How the Runner works:**
- It launches `scraper.py` and extracts `200` leads.
- It intentionally terminates the browser, instantly flushing all 6GB+ of cached RAM back to your OS.
- It automatically reboots the browser, skips the first 200 leads via Google Sheets deduplication, and seamlessly scrapes the next 200 leads.

---

## 🛡️ Crash Resilience Architecture

The script is built to be practically indestructible, operating on two distinct layers:

### The Micro Layer (`scraper.py`)
- **Deep-Crawl Timeouts**: If a restaurant's website is dead or hangs, the script catches the timeout, skips the email extraction for that site, and safely moves to the next lead without breaking the loop.
- **LLM API Cascades**: If the primary AI model hits a `429 Too Many Requests` error, it doesn't crash; it instantly drops down to the next free model.
- **CRM Rate Limits**: If Google Sheets rejects a real-time upload, it initiates an exponential backoff (retrying 3 times) before saving it locally and moving on.

### The Macro Layer (`run_forever.py`)
- **Catastrophic Failures**: If your internet drops or Google throws a completely unresolvable CAPTCHA wall that freezes the browser, `scraper.py` will suffer a fatal timeout.
- **Auto-Recovery**: `run_forever.py` catches this fatal crash, waits exactly 10 seconds for your system to stabilize, and simply re-launches the script.
- **Stateless Resumes**: Because the state is managed in the cloud, the script connects to Google Sheets, sees exactly where it crashed, and flawlessly resumes scraping without missing a beat.

---

## ☁️ Free Hosting on Oracle Cloud (Telegram Bot Integration)

You can host this non-headless scraper completely for free using Oracle Cloud's "Always Free" tier, and control it from your smartphone.

### Step 1: Provision the Server
1. Sign up for an Oracle Cloud Free Tier account.
2. Create an **Ampere A1 Compute (Virtual Machine)** instance running **Ubuntu 22.04**.
3. Maximize the sliders to **4 OCPUs** and **24 GB Memory** (100% free forever).

### Step 2: Install Visual Desktop (GUI)
Playwright requires a visual display. SSH into your server and install a lightweight desktop and Remote Desktop Protocol (RDP):
```bash
sudo apt update
sudo apt install xfce4 xfce4-goodies -y
sudo apt install xrdp -y
sudo systemctl enable xrdp
echo xfce4-session > ~/.xsession
sudo service xrdp restart
```
Open port `3389` in your Oracle VCN. You can now use Microsoft Remote Desktop to visually log into the server.

### Step 3: Telegram Remote Control
Since you don't want to log into the server every time, use the included Telegram Bot!
1. Get a bot token from `@BotFather` on Telegram.
2. Open `telegram_bot.py` and paste your token at the top.
3. Install the bot library: `pip install python-telegram-bot`
4. Run the bot listener on your server: `python telegram_bot.py`
5. From your phone, text your bot using the new syntax: 
   `/scrape plumbers, in USA, Sydney, 500`

The bot will automatically launch the memory-safe `run_forever.py` supervisor, monitor the progress invisibly, and text you the `.xlsx` file when the 500 leads are completely scraped!

### Step 4: Autonomous Control via Antigravity IDE
Alternatively, install Antigravity IDE on the Ubuntu Desktop. Access it via Remote Desktop from your phone, and simply type: *"Run the scraper for Plumbers in Sydney."* The AI will execute the scripts, monitor the terminal, and handle the entire extraction autonomously.
