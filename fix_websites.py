import asyncio
import pandas as pd
from playwright.async_api import async_playwright
import gspread

SPREADSHEET_NAME = "Google Maps Leads"
WORKSHEET_NAME = "Sheet1"
SERVICE_ACCOUNT_FILE = "service_account.json"

async def fix_websites():
    print("\n=======================================================")
    print("[INIT] INITIALIZING LOCAL-SESSION WEBSITE FIXER")
    print("=======================================================\n")
    
    print("[INFO] Loading current session leads from local Excel...")
    try:
        df = pd.read_excel('google_maps_leads.xlsx')
    except Exception as e:
        print(f"[ERROR] Failed to load local Excel file: {e}")
        return
        
    missing_indices = df[df['Website URL'].isna() | (df['Website URL'] == '') | (df['Website URL'].astype(str).str.strip() == '')].index
    total_missing = len(missing_indices)
    
    if total_missing == 0:
        print("[SUCCESS] No missing websites found in the current session!")
        return
        
    print(f"[INFO] Found {total_missing} leads with missing websites. Booting Playwright...\n")
    
    fixed_count = 0
    rescued_websites = {} # Map Client ID -> Website
    
    # 1. Rescue missing websites
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        
        for count, idx in enumerate(missing_indices, 1):
            row = df.loc[idx]
            client_id = str(row['Client ID'])
            name = str(row['Business Name']).encode('ascii', 'replace').decode('ascii')
            url = row['Maps URL']
            
            print(f"[{count}/{total_missing}] Analyzing: {name} (ID: {client_id})")
            
            if pd.isna(url) or not str(url).startswith("http"):
                print("  [SKIP] No valid Maps URL found. Skipping.")
                continue
                
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=25000)
                await page.wait_for_timeout(6000) # Give React UI time to render
                
                website = ""
                # A: Try standard authority
                website_elem = await page.query_selector('a[data-item-id="authority"]')
                if website_elem:
                    website = await website_elem.get_attribute('href')
                    
                # B: Try robust fallback
                if not website:
                    web_elems = await page.query_selector_all("[aria-label*='Website'], [aria-label*='website'], [data-item-id*='authority']")
                    for w in web_elems:
                        href = await w.get_attribute("href")
                        if href and "google.com" not in href:
                            website = href
                            break
                            
                # C: Menu / Reservation fallback
                if not website:
                    fallback_elem = await page.query_selector('a[data-item-id="menu"], a[data-item-id="action:link"]')
                    if fallback_elem:
                        f_href = await fallback_elem.get_attribute('href')
                        if f_href and 'google.com' not in f_href:
                            website = f_href
                            
                if website:
                    print(f"  [SUCCESS] Website Rescued: {website}")
                    df.at[idx, 'Website URL'] = website
                    rescued_websites[client_id] = website
                    fixed_count += 1
                else:
                    print("  [SKIP] No website listed for this business on Google Maps.")
                    
            except Exception as e:
                print(f"  [ERROR] Playwright error: {str(e)[:100]}...")
                
        await browser.close()
        
    print(f"\n=======================================================")
    print(f"[DONE] OPERATION COMPLETE! Rescued {fixed_count} websites.")
    print("=======================================================")
    
    # 2. Sync to Google Sheets explicitly safely
    if rescued_websites:
        print("[INFO] Connecting to Google Sheets to locate these specific rows...")
        try:
            gc = gspread.service_account(filename=SERVICE_ACCOUNT_FILE)
            sh = gc.open(SPREADSHEET_NAME)
            gs_worksheet = sh.worksheet(WORKSHEET_NAME)
            
            # Fetch minimal data just to map Client IDs to Row Numbers
            gs_data = gs_worksheet.get_all_values()
            headers = gs_data[0]
            
            try:
                client_id_col = headers.index("Client ID")
            except ValueError:
                print("[ERROR] 'Client ID' column not found in Google Sheets!")
                return
                
            updates = []
            
            # Find the row numbers for the rescued client IDs
            for row_idx, row in enumerate(gs_data):
                if row_idx == 0: continue # Skip headers
                if len(row) > client_id_col:
                    gs_client_id = str(row[client_id_col]).strip()
                    if gs_client_id in rescued_websites:
                        # GSpread rows are 1-indexed. row_idx is 0-indexed, so add 1.
                        actual_sheet_row = row_idx + 1
                        website = rescued_websites[gs_client_id]
                        updates.append({
                            'range': f'G{actual_sheet_row}',
                            'values': [[website]]
                        })
                        
            if updates:
                print(f"[INFO] Pushing safe batch update to modify ONLY {len(updates)} specific cells...")
                gs_worksheet.batch_update(updates, value_input_option="USER_ENTERED")
                print("[SUCCESS] Live Google Sheets successfully patched without touching any other data!")
            else:
                print("[WARN] Rescued websites were not found in Google Sheets! Are you sure they synced during the scrape?")
                
        except Exception as e:
            print(f"[ERROR] Failed to patch Google Sheets: {e}")
            
    # Save Local Excel
    df.to_excel('google_maps_leads.xlsx', index=False)
    print("[SUCCESS] Local Excel file overwritten with the rescued session data.")

if __name__ == "__main__":
    asyncio.run(fix_websites())
