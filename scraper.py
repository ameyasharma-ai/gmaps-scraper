import asyncio
import re
import datetime
from urllib.parse import quote_plus
import pandas as pd
from playwright.async_api import async_playwright
from playwright_stealth import Stealth
import aiohttp
from bs4 import BeautifulSoup

# --- CONFIGURATION VARIABLES ---
search_query = "Gyms"
locality = "in Dubai Marina"
city = "Dubai"
num_of_leads = 25
client_id_start = 1

SPREADSHEET_NAME = "Google Maps Leads"
WORKSHEET_NAME = "Sheet1"
SERVICE_ACCOUNT_FILE = "service_account.json"

# --- SCRIPT ---
COLUMNS = [
    "Client ID", "Date Added", "Business Name", "Industry/Niche", "City/State", 
    "Phone/WhatsApp", "Email", "Instagram", "LinkedIn", "Website URL", "Ratings", "Number Of Reviews", 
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

async def crawl_website(url):
    results = {
        "Email": "",
        "Instagram": "",
        "LinkedIn": "",
        "Owner Name": "",
        "Contact Person": ""
    }
    if not url:
        return results

    timeout = aiohttp.ClientTimeout(total=15)
    
    if not url.startswith('http'):
        url = 'https://' + url
        
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            urls_to_check = [url]
            if url.endswith('/'):
                urls_to_check.extend([url + 'contact', url + 'about'])
            else:
                urls_to_check.extend([url + '/contact', url + '/about'])
            
            emails = set()
            instagrams = set()
            linkedins = set()
            
            for u in urls_to_check:
                try:
                    async with session.get(u, ssl=False) as response:
                        if response.status == 200:
                            text = await response.text()
                            soup = BeautifulSoup(text, 'html.parser')
                            
                            found_emails = re.findall(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
                            for e in found_emails:
                                if not any(x in e.lower() for x in ['.png', '.jpg', '.jpeg', '.gif', 'sentry', 'wix']):
                                    emails.add(e)
                            
                            for a in soup.find_all('a', href=True):
                                href = a['href']
                                if 'instagram.com' in href:
                                    instagrams.add(href)
                                if 'linkedin.com' in href:
                                    linkedins.add(href)
                except Exception:
                    pass

            if emails:
                results["Email"] = ", ".join(list(emails))
            if instagrams:
                results["Instagram"] = ", ".join(list(instagrams))
            if linkedins:
                results["LinkedIn"] = ", ".join(list(linkedins))
    except Exception as e:
        print(f"Error initializing session for {url}: {e}")
            
    return results

INDIAN_STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", 
    "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", 
    "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", 
    "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", 
    "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal", "Andaman and Nicobar Islands", 
    "Chandigarh", "Dadra and Nagar Haveli", "Daman and Diu", "Delhi", "Lakshadweep", 
    "Puducherry", "Jammu and Kashmir", "Ladakh"
]


async def main():
    industry = clean_industry(search_query, locality, city)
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
        
        # Check for existing data to prevent accidental overwriting
        target_row = client_id_start + 1
        existing_cell = gs_worksheet.acell(f"A{target_row}").value
        if existing_cell:
            print(f"\n[CRITICAL WARNING] Row {target_row} already contains data in 'Client ID' column: '{existing_cell}'.")
            print("Aborting script to prevent overwriting your Google Sheets data. Please increment 'client_id_start'.\n")
            sys.exit(1)
            
        # Global deduplication setup
        seen_leads = set()
        print("[INFO] Fetching historical data for deduplication...")
        all_records = gs_worksheet.get_all_values()
        if len(all_records) > 1:
            headers = all_records[0]
            try:
                name_idx = headers.index("Business Name")
                url_idx = headers.index("Maps URL")
                for row in all_records[1:]:
                    if len(row) > max(name_idx, url_idx):
                        seen_leads.add((row[name_idx].strip(), row[url_idx].strip()))
                print(f"[INFO] Deduplication active: Loaded {len(seen_leads)} unique historical leads.")
            except ValueError:
                print("[WARNING] Could not map columns for deduplication. Headers might be missing.")
            
        gs_enabled = True
        print(f"[INFO] Google Sheets synced successfully. Target row {target_row} is empty. Real-time uploading enabled.")
    except SystemExit:
        sys.exit(1)
    except Exception as e:
        print(f"[WARNING] Google Sheets upload disabled: {e}")
        
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False, args=['--window-size=1920,1080'])
        context = await browser.new_context(viewport={'width': 1920, 'height': 1080})
        page = await context.new_page()
        await Stealth().apply_stealth_async(page)
        
        full_query = f"{search_query} {locality} {city}".strip()
        search_url = f"https://www.google.com/maps/search/{quote_plus(full_query)}"
        await page.goto(search_url)
        
        feed_selector = 'div[role="feed"]'
        try:
            await page.wait_for_selector(feed_selector, timeout=15000)
        except Exception:
            print("Could not find the feed container. Exiting.")
            await browser.close()
            return
            
        scraped_urls = set()
        client_id_counter = client_id_start
        end_reached = False
        empty_scroll_count = 0
        
        while len(leads) < num_of_leads and not end_reached:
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
                    await page.wait_for_timeout(3000)
                continue

            # Reset counter since we found cards
            empty_scroll_count = 0

            for name_attr, url in new_items:
                if len(leads) >= num_of_leads:
                    break
                    
                scraped_urls.add(url)
                
                # Fast Deduplication Check (Name + Maps URL)
                if (name_attr.strip(), url.strip()) in seen_leads:
                    print(f"[SKIP] Duplicate detected: '{name_attr}'. Already in database. Skipping...")
                    continue
                    
                seen_leads.add((name_attr.strip(), url.strip()))
                
                # Open details in a new tab to preserve the search list state perfectly
                detail_page = await context.new_page()
                try:
                    await detail_page.goto(url, timeout=30000)
                    
                    try:
                        await detail_page.wait_for_selector('h1', timeout=5000)
                        await detail_page.wait_for_timeout(1500)
                        
                        name = name_attr
                        if not name:
                            name_elem = await detail_page.query_selector('h1.DUwDvf')
                            if name_elem:
                                name = await name_elem.inner_text()
                            else:
                                name_elem = await detail_page.query_selector('h1')
                                if name_elem:
                                    name = await name_elem.inner_text()
                            
                        phones = []
                        phone_elems = await detail_page.query_selector_all('button[data-item-id^="phone:tel:"]')
                        for pe in phone_elems:
                            phone_attr = await pe.get_attribute('data-item-id')
                            if phone_attr:
                                p_num = phone_attr.replace('phone:tel:', '').strip()
                                if p_num and p_num not in phones:
                                    phones.append(p_num)
                        phone = " / ".join(phones)
                                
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
                                
                        # Extract Timings
                        timings = ""
                        timings_elem = await detail_page.query_selector('.ZDu9vd')
                        if timings_elem:
                            timings = (await timings_elem.inner_text()).replace('\n', ' ').strip()
                        if not timings:
                            alt_timing = await detail_page.query_selector('[data-item-id*="schedule"]')
                            if alt_timing:
                                timings = (await alt_timing.inner_text()).replace('\n', ' ').strip()
                                if not timings:
                                    timings = await alt_timing.get_attribute('aria-label') or ""
                            
                        website = ""
                        website_elem = await detail_page.query_selector('a[data-item-id="authority"]')
                        if website_elem:
                            website = await website_elem.get_attribute('href')
                            
                        address = ""
                        addr_elem = await detail_page.query_selector('[data-item-id="address"] .Io6YTe, [data-item-id="address"]')
                        if addr_elem:
                            address = (await addr_elem.inner_text()).strip()
                            
                        # Extract State by parsing the entire body text of the maps listing
                        state_found = "State"
                        try:
                            body_text = await detail_page.inner_text('body', timeout=2000)
                            for s in INDIAN_STATES:
                                if re.search(r'\b' + re.escape(s) + r'\b', body_text, re.IGNORECASE):
                                    state_found = s
                                    break
                        except Exception:
                            pass
                                    
                        # Construct the dynamic City/State/Locality string
                        city_state_loc = f"{city.title()}/{state_found}/{clean_loc}"
                            
                        website_data = await crawl_website(website)
                        
                        lead_row = {col: "" for col in COLUMNS}
                        lead_row["Client ID"] = client_id_counter
                        lead_row["Date Added"] = today_formatted
                        lead_row["Business Name"] = name
                        lead_row["Industry/Niche"] = industry
                        lead_row["City/State"] = city_state_loc
                        lead_row["Phone/WhatsApp"] = phone
                        lead_row["Email"] = website_data["Email"]
                        lead_row["Instagram"] = website_data["Instagram"]
                        lead_row["LinkedIn"] = website_data["LinkedIn"]
                        lead_row["Ratings"] = rating
                        lead_row["Number Of Reviews"] = num_reviews
                        lead_row["Timings"] = timings
                        lead_row["Address"] = address.replace('\n', ', ') if address else ""
                        lead_row["Maps URL"] = url
                        lead_row["Website URL"] = website
                        
                        leads.append(lead_row)
                        print(f"[SUCCESS] Client ID #{client_id_counter}: '{name}' parsed completely.")
                        
                        if gs_enabled:
                            try:
                                row_data = [lead_row.get(col, "") for col in COLUMNS]
                                target_row = client_id_counter + 1
                                gs_worksheet.update(values=[row_data], range_name=f"A{target_row}")
                            except Exception as e:
                                print(f"[ERROR] Failed to sync Client ID #{client_id_counter} to Google Sheets: {e}")
                                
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

        await browser.close()
        
    df = pd.DataFrame(leads, columns=COLUMNS)
    df.to_excel('google_maps_leads.xlsx', index=False)
    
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
    asyncio.run(main())
