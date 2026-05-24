import asyncio
import re
import datetime
from urllib.parse import quote_plus
import pandas as pd
from playwright.async_api import async_playwright
from playwright_stealth import Stealth
import aiohttp
from bs4 import BeautifulSoup
import os
from dotenv import load_dotenv
import time

load_dotenv()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")

async def extract_city_state_llm(address):
    models = [
        "openai/gpt-oss-120b:free",
        "tencent/hy3-preview:free",
        "cognitivecomputations/dolphin-mistral-24b-venice-edition:free",
        "nousresearch/hermes-3-llama-3.1-405b:free",
        "liquid/lfm-2.5-1.2b-instruct:free",
        "qwen/qwen3-coder:free",
        "nvidia/nemotron-nano-9b-v2:free"
    ]
    
    prompt = f"Extract the Locality (Street/Neighborhood), City, State/Region/Province, and Country from the following address: '{address}'. If it is an international address where states do not exist, use the Emirate/Region as the State. If any component is missing, leave it blank. You must respond strictly in this exact format with no extra text: LOCALITY: <locality> | CITY: <city> | STATE: <state> | COUNTRY: <country>"
    
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    
    async with aiohttp.ClientSession() as session:
        for model in models:
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}]
            }
            try:
                async with session.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload, timeout=15) as response:
                    if response.status == 200:
                        data = await response.json()
                        if "choices" in data and len(data["choices"]) > 0:
                            content = data["choices"][0]["message"]["content"].strip()
                            import re
                            loc_match = re.search(r'LOCALITY:\s*(.*?)\s*\|', content, re.IGNORECASE)
                            city_match = re.search(r'CITY:\s*(.*?)\s*\|', content, re.IGNORECASE)
                            state_match = re.search(r'STATE:\s*(.*?)\s*\|', content, re.IGNORECASE)
                            country_match = re.search(r'COUNTRY:\s*(.*?)$', content, re.IGNORECASE)
                            if loc_match and city_match and state_match and country_match:
                                l = loc_match.group(1).strip()
                                c = city_match.group(1).strip()
                                s = state_match.group(1).strip()
                                co = country_match.group(1).strip()
                                print(f"      [LLM Fallback] Successfully parsed with {model}: Locality='{l}', City='{c}', State='{s}', Country='{co}'")
                                return l, c, s, co
                    elif response.status == 429:
                        await asyncio.sleep(2)
            except Exception:
                pass
                
    return "Failed to extract", "Failed to extract", "Failed to extract", "Failed to extract"

async def generate_review_overview(reviews_text):
    if not reviews_text or len(reviews_text) < 10:
        return ""
        
    models = [
        "cognitivecomputations/dolphin-mistral-24b-venice-edition:free",
        "nousresearch/hermes-3-llama-3.1-405b:free",
        "qwen/qwen3-coder:free",
        "nvidia/nemotron-nano-9b-v2:free",
        "liquid/lfm-2.5-1.2b-instruct:free",
        "tencent/hy3-preview:free",
        "openai/gpt-oss-120b:free"
    ]
    
    prompt = f"Analyze these structured reviews for a business on Google Maps:\n\n{reviews_text}\n\nIdentify high-value pain points and common praises. Draft a highly insightful 2-4 sentence overview tailored to help an outreach agent formulate a compelling pitch to fix their issues. Do not mention that you are an AI or that you are summarizing reviews. Just provide the summary directly."
    
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "Content-Type": "application/json"
    }
    
    async with aiohttp.ClientSession() as session:
        for model in models:
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}]
            }
            try:
                async with session.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json=payload, timeout=20) as response:
                    if response.status == 200:
                        data = await response.json()
                        if "choices" in data and len(data["choices"]) > 0:
                            content = data["choices"][0]["message"]["content"].strip()
                            # Clean out any quotes
                            content = content.replace('"', '').replace('\n', ' ')
                            return content
                    elif response.status == 429:
                        await asyncio.sleep(2)
            except Exception:
                pass
                
    return ""

# --- CONFIGURATION VARIABLES ---
SPREADSHEET_NAME = "Google Maps Leads"
WORKSHEET_NAME = "Sheet1"
SERVICE_ACCOUNT_FILE = "service_account.json"

# --- SCRIPT ---
COLUMNS = [
    "Client ID", "Date Added", "Business Name", "Industry/Niche", "City/State", 
    "Phone/WhatsApp", "Website URL", "Email", "Instagram", "Facebook", "X (Twitter)", "YouTube", "TikTok", "LinkedIn", "Ratings", "Number Of Reviews", 
    "Timings", "Address", "Maps URL", "Owner Name", "Contact Person", 
    "Outreach Platform", "Outreach Date", "Follow-Up Date", "Current Status", "Priority Level", 
    "Interested Services", "Pain Points", "Project Type", "Estimated Budget", 
    "Quoted Price", "Negotiation Status", "Meeting Scheduled", "Meeting Date", 
    "Proposal Sent", "Contract Sent", "Payment Status", "Advance Received", 
    "Final Payment", "Delivery Deadline", "Project Status", "Testimonials Received", 
    "Referral Potential", "Notes"
]

def clean_industry(query, loc, cit):
    stop_words = ["in", "near", "at", "around", "on", "the", loc.lower(), cit.lower()]
    query_lower = query.lower()
    loc_lower = loc.lower()
    
    if loc_lower in query_lower:
        query_lower = query_lower.replace(loc_lower, "").strip()
        
    words = query_lower.split()
    cleaned_words = [w for w in words if w not in stop_words]
    
    if not cleaned_words:
        return query.title()
    return " ".join(cleaned_words).title()

async def crawl_website(url, context, maps_socials=None):
    results = {
        "Email": set(),
        "Instagram": set(),
        "LinkedIn": set(),
        "Facebook": set(),
        "X (Twitter)": set(),
        "YouTube": set(),
        "TikTok": set(),
        "Owner Name": "",
        "Contact Person": "",
        "Meta Vibe": "",
        "Menu Services": set()
    }
    
    if maps_socials:
        for k in results.keys():
            if k in maps_socials and isinstance(results[k], set):
                results[k].update(maps_socials[k])

    if not url:
        return format_socials(results)

    if not url.startswith('http'):
        url = 'https://' + url
        
    page = await context.new_page()
    visited = set()
    to_visit = [url]
    internal_links = set([url])
    
    # Crawl up to 15 sub-pages to guarantee deep coverage
    MAX_PAGES = 15
    pages_crawled = 0
    
    try:
        while to_visit and pages_crawled < MAX_PAGES:
            current_url = to_visit.pop(0)
            if current_url in visited:
                continue
                
            visited.add(current_url)
            pages_crawled += 1
            
            total_pages = min(pages_crawled + len(to_visit), MAX_PAGES)
            print(f"  [Deep Crawl]  | Crawling {pages_crawled}/{total_pages}   | {current_url}")
            
            try:
                await page.goto(current_url, timeout=60000, wait_until="domcontentloaded")
                
                # Intelligently close popups (Cookies, Overlays)
                try:
                    popup_selectors = [
                        "button:has-text('Accept')", "button:has-text('Agree')",
                        "button:has-text('Got it')", "button:has-text('Close')",
                        "button:has-text('Allow cookies')", ".cookie-banner button",
                        "[aria-label='Close']"
                    ]
                    for selector in popup_selectors:
                        elements = await page.query_selector_all(selector)
                        for el in elements:
                            if await el.is_visible():
                                await el.click(timeout=1000)
                except Exception:
                    pass
                    
                # Visually scroll to bottom to guarantee all lazy-loaded footers and elements trigger
                try:
                    await page.evaluate('''async () => {
                        await new Promise((resolve) => {
                            let totalHeight = 0;
                            let distance = 3000;
                            let maxScrolls = 40; // 120,000 pixels deep
                            let scrolls = 0;
                            let timer = setInterval(() => {
                                let scrollHeight = document.body.scrollHeight;
                                window.scrollBy(0, distance);
                                totalHeight += distance;
                                scrolls++;
                                if(totalHeight >= scrollHeight || scrolls >= maxScrolls){
                                    clearInterval(timer);
                                    resolve();
                                }
                            }, 100); // 100ms micro-interval (generous scrolling)
                        });
                    }''')
                except Exception:
                    pass
                
                # Smart SPA Delay: Wait for React/Next.js to fully hydrate the DOM before ripping
                if pages_crawled == 1:
                    await page.wait_for_timeout(10000)
                else:
                    await page.wait_for_timeout(5000)
                
                html = await page.content()
                
                # Extract emails (Robust Universal Regex with strict TLDs)
                import re
                valid_tlds = r'(?:com|net|org|edu|gov|mil|int|info|biz|name|pro|aero|coop|museum|jobs|travel|mobi|cat|tel|asia|post|arpa|io|me|tv|ai|app|dev|tech|store|shop|online|site|website|club|xyz|global|[a-z]{2})'
                found_emails = re.findall(rf'\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.{valid_tlds})\b', html, re.IGNORECASE)
                generic_emails = ['user@', 'example', 'filler@', 'domain.com', 'mysite.com', 'godaddy.com', 'wix', 'sentry', 'email.com', '.png', '.jpg', '.jpeg', '.gif', '.css', '.js', 'checkout.if', 'name@', 'test@']
                for e in found_emails:
                    if not any(x in e.lower() for x in generic_emails):
                        clean_e = e.lower()
                        if clean_e not in results["Email"]:
                            print(f"  [Deep Crawl]  | {'Email'.ljust(11)} | {clean_e}")
                            results["Email"].add(clean_e)
                        
                # Industry robust technique: Parse obfuscated emails (All known patterns, strict TLDs)
                obfuscation_pattern = rf'([A-Za-z0-9._%+-]+)\s*(?:\[at\]|\(at\)|[{{]at[}}]|<at>|@|\bAT\b|\bat\b|_at_|-at-)\s*([A-Za-z0-9.-]+)\s*(?:\[dot\]|\(dot\)|[{{]dot[}}]|<dot>|\.|\bDOT\b|\bdot\b|_dot_|-dot-)\s*({valid_tlds})\b'
                obfuscated = re.findall(obfuscation_pattern, html, re.IGNORECASE)
                for parts in obfuscated:
                    e = f"{parts[0]}@{parts[1]}.{parts[2]}"
                    if not any(x in e.lower() for x in generic_emails):
                        clean_e = e.lower()
                        if clean_e not in results["Email"]:
                            print(f"  [Deep Crawl]  | {'Email'.ljust(11)} | {clean_e}")
                            results["Email"].add(clean_e)
                        
                # Explicitly parse mailto: links without fail (case-insensitive, URL decoded, comma-separated)
                try:
                    import urllib.parse
                    links = await page.query_selector_all('a')
                    for m in links:
                        href = await m.get_attribute('href')
                        if href and 'mailto:' in href.lower():
                            raw_email = urllib.parse.unquote(href.lower().replace('mailto:', '').split('?')[0].strip())
                            for split_e in raw_email.split(','):
                                split_e = split_e.strip()
                                if split_e and not any(x in split_e for x in generic_emails):
                                    if split_e not in results["Email"]:
                                        print(f"  [Deep Crawl]  | {'Email'.ljust(11)} | {split_e}")
                                        results["Email"].add(split_e)
                except Exception:
                    pass
                        
                # BI: Extract Meta Description or H1 for Vibe Analysis
                if pages_crawled == 1:
                    try:
                        vibe = await page.evaluate('''() => {
                            let meta = document.querySelector('meta[name="description"]');
                            if (meta && meta.content) return meta.content;
                            let h1 = document.querySelector('h1');
                            if (h1) return h1.innerText;
                            return "";
                        }''')
                        if vibe:
                            results["Meta Vibe"] = vibe.strip().replace('\n', ' ')
                    except Exception:
                        pass
                        
                # Raw regex fallback for socials hidden in JS objects or missing href tags
                social_patterns = [
                    (r'https?://(?:www\.)?instagram\.com/[a-zA-Z0-9_.-]+/?', "Instagram"),
                    (r'https?://(?:www\.)?linkedin\.com/(?:company|in)/[a-zA-Z0-9_.-]+/?', "LinkedIn"),
                    (r'https?://(?:www\.)?facebook\.com/[a-zA-Z0-9_.-]+/?', "Facebook"),
                    (r'https?://(?:www\.)?(?:twitter\.com|x\.com)/[a-zA-Z0-9_.-]+/?', "X (Twitter)"),
                    (r'https?://(?:www\.)?youtube\.com/(?:c/|channel/|user/|@)?[a-zA-Z0-9_.-]+/?', "YouTube"),
                    (r'https?://(?:www\.)?tiktok\.com/@[a-zA-Z0-9_.-]+/?', "TikTok")
                ]
                bad_socials = ['/p/', '/tr', '/sharer', '/pages/', '/share', '/videos/', '/watch', '/embed', '/s/', 'iframe_api', '/status/', '/hashtag/']
                
                def normalize_url(u):
                    return u.replace('https://','').replace('http://','').replace('www.','').rstrip('/').lower()
                
                for pattern, platform in social_patterns:
                    found_links = re.findall(pattern, html)
                    for fl in found_links:
                        if not any(bad in fl.lower() for bad in bad_socials):
                            clean_fl = fl.split('?')[0].rstrip('/')
                            if not any(normalize_url(clean_fl) == normalize_url(ex) for ex in results[platform]):
                                print(f"  [Deep Crawl]  | {platform.ljust(11)} | {clean_fl}")
                                results[platform].add(clean_fl)
                
                # Extract socials and internal links via DOM parsing
                links = await page.query_selector_all('a[href]')
                for link in links:
                    href = await link.get_attribute('href')
                    if not href:
                        continue
                    href_lower = href.lower()
                    
                    # Strict Domain Parsing for Socials
                    import urllib.parse
                    try:
                        p = urllib.parse.urlparse(href_lower)
                        domain = p.netloc.replace('www.', '')
                        
                        if domain in ['instagram.com', 'linkedin.com', 'facebook.com', 'twitter.com', 'x.com', 'youtube.com', 'youtu.be', 'tiktok.com']:
                            if not any(bad in href_lower for bad in bad_socials):
                                clean_href = href.split('?')[0].rstrip('/')
                                
                                platform = ""
                                if domain == 'instagram.com': platform = 'Instagram'
                                elif domain == 'linkedin.com': platform = 'LinkedIn'
                                elif domain == 'facebook.com': platform = 'Facebook'
                                elif domain in ['twitter.com', 'x.com']: platform = 'X (Twitter)'
                                elif domain in ['youtube.com', 'youtu.be']: platform = 'YouTube'
                                elif domain == 'tiktok.com': platform = 'TikTok'
                                
                                if platform and not any(normalize_url(clean_href) == normalize_url(ex) for ex in results[platform]):
                                    print(f"  [Deep Crawl]  | {platform.ljust(11)} | {clean_href}")
                                    results[platform].add(clean_href)
                    except Exception:
                        pass
                    
                    # BI: Extract Menu/Services URLs
                    if any(k in href_lower for k in ['/menu', '/pricing', '/services', '/catalog']):
                        results["Menu Services"].add(href)
                    
                    # Internal links for deep crawling (only from homepage)
                    elif pages_crawled == 1 and (href.startswith('/') or (domain and domain in url) or url in href):
                        full_href = urllib.parse.urljoin(url, href).split('#')[0].rstrip('/')
                        if full_href not in internal_links and not any(ext in full_href for ext in ['.pdf', '.jpg', '.png']):
                            internal_links.add(full_href)
                            # Prioritize high-value pages so they are crawled first
                            high_value_words = ['contact', 'about', 'connect', 'team', 'info', 'support', 'help', 'shipping', 'faq', 'directory', 'locations', 'reach', 'questions', 'inquiries', 'feedback', 'reservation', 'booking', 'sales', 'press', 'media', 'customer', 'service', 'assistance', 'staff', 'management']
                            if any(k in full_href.lower() for k in high_value_words):
                                to_visit.insert(0, full_href)
                            else:
                                to_visit.append(full_href)
                            
            except Exception:
                pass
    finally:
        await page.close()
        
    return format_socials(results)

def format_socials(results):
    import urllib.parse
    formatted = {}
    
    blacklist = {
        "Instagram": ["/p/", "/reel/", "/explore/", "/stories/", "cdninstagram.com", "instagram.com/share", "instagram.com/create"],
        "Facebook": ["/tr", "/sharer", "/pages/", "/events/", "/groups/", "/post", "/posts/", "/video/", "/2008", "/2009", "/home"],
        "X (Twitter)": ["/status/", "/intent/", "/share", "/tweet"],
        "YouTube": ["/embed", "/s/", "iframe_api", "/watch"],
        "LinkedIn": ["/pulse/", "/jobs/"],
        "TikTok": ["/video/"]
    }
    
    for key, val in results.items():
        if isinstance(val, set):
            if key == "Email":
                unique_emails = list(set(e.lower() for e in val))
                formatted[key] = ", ".join(unique_emails)
            else:
                unique_urls = []
                seen_norms = set()
                for url in val:
                    url_lower = url.lower()
                    
                    if key in blacklist:
                        if any(b in url_lower for b in blacklist[key]):
                            continue
                            
                    if any(ext in url_lower for ext in ['.jpg', '.png', '.jpeg', '.gif', '.mp4']):
                        continue
                        
                    try:
                        p = urllib.parse.urlparse(url)
                        n = p.netloc.lower()
                        if n.startswith('www.'): n = n[4:]
                        path = p.path.rstrip('/')
                        norm = n + path
                        
                        # Reconstruct the clean URL without queries or fragments
                        clean_url = f"https://{n}{p.path}"
                        if clean_url.endswith('/'): clean_url = clean_url[:-1]
                    except Exception:
                        norm = url_lower.rstrip('/')
                        clean_url = url
                    
                    # Prevent naked domains like instagram.com/
                    parts = norm.split('/')
                    if norm not in seen_norms and len(parts) > 1 and parts[1].strip() != "":
                        seen_norms.add(norm)
                        unique_urls.append(clean_url)
                        
                formatted[key] = ", ".join(unique_urls)
        else:
            formatted[key] = val
    return formatted


async def main(search_query, locality, city, num_of_leads, end_date="", end_time=""):
    industry = clean_industry(search_query, locality, city)
    
    import datetime
    deadline = None
    if end_date and end_time:
        try:
            deadline = datetime.datetime.strptime(f"{end_date} {end_time}", "%Y-%m-%d %H:%M")
        except ValueError:
            print("Invalid date/time format for deadline. Ignored.")
            
    now = datetime.datetime.now()
    today_formatted = f"{now.month}/{now.day}/{now.strftime('%y')}"
    
    clean_loc = re.sub(r'^(in|near|at|around|on)\s+', '', locality, flags=re.IGNORECASE).title()
    
    leads = []
    
    print(f"Starting scraper for query: '{search_query} {locality} {city}'")
    print(f"Targeting: {num_of_leads} leads")
    
    # --- GOOGLE SHEETS SETUP ---
    gs_enabled = False
    try:
        import gspread
        import sys
        gc = gspread.service_account(filename=SERVICE_ACCOUNT_FILE)
        sh = gc.open(SPREADSHEET_NAME)
        gs_worksheet = sh.worksheet(WORKSHEET_NAME)
        
        # Check and update headers if missing/incomplete
        try:
            current_headers = gs_worksheet.row_values(1)
        except Exception:
            current_headers = []
            
        if current_headers != COLUMNS:
            print("[INFO] Google Sheets headers missing or outdated. Generating CRM headers...")
            gs_worksheet.update(values=[COLUMNS], range_name="A1")
            sh.batch_update({
                "requests": [
                    {
                        "repeatCell": {
                            "range": {
                                "sheetId": gs_worksheet.id,
                                "startRowIndex": 0,
                                "endRowIndex": 1,
                                "startColumnIndex": 0,
                                "endColumnIndex": len(COLUMNS)
                            },
                            "cell": {
                                "userEnteredFormat": {
                                    "textFormat": {"bold": True}
                                }
                            },
                            "fields": "userEnteredFormat.textFormat"
                        }
                    }
                ]
            })

        # Fetch historical data to find the next empty row automatically
        all_records = gs_worksheet.get_all_values()
        
        # Calculate next Client ID dynamically
        # Header is row 1. If 10 leads exist, len(all_records) is 11. 
        # Next target row is 12. Next Client ID is 11.
        client_id_start = len(all_records)
        target_row = client_id_start + 1
        # Global deduplication setup
        seen_leads = set()
        print("[INFO] Fetching historical data for deduplication...")
        if len(all_records) > 1:
            headers = all_records[0]
            try:
                name_idx = headers.index("Business Name")
                url_idx = headers.index("Maps URL")
                for row in all_records[1:]:
                    if len(row) > max(name_idx, url_idx):
                        seen_leads.add((row[name_idx].strip(), row[url_idx].strip()))
                print(f"[INFO] Deduplication active: Loaded {len(seen_leads)} unique historical leads.")
                
                # --- SELF-HEALING CRM SYNC ---
                try:
                    client_id_idx = headers.index("Client ID")
                    existing_ids = []
                    for row in all_records[1:]:
                        if len(row) > client_id_idx and str(row[client_id_idx]).strip().isdigit():
                            existing_ids.append(int(str(row[client_id_idx]).strip()))
                    
                    if existing_ids:
                        max_id = max(existing_ids)
                        expected_ids = set(range(1, max_id + 1))
                        missing_ids = expected_ids - set(existing_ids)
                        
                        if missing_ids:
                            print(f"[SELF-HEALING] Detected {len(missing_ids)} missing leads in Google Sheets (IDs: {sorted(list(missing_ids))[:10]}{'...' if len(missing_ids)>10 else ''}). Attempting local recovery...")
                            try:
                                local_df = pd.read_excel('google_maps_leads.xlsx')
                                
                                patched = 0
                                for mid in sorted(list(missing_ids)):
                                    matching_rows = local_df[local_df['Client ID'] == mid]
                                    if not matching_rows.empty:
                                        lead_row = matching_rows.iloc[0]
                                        row_data = lead_row.fillna('').astype(str).tolist()
                                        target_patch_row = mid + 1
                                        
                                        print(f"  -> Patching Client ID {mid} from local Excel into Google Sheets row A{target_patch_row}...")
                                        gs_worksheet.update(values=[row_data], range_name=f"A{target_patch_row}", value_input_option="RAW")
                                        time.sleep(2)  # Prevent rate limits during rapid patching
                                        patched += 1
                                    else:
                                        print(f"  -> Client ID {mid} not found in local Excel either.")
                                        
                                print(f"[SELF-HEALING] Successfully recovered {patched} missing leads back into the live CRM!")
                            except Exception as e:
                                print(f"[SELF-HEALING] Local recovery failed: {e}")
                except Exception as e:
                    print(f"[WARNING] Self-Healing Sync error: {e}")
                # -----------------------------
                
                print(f"[INFO] Auto-detected next Client ID: {client_id_start} (Target Row: {target_row})")
            except ValueError:
                print("[WARNING] Could not map columns for deduplication. Headers might be missing.")
            
        gs_enabled = True
        print(f"[INFO] Google Sheets synced successfully. Target row {target_row} is empty. Real-time uploading enabled.")
    except SystemExit:
        sys.exit(1)
    except Exception as e:
        print(f"[WARNING] Google Sheets upload disabled: {e}")
        
    
    try:
        async with async_playwright() as p:
            import os
            user_data_dir = os.path.join(os.getcwd(), 'playwright_auth')
            context = await p.chromium.launch_persistent_context(
                user_data_dir,
                headless=False,
                channel="chrome",
                args=['--window-size=1920,1080', '--disable-blink-features=AutomationControlled'],
                viewport={'width': 1920, 'height': 1080}
            )
            pages = context.pages
            page = pages[0] if pages else await context.new_page()
            await Stealth().apply_stealth_async(page)
            
            full_query = f"{search_query} {locality} {city}".strip()
            search_url = f"https://www.google.com/maps/search/{quote_plus(full_query)}"
            await page.goto(search_url)
            
            feed_selector = 'div[role="feed"]'
            try:
                await page.wait_for_selector(feed_selector, timeout=15000)
            except Exception:
                print("Could not find the feed container. Exiting.")
                await context.close()
                return
                
            scraped_urls = set()
            client_id_counter = client_id_start
            end_reached = False
            empty_scroll_count = 0
            
            while len(leads) < num_of_leads and not end_reached:
                import os
                if os.path.exists("stop_scraper.flag"):
                    print("\n[SHUTDOWN] Stop flag detected! Terminating extraction cleanly and compiling Excel...")
                    break
                    
                # First, check if the end marker is visible at the current scroll position
                # Sometimes it's loaded without scrolling much
                end_marker = await page.query_selector('span:has-text("You\'ve reached the end of the list.")')
                if end_marker and await end_marker.is_visible():
                    end_reached = True
                
                # Wait for feed to be ready (especially after coming back from a detail view)
                try:
                    await page.wait_for_selector('a[href*="https://www.google.com/maps/place/"]', timeout=3000)
                except Exception:
                    pass
                    
                cards = await page.query_selector_all('a[href*="https://www.google.com/maps/place/"]')
                
                new_items = []
                for card in cards:
                    url = await card.get_attribute("href")
                    name = await card.get_attribute("aria-label")
                    if url and url not in scraped_urls:
                        new_items.append((name, url))
                
                if not new_items and end_reached:
                    break
                    
                if not new_items:
                    empty_scroll_count += 1
                    if empty_scroll_count > 5:
                        print("No new cards found after scrolling multiple times. Ending early.")
                        break
                    
                    # Scroll the feed container to trigger lazy loading via PageDown
                    await page.bring_to_front()
                    cards_fresh = await page.query_selector_all('a[href*="https://www.google.com/maps/place/"]')
                    if cards_fresh:
                        try:
                            await cards_fresh[-1].hover()
                            await cards_fresh[-1].focus()
                            await page.keyboard.press("PageDown")
                            await page.keyboard.press("PageDown")
                        except Exception:
                            pass
                        await page.wait_for_timeout(5000)
                    continue
    
                # Reset counter since we found cards
                empty_scroll_count = 0
    
                for name_attr, url in new_items:
                    if deadline and datetime.datetime.now() > deadline:
                        print("\n[SHUTDOWN] Deadline reached! Terminating extraction cleanly...")
                        num_of_leads = len(leads) # Force the loop to end and exit
                        break
                        
                    import os
                    if os.path.exists("target_update.txt"):
                        try:
                            with open("target_update.txt", "r") as f:
                                num_of_leads = int(f.read().strip())
                        except Exception:
                            pass
                            
                    if len(leads) >= num_of_leads:
                        break
                        
                    scraped_urls.add(url)
                    
                    safe_name_attr = name_attr.encode('ascii', 'replace').decode('ascii')
                    # Fast Deduplication Check (Name + Maps URL)
                    if (name_attr.strip(), url.strip()) in seen_leads:
                        print(f"[SKIP] Duplicate detected: '{safe_name_attr}'. Already in database. Skipping...")
                        continue
                        
                    seen_leads.add((name_attr.strip(), url.strip()))
                    
                    # Write live status to file for Telegram Bot
                    try:
                        import json
                        with open("status.json", "w") as f:
                            json.dump({
                                "current_lead": safe_name_attr,
                                "leads_extracted": len(leads),
                                "target": num_of_leads
                            }, f)
                    except Exception:
                        pass
                    
                    print(f"\n=======================================================")
                    print(f"[{len(leads) + 1}/{num_of_leads}] ANALYZING LEAD: {safe_name_attr}")
                    print(f"=======================================================")
                    
                    # Open details in a new tab to preserve the search list state perfectly
                    detail_page = await context.new_page()
                    try:
                        try:
                            await detail_page.goto(url, timeout=90000, wait_until="domcontentloaded")
                        except Exception:
                            print(f"[WARNING] Slow load for '{name_attr}', attempting extraction anyway...")
                            
                        try:
                            await detail_page.wait_for_selector('h1', timeout=15000)
                            await detail_page.wait_for_timeout(5000)
                            
                            name = name_attr
                            if not name:
                                name_elem = await detail_page.query_selector('h1.DUwDvf')
                                if name_elem:
                                    name = await name_elem.inner_text()
                                else:
                                    name_elem = await detail_page.query_selector('h1')
                                    if name_elem:
                                        name = await name_elem.inner_text()
                                        
                            safe_name = name.encode('ascii', 'replace').decode('ascii')
                            print(f"\n  [Google Maps] | {'Name'.ljust(11)} | {safe_name}")
                                
                            phones = []
                            phone_elems = await detail_page.query_selector_all('button[data-item-id^="phone:tel:"]')
                            for pe in phone_elems:
                                phone_attr = await pe.get_attribute('data-item-id')
                                if phone_attr:
                                    p_num = phone_attr.replace('phone:tel:', '').strip()
                                    if p_num and p_num not in phones:
                                        phones.append(p_num)
                            phone = " / ".join(phones)
                            # Sanitize Phone (strip alphabets and clamp length)
                            phone_clean = re.sub(r'[A-Za-z]', '', phone).strip()
                            if len(phone_clean) > 30:
                                phone_clean = phone_clean[:30]
                            # Ensure standard format
                            if phone_clean and not phone_clean.startswith('+'):
                                phone_clean = '+' + phone_clean
                            phone = phone_clean
                            print(f"  [Google Maps] | {'Phone'.ljust(11)} | {phone}")
                                    
                            # Extract Ratings and Reviews
                            rating = ""
                            num_reviews = ""
                            rating_elem = await detail_page.query_selector('div.F7nice span[aria-hidden="true"]')
                            if rating_elem:
                                rating = await rating_elem.inner_text()
                                
                            reviews_elem = await detail_page.query_selector('div.F7nice span[aria-label*="reviews"]')
                            if reviews_elem:
                                num_reviews_text = await reviews_elem.get_attribute('aria-label')
                                if num_reviews_text:
                                    num_reviews = num_reviews_text.replace("reviews", "").replace("review", "").replace("(", "").replace(")", "").strip()
                                    
                            print(f"  [Google Maps] | {'Rating'.ljust(11)} | {rating} ({num_reviews} Reviews)")
                                    
                            # --- EXTRACT REVIEWS & GENERATE LLM SUMMARY ---
                            overview_text = ""
                            try:
                                # 1. Look for the "Reviews" tab button
                                reviews_tab = await detail_page.query_selector('button[aria-label*="Reviews"], button:has-text("Reviews")')
                                if reviews_tab and await reviews_tab.is_visible():
                                    await reviews_tab.click(timeout=5000)
                                    await detail_page.wait_for_timeout(3000)
                                    
                                    # --- EXTRACT REVIEW CHART BREAKDOWN ---
                                    try:
                                        chart_rows = await detail_page.query_selector_all('tr[aria-label*="stars"], tr[aria-label*="star"]')
                                        breakdown_parts = []
                                        for row in chart_rows:
                                            aria = await row.get_attribute('aria-label')
                                            if aria:
                                                # e.g. "1,532 reviews for 5 stars" or "1 review for 1 star"
                                                star_match = re.search(r'(\d+)\s+star', aria, re.IGNORECASE)
                                                count_match = re.search(r'([\d,]+)\s+review', aria, re.IGNORECASE)
                                                if star_match and count_match:
                                                    star_val = star_match.group(1)
                                                    count_val = count_match.group(1)
                                                    breakdown_parts.append((int(star_val), f"{star_val} Stars: {count_val}"))
                                                    
                                        if breakdown_parts:
                                            breakdown_parts.sort(key=lambda x: x[0], reverse=True)
                                            formatted_parts = [p[1] for p in breakdown_parts]
                                            num_reviews = f"Total: {num_reviews} (" + " | ".join(formatted_parts) + ")"
                                            print(f"  [Google Maps] | {'Breakdown'.ljust(11)} | {num_reviews}")
                                    except Exception as e:
                                        print(f"  [Google Maps] | {'Breakdown'.ljust(11)} | Failed to extract chart: {e}")
                                        
                                    # Deep Scroll for Reviews (Safety Cap: ~120 reviews)
                                    last_count = 0
                                    same_count = 0
                                    print(f"  [Google Maps] | {'Reviews'.ljust(11)} | Deep scrolling to extract maximum reviews...")
                                    for _ in range(25): # 25 scrolls
                                        await detail_page.keyboard.press("PageDown")
                                        await detail_page.wait_for_timeout(600)
                                        await detail_page.keyboard.press("PageDown")
                                        await detail_page.wait_for_timeout(800)
                                        
                                        if os.path.exists("stop_scraper.flag"):
                                            break
                                        
                                        # Check progress
                                        review_blocks = await detail_page.query_selector_all('div.jftiEf')
                                        current_count = len(review_blocks)
                                        if current_count == last_count:
                                            same_count += 1
                                            if same_count >= 3:
                                                break # Hit the absolute bottom
                                        else:
                                            same_count = 0
                                            last_count = current_count
                                            
                                        if current_count >= 120:
                                            break # Safety cap hit
                                            
                                    # Extract structured review data
                                    review_blocks = await detail_page.query_selector_all('div.jftiEf')
                                    extracted_reviews = []
                                    
                                    for block in review_blocks:
                                        try:
                                            # Extract Text
                                            txt_elem = await block.query_selector('span.wiI7pd')
                                            if not txt_elem:
                                                continue
                                            txt = (await txt_elem.inner_text()).strip()
                                            if len(txt) < 15:
                                                continue # Skip empty/tiny reviews
                                                
                                            # Extract Star Rating
                                            star = "Unknown"
                                            star_elem = await block.query_selector('span[aria-label*="star"]')
                                            if star_elem:
                                                aria = await star_elem.get_attribute('aria-label')
                                                if aria:
                                                    star_match = re.search(r'(\d+)', aria)
                                                    if star_match:
                                                        star = star_match.group(1)
                                                        
                                            extracted_reviews.append(f"[{star} Stars] \"{txt}\"")
                                        except Exception:
                                            pass
                                            
                                    if not extracted_reviews:
                                        # Ultimate Fallback if DOM changed: just grab texts
                                        fallback_spans = await detail_page.query_selector_all('span.wiI7pd')
                                        for fs in fallback_spans:
                                            txt = (await fs.inner_text()).strip()
                                            if len(txt) > 15:
                                                extracted_reviews.append(f"[Unknown Stars] \"{txt}\"")
                                                
                                    if extracted_reviews:
                                        # Limit to top ~120 substantial reviews to save tokens and context
                                        review_block = "\n---\n".join(extracted_reviews[:120])
                                        print(f"  [Google Maps] | {'Reviews'.ljust(11)} | Extracted {len(extracted_reviews[:120])} structured reviews.")
                                        
                                        try:
                                            safe_payload = review_block.encode('ascii', 'replace').decode('ascii')
                                            print(f"\n[DEBUG] --- PAYLOAD SENT TO LLM ---\n{safe_payload}\n-----------------------------------\n")
                                        except Exception:
                                            pass
                                            
                                        print(f"  [Google Maps] | {'Reviews'.ljust(11)} | Generating LLM outreach analysis...")
                                        
                                        if os.path.exists("stop_scraper.flag"):
                                            print("\n[SHUTDOWN] Stop flag detected! Cancelling LLM API call...")
                                            break
                                            
                                        overview_text = await generate_review_overview(review_block)
                                        if overview_text:
                                            safe_overview = overview_text.encode('ascii', 'replace').decode('ascii')
                                            print(f"\n[DEBUG] --- LLM RESPONSE ---\n{safe_overview}\n----------------------------\n")
                                            print(f"  [Google Maps] | {'Overview'.ljust(11)} | {safe_overview[:100]}...")
                                            
                                            
                            except Exception as e:
                                print(f"  [Google Maps] | {'Reviews'.ljust(11)} | Failed to extract reviews: {e}")
                            finally:
                                # GUARANTEED execution: Click back to "Overview" tab so the rest of the extraction works
                                try:
                                    overview_tab = await detail_page.query_selector('button[aria-label*="Overview"], button:has-text("Overview")')
                                    if overview_tab:
                                        await overview_tab.click(timeout=5000)
                                        await detail_page.wait_for_timeout(2000)
                                except Exception:
                                    pass
                                
                            # Combine the rating with the AI overview
                            if overview_text and rating:
                                rating = f"{rating}, {overview_text}"
                            elif overview_text:
                                rating = overview_text
                                    
                            # Extract Day-Wise Timings
                            timings = ""
                            try:
                                # INVISIBLE MAGIC: Forcefully click the dropdown natively in Javascript memory 
                                # to bypass Google Maps removing targetable CSS classes and aria-labels
                                await detail_page.evaluate('''() => {
                                    let clickables = document.querySelectorAll('[aria-expanded="false"]');
                                    for (let el of clickables) {
                                        let txt = el.textContent || "";
                                        let aria = el.getAttribute('aria-label') || "";
                                        if (txt.includes('Open') || txt.includes('Closed') || txt.includes('Hours') || aria.includes('Hours') || aria.includes('Open') || aria.includes('Closed')) {
                                            el.click(); // Trigger native DOM click event
                                        }
                                    }
                                }''')
                                await detail_page.wait_for_timeout(3000) # Give the table time to render
                                    
                                # Extract table
                                table = await detail_page.query_selector('table.eKPi5e, table[class*="schedule"]')
                                if not table:
                                    # Prevent it from accidentally grabbing the review ratings table
                                    table = await detail_page.query_selector('table:has-text("Mon")')
                                    if not table:
                                        table = await detail_page.query_selector('table:has-text("Tue")')
                                    
                                if table:
                                    rows = await table.query_selector_all('tr')
                                    timing_list = []
                                    for r in rows:
                                        cols = await r.query_selector_all('td')
                                        if len(cols) >= 2:
                                            day = await cols[0].inner_text()
                                            hours = await cols[1].inner_text()
                                            day = day.replace('\u200f', '').replace('\u200e', '').strip()
                                            hours = hours.replace('\u200f', '').replace('\u200e', '').replace('\n', ', ').strip()
                                            timing_list.append(f"{day}: {hours}")
                                    if timing_list:
                                        timings = " | ".join(timing_list)
                            except Exception:
                                pass
                                
                            # Ultimate JavaScript Fallback if table fails (Bypasses all Playwright selector quirks)
                            if not timings:
                                try:
                                    timings = await detail_page.evaluate('''() => {
                                        // 1. Try to extract the HTML table directly (ignores CSS visibility)
                                        let tables = document.querySelectorAll('table');
                                        for (let t of tables) {
                                            let text = t.textContent || "";
                                            if (text.includes('Monday') || text.includes('Mon') || text.includes('Tuesday') || text.includes('Tue')) {
                                                let rows = t.querySelectorAll('tr');
                                                let timingList = [];
                                                for (let r of rows) {
                                                    let cols = r.querySelectorAll('td');
                                                    if (cols.length >= 2) {
                                                        let day = cols[0].textContent.replace(/\\u200f|\\u200e/g, '').trim();
                                                        let hours = cols[1].textContent.replace(/\\u200f|\\u200e/g, '').trim();
                                                        timingList.push(day + ': ' + hours);
                                                    }
                                                }
                                                if (timingList.length > 0) return timingList.join(' | ');
                                            }
                                        }
                                        
                                        // 2. Try the aria-label string wrapper
                                        let elems = document.querySelectorAll('[aria-label]');
                                        for (let e of elems) {
                                            let lbl = e.getAttribute('aria-label');
                                            if (lbl && (lbl.includes('Monday,') || lbl.includes('Sunday,') || lbl.includes('Friday,'))) {
                                                if (lbl.includes('AM') || lbl.includes('PM') || lbl.includes('Closed') || lbl.includes('Open')) {
                                                    return lbl;
                                                }
                                            }
                                        }
                                        
                                        // 3. Fallback: Search all text nodes for schedule structure
                                        let txtElems = document.querySelectorAll('.ZDu9vd, [data-item-id*="schedule"], [aria-label*="Hours"]');
                                        for (let e of txtElems) {
                                            let txt = e.textContent || "";
                                            if (txt.includes('Mon') || txt.includes('Sun') || txt.includes('24 hours')) {
                                                return txt.trim();
                                            }
                                        }
                                        
                                        // 4. ULTIMATE FALLBACK: Grab the current day's Open/Close status if the full table is blocked
                                        let simpleElems = document.querySelectorAll('div, span');
                                        for (let e of simpleElems) {
                                            let txt = e.textContent || "";
                                            if ((txt.includes('Opens ') || txt.includes('Closes ')) && (txt.includes('AM') || txt.includes('PM') || txt.includes('am') || txt.includes('pm'))) {
                                                if (txt.length > 5 && txt.length < 50) return "Summarised_time: " + txt.trim();
                                            }
                                        }
                                        
                                        return "";
                                    }''')
                                except Exception:
                                    pass
                            
                            if timings:
                                timings = timings.replace('\n', ', ').strip()
                                
                            try:
                                safe_print = timings.encode('ascii', 'replace').decode('ascii')
                                print(f"  [Google Maps] | {'Timings'.ljust(11)} | {safe_print[:100]}..." if len(safe_print)>100 else f"  [Google Maps] | {'Timings'.ljust(11)} | {safe_print}")
                            except Exception:
                                pass
                                
                            website = ""
                            # MAXIMUM SECURITY WEBSITE EXTRACTION: 3-loop polling over ~4.5 seconds to bypass React hydration
                            for _ in range(3):
                                try:
                                    # Trick 1: Playwright Native Wait (hooks into rendering engine)
                                    try:
                                        w_elem = await detail_page.wait_for_selector('a[data-item-id="authority"], a[data-item-id*="action:"], a[data-item-id*="menu"]', timeout=1500)
                                        if w_elem:
                                            href = await w_elem.get_attribute('href')
                                            if href and "google.com" not in href:
                                                website = href
                                                break
                                    except Exception:
                                        pass
                                        
                                    # Trick 2: Javascript DOM Extraction (searches memory instantly)
                                    if not website:
                                        website = await detail_page.evaluate('''() => {
                                            let anchors = Array.from(document.querySelectorAll("a"));
                                            let exact = anchors.find(a => a.getAttribute("data-item-id") === "authority");
                                            if (exact && exact.href && !exact.href.includes("google.com")) return exact.href;
                                            let fuzzy = anchors.find(a => {
                                                let aria = a.getAttribute("aria-label") || "";
                                                let did = a.getAttribute("data-item-id") || "";
                                                return (aria.toLowerCase().includes("website") || did.includes("authority")) && a.href && !a.href.includes("google.com");
                                            });
                                            if (fuzzy) return fuzzy.href;
                                            let fallback = anchors.find(a => {
                                                let did = a.getAttribute("data-item-id") || "";
                                                return (did.includes("menu") || did.includes("action:")) && a.href && !a.href.includes("google.com");
                                            });
                                            if (fallback) return fallback.href;
                                            return "";
                                        }''')
                                        if website: break
                                        
                                    # Trick 3: Brute Force Text Regex Locator
                                    if not website:
                                        try:
                                            w_text = await detail_page.query_selector('a:has-text("Website"), a:has-text("website.com"), a[href^="http"]:not([href*="google.com"])')
                                            if w_text:
                                                href = await w_text.get_attribute('href')
                                                if href and "google.com" not in href:
                                                    website = href
                                                    break
                                        except Exception:
                                            pass
                                    
                                except Exception:
                                    pass
                                
                                # If not found, wait 1 second for React to paint and retry
                                await detail_page.wait_for_timeout(1000)
                                
                            print(f"  [Google Maps] | {'Website'.ljust(11)} | {website if website else 'Not Found'}")
                                
                            address = ""
                            try:
                                # Use wait_for_selector to give React UI time to paint
                                addr_elem = await detail_page.wait_for_selector('[data-item-id="address"]', timeout=3000)
                                if addr_elem:
                                    address = (await addr_elem.inner_text()).strip()
                                    address = address.encode('ascii', 'ignore').decode('ascii').strip().lstrip(', ')
                            except Exception:
                                pass
                                
                            if not address:
                                try:
                                    fallback = await detail_page.query_selector('button[aria-label*="Address"]')
                                    if fallback:
                                        address = await fallback.get_attribute('aria-label')
                                        if address:
                                            address = address.replace("Address: ", "").encode('ascii', 'ignore').decode('ascii').strip().lstrip(', ')
                                except Exception:
                                    pass
                            print(f"  [Google Maps] | {'Address'.ljust(11)} | {address}")
                                
                            # Extract City and State dynamically from physical US Address
                            loc_found = ""
                            city_found = city.title().strip()
                            state_found = "State"
                            country_found = clean_loc
                            if address:
                                is_robust = False
                                try:
                                    # Standard US Format: City, ST Zip
                                    match = re.search(r'([\s\S]*?),\s*([A-Za-z\s]+),\s*([A-Z]{2})\s+\d{5}', address)
                                    if match:
                                        loc_found = match.group(1).strip()
                                        city_found = match.group(2).strip()
                                        state_found = match.group(3).strip()
                                        country_found = "United States"
                                        is_robust = True
                                    else:
                                        parts = [p.strip() for p in address.split(',')]
                                        if len(parts) >= 4 and any(us in address.lower() for us in ['united states', 'usa', ' us']):
                                            city_found = parts[-3]
                                            state_found = parts[-2]
                                            country_found = parts[-1]
                                            loc_found = parts[-4] if len(parts) >= 4 else ""
                                            if len(state_found) <= 4:
                                                is_robust = True
                                except Exception:
                                    pass
                                
                                if not is_robust:
                                    print("      [LLM Fallback] Standard parsing tripped. Engaging global OpenRouter cascade...")
                                    loc_found, city_found, state_found, country_found = await extract_city_state_llm(address)
                                        
                            # Extract socials directly from Maps DOM
                            maps_socials = {
                                "Facebook": set(), "Instagram": set(), "LinkedIn": set(),
                                "X (Twitter)": set(), "YouTube": set(), "TikTok": set(),
                            }
                            maps_links = await detail_page.query_selector_all('a[href]')
                            for link in maps_links:
                                href = await link.get_attribute('href')
                                if href:
                                    hl = href.lower()
                                    if 'facebook.com' in hl: maps_socials["Facebook"].add(href)
                                    elif 'instagram.com' in hl: maps_socials["Instagram"].add(href)
                                    elif 'linkedin.com' in hl: maps_socials["LinkedIn"].add(href)
                                    elif 'twitter.com' in hl or 'x.com' in hl: maps_socials["X (Twitter)"].add(href)
                                    elif 'youtube.com' in hl: maps_socials["YouTube"].add(href)
                                    elif 'tiktok.com' in hl: maps_socials["TikTok"].add(href)
                                    
                            # Construct the dynamic City/State/Locality string
                            if city_found == "Failed to extract":
                                city_state_loc = address if address else "Unknown"
                            else:
                                # Format: Locality/City/State/Country
                                components = [loc_found, city_found, state_found, country_found]
                                city_state_loc = "/".join([c for c in components if c])
                                
                            if os.path.exists("stop_scraper.flag"):
                                print("\n[SHUTDOWN] Stop flag detected! Cancelling deep website crawl...")
                                break
                                
                            website_data = await crawl_website(website, context, maps_socials)
                            
                            # Priority Level is strictly reserved for a secondary AI research agent.
                            # Do not populate.
                            lead_row = {col: "" for col in COLUMNS}
                            lead_row["Client ID"] = client_id_counter
                            lead_row["Date Added"] = today_formatted
                            lead_row["Business Name"] = name
                            lead_row["Industry/Niche"] = industry
                            lead_row["City/State"] = city_state_loc
                            lead_row["Phone/WhatsApp"] = phone
                            lead_row["Website URL"] = website
                            lead_row["Email"] = website_data["Email"]
                            lead_row["Instagram"] = website_data["Instagram"]
                            lead_row["LinkedIn"] = website_data["LinkedIn"]
                            lead_row["Facebook"] = website_data["Facebook"]
                            lead_row["X (Twitter)"] = website_data["X (Twitter)"]
                            lead_row["YouTube"] = website_data["YouTube"]
                            lead_row["TikTok"] = website_data["TikTok"]
                            lead_row["Ratings"] = rating
                            lead_row["Number Of Reviews"] = num_reviews
                            lead_row["Timings"] = timings
                            lead_row["Address"] = address.replace('\n', ', ') if address else ""
                            lead_row["Maps URL"] = url
                            
                            # BI Columns (Priority Level, Interested Services, Notes) are reserved for a secondary AI.
                            # They will remain blank in this pipeline.
                            # Root Website URL
                            import urllib.parse
                            root_web = ""
                            if website:
                                try:
                                    wp = urllib.parse.urlparse(website)
                                    root_web = f"{wp.scheme}://{wp.netloc}/"
                                except Exception:
                                    root_web = website
                            lead_row["Website URL"] = root_web
                            
                            leads.append(lead_row)
                            import json
                            print(f"\n[DATA EXTRACTED] --------------------------------------")
                            print(json.dumps(lead_row, indent=4))
                            print(f"-------------------------------------------------------\n")
                            safe_name_success = name.encode('ascii', 'replace').decode('ascii')
                            print(f"[SUCCESS] Client ID #{client_id_counter}: '{safe_name_success}' parsed completely.")
                            
                            if gs_enabled:
                                for attempt in range(3):
                                    try:
                                        row_data = [lead_row.get(col, "") for col in COLUMNS]
                                        target_row = client_id_counter + 1
                                        gs_worksheet.update(values=[row_data], range_name=f"A{target_row}", value_input_option="RAW")
                                        break
                                    except Exception as e:
                                        if attempt == 2:
                                            print(f"[ERROR] Failed to sync Client ID #{client_id_counter} to Google Sheets after 3 attempts: {e}")
                                        else:
                                            print(f"[WARNING] Google Sheets sync failed for Client ID #{client_id_counter}. Retrying... ({e})")
                                            import time
                                            time.sleep(5)
                                            
                            client_id_counter += 1
                            
                        except Exception as e:
                            print(f"Error extracting detail for card: {e}")
                            pass
                    finally:
                        await detail_page.close()
                # Scroll the feed container for the next batch via PageDown
                await page.bring_to_front()
                cards_fresh = await page.query_selector_all('a[href*="https://www.google.com/maps/place/"]')
                if cards_fresh:
                    try:
                        await cards_fresh[-1].hover()
                        await cards_fresh[-1].focus()
                        await page.keyboard.press("PageDown")
                        await page.keyboard.press("PageDown")
                    except Exception:
                        pass
                    await page.wait_for_timeout(3000)
                    
            await context.close()
            
    except Exception as e:
        print(f"\n[FATAL ERROR] Playwright/Scraper encountered a critical crash: {e}")
        print("[RECOVERY] Bypassing crash to forcefully save extracted data to local Excel...")
    # Save to Excel
    try:
        df = pd.DataFrame(leads, columns=COLUMNS)
        if os.path.exists('google_maps_leads.xlsx'):
            try:
                existing_df = pd.read_excel('google_maps_leads.xlsx')
                df = pd.concat([existing_df, df], ignore_index=True)
            except Exception:
                pass
        df.to_excel('google_maps_leads.xlsx', index=False)
    except Exception as e:
        print(f"[ERROR] Could not save to Excel: {e}")
        
    # --- AUTO ADJUST COLUMN WIDTHS ---
    try:
        from openpyxl import load_workbook
        from openpyxl.utils import get_column_letter
        
        wb = load_workbook('google_maps_leads.xlsx')
        ws = wb.active
        for col in ws.columns:
            max_length = 0
            column = col[0].column_letter
            for cell in col:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = (max_length + 2)
            ws.column_dimensions[column].width = adjusted_width
            
        wb.save('google_maps_leads.xlsx')
    except Exception as e:
        print(f"Could not autofit columns: {e}")
    
    if len(leads) < num_of_leads:
        print(f"\nTarget requested: {num_of_leads} | Actual leads fetched: {len(leads)} due to location boundary exhaustion. File safely saved.")
    else:
        print(f"\nTarget requested: {num_of_leads} | Actual leads fetched: {len(leads)}. Target reached. File safely saved.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Google Maps Leads Scraper")
    parser.add_argument("--query", type=str, default="restaurants", help="Search query (e.g., 'restaurants')")
    parser.add_argument("--locality", type=str, default="in USA", help="Locality/Area (e.g., 'in USA')")
    parser.add_argument("--city", type=str, default="Los Angeles", help="City or specific location")
    parser.add_argument("--leads", type=int, default=1500, help="Number of leads to extract")
    parser.add_argument("--end_date", type=str, default="", help="Optional end date (YYYY-MM-DD)")
    parser.add_argument("--end_time", type=str, default="", help="Optional end time (HH:MM) 24h format")
    
    args = parser.parse_args()
    asyncio.run(main(args.query, args.locality, args.city, args.leads, args.end_date, args.end_time))
