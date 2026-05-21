import asyncio
from playwright.async_api import async_playwright

async def test():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto('https://www.google.com/maps/search/Gyms+in+Dubai+Marina+Dubai')
        
        await page.wait_for_selector('div[role="feed"]', timeout=10000)
        await page.wait_for_timeout(3000)
        
        for i in range(10):
            cards = await page.query_selector_all('a[href*="https://www.google.com/maps/place/"]')
            print(f"Scroll {i}: Found {len(cards)} cards")
            
            if cards:
                try:
                    await cards[-1].focus()
                    await page.keyboard.press("PageDown")
                    await page.keyboard.press("PageDown")
                except Exception as e:
                    print(f"Error focusing: {e}")
                    
                await page.wait_for_timeout(2000)
                
        await browser.close()

asyncio.run(test())
