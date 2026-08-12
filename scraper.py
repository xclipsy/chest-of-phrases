import asyncio
import threading

from playwright.async_api import async_playwright

BASE_URL = "https://quotes.toscrape.com"


async def extract_phrases():
    phrases = []

    async with async_playwright() as p:
        try:
            browser = await p.chromium.launch(channel="chrome", headless=True)
        except Exception:
            browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        flag = True
        counter = 1
        while flag:
            await page.goto(f"{BASE_URL}/page/{counter}")
            elements = await page.locator(".quote").all()
            if elements:
                for element in elements:
                    phrase = await element.locator(".text").inner_text()
                    phrase = phrase.replace("\u201c", "").replace("\u201d", "")
                    author = await element.locator(".author").inner_text()
                    tags = await element.locator(".tags").inner_text()

                    phrases.append({
                        "author": author,
                        "phrase": phrase,
                        "tags": tags
                    })
                counter += 1
            else:
                flag = False
        await browser.close()
    return phrases


def run_async(coro):
    loop, out = asyncio.ProactorEventLoop(), {}

    def worker():
        out['r'] = loop.run_until_complete(coro)
        loop.close()

    t = threading.Thread(target=worker, daemon=True)
    t.start()
    t.join()
    return out['r']