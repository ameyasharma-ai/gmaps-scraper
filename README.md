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

## ☁️ 24/7 Deployment Options (Telegram Bot Integration)

You can host this non-headless scraper 24/7 and control it directly from your smartphone!

### Option A: Your Local Machine (100% Free - Recommended)
If you don't have a credit card for cloud hosting, you can use your current Windows/Mac laptop as a server. Because the script flushes RAM every 200 leads, it will never slow down or crash your computer.
1. Plug your laptop into the charger.
2. Open Windows **Power & Sleep Settings** (or Mac Energy Saver).
3. Change **"Put the computer to sleep"** to **"Never"** (when plugged in). *Note: You can still let the screen turn off after 5 minutes to save electricity!*
4. Run `python telegram_bot.py` in your terminal and minimize the window.
5. You can now leave your house and securely text the bot from your phone to start, stop, or monitor the scraper.

### Option B: Azure for Students (No Credit Card Required)
If you have a university `.edu` email or the GitHub Student Developer Pack, you can get free hosting without a credit card.
1. Sign up for [Azure for Students](https://azure.microsoft.com/en-us/free/students/).
2. Create an **Ubuntu Linux Virtual Machine** (the `B1s` size is completely free).

### Option C: DigitalOcean ($200 GitHub Student Credit)
If you link your GitHub Student Pack to DigitalOcean, you get $200 in free credits, which easily covers a cloud server running 24/7 for a year.
1. Navigate to your [GitHub Student Developer Pack](https://education.github.com/pack) dashboard.
2. Find the DigitalOcean offer and click the link to claim your $200 credit.
3. Once logged into DigitalOcean, click **Create** -> **Droplets** (this is their name for a Virtual Machine).
4. **Choose Region:** Pick a datacenter close to your target scraping region (e.g., New York or San Francisco) for faster page loads.
5. **Choose Image:** Select **Ubuntu** (version 22.04 or 24.04 LTS).
6. **Choose Size:** Select **Basic** -> **Regular** -> the **$6/month** tier (1GB RAM, 1 CPU). 
7. **Authentication:** Select **Password** and create a strong root password (or use SSH keys if you prefer).
8. Click **Create Droplet**. Once it spins up, copy the IP Address and SSH into it (`ssh root@<IP_ADDRESS>`).

### Option D: Oracle Cloud Always Free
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
5. From your phone, text your bot using any of the available commands below:

### Available Telegram Commands

**1. Start Scraping (`/scrape`)**
Launches the memory-safe supervisor. You can pass any parameters directly into the text message just like a terminal!
`/scrape --query "plumbers" --locality "in USA" --city "Sydney" --target 500`

*Advanced Auto-Shutdown:* You can also pass an exact deadline to safely shut down the bot at a specific date and time:
`/scrape --query "gyms" --city "Delhi" --target 1500 --end_date "2026-05-25" --end_time "17:00"`

**2. Live Dashboard (`/status`)**
Reads the real-time extraction heartbeat to tell you exactly how many leads have been secured and which business the scraper is looking at at that very second.

**3. Dynamic Target Hot-Swap (`/new_target_update`)**
Safely changes the lead target ceiling mid-extraction without restarting the script!
`/new_target_update 750`

**4. Stream Internal Terminal (`/logs`)**
*(Requires stdout piping)* Tells the bot to stream the raw terminal logs straight to your chat so you can see Playwright or OpenRouter API outputs.

**5. Missing Data Tracker (`/missing_websites`)**
Instantly counts how many leads in your database are currently missing a website and sends you a `.txt` file containing their exact Client IDs for your records.

**6. AI Auto-Fixer (`/fix_empty_website_urls`)**
The ultimate data rescue tool. Automatically scans your database for any leads missing a website, boots up headless Playwright, visits their Google Maps listings, aggressively hunts for hidden website buttons using a bulletproof DOM-scanning fallback system, patches your live Google Sheet and local Excel file, and texts you the fixed `.xlsx` file when done!

**7. Graceful Termination (`/stop`)**
You can stop the script remotely at any time by texting `/stop`. The system will safely dump its cache, compile the local Excel file securely, and upload the `.xlsx` file straight into your Telegram chat instantly!

### Step 4: Autonomous Control via Antigravity IDE
Alternatively, install Antigravity IDE on the Ubuntu Desktop. Access it via Remote Desktop from your phone, and simply type: *"Run the scraper for Plumbers in Sydney."* The AI will execute the scripts, monitor the terminal, and handle the entire extraction autonomously.
