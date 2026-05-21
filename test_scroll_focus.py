import asyncio
from playwright.async_api import async_playwright

async def test():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()
        await page.goto('https://www.google.com/maps/search/Gyms+in+Dubai+Marina+Dubai')
        
        await page.wait_for_selector('div[role="feed"]', timeout=10000)
        await page.wait_for_timeout(3000)
        
        for i in range(5):
            cards = await page.query_selector_all('a[href*="https://www.google.com/maps/place/"]')
            print(f"Scroll {i}: Found {len(cards)} cards")
            
            if cards:
                # Open a new tab and close it to simulate the focus loss
                detail_page = await context.new_page()
                await detail_page.goto("https://example.com")
                await detail_page.close()
                
                # Try to scroll
                await page.bring_to_front()
                await page.wait_for_timeout(500)
                
                cards_fresh = await page.query_selector_all('a[href*="https://www.google.com/maps/place/"]')
                try:
                    await cards_fresh[-1].hover()
                    await cards_fresh[-1].focus()
                    await page.keyboard.press("PageDown")
                    await page.wait_for_timeout(500)
                    await page.keyboard.press("PageDown")
                except Exception as e:
                    print(f"Error focusing: {e}")
                    
                await page.wait_for_timeout(3000)
                
        await browser.close()

asyncio.run(test())
